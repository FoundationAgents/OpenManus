import pytest

from app.tool.python_execute import PythonExecute


@pytest.mark.asyncio
async def test_output_before_exception_is_kept():
    result = await PythonExecute().execute(
        "print('row 1 ok'); print('row 2 has a wrong date'); "
        "raise ValueError('stopped')"
    )
    assert result["success"] is False
    assert "row 1 ok" in result["observation"]
    assert "row 2 has a wrong date" in result["observation"]
    assert "stopped" in result["observation"]


@pytest.mark.asyncio
async def test_output_and_message_before_sys_exit_are_kept():
    result = await PythonExecute().execute(
        "import sys; print('checked 12 invoices'); "
        "sys.exit('invoice 7 has no date')"
    )
    assert result["success"] is False
    assert "checked 12 invoices" in result["observation"]
    assert "invoice 7 has no date" in result["observation"]


@pytest.mark.asyncio
async def test_output_before_timeout_is_kept():
    result = await PythonExecute().execute(
        "import time; print('step 1 done', flush=True); time.sleep(8)",
        timeout=1,
    )
    assert result["success"] is False
    assert "step 1 done" in result["observation"]
    assert "Execution timeout after 1 seconds" in result["observation"]


@pytest.mark.asyncio
async def test_child_process_output_is_captured():
    result = await PythonExecute().execute(
        "import subprocess; "
        "subprocess.run(['sh', '-c', 'echo uploaded; echo health check failed >&2'])"
    )
    assert result["success"] is True
    assert "uploaded" in result["observation"]
    assert "health check failed" in result["observation"]


@pytest.mark.asyncio
async def test_plain_output_still_works():
    result = await PythonExecute().execute("print('hello')")
    assert result == {"observation": "hello\n", "success": True}
