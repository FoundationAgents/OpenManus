import asyncio
import os
import shlex
import signal
import sys

import pytest
import pytest_asyncio


pytestmark = pytest.mark.skipif(os.name != "posix", reason="Bash uses POSIX sessions")


def python_command(code):
    return f"{shlex.quote(sys.executable)} -c {shlex.quote(code)}"


@pytest_asyncio.fixture
async def bash_session(offline_tool_config):
    from app.tool.bash import _BashSession

    session = _BashSession()
    session._timeout = 2
    await session.start()
    try:
        yield session
    finally:
        try:
            os.killpg(session._process.pid, signal.SIGKILL)
        except ProcessLookupError:
            pass
        await asyncio.wait_for(session._process.communicate(), 3)


@pytest.mark.asyncio
@pytest.mark.parametrize("stream", ["stdout", "stderr"])
async def test_output_larger_than_the_pipe_limit_is_drained(bash_session, stream):
    command = python_command(f"import sys; sys.{stream}.write('x' * 300000)")
    result = await bash_session.run(command)
    assert result.output == ("x" * 300000 if stream == "stdout" else "")
    assert result.error == ("x" * 300000 if stream == "stderr" else "")


@pytest.mark.asyncio
async def test_both_large_streams_are_drained_concurrently(bash_session):
    code = (
        "import sys\n"
        "for _ in range(32):\n"
        " sys.stdout.write('x' * 16384); sys.stdout.flush()\n"
        " sys.stderr.write('y' * 16384); sys.stderr.flush()\n"
    )
    result = await bash_session.run(python_command(code))
    assert result.output == "x" * 524288
    assert result.error == "y" * 524288


@pytest.mark.asyncio
async def test_literal_old_sentinel_in_output_does_not_end_the_response(bash_session):
    result = await bash_session.run("printf 'before<<exit>>after'")
    assert result.output == "before<<exit>>after"


@pytest.mark.asyncio
async def test_trailing_shell_comment_does_not_hide_the_completion_marker(bash_session):
    result = await bash_session.run("printf 'done' # a valid shell comment")
    assert result.output == "done"


@pytest.mark.asyncio
async def test_utf8_split_between_writes_is_decoded_after_completion(bash_session):
    code = (
        "import sys,time; sys.stdout.buffer.write(b'\\xe4'); sys.stdout.flush(); "
        "time.sleep(0.35); sys.stdout.buffer.write(b'\\xb8\\xad'); sys.stdout.flush()"
    )
    result = await bash_session.run(python_command(code))
    assert result.output == "中"


@pytest.mark.asyncio
async def test_sequential_calls_keep_streams_separate(bash_session):
    first = await bash_session.run("printf 'first'; printf 'error one' >&2")
    second = await bash_session.run("printf 'second'; printf 'error two' >&2")
    assert (first.output, first.error) == ("first", "error one")
    assert (second.output, second.error) == ("second", "error two")


@pytest.mark.asyncio
async def test_concurrent_calls_do_not_consume_each_others_response(bash_session):
    first, second = await asyncio.gather(
        bash_session.run("printf 'first'"), bash_session.run("printf 'second'")
    )
    assert (first.output, second.output) == ("first", "second")


@pytest.mark.asyncio
async def test_timeout_still_requires_a_restart(bash_session):
    from app.exceptions import ToolError

    bash_session._timeout = 0.1
    with pytest.raises(ToolError, match="timed out"):
        await bash_session.run("sleep 5")
    with pytest.raises(ToolError, match="must be restarted"):
        await bash_session.run("printf 'next'")


@pytest.mark.asyncio
async def test_shell_eof_is_reported_as_a_closed_stream(bash_session):
    from app.exceptions import ToolError

    with pytest.raises(ToolError, match="closed|exited"):
        await bash_session.run("exit")


@pytest.mark.asyncio
async def test_cancelling_an_incomplete_response_requires_a_restart(
    bash_session, tmp_path
):
    from app.exceptions import ToolError

    started = tmp_path / "started"
    command = python_command(
        f"from pathlib import Path; import time; Path({str(started)!r}).write_text('ready'); time.sleep(5)"
    )
    task = asyncio.create_task(bash_session.run(command))

    async def wait_for_start():
        while not started.exists():
            await asyncio.sleep(0.01)

    try:
        await asyncio.wait_for(wait_for_start(), 1)
    finally:
        task.cancel()
        with pytest.raises(asyncio.CancelledError):
            await task
    with pytest.raises(ToolError, match="previous command"):
        await bash_session.run("printf 'next'")


@pytest.mark.asyncio
async def test_empty_command_returns_empty_streams(bash_session):
    result = await bash_session.run("")
    assert (result.output, result.error) == ("", "")


@pytest.mark.asyncio
async def test_persistent_stderr_redirection_does_not_close_completion_channel(
    bash_session,
):
    first = await bash_session.run("exec 2>&1; printf 'merged' >&2")
    second = await bash_session.run("printf 'later' >&2")
    assert (first.output, first.error) == ("merged", "")
    assert (second.output, second.error) == ("later", "")


@pytest.mark.asyncio
async def test_commands_keep_their_working_directory(bash_session, tmp_path):
    await bash_session.run(f"cd {shlex.quote(str(tmp_path))}")
    result = await bash_session.run("pwd")
    assert result.output == str(tmp_path)


@pytest.mark.asyncio
async def test_user_file_descriptors_persist_between_commands(bash_session, tmp_path):
    output = tmp_path / "descriptor-output.txt"
    await bash_session.run(f"exec 3>{shlex.quote(str(output))}; printf 'first' >&3")
    await bash_session.run("printf 'second' >&3")
    await bash_session.run("exec 3>&-")
    assert output.read_text() == "firstsecond"
