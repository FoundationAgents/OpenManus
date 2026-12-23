import pytest

from app.exceptions import ToolError
from app.tool.file_operators import LocalFileOperator
from app.tool.str_replace_editor import StrReplaceEditor


@pytest.mark.asyncio
@pytest.mark.parametrize(
    "content, old_str, lines",
    [
        ("header\na\nb\ngap\na\nb", "a\nb", [2, 5]),
        ("a\nb\na\nb\n", "a\nb\n", [1, 3]),
        ("x.y\nz\nxay\nz\nx.y\nz", "x.y\nz", [1, 5]),
        ("a a\nother\na", "a", [1, 3]),
    ],
)
async def test_duplicate_replacement_reports_start_lines(
    tmp_path, content, old_str, lines
):
    path = tmp_path / "example.txt"
    path.write_text(content)
    editor = StrReplaceEditor()

    with pytest.raises(ToolError) as exc:
        await editor.str_replace(path, old_str, "replacement", LocalFileOperator())

    assert f"in lines {lines}" in exc.value.message
    assert path.read_text() == content
