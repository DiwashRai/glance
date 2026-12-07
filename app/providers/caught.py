"""The errors every provider turns into `Failed`: the outside world failing, not glance. Its own
module, since `app.providers` imports every provider."""

import http.client
import subprocess

import msgspec

CAUGHT = (
    OSError,  # network errors, timeouts, a missing program
    http.client.HTTPException,
    subprocess.TimeoutExpired,
    UnicodeDecodeError,  # a program's output in an unexpected encoding
    msgspec.DecodeError,
)


def reason(source: str, error: BaseException) -> str:
    """Why `source` failed. The type is named, since some errors have no message."""
    return f"{source}: {type(error).__name__}: {error}"
