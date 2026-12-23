import pytest


@pytest.fixture
def python_tool(offline_tool_config):
    from app.tool.python_execute import PythonExecute

    return PythonExecute()


@pytest.mark.asyncio
@pytest.mark.parametrize(
    "code, observation, success",
    [
        ("import sys\nprint('before')\nsys.exit(0)\nprint('after')", "before\n", True),
        ("import sys\nsys.exit()", "", True),
        ("raise SystemExit", "", True),
        ("import sys\nsys.exit(False)", "", True),
        ("import sys\nprint('before')\nsys.exit(2)", "before\nSystemExit: 2", False),
        ("raise SystemExit('problem')", "SystemExit: problem", False),
        ("raise SystemExit('0')", "SystemExit: 0", False),
        ("raise SystemExit(0.0)", "SystemExit: 0.0", False),
        ("print('正常完成')", "正常完成\n", True),
        ("raise ValueError('ordinary error')", "ordinary error", False),
    ],
)
async def test_system_exit_preserves_output_and_exit_status(
    python_tool, code, observation, success
):
    result = await python_tool.execute(code=code, timeout=30)

    assert result == {"observation": observation, "success": success}
