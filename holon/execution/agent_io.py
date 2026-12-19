"""Agent runner IPC client & settled-file reader (L2 leaf module).

Extracted from `holon.execution.isolation` so `holon.execution.drivers` never forms a cycle
with `isolation.reach` (which inspects configured drivers). `isolation.py` re-exports every
public name here so callers see no change.
"""

from __future__ import annotations

import json
import os
import select
import socket
import struct
import time

MAX_REQUEST = 16 * 1024 * 1024
MAX_FILE = 8 * 1024 * 1024


class IsolationError(RuntimeError):
    pass


def _addr(address: str) -> str:
    """'@name' is a Linux abstract socket; anything else is a filesystem path."""
    return "\0" + address[1:] if address.startswith("@") else address


def peer_uid(conn: socket.socket) -> int:
    creds = conn.getsockopt(socket.SOL_SOCKET, socket.SO_PEERCRED, struct.calcsize("3i"))
    return struct.unpack("3i", creds)[1]


def _send(conn: socket.socket, obj: dict) -> None:
    conn.sendall(json.dumps(obj).encode() + b"\n")


def _recv(f) -> dict | None:
    line = f.readline(MAX_REQUEST + 1)
    if not line:
        return None
    if len(line) > MAX_REQUEST:
        raise IsolationError("request too large")
    return json.loads(line)


def connect(address: str, timeout: float | None = 30) -> socket.socket:
    s = socket.socket(socket.AF_UNIX, socket.SOCK_STREAM)
    s.settimeout(timeout)
    try:
        s.connect(_addr(address))
    except OSError as e:
        s.close()
        raise IsolationError(f"cannot reach {address}: {e}") from None
    return s


def run(address: str, cmd: str, cwd: str, env: dict, timeout_s: float, alive=None,
        alive_every_s: float = 15.0) -> tuple[int, str, str]:
    """Start `cmd` through the runner and wait; `alive()` returning False stops it."""
    s = connect(address, timeout=None)
    with s, s.makefile("rb") as f:
        _send(s, {"cmd": cmd, "cwd": cwd, "env": env, "timeout_s": timeout_s})
        stop_sent = False
        while not select.select([s], [], [], alive_every_s)[0]:
            if not stop_sent and alive and alive() is False:
                _send(s, {"stop": True})
                stop_sent = True
        resp = _recv(f)
    if resp is None:
        raise IsolationError("the runner closed the connection")
    if "error" in resp:
        raise IsolationError(resp["error"])
    err = resp["stderr"] + ("\n[stopped: the run's result was already in]" if resp.get("stopped") else "")
    return (0 if resp.get("stopped") else resp["exit_code"]), resp["stdout"], err


def _read_once(path) -> str | None:
    try:
        fd = os.open(path, os.O_RDONLY | os.O_NOFOLLOW)
    except FileNotFoundError:
        return None
    except OSError as e:
        raise IsolationError(f"{path}: refused ({e.strerror}: a symlink?)") from None
    with os.fdopen(fd) as fh:
        st = os.fstat(fh.fileno())
        if not (st.st_mode & 0o170000 == 0o100000) or st.st_size > MAX_FILE:
            raise IsolationError(f"{path}: not a regular file of at most {MAX_FILE} bytes")
        return fh.read()


def read_agent_file(path, *, settle_s: float = 0.0) -> str | None:
    """Read a regular non-symlink file written by an agent, waiting up to `settle_s` for valid JSON."""
    deadline = time.monotonic() + max(0.0, float(settle_s))
    while True:
        text = _read_once(path)
        if text is None:
            return None
        if not text.strip():
            if time.monotonic() < deadline:
                time.sleep(0.05)
                continue
            return text
        try:
            json.loads(text)
            return text
        except ValueError:
            if time.monotonic() >= deadline:
                return text
            time.sleep(0.05)
