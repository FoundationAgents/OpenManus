"""Helpers for normalizing Daytona command logs across SDK versions."""

from typing import Any


def extract_session_command_output(logs: Any) -> str:
    """Return session command logs as plain text.

    Older Daytona SDKs return the logs as a string. Newer SDKs return a
    ``SessionCommandLogsResponse``-like object with ``output``, ``stdout``
    and ``stderr`` attributes.
    """
    if logs is None:
        return ""
    if isinstance(logs, str):
        return logs

    output = getattr(logs, "output", None)
    if isinstance(output, str) and output:
        return output

    stdout = getattr(logs, "stdout", None) or ""
    stderr = getattr(logs, "stderr", None) or ""
    return "\n".join(part for part in (stdout, stderr) if isinstance(part, str) and part)
