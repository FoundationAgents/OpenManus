import multiprocessing
import os
import sys
import threading
from typing import Dict

from app.tool.base import BaseTool


class PythonExecute(BaseTool):
    """A tool for executing Python code with timeout and safety restrictions."""

    name: str = "python_execute"
    description: str = "Executes Python code string. Note: Only print outputs are visible, function return values are not captured. Use print statements to see results."
    parameters: dict = {
        "type": "object",
        "properties": {
            "code": {
                "type": "string",
                "description": "The Python code to execute.",
            },
        },
        "required": ["code"],
    }

    def _run_code(self, code: str, result_dict: dict, safe_globals: dict) -> None:
        # Stream everything written to stdout/stderr (including by child
        # processes, which inherit the file descriptors) into the shared
        # result as it is produced. Buffering it locally and only reading
        # it after exec() returns would lose the output whenever the code
        # raises, calls sys.exit(), or is killed on timeout.
        read_fd, write_fd = os.pipe()
        saved_fds = {}
        reader = None

        def _drain() -> None:
            while True:
                try:
                    chunk = os.read(read_fd, 4096)
                except OSError:
                    break
                if not chunk:
                    break
                previous = result_dict.get("observation", "")
                result_dict["observation"] = previous + chunk.decode(errors="replace")

        original_stdout, original_stderr = sys.stdout, sys.stderr
        capture_streams = []
        error = None
        success = True
        try:
            reader = threading.Thread(target=_drain, daemon=True)
            reader.start()
            for fd in (1, 2):
                saved_fds[fd] = os.dup(fd)
                os.dup2(write_fd, fd)
            sys.stdout = os.fdopen(
                os.dup(write_fd), "w", buffering=1, errors="replace"
            )
            sys.stderr = os.fdopen(
                os.dup(write_fd), "w", buffering=1, errors="replace"
            )
            capture_streams = [sys.stdout, sys.stderr]
            try:
                exec(code, safe_globals, safe_globals)
            except SystemExit as e:
                # sys.exit() is a normal way for executed code to stop;
                # keep its message instead of letting it kill this process
                # with an empty observation.
                if e.code not in (None, 0):
                    success = False
                    error = str(e.code)
            except BaseException as e:  # noqa: BLE001 - report, don't crash
                success = False
                error = str(e)
        finally:
            for stream in capture_streams:
                try:
                    stream.close()
                except Exception:
                    pass
            sys.stdout, sys.stderr = original_stdout, original_stderr
            for fd, saved in saved_fds.items():
                os.dup2(saved, fd)
                os.close(saved)
            os.close(write_fd)
            if reader is not None:
                # A background child process may keep the pipe open after
                # the executed code finishes; don't wait for it forever.
                reader.join(timeout=1)
            os.close(read_fd)

        if error:
            observation = result_dict.get("observation", "")
            if observation and not observation.endswith("\n"):
                observation += "\n"
            result_dict["observation"] = observation + error
        result_dict["success"] = success

    async def execute(
        self,
        code: str,
        timeout: int = 5,
    ) -> Dict:
        """
        Executes the provided Python code with a timeout.

        Args:
            code (str): The Python code to execute.
            timeout (int): Execution timeout in seconds.

        Returns:
            Dict: Contains 'output' with execution output or error message and 'success' status.
        """

        with multiprocessing.Manager() as manager:
            result = manager.dict({"observation": "", "success": False})
            if isinstance(__builtins__, dict):
                safe_globals = {"__builtins__": __builtins__}
            else:
                safe_globals = {"__builtins__": __builtins__.__dict__.copy()}
            proc = multiprocessing.Process(
                target=self._run_code, args=(code, result, safe_globals)
            )
            proc.start()
            proc.join(timeout)

            # timeout process
            if proc.is_alive():
                proc.terminate()
                proc.join(1)
                observation = result.get("observation", "")
                if observation and not observation.endswith("\n"):
                    observation += "\n"
                return {
                    "observation": observation
                    + f"Execution timeout after {timeout} seconds",
                    "success": False,
                }
            return dict(result)
