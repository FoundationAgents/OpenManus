from types import SimpleNamespace

from app.daytona.logs import extract_session_command_output


def test_string_logs_are_returned_as_is():
    assert extract_session_command_output("not_exists") == "not_exists"


def test_response_output_is_preferred():
    logs = SimpleNamespace(output="combined", stdout="out", stderr="err")
    assert extract_session_command_output(logs) == "combined"


def test_response_falls_back_to_stdout_and_stderr():
    logs = SimpleNamespace(output=None, stdout="out", stderr="err")
    assert extract_session_command_output(logs) == "out\nerr"


def test_missing_logs_return_empty_string():
    assert extract_session_command_output(None) == ""
