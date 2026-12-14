from pathlib import Path

import pytest


@pytest.fixture(scope="module")
def offline_tool_config():
    path = Path(__file__).resolve().parents[2] / "config" / "config.toml"
    contents = (
        '[llm]\nmodel = "offline-test"\napi_key = "offline-test"\n'
        'base_url = "http://127.0.0.1:1"\n'
        '[daytona]\ndaytona_api_key = "offline-test"\n'
    )
    created = not path.exists()
    if created:
        path.write_text(contents)
    try:
        yield
    finally:
        if created and path.exists() and path.read_text() == contents:
            path.unlink()
