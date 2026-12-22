from types import SimpleNamespace

import pytest

from app.sandbox.core.sandbox import DockerSandbox


def _make_sandbox(
    work_dir: str = "/workspace",
    volume_bindings: dict[str, str] | None = None,
    include_bindings: bool = True,
) -> DockerSandbox:
    sandbox = object.__new__(DockerSandbox)
    sandbox.config = SimpleNamespace(work_dir=work_dir)
    if include_bindings:
        sandbox.volume_bindings = volume_bindings or {}
    return sandbox


@pytest.mark.parametrize(
    ("raw_path", "expected"),
    [
        ("file.txt", "/workspace/file.txt"),
        ("sub/file.txt", "/workspace/sub/file.txt"),
        ("/workspace", "/workspace"),
        ("/workspace/sub/file.txt", "/workspace/sub/file.txt"),
    ],
)
def test_safe_resolve_path_allows_workspace_paths(raw_path: str, expected: str) -> None:
    sandbox = _make_sandbox()
    assert sandbox._safe_resolve_path(raw_path) == expected


def test_safe_resolve_path_allows_trailing_slash_and_missing_bindings_attr() -> None:
    sandbox = _make_sandbox(work_dir="/workspace/", include_bindings=False)
    assert sandbox._safe_resolve_path("file.txt") == "/workspace/file.txt"
    assert sandbox._safe_resolve_path("/workspace/nested") == "/workspace/nested"


def test_safe_resolve_path_allows_configured_volume_bindings() -> None:
    sandbox = _make_sandbox(volume_bindings={"/host/data": "/data"})
    assert sandbox._safe_resolve_path("/data") == "/data"
    assert sandbox._safe_resolve_path("/data/test.txt") == "/data/test.txt"


@pytest.mark.parametrize(
    "unsafe_path",
    [
        "../etc/hostname",
        "a/../../etc/hostname",
        "/workspace/../etc/hostname",
        "..\\etc\\hostname",
        "",
        "/workspace/a\x00b",
    ],
)
def test_safe_resolve_path_rejects_unsafe_patterns(unsafe_path: str) -> None:
    sandbox = _make_sandbox()
    with pytest.raises(ValueError, match="unsafe patterns"):
        sandbox._safe_resolve_path(unsafe_path)


@pytest.mark.parametrize(
    "outside_path",
    [
        "/etc/hostname",
        "/",
        "//etc/hostname",
        "/workspace-other/secret.txt",
        "/data-other/test.txt",
    ],
)
def test_safe_resolve_path_rejects_paths_outside_allowed_roots(
    outside_path: str,
) -> None:
    sandbox = _make_sandbox(volume_bindings={"/host/data": "/data"})
    with pytest.raises(ValueError, match="outside allowed sandbox directories"):
        sandbox._safe_resolve_path(outside_path)
