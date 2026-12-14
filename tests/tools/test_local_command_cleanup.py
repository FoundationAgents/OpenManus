import asyncio
import os
import shlex
import signal
import subprocess
import sys

import pytest
import pytest_asyncio


pytestmark = pytest.mark.skipif(
    os.name != "posix", reason="POSIX process-group regression"
)


def child_is_running(pid):
    result = subprocess.run(
        ["ps", "-o", "stat=", "-p", str(pid)],
        capture_output=True,
        text=True,
        check=False,
    )
    status = result.stdout.strip()
    return bool(status) and not status.startswith("Z")


def kill_owned_child(pid):
    try:
        os.kill(pid, signal.SIGKILL)
    except ProcessLookupError:
        pass


def command_with_child(pid_file):
    code = (
        "import os,time; from pathlib import Path; "
        f"Path({str(pid_file)!r}).write_text(str(os.getpid())); "
        "print('child ready', flush=True); time.sleep(5)"
    )
    return f"{shlex.quote(sys.executable)} -c {shlex.quote(code)} & wait"


async def wait_for_pid(path):
    async def read_pid():
        while not path.exists() or not path.read_text():
            await asyncio.sleep(0.01)
        return int(path.read_text())

    return await asyncio.wait_for(read_pid(), 3)


@pytest_asyncio.fixture
async def local_operator(offline_tool_config, monkeypatch):
    from app.tool.file_operators import LocalFileOperator

    processes = []
    real_spawn = asyncio.create_subprocess_shell

    async def record_spawn(*args, **kwargs):
        process = await real_spawn(*args, **kwargs)
        processes.append(process)
        return process

    monkeypatch.setattr(asyncio, "create_subprocess_shell", record_spawn)
    yield LocalFileOperator(), processes
    for process in processes:
        if process.returncode is None:
            process.kill()
        try:
            await asyncio.wait_for(process.communicate(), 2)
        except (asyncio.TimeoutError, ProcessLookupError):
            pass


@pytest.mark.asyncio
async def test_timeout_terminates_the_command_child_and_reaps_the_shell(
    local_operator, tmp_path
):
    operator, processes = local_operator
    pid_file = tmp_path / "child.pid"
    task = asyncio.create_task(
        operator.run_command(command_with_child(pid_file), timeout=2)
    )
    pid = None
    try:
        pid = await wait_for_pid(pid_file)
        with pytest.raises(TimeoutError, match="timed out after 2"):
            await task
        assert not child_is_running(pid)
        assert processes[0].returncode is not None
    finally:
        if pid is not None:
            kill_owned_child(pid)
        if not task.done():
            task.cancel()
            with pytest.raises(asyncio.CancelledError):
                await task


@pytest.mark.asyncio
async def test_cancellation_terminates_the_child_before_propagating(
    local_operator, tmp_path
):
    operator, processes = local_operator
    pid_file = tmp_path / "child.pid"
    task = asyncio.create_task(
        operator.run_command(command_with_child(pid_file), timeout=10)
    )
    pid = None
    try:
        pid = await wait_for_pid(pid_file)
        task.cancel()
        with pytest.raises(asyncio.CancelledError):
            await task
        assert not child_is_running(pid)
        assert processes[0].returncode is not None
    finally:
        if pid is not None:
            kill_owned_child(pid)
        if not task.done():
            task.cancel()
            with pytest.raises(asyncio.CancelledError):
                await task


@pytest.mark.asyncio
async def test_success_keeps_stdout_stderr_and_exit_status(local_operator):
    operator, _ = local_operator
    result = await operator.run_command("printf 'output'; printf 'error' >&2; exit 7")
    assert result == (7, "output", "error")


@pytest.mark.asyncio
async def test_none_timeout_still_allows_a_successful_command(local_operator):
    operator, _ = local_operator
    assert await operator.run_command("printf 'done'", timeout=None) == (0, "done", "")
