"""Regression tests for CRLF preservation in str_replace_editor (#1530)."""

import asyncio
from pathlib import Path

_CONFIG_PATH = Path(__file__).parents[2] / "config" / "config.toml"
_CREATED_TEST_CONFIG = not _CONFIG_PATH.exists()
if _CREATED_TEST_CONFIG:
    _CONFIG_PATH.write_text(
        '[llm]\nmodel = "test"\nbase_url = "http://localhost"\n'
        'api_key = "test"\n'
    )

try:
    from app.tool.file_operators import LocalFileOperator
    from app.tool.str_replace_editor import StrReplaceEditor
finally:
    if _CREATED_TEST_CONFIG:
        _CONFIG_PATH.unlink()


def _editor():
    return StrReplaceEditor(), LocalFileOperator()


def test_str_replace_preserves_crlf(tmp_path):
    editor, operator = _editor()
    path = tmp_path / "settings.ini"
    path.write_bytes(b"[server]\r\nhost=localhost\r\ntimeout=30\r\n")
    asyncio.run(
        editor.str_replace(
            str(path), "timeout=30", "timeout=60", operator=operator
        )
    )
    assert path.read_bytes() == b"[server]\r\nhost=localhost\r\ntimeout=60\r\n"


def test_str_replace_multiline_old_str_on_crlf(tmp_path):
    editor, operator = _editor()
    path = tmp_path / "settings.ini"
    path.write_bytes(b"host=localhost\r\ntimeout=30\r\n")
    asyncio.run(
        editor.str_replace(
            str(path),
            "host=localhost\ntimeout=30",
            "host=example.com\ntimeout=60",
            operator=operator,
        )
    )
    assert path.read_bytes() == b"host=example.com\r\ntimeout=60\r\n"


def test_insert_preserves_crlf(tmp_path):
    editor, operator = _editor()
    path = tmp_path / "orders.csv"
    path.write_bytes(b"a\r\nb\r\n")
    asyncio.run(editor.insert(str(path), 1, "x", operator=operator))
    assert path.read_bytes() == b"a\r\nx\r\nb\r\n"


def test_lf_file_stays_lf_and_undo_restores_crlf(tmp_path):
    editor, operator = _editor()
    lf_path = tmp_path / "lf.txt"
    lf_path.write_bytes(b"a\nb\n")
    asyncio.run(
        editor.str_replace(str(lf_path), "a", "z", operator=operator)
    )
    assert lf_path.read_bytes() == b"z\nb\n"

    crlf_path = tmp_path / "crlf.txt"
    crlf_path.write_bytes(b"a\r\nb\r\n")
    asyncio.run(
        editor.str_replace(str(crlf_path), "a", "z", operator=operator)
    )
    assert crlf_path.read_bytes() == b"z\r\nb\r\n"
    asyncio.run(editor.undo_edit(str(crlf_path), operator=operator))
    assert crlf_path.read_bytes() == b"a\r\nb\r\n"
