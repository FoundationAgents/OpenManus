import asyncio
import os
from typing import Optional
from uuid import uuid4

from app.exceptions import ToolError
from app.tool.base import BaseTool, CLIResult


_BASH_DESCRIPTION = """Execute a bash command in the terminal.
* Long running commands: For commands that may run indefinitely, it should be run in the background and the output should be redirected to a file, e.g. command = `python3 app.py > server.log 2>&1 &`.
* Interactive: If a bash command returns exit code `-1`, this means the process is not yet finished. The assistant must then send a second call to terminal with an empty `command` (which will retrieve any additional logs), or it can send additional text (set `command` to the text) to STDIN of the running process, or it can send command=`ctrl+c` to interrupt the process.
* Timeout: If a command execution result says "Command timed out. Sending SIGINT to the process", the assistant should retry running the command in the background.
"""


class _BashSession:
    """A session of a bash shell."""

    _started: bool
    _process: asyncio.subprocess.Process

    command: str = "/bin/bash"
    _timeout: float = 120.0  # seconds
    _sentinel: str = "<<exit>>"

    def __init__(self):
        self._started = False
        self._requires_restart = False
        self._run_lock = asyncio.Lock()

    async def start(self):
        if self._started:
            return

        self._process = await asyncio.create_subprocess_shell(
            self.command,
            preexec_fn=os.setsid,
            shell=True,
            bufsize=0,
            stdin=asyncio.subprocess.PIPE,
            stdout=asyncio.subprocess.PIPE,
            stderr=asyncio.subprocess.PIPE,
        )
        assert self._process.stdin
        # Completion markers must survive user commands such as `exec 2>&1`.
        self._process.stdin.write(b"exec 9>&1 8>&2\n")
        await self._process.stdin.drain()

        self._started = True

    def stop(self):
        """Terminate the bash shell."""
        if not self._started:
            raise ToolError("Session has not started.")
        if self._process.returncode is not None:
            return
        self._process.terminate()

    async def run(self, command: str):
        """Execute a command in the bash shell."""
        async with self._run_lock:
            return await self._run_command(command)

    async def _read_until_marker(self, reader: asyncio.StreamReader, marker: bytes):
        output = bytearray()
        while True:
            chunk = await reader.read(65536)
            if not chunk:
                raise ToolError(
                    "bash output stream closed before command completion and must be restarted"
                )
            search_start = max(0, len(output) - len(marker) + 1)
            output.extend(chunk)
            index = output.find(marker, search_start)
            if index >= 0:
                return bytes(output[:index])

    async def _run_command(self, command: str):
        if not self._started:
            raise ToolError("Session has not started.")
        if self._process.returncode is not None:
            return CLIResult(
                system="tool must be restarted",
                error=f"bash has exited with returncode {self._process.returncode}",
            )
        if self._requires_restart:
            raise ToolError(
                "bash did not complete its previous command and must be restarted",
            )

        # we know these are not None because we created the process with PIPEs
        assert self._process.stdin
        assert self._process.stdout
        assert self._process.stderr

        marker = f"{self._sentinel}{uuid4().hex}"
        delimiter = f"\n{marker}\n".encode()
        readers = [
            asyncio.create_task(
                self._read_until_marker(self._process.stdout, delimiter)
            ),
            asyncio.create_task(
                self._read_until_marker(self._process.stderr, delimiter)
            ),
        ]
        try:
            async with asyncio.timeout(self._timeout):
                self._process.stdin.write(
                    # Keep the marker descriptors out of commands and their children.
                    (
                        f"{{\n:\n{command}\n}} 9>&- 8>&-\n"
                        f"builtin printf '\\n%s\\n' '{marker}' >&9\n"
                        f"builtin printf '\\n%s\\n' '{marker}' >&8\n"
                    ).encode()
                )
                await self._process.stdin.drain()
                output, error = await asyncio.gather(*readers)
        except asyncio.TimeoutError:
            self._requires_restart = True
            raise ToolError(
                f"timed out: bash has not returned in {self._timeout} seconds and must be restarted",
            ) from None
        except (asyncio.CancelledError, ToolError):
            self._requires_restart = True
            raise
        except (BrokenPipeError, ConnectionResetError):
            self._requires_restart = True
            raise ToolError("bash input stream closed and must be restarted") from None
        finally:
            for reader in readers:
                if not reader.done():
                    reader.cancel()
            await asyncio.gather(*readers, return_exceptions=True)

        return CLIResult(
            output=output.decode().removesuffix("\n"),
            error=error.decode().removesuffix("\n"),
        )


class Bash(BaseTool):
    """A tool for executing bash commands"""

    name: str = "bash"
    description: str = _BASH_DESCRIPTION
    parameters: dict = {
        "type": "object",
        "properties": {
            "command": {
                "type": "string",
                "description": "The bash command to execute. Can be empty to view additional logs when previous exit code is `-1`. Can be `ctrl+c` to interrupt the currently running process.",
            },
        },
        "required": ["command"],
    }

    _session: Optional[_BashSession] = None

    async def execute(
        self, command: str | None = None, restart: bool = False, **kwargs
    ) -> CLIResult:
        if restart:
            if self._session:
                self._session.stop()
            self._session = _BashSession()
            await self._session.start()

            return CLIResult(system="tool has been restarted.")

        if self._session is None:
            self._session = _BashSession()
            await self._session.start()

        if command is not None:
            return await self._session.run(command)

        raise ToolError("no command provided.")


if __name__ == "__main__":
    bash = Bash()
    rst = asyncio.run(bash.execute("ls -l"))
    print(rst)
