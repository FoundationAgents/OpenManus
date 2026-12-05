import sys
import types
from pathlib import Path

from pydantic import BaseModel

# Ensure app.bedrock can be tested even when boto3 is absent in lightweight CI.
if "boto3" not in sys.modules:
    sys.modules["boto3"] = types.SimpleNamespace(client=lambda *args, **kwargs: None)

_CONFIG_PATH = Path(__file__).parents[2] / "config" / "config.toml"
_CREATED_TEST_CONFIG = not _CONFIG_PATH.exists()
if _CREATED_TEST_CONFIG:
    _CONFIG_PATH.write_text(
        '[llm]\nmodel = "test"\nbase_url = "http://localhost"\napi_key = "test"\n'
        '\n[daytona]\ndaytona_api_key = "test"\n'
    )

try:
    from app.bedrock import ChatCompletions
    from app.tool.tool_collection import ToolCollection
finally:
    if _CREATED_TEST_CONFIG:
        _CONFIG_PATH.unlink()


class _DummyTool(BaseModel):
    name: str
    description: str = "dummy"
    parameters: dict = {"type": "object"}

    def to_param(self) -> dict:
        return {
            "type": "function",
            "function": {
                "name": self.name,
                "description": self.description,
                "parameters": self.parameters,
            },
        }


def test_tool_collection_to_params_is_deterministic_across_insertion_order():
    order_a = ToolCollection(
        _DummyTool(name="z_search"),
        _DummyTool(name="a_read"),
        _DummyTool(name="m_edit"),
    )
    order_b = ToolCollection(
        _DummyTool(name="m_edit"),
        _DummyTool(name="z_search"),
        _DummyTool(name="a_read"),
    )

    params_a = order_a.to_params()
    params_b = order_b.to_params()

    assert params_a == params_b
    assert [p["function"]["name"] for p in params_a] == ["a_read", "m_edit", "z_search"]


def test_bedrock_preserves_multiple_system_messages():
    completions = ChatCompletions(client=None)
    system_prompt, bedrock_messages = completions._convert_openai_messages_to_bedrock_format(
        [
            {"role": "system", "content": "Primary system prompt."},
            {"role": "system", "content": "MCP server instructions."},
            {"role": "user", "content": "Run task"},
        ]
    )

    assert system_prompt == [
        {"text": "Primary system prompt."},
        {"text": "MCP server instructions."},
    ]
    assert bedrock_messages == [{"role": "user", "content": [{"text": "Run task"}]}]
