from unittest.mock import patch

import pytest


with patch(
    "tomllib.load",
    return_value={
        "llm": {"model": "test", "base_url": "http://localhost", "api_key": "test"},
        "daytona": {"daytona_api_key": "test"},
    },
):
    from app.llm import TokenCounter


@pytest.mark.parametrize(
    "image, expected",
    [
        ({"image_url": {"url": "sample", "detail": "low"}}, 85),
        ({"image_url": {"url": "sample", "detail": "high"}}, 765),
        (
            {
                "image_url": {"url": "sample", "detail": "high"},
                "dimensions": (1536, 768),
            },
            1105,
        ),
        ({"image_url": {"url": "sample"}, "detail": "low"}, 85),
        ({"image_url": "sample"}, 1024),
    ],
)
def test_count_image_in_message_content(image, expected):
    counter = TokenCounter(tokenizer=None)
    assert counter.count_content([{"type": "image_url", **image}]) == expected
