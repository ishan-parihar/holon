"""Isolation: agents run as their own Unix user and reach the organization only through the broker.

Without it, an agent runs as the kernel's user, so any agent with a shell can read the Chair key or
write work.db directly, and every check the kernel makes can be walked around. With `[isolation]
agent_user` set (docs/BYLAWS.md §11):

  runner  a small service running AS THE AGENT USER (installed once by root). The kernel sends it a
          command, a working directory and the run's environment; it starts the process, reports its
          output and exit code, and stops it when the kernel says the run is over. Harnesses, machine
          checks and script operations all start here, so nothing an agent wrote runs as the kernel.
  broker  a small service running AS THE KERNEL'S USER (`holon broker`). An agent's `holon` command
          (and `holon mcp`) sends its argv and its run token or employee key here instead of opening
          the databases. The broker authenticates the token, never the Chair key, allows only the
          commands an employee needs, never takes --home from the caller, and never reads a file on the
          caller's behalf: file arguments travel inside the request, read by the client as the agent.

Both listen on Linux abstract Unix sockets (no file to squat or chmod) and check the caller's uid
(SO_PEERCRED). One request per line, JSON both ways.
"""

from __future__ import annotations

import errno
import fnmatch
import io
import json
import os
import select
import signal
import pwd
import re
import socket
import struct
import subprocess
import sys
import shlex
import shutil
import threading
import time

try:
    import fcntl
except ImportError:  # non-POSIX: lock fencing degrades to a no-op, like ChildManager's
    fcntl = None
from contextlib import redirect_stderr, redirect_stdout
from pathlib import Path

from holon.core.env import env_employee_key, env_run_token

MAX_REQUEST = 16 << 20
MAX_FILE = 8 << 20


class IsolationError(RuntimeError):
    pass


# ── sockets ─────────────────────────────────────────────────────────────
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


def listen(address: str) -> socket.socket:
    s = socket.socket(socket.AF_UNIX, socket.SOCK_STREAM)
    try:
        s.bind(_addr(address))
        s.listen(16)
    except OSError:
        s.close()   # claim_broker_socket retries this in a loop: a leaked fd per try
        raise
    return s


# ── taking the broker's socket back from a squatter ─────────────────────
def _socket_owner_pid(address: str) -> int | None:
    """The pid holding `address`'s abstract socket, found through /proc — or None.

    An abstract socket leaves NO filesystem trace (that is why `var/sockets/` is
    empty while a broker squats), so the only map from name to process is
    `/proc/net/unix` (name -> inode) crossed with `/proc/*/fd` (inode -> pid).
    Same-uid holders are visible; a foreign-uid squatter answers None and the
    caller must refuse rather than guess.
    """
    # /proc/net/unix prints an abstract socket's name with a leading '@' and a
    # filesystem socket's as its path — exactly the two spellings `address` takes.
    # A CONNECTED client shows the server's name in its Path column too — with
    # its own real inode — so only LISTEN-state rows (St 01) may name a holder;
    # anything else is a caller, and reaping a caller would kill an agent's CLI.
    want = {address}
    inodes = set()
    try:
        with open("/proc/net/unix", encoding="utf-8", errors="replace") as fh:
            for line in fh:
                parts = line.split()
                # field order: Num RefCount Protocol Flags Type St Inode Path
                if len(parts) >= 8 and parts[-1] in want and parts[5] == "01" \
                        and parts[6] != "0":
                    inodes.add(parts[6])
    except OSError:
        return None
    if not inodes:
        return None
    tags = {f"socket:[{inode}]" for inode in inodes}
    try:
        for pid_dir in os.listdir("/proc"):
            if not pid_dir.isdigit():
                continue
            fd_dir = f"/proc/{pid_dir}/fd"
            try:
                for fd in os.listdir(fd_dir):
                    try:
                        if os.readlink(f"{fd_dir}/{fd}") in tags:
                            return int(pid_dir)
                    except OSError:
                        continue
            except OSError:
                continue
    except OSError:
        return None
    return None


def _holder_is_orphaned(pid: int) -> bool:
    """True when `pid`'s parent is dead or the user manager — i.e. it was reparented
    when its supervisor died, and nothing will ever restart or drain it again.

    Measured live 2026-12-20/21: `holon.service` was SIGKILLed repeatedly
    (`status=9/KILL`), the broker child survived as an orphan reparented to
    `systemd --user` (ppid 914), kept the abstract socket, and every respawn of
    `holon broker` exited 1 on EADDRINUSE — the crash-loop this function exists
    to end. A holder whose parent is ALIVE is somebody's live child: yielding to
    it is what keeps two supervisors from fighting over one socket.
    """
    if pid <= 1 or pid == os.getpid():
        return False
    try:
        stat = Path(f"/proc/{pid}/stat").read_text()
        # comm is parenthesised and may itself contain spaces/parens: fields after
        # the LAST ')' are state, ppid, ...
        ppid = int(stat.rsplit(")", 1)[1].split()[1])
    except (OSError, ValueError, IndexError):
        return True   # the holder is already gone or unreadable: nothing owns it
    if ppid <= 1:
        return True
    try:
        comm = Path(f"/proc/{ppid}/comm").read_text().strip()
    except OSError:
        return True   # parent died between the two reads
    # The user manager adopts orphans of dead user services; a live `python3
    # -m holon supervisor run` parent means a live supervisor owns the holder.
    return comm == "systemd"


def _probe_holder(address: str, timeout: float = 8.0) -> dict | None:
    """The squatter's own version reply, or None when it does not answer."""
    try:
        with connect(address, timeout=timeout) as conn:
            _send(conn, {"argv": ["__holon_broker_version__"], "cwd": "/", "env": {},
                         "timeout_s": 10, "token": None, "key": None, "files": {}})
            reply = _recv(conn.makefile("rb")) or {}
        if reply.get("code") != 0:
            return None
        return json.loads(reply.get("stdout") or "{}")
    except Exception:
        return None


def claim_broker_socket(address: str, *, probe_timeout: float = 8.0,
                        reap_timeout: float = 5.0) -> socket.socket:
    """Bind the broker's socket, taking it back from an orphaned squatter.

    `listen()` alone loses to any process that already holds the abstract name —
    and an ORPHANED holder is invisible to every file-based check (no socket file,
    the flock lives in the dead supervisor). The rule:

      * holder has a LIVE parent          -> yield: its owner manages it; two
        supervisors must never fight over one socket (a second `holon broker`
        still fails, as `test_broker_process` requires).
      * holder is ORPHANED (parent dead / user manager) or does not answer the
        version probe -> SIGTERM, SIGKILL if it lingers, then bind. An orphan
        serves nobody's supervision; a wedged one serves no requests.
    """
    try:
        return listen(address)
    except OSError as e:
        if getattr(e, "errno", None) != errno.EADDRINUSE:
            raise
    pid = _socket_owner_pid(address)
    if pid is None:
        raise IsolationError(
            f"{address} is already bound by a process this user cannot see; "
            "find and stop it before starting the broker")
    if not _holder_is_orphaned(pid):
        info = _probe_holder(address, timeout=probe_timeout)
        if info is not None:
            digest = ((info.get("code") or {}).get("digest") or "?")[:12]
            raise IsolationError(
                f"{address} is already served by pid {pid} (code digest {digest}…, "
                f"broker pid {info.get('pid')}): it has a live parent, so its owner "
                "manages it — stop that broker first instead of starting a second")
        raise IsolationError(
            f"{address} is held by pid {pid}, which has a live parent but did not "
            "answer the broker version probe; stop that broker first")
    # ORPHANED OR WEDGED: reap it. SIGTERM first — a real broker's handler closes
    # the socket inside its 0.5 s accept poll — then SIGKILL a survivor.
    try:
        os.kill(pid, signal.SIGTERM)
    except (ProcessLookupError, PermissionError, OSError):
        pass
    deadline = time.monotonic() + reap_timeout
    while time.monotonic() < deadline:
        try:
            return listen(address)
        except OSError as e:
            if getattr(e, "errno", None) != errno.EADDRINUSE:
                raise
            time.sleep(0.1)
    try:
        os.kill(pid, signal.SIGKILL)
    except (ProcessLookupError, PermissionError, OSError):
        pass
    deadline = time.monotonic() + reap_timeout
    while time.monotonic() < deadline:
        try:
            return listen(address)
        except OSError as e:
            if getattr(e, "errno", None) != errno.EADDRINUSE:
                raise
            time.sleep(0.1)
    raise IsolationError(
        f"{address} is still bound after reaping pid {pid}; another squatter holds it")


# ── the broker's singleton flock ────────────────────────────────────────
def broker_lock_path(home) -> Path:
    """The SAME flock `ChildManager` holds for the supervised broker child —
    `var/locks/service-<name>.lock` (supervisor.py `_lock_path`). A standalone
    `holon broker` must take it too: without it a manual launch squats
    `@holon-broker-*` outside `holon.service` — the orphaned PID 431811 shape
    of 2026-12-20, where the socket claim could not tell a stray from a child."""
    return Path(home) / "var" / "locks" / "service-broker.lock"


def _ancestor_pids() -> set[int]:
    """This process's ppid chain via /proc — empty where /proc is absent."""
    out: set[int] = set()
    pid = os.getpid()
    for _ in range(64):
        try:
            stat = Path(f"/proc/{pid}/stat").read_text()
            ppid = int(stat.rsplit(")", 1)[1].split()[1])
        except (OSError, ValueError, IndexError):
            break
        if ppid <= 1 or ppid in out:
            break
        out.add(ppid)
        pid = ppid
    return out


def _fd_holders(path: Path) -> set[int]:
    """Pids with ANY fd open on `path`. A superset of the flock holder — the
    holder must keep its fd open for the lock to live — and the only /proc
    evidence a flock leaves, since the lock itself has no filesystem trace."""
    try:
        want = os.path.realpath(path)
    except OSError:
        want = str(path)
    out: set[int] = set()
    try:
        pid_dirs = [d for d in os.listdir("/proc") if d.isdigit()]
    except OSError:
        return out
    for d in pid_dirs:
        fd_dir = f"/proc/{d}/fd"
        try:
            fds = os.listdir(fd_dir)
        except OSError:
            continue
        for fd in fds:
            try:
                if os.path.realpath(f"{fd_dir}/{fd}") == want:
                    out.add(int(d))
                    break
            except OSError:
                continue
    return out


def _lock_holder_pid(path: Path) -> int | None:
    """Best-effort holder pid for the refusal message: the owner stamp when it
    names a live process, else any process holding the file open."""
    try:
        pid = int(path.read_text().split()[0])
        os.kill(pid, 0)
        return pid
    except (OSError, ValueError, IndexError):
        pass
    holders = _fd_holders(path)
    return min(holders) if holders else None


def _lock_held_by_ancestor(path: Path) -> bool:
    """True when THIS process's supervisor holds the lock — the ChildManager
    takes `service-broker.lock` in the daemon and the broker child must not
    reject its own parent (no double-lock, no self-deadlock). Only
    ChildManager and `claim_broker_lock` ever open that path, so an ancestor
    with the file open IS the flock's holder."""
    try:
        ancestors = _ancestor_pids()
    except Exception:
        return False
    if not ancestors:
        return False
    try:
        pid = int(path.read_text().split()[0])
        if pid in ancestors:
            return True
    except (OSError, ValueError, IndexError):
        pass
    return bool(_fd_holders(path) & ancestors)


def _socket_already_served(address: str) -> IsolationError | None:
    """When the lock is contended, the socket's own refusal is the more precise
    answer IF a live broker already serves there — keeps `claim_broker_socket`'s
    wording so the second-broker tests keep their contract. None when the
    socket is free or held by an orphan (the lock refusal then stands, and no
    reap happens on a broker that is already refusing)."""
    try:
        probe = listen(address)
    except OSError as e:
        if getattr(e, "errno", None) != errno.EADDRINUSE:
            return None
    else:
        probe.close()
        return None
    pid = _socket_owner_pid(address)
    if pid is None or _holder_is_orphaned(pid):
        return None
    return IsolationError(
        f"{address} is already served by pid {pid}: it has a live parent, so "
        "its owner manages it — stop that broker first (`holon service status`)")


def claim_broker_lock(home, *, address: str | None = None) -> int | None:
    """Take `var/locks/service-broker.lock` — the same non-blocking flock the
    supervisor holds for the broker child.

    Returns the fd to hold for the process lifetime, or None when an ANCESTOR
    holds it: this process IS the supervised child, the daemon locked on its
    behalf, and proceeding unlocked is correct — the parent's lock still fences
    out every other broker. Raises IsolationError naming the holder when anyone
    else has it. `address`, when given, lets a contended lock defer to the
    socket's own refusal when a live broker is already serving there."""
    if fcntl is None:
        return None
    path = broker_lock_path(home)
    try:
        path.parent.mkdir(parents=True, exist_ok=True)
        fd = os.open(path, os.O_RDWR | os.O_CREAT, 0o644)
    except OSError:
        return None   # an unwritable lock path must not stop the broker (ChildManager's rule)
    try:
        fcntl.flock(fd, fcntl.LOCK_EX | fcntl.LOCK_NB)
    except OSError:
        os.close(fd)
        if _lock_held_by_ancestor(path):
            return None   # the supervised child: the daemon locked on its behalf
        if address is not None:
            served = _socket_already_served(address)
            if served is not None:
                raise served
        pid = _lock_holder_pid(path)
        who = f"pid {pid}" if pid is not None else "an unidentified process"
        raise IsolationError(
            f"{path} is held by {who} — a broker is already running or "
            "supervised; a standalone `holon broker` must not squat the "
            "socket (`holon service status` shows who owns it)")
    try:
        os.ftruncate(fd, 0)
        os.write(fd, f"{os.getpid()}\n".encode())
    except OSError:
        pass
    return fd


def _release_lock_fd(fd: int | None) -> None:
    if fd is None or fcntl is None:
        return
    try:
        fcntl.flock(fd, fcntl.LOCK_UN)
    except OSError:
        pass
    try:
        os.close(fd)
    except OSError:
        pass


def connect(address: str, timeout: float | None = 30) -> socket.socket:
    s = socket.socket(socket.AF_UNIX, socket.SOCK_STREAM)
    s.settimeout(timeout)
    try:
        s.connect(_addr(address))
    except OSError as e:
        s.close()
        raise IsolationError(f"cannot reach {address}: {e}") from None
    return s


# ── the broker: the organization, for agents ─────────────────────────────
def _strip_globals(argv: list[str]) -> list[str]:
    """Drop the caller's --home and --token: the broker names the instance, the token travels apart."""
    out, skip = [], False
    for a in argv:
        if skip:
            skip = False
        elif a in ("--home", "--token"):
            skip = True
        elif not a.startswith(("--home=", "--token=")):
            out.append(a)
    return out


def handle_broker(conn: socket.socket, home: str, allowed_uids: set[int]) -> None:
    from holon.core import runtime_hooks
    _forbidden = runtime_hooks.get("cli.FORBIDDEN", 4)
    _cli_main = runtime_hooks.get("cli.main")
    with conn, conn.makefile("rb") as f:
        if peer_uid(conn) not in allowed_uids:
            _send(conn, {"code": _forbidden, "stdout": "", "stderr": "holon broker: your uid may not call it\n"})
            return
        try:
            req = _recv(f)
        except (ValueError, IsolationError) as e:
            _send(conn, {"code": 2, "stdout": "", "stderr": f"holon broker: bad request: {e}\n"})
            return
        if req is None:
            return
        # ONE STRUCTURED LINE PER BROKER CALL (observability phase 1): the worker's
        # HOLON_TRACE_ID is the causal join from the run to every organization call it
        # makes — without it a broker request is an untraceable mutation. Best-effort:
        # telemetry must never be the reason a request fails.
        try:
            from holon.execution import runtime_log
            _env = req.get("env") or {}
            runtime_log.emit(home, "broker_call",
                             trace_id=_env.get("HOLON_TRACE_ID"),
                             argv=" ".join(str(a) for a in list(req.get("argv") or [])[:8])[:200])
        except Exception:
            pass
        # A BROKER THAT HAS BEEN RUNNING SINCE BEFORE A CODE CHANGE ANSWERS WITH THE OLD CODE,
        # AND NOTHING SAID SO. Measured live 2026-11-23: the broker had been up since 11-17, and
        # `repair` entered `contract.SPECS` on 11-18 -- so for 5.6 days every repair submission
        # came back `unknown stage 'repair'`, the run was marked failed, and the estate recorded a
        # cluster of `result_landed` incidents whose cause was a stale PROCESS rather than a wrong
        # file. The doctor's broker check tested reachability, which passed the whole time.
        #
        # This answers what code the broker is actually running, so a reader can compare it to the
        # tree. A reserved argv that cannot collide with a real command, answered before the
        # ordinary dispatch and with no database access at all.
        if list(req.get("argv") or [])[:1] == ["__holon_broker_version__"]:
            from holon.core import contract as _contract
            from holon.core import vocab as _vocab
            _send(conn, {"code": 0, "stderr": "", "stdout": json.dumps({
                "stages": sorted(_contract.SPECS),
                "vocab_stages": sorted(_vocab.STAGES),
                # Round 68's fix is a function, not a stage: a broker older than it still voids a
                # whole submission over a malformed annotation, and the stage list would not show it.
                "annotation_repair": hasattr(_contract, "_drop_malformed_annotations"),
                "code": code_fingerprint(),
                "pid": os.getpid(),
            })})
            return
        out, err = io.StringIO(), io.StringIO()
        stdin = sys.stdin
        sys.stdin = io.StringIO(req.get("stdin") or "")
        try:
            with redirect_stdout(out), redirect_stderr(err):
                try:
                    if _cli_main is None:
                        raise IsolationError("broker CLI dispatcher is not registered")
                    code = _cli_main(["--home", home, *_strip_globals(list(req.get("argv") or []))],
                                     broker={"token": req.get("token"), "key": req.get("key"),
                                             "files": dict(req.get("files") or {})})
                except SystemExit as e:  # argparse usage errors and --help
                    code = e.code if isinstance(e.code, int) else 2
                except Exception as e:
                    # One request must not take the organization down. The broker is the only door
                    # an isolated body has, and a request that raised used to end the service for
                    # every agent on the instance. Measured live 2026-11-06: one body's `recall`
                    # raised a database error, the traceback left the request handler, and the
                    # broker — the door every other body was using — was gone.
                    code = 2
                    err.write(f"holon broker: {type(e).__name__}: {e}\n")
        finally:
            sys.stdin = stdin
        _send(conn, {"code": code, "stdout": out.getvalue(), "stderr": err.getvalue()})


def _scan_code_fingerprint(root=None) -> dict:
    """Fingerprint the `holon` package as it sits ON DISK right now.

    WHY A FINGERPRINT AND NOT A STAGE LIST. Round 78 taught the broker to answer with its stage
    list, because a broker that predated the `repair` stage refused every repair hand-in. That
    detector was narrower than the problem: the broker also holds the FAILURE CLASSIFIER, and
    `_close_run` runs in the broker -- so a rule-order change in `failure.py` does not reach a
    running broker either. Measured live 2026-11-23: a classifier fix committed at 01:01 UTC did not
    apply until the broker was restarted, and the doctor's stage comparison could not see it, because
    the stages had not changed.

    So report the code itself. Every `.py` under the package root contributes its relative path and
    a digest of its BYTES; the digest is over that list. Any edit anywhere in the kernel changes it,
    which is exactly the question -- "is the process running the tree I am looking at?"

    BYTES, NOT MTIME. The first version hashed `size:mtime_ns`, which answers "did a file be
    touched" rather than "did the code change": MEASURED LIVE 2026-12-07, a lint pack that rewrites
    `capabilities/context.py` and restores it byte-identically on every full-suite run re-armed
    `broker_stale` each time, and any `git checkout` or editor save-without-change did the same.
    A same-content rewrite is not a stale broker.
    """
    import hashlib as _h
    import holon as _holon
    root = Path(root) if root else Path(_holon.__file__).resolve().parent
    rows = []
    for f in sorted(root.rglob("*.py")):
        try:
            data = f.read_bytes()
        except OSError:
            continue
        rows.append(f"{f.relative_to(root).as_posix()}:{_h.sha256(data).hexdigest()}")
    return {"algorithm": "holon-py-v2", "files": len(rows),
            "digest": _h.sha256("\n".join(rows).encode()).hexdigest()[:32]}


# THE SNAPSHOT IS TAKEN AT IMPORT, AND THAT IS THE WHOLE POINT. A fingerprint recomputed per request
# describes the FILES, not the CODE THIS PROCESS LOADED -- so editing a file after start-up changes
# the answer without changing the running behaviour, and the doctor compares two readings of the same
# disk and reports a match. Measured the moment it was written: appending a line to `failure.py` and
# re-running the doctor produced "broker_stale: 0 findings", because the broker statted the edited
# file and answered with the new digest. A detector that cannot fire is worse than none.
_CODE_AT_IMPORT = _scan_code_fingerprint()


def code_fingerprint() -> dict:
    """What code THIS PROCESS loaded, frozen at import: the answer a doctor can compare against a
    tree that has since moved."""
    return dict(_CODE_AT_IMPORT)


def broker_code_version(address: str, timeout: float | None = 10) -> dict:
    """What code the RUNNING broker answers with: its stage list, and whether it has the repairs.

    The doctor's reachability check passed for 5.6 days while the broker served a contract that
    predated the `repair` stage, so every repair submission was refused and every one of those runs
    was recorded as a failed hand-in. Reachability is not currency. This asks.
    """
    import json as _json
    with connect(address, timeout=timeout) as conn:
        _send(conn, {"argv": ["__holon_broker_version__"], "cwd": "/", "env": {},
                     "timeout_s": 10, "token": None, "key": None, "files": {}})
        f = conn.makefile("rb")
        reply = _recv(f) or {}
    if reply.get("code") != 0:
        raise IsolationError(f"broker answered {reply.get('code')}: {reply.get('stderr', '')[:200]}")
    try:
        return _json.loads(reply.get("stdout") or "{}")
    except ValueError as e:
        raise IsolationError(f"broker's version reply was not JSON: {e}") from None


def serve_broker(home: str, address: str, allowed_uids: set[int], stop: threading.Event | None = None,
                 server: socket.socket | None = None) -> None:
    """Serve until `stop` is set. ponytail: one request at a time (cli.main swaps sys.stdout); requests take
    milliseconds, so a thread per request only matters if a slow agent command appears."""
    # `claim_broker_socket`, not bare `listen`: an orphaned broker (its supervisor
    # SIGKILLed, reparented to the user manager) still holds the abstract name and
    # no file-based check can see it — the crash-loop of 2026-12-20. The claim
    # reaps orphans and yields to a live parent's broker; a test passing `server`
    # keeps the old bind-it-yourself contract.
    #
    # `claim_broker_lock` first, and only on the real bind path: the SAME flock
    # the supervisor holds for this child. A standalone `holon broker` that
    # cannot take it is a squatter and exits before it can bind; the supervised
    # child sees its daemon ANCESTOR holding it and proceeds (the parent fences
    # for it — no double-lock, no self-rejection).
    lock_fd = claim_broker_lock(home, address=address) if server is None else None
    try:
        srv = server or claim_broker_socket(address)
    except Exception:
        _release_lock_fd(lock_fd)
        raise
    srv.settimeout(0.5)
    with srv:
        while not (stop and stop.is_set()):
            try:
                conn, _ = srv.accept()
            except socket.timeout:
                continue
            except OSError:
                # The listening socket was closed under us: a test's teardown, or a broker
                # restarted while its predecessor was inside `accept()`. Measured 2026-11-04:
                # the uncaught `OSError: [Errno 9] Bad file descriptor` killed the accept thread
                # and its traceback landed on whatever test ran next (`Kernel(...)` failing
                # inside `org.bootstrap()` -- one test's teardown race reported as another test's
                # defect, which is how a flake spends an hour). A closed socket is the loop's
                # natural end, not a failure: `stop` is the signal, and a dead fd is the same
                # signal arriving sooner.
                return
            conn.settimeout(60)
            try:
                handle_broker(conn, home, allowed_uids)
            except OSError:
                pass
            except Exception:
                # A request that broke the handler is that request's failure, not the service's
                # end: the broker is the only door an isolated body has, and it must outlive the
                # requests it answers.
                continue
    _release_lock_fd(lock_fd)


def _client_files(argv: list[str]) -> dict[str, str]:
    """The file arguments of a command (@path for text, --file PATH), read here, as the agent."""
    files, total = {}, 0
    for i, a in enumerate(argv):
        path = key = None
        if a.startswith("@") and len(a) > 1:
            path, key = os.path.expanduser(a[1:]), a[1:]
        elif a == "--file" and i + 1 < len(argv):
            path, key = argv[i + 1], argv[i + 1]
        elif a.startswith("--file="):
            path = key = a[len("--file="):]
        if path is None or key is None:
            continue
        try:
            with open(path) as fh:
                files[key] = fh.read(MAX_FILE + 1)
        except OSError:
            continue  # the broker will say it was not sent
        total += len(files[key])
        if len(files[key]) > MAX_FILE or total > MAX_REQUEST // 2:
            raise IsolationError(f"{path} is too large to send")
    return files


def forward(argv: list[str], address: str) -> int:
    """The client: what `holon …` does when HOLON_BROKER is set (an agent under isolation)."""
    token = None
    for i, a in enumerate(argv):
        if a == "--token" and i + 1 < len(argv):
            token = argv[i + 1]
        elif a.startswith("--token="):
            token = a[len("--token="):]
    token = env_run_token(token)
    req = {"argv": argv, "token": token, "key": env_employee_key(), "files": _client_files(argv),
           "stdin": sys.stdin.read() if "-" in argv else "",
           # The causal id only — never the environment: the broker logs it against the
           # call so a run's organization mutations join back to `runs.trace_id` (0046).
           "env": {"HOLON_TRACE_ID": os.environ.get("HOLON_TRACE_ID") or ""}}
    try:
        with connect(address, timeout=300) as s, s.makefile("rb") as f:
            _send(s, req)
            resp = _recv(f)
    except (IsolationError, OSError, ValueError) as e:
        print(f"holon: the broker is unreachable ({e})", file=sys.stderr)
        return 1
    if resp is None:
        print("holon: the broker closed the connection", file=sys.stderr)
        return 1
    sys.stdout.write(resp.get("stdout") or "")
    sys.stderr.write(resp.get("stderr") or "")
    return int(resp.get("code") or 0)


# ── the runner: processes, started as the agent user ──────────────────────
def _kill(proc: subprocess.Popen, sig: int) -> None:
    try:
        os.killpg(proc.pid, sig)
    except ProcessLookupError:
        pass



def runner_exec(cmd: str, cwd: str, address: str, env: dict | None = None,
                timeout_s: int = 600) -> dict:
    """Run ONE command as the AGENT USER, through the runner, and return its result.

    The runner is the kernel's own machinery and it runs as the agent by construction (the
    systemd unit's `User=`), so a command sent here executes with the agent's identity and
    the agent's reach — never the operator's.

    It exists for one class of work: **only the owner of a file may set its ACL.** The
    isolation plan is computed and applied by the operator, so it cannot repair anything the
    agent created — and the harness creates its session directories 0700, which rewrites an
    ACL's mask to the group bits and makes every named entry on them `#effective:---`.
    Measured 2026-11-12: 190 files denied in one `holon backup`, every one of them a body
    session or its projection, and the harness's own state store unreadable to the operator.

    The repair has to be done by the party that owns the files. This is that door.
    """
    req = {"cmd": cmd, "cwd": cwd, "env": dict(env or {}), "timeout_s": timeout_s}
    try:
        with connect(address, timeout=30) as s, s.makefile("rb") as f:
            _send(s, req)
            resp = _recv(f)
    except (IsolationError, OSError, ValueError) as e:
        return {"exit_code": 127, "stdout": "", "stderr": f"runner unreachable: {e}"}
    if resp is None:
        return {"exit_code": 127, "stdout": "", "stderr": "the runner closed the connection"}
    return {"exit_code": int(resp.get("exit_code") or 0),
            "stdout": resp.get("stdout") or "", "stderr": resp.get("stderr") or ""}


def handle_runner(conn: socket.socket, allowed_uids: set[int]) -> None:
    with conn, conn.makefile("rb") as f:
        if peer_uid(conn) not in allowed_uids:
            _send(conn, {"error": "your uid may not start processes here"})
            return
        req = _recv(f)
        if req is None:
            return
        # The process gets ONLY the environment its caller asked for. The runner
        # inherits its service's whole environment (its systemd unit sanitizes nothing
        # beyond NoNewPrivileges, and on a host whose user manager carries a credential
        # — measured 2026-10-23, a real API key in `systemctl --user show-environment` —
        # that name arrives inside every agent process), and merging `os.environ` under
        # the caller's dict hands a body with a shell everything the service sees.
        # drivers.run's own contract is "only the run's environment (never the kernel's)";
        # the non-isolated branch filters the Chair and key names explicitly, so the
        # isolated one must not be the less filtered of the two. An agent user whose
        # reach is fenced by ACLs must not be handed back through the environment what
        # the ACLs deny it.
        env = dict(req.get("env") or {})
        try:
            # A LIST IS AN ARGV, NOT A COMMAND LINE. The runner used to hand `cmd` to
            # `shell=True` unconditionally, and on POSIX a list with a shell *disables* the shell:
            # `argv[0]` becomes the command and the rest of the list is dropped silently.
            # `Kernel.exec_argv` passes a list on purpose -- it resolved a real path and must not
            # re-render it into a shell string, because quoting a path back into a command line is
            # where an injection lives. Measured before this fix: `[python, script.py]` ran the
            # interpreter with no program, exited 0, and did nothing. One command contract, both
            # shapes honoured: a string goes through the shell, a list is executed directly, which
            # is the same distinction `subprocess.run` makes and the same one the kernel's own
            # `subprocess` branch already relies on.
            argv = req["cmd"]
            if isinstance(argv, list):
                argv = [str(a) for a in argv]
                shell = False
            else:
                shell = True
            proc = subprocess.Popen(argv, shell=shell, cwd=req["cwd"], env=env,
                                    stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True, start_new_session=True)
        except OSError as e:
            detail = f"runner: {e}"
            if isinstance(e, PermissionError) or e.errno == 13:
                diag = diagnose_workdir_access(req.get("cwd") or "")
                if diag.get("fix_cmd"):
                    detail += f" ({diag['reason']}; safe fix: {diag['fix_cmd']})"
            _send(conn, {"exit_code": 127, "stdout": "", "stderr": detail})
            return
        stopped = threading.Event()

        def watch() -> None:  # the kernel says "stop" (the run is over) or hangs up
            try:
                msg = _recv(f)
            except (OSError, ValueError, IsolationError):
                msg = None
            if msg is None or msg.get("stop"):
                stopped.set()
                _kill(proc, signal.SIGTERM)
        threading.Thread(target=watch, daemon=True).start()
        deadline = time.monotonic() + float(req.get("timeout_s") or 3600)
        try:
            stdout, stderr = proc.communicate(timeout=max(0.1, deadline - time.monotonic()))
            code = proc.returncode
        except subprocess.TimeoutExpired:
            _kill(proc, signal.SIGKILL)
            stdout, _ = proc.communicate()
            code, stderr = 124, f"timed out after {req.get('timeout_s')}s"
        if stopped.is_set():
            _kill(proc, signal.SIGKILL)
        try:
            _send(conn, {"exit_code": code, "stdout": stdout, "stderr": stderr, "stopped": stopped.is_set()})
        except OSError:
            pass


def serve_runner(address: str, allowed_uids: set[int], stop: threading.Event | None = None,
                 server: socket.socket | None = None) -> None:
    """One thread per process: runs are long and several run at once."""
    srv = server or listen(address)
    srv.settimeout(0.5)
    with srv:
        while not (stop and stop.is_set()):
            try:
                conn, _ = srv.accept()
            except socket.timeout:
                continue
            except OSError:
                # The same class as serve_broker's, one layer more consequential: this socket
                # serves every dispatch on a live instance, so a stale thread mid-accept is a
                # restart rather than a test teardown. Returning quietly is correct in both
                # cases -- a thread whose socket is gone has nothing left to serve.
                return
            threading.Thread(target=handle_runner, args=(conn, allowed_uids), daemon=True).start()


def run(address: str, cmd: str, cwd: str, env: dict, timeout_s: float, alive=None,
        alive_every_s: float = 15.0) -> tuple[int, str, str]:
    """Start `cmd` through the runner and wait; `alive()` returning False stops it (the run's result is
    already in). `env` is added to the runner's own environment: the kernel's never crosses over."""
    s = connect(address, timeout=None)
    with s, s.makefile("rb") as f:
        _send(s, {"cmd": cmd, "cwd": cwd, "env": env, "timeout_s": timeout_s})
        stop_sent = False
        while not select.select([s], [], [], alive_every_s)[0]:  # select, not timeouts: a timed-out reader is dead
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


def _chunk(paths: list[str], budget: int = 100000) -> list[list[str]]:
    """Split a path list into argv-safe groups. `execve` allows one argument at most
    `MAX_ARG_STRLEN` (131072 bytes on this host) and a whole argv at most `SC_ARG_MAX`
    (2097152), so an unbounded spread raises an uncaught `OSError [Errno 7]`. Measured
    2026-10-24: `setup_plan` emitted one 2.2 MB argv (35,170 arguments) and
    `holon isolation apply` died on the step it had just instructed the Chair to run."""
    out, cur, size = [], [], 0
    for p in paths:
        # a single path already too long cannot be granted: say so rather than crash
        if len(p) > budget:
            raise IsolationError(f"a path is {len(p)} bytes, over the {budget}-byte argv budget")
        if cur and size + len(p) > budget:
            out.append(cur)
            cur, size = [], 0
        cur.append(p)
        size += len(p)
    if cur:
        out.append(cur)
    return out


def share_run_dir(path, agent_user: str) -> None:
    """A run directory the agent user may read and add its result to, but where it cannot replace what the
    kernel wrote: sticky, owned by the kernel, the agent granted rwx by ACL, kernel files readable only —
    and a directory the kernel wrote (the run's exported skills) readable recursively, never writable.
    The kernel's log is created now, so the agent cannot plant a symlink where the kernel later writes.

    A DEFAULT ACL grants the OPERATOR read on everything the agent creates here, `result.json`
    included. Without it the kernel cannot read the hand-in it must judge: 520 of 538 live
    `result.json` files were unreadable by the operator, and every one was a submission the agent
    made correctly, recorded as a contract breach."""
    path = str(path)
    open(os.path.join(path, "driver.log"), "a").close()
    os.chmod(path, 0o1700)
    # A DEFAULT ACL FOR THE OPERATOR, OF EVERY FILE THE AGENT CREATES HERE -- `result.json` above
    # all. Measured live 2026-11-23: 520 of 538 `result.json` files (97%) were written by the agent
    # user with mode 640 and no ACL for the operator, and `holon tick` runs as the operator (the unit
    # has no `User=`). So `submit()` could not read what the agent handed in, the envelope came back
    # `{"_invalid_json": ...}`, that became `EnvelopeError`, and `_contract_breach` marked the run
    # FAILED: a submission made correctly, recorded as a contract breach, the stage recycled and
    # `failure_streak` incremented. That is the cause behind the 93 open "runs keep failing"
    # incidents and ~40 incidents opened per day.
    #
    # The AGENT is still denied read on other runs' results -- that skip stays -- this grants the
    # OPERATOR read on the results the agent writes, which is the other half of the same command.
    cmds = [["setfacl", "-m", f"u:{agent_user}:rwx", path]]
    files = []
    for entry in sorted(os.listdir(path)):
        if entry == "result.json":
            continue
        full = os.path.join(path, entry)
        if os.path.isdir(full) and not os.path.islink(full):
            cmds.append(["setfacl", "-R", "-m", f"u:{agent_user}:rX", full])
        else:
            files.append(full)
    if files:
        for group in _chunk(files):
            cmds.append(["setfacl", "-m", f"u:{agent_user}:r", *group])
    for cmd in cmds:
        p = subprocess.run(cmd, capture_output=True, text=True)
        if p.returncode:
            raise IsolationError(f"{' '.join(cmd[:3])} failed: {p.stderr.strip()}")

    # BEST-EFFORT, DELIBERATELY NOT PART OF `cmds` ABOVE. That loop RAISES on failure, and it must:
    # the agent's own grant is the isolation boundary and a run whose dir the agent cannot write is
    # broken. The operator's read grant is a different thing -- without it the kernel cannot read the
    # hand-in (see above) -- but a failure here must DEGRADE, not abort the run. A filesystem with no
    # ACL support, or a `setfacl` missing from PATH, would otherwise take down every dispatch, which
    # is a worse failure than the one this fixes: a run that starts and cannot be read is recoverable,
    # a kernel that cannot start a run at all is not. Recorded as a kernel event where the caller has
    # one, and silent here because this function has no connection to write one with.
    try:
        operator = pwd.getpwuid(os.stat(path).st_uid).pw_name
    except (KeyError, OSError):
        return
    p = subprocess.run(["setfacl", "-m", f"d:u:{operator}:rX", path],
                       capture_output=True, text=True)
    if p.returncode:
        # Not fatal. The reader that needs this logs its own refusal by name now
        # (drivers.run writes "[result unreadable] ..."), so the failure is visible where it
        # costs something rather than hidden behind a raise nobody traces back here.
        pass


# ── reading what an agent wrote ──────────────────────────────────────────
def read_agent_file(path, *, settle_s: float = 0.0) -> str | None:
    """A file an agent wrote (result.json), read without following a symlink it may have planted and
    only if it is a regular file of sane size. None if absent.

    IT READS A SETTLED FILE, NOT A PARTIAL ONE. Measured live 2026-11-23, run
    `run_01M82JQR3...`: the agent wrote `result.json` at 03:03:20 and the driver read it at 03:03:21
    -- one second later, mid-write. It parsed as invalid JSON, became an `EnvelopeError`, and
    `_contract_breach` recorded the run `failed` for a submission the agent had made correctly. The
    harness had already said "the run's result was already in"; the kernel simply read too early.

    The rule: if the text is not valid JSON, wait for the writer and try again, up to `settle_s`. A
    file that is still not valid JSON afterwards is genuinely malformed and is returned as-is, so the
    caller's own breach path still runs and still names the cause.
    """
    import json as _json
    import time as _time

    deadline = _time.monotonic() + max(0.0, float(settle_s))
    last = None
    while True:
        text = _read_once(path)
        last = text
        if text is None:
            return None
        if not text.strip():
            # An empty file is a writer that has created but not yet filled it.
            if _time.monotonic() < deadline:
                _time.sleep(0.05)
                continue
            return text
        try:
            _json.loads(text)
            return text
        except ValueError:
            if _time.monotonic() >= deadline:
                return text
            _time.sleep(0.05)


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


# ── setting it up, and checking that it holds ─────────────────────────────
def _chain(path: Path, top: Path) -> list[Path]:
    """The directories from `top` down to (not including) `path`."""
    rel = path.relative_to(top)
    return [top.joinpath(*rel.parts[:i]) for i in range(len(rel.parts))]


def reach(k) -> dict:
    """What the agent user needs: trees it writes (the departments' reach, `[isolation] grants`, harness
    homes named in driver environments), trees it only reads (`[isolation] reads`, the pooled units'
    read-only roots, the knowledge bases, the kernel distribution, harness binaries) and the run
    directories."""
    from holon.execution import drivers
    c = k.config["isolation"]
    writes = {Path(r).expanduser() for r in c.get("grants") or []}
    hops: set[Path] = set()
    # The distribution trees, not just the one this module was imported from. Measured
    # 2026-10-26 on the live instance: the kernel user's PATH carries a launcher into one
    # checkout (`~/.local/bin/holon` → the universal repo), while the doctor that day ran
    # from the operator's overlay checkout — so `parents[2]` named one tree and the runner's
    # own `command -v holon` named the other, and the agent user got EACCES on the
    # distribution's own skills and law files depending on which directory the tick started
    # in. Two trees, one running kernel: both belong in the reach. `__file__`'s parent is
    # the imported copy; PATH's is the copy the runner resolves at dispatch; they differ by
    # a checkout, and a body reading `holon law show` must not depend on the dispatcher's cwd.
    distro = {Path(__file__).resolve().parents[2]}
    launcher = shutil.which("holon")
    if launcher:
        tree = Path(launcher).resolve().parent.parent
        if (tree / "holon" / "__init__.py").exists():
            distro.add(tree)
    reads = {Path(r).expanduser() for r in c.get("reads") or []} | distro
    # **THE RUNNER'S OWN ADDRESS IS A READ.** The unit runs AS THE AGENT, and it reads the
    # address it serves from `$HOLON_HOME/isolation/runner-address` at start. Nothing named
    # that file in the reach, so the deny sweep — which fences every sibling the reach does
    # not name — fenced it, and the agent's own unit could not start: measured live
    # 2026-11-13, the root script installed a unit that crash-looped 16 times with "no
    # address for <home>" while every guard read green, because the file exists, is 644,
    # and the directory holding it carries a NAMED deny for the agent — and a named entry is
    # checked before `other::`, so the 755 mode bought nothing.
    #
    # The fix is the same rule as every other grant: the boundary's own bookkeeping must
    # name what its own machinery reads. The file is the path; its directory joins the chain
    # (`_chain`), which gets traversal and is exempt from the sweep, because a file the agent
    # reads is worthless if it cannot walk to it.
    reads.add(k.home.root / "isolation" / "runner-address")
    # The knowledge bases are read-only to an agent: the kernel is their writer (one verb, one
    # commit, one seat), so the tree is granted as a read, never as a grant. Without this the
    # agent user cannot read the KB it is bound to — `holon kb run` still works, because the
    # kernel runs the vendored CLI, but a body that wants to read or diff its own KB is denied.
    reads.add(k.home.root / "kb")
    for s in k.scopes():
        writes |= {Path(r) for r in s["roots"]}
        reads |= {Path(r) for r in s.get("read_roots") or []}   # U2: pooled roots are reads, never the pen
    # A pooled unit's service is offered to every department that pools it, and the terminal fence
    # already names its entry-point token (`execution/service.py:1946`, BYLAWS §14) — so the agent
    # is told it may run `identity get` while nothing on its PATH resolves it and no grant covers
    # the binary. Measured 2026-10-24: the isolated runner's PATH is
    # `%h/bin:%h/.local/bin:/usr/local/bin:/usr/bin:/bin`, so an out-of-tree tool's bare name is
    # `FileNotFoundError`. The grant is the read half of the fence the architecture already intends,
    # and it is read-only for the same reason a harness binary is (`:367-374` above): this is
    # executable code the agent runs, not a place to be selective.
    #
    # The predicate is `capabilities_for`'s, not `pooled_by`'s: a unit pooled `pool_of = ["*"]`
    # (org-wide, the identity case) has an edge with `other = '*'`, which `pooled_by`'s
    # `e.other = <slug>` never matches — so using it here would have granted *nothing* to the
    # most widely pooled units and everything to a unit pooled by nobody. `e.other = ? OR
    # e.other = '*'` is the same join `capabilities_for` and `service.scope` use, restricted to
    # the departments this deployment has, so an unpooled manifest widens nobody's reach.
    slugs = {s.get("name") for s in k.scopes()} | {None}
    from holon.bylaws import units as units_mod
    # `pool_of = ["*"]` (org-wide) or a named department this deployment has. The IN clause is
    # built only from the named slugs, so an empty department set still leaves the '*' arm.
    named = sorted(s for s in slugs if s)
    if named:
        rows = k.wconn.execute(
            "SELECT DISTINCT u.slug FROM unit_edges e JOIN units u ON u.slug = e.slug"
            " WHERE e.kind='pool' AND (e.other IN (" + ",".join("?" * len(named)) +
            ") OR e.other='*')", tuple(named)).fetchall()
    else:
        rows = k.wconn.execute(
            "SELECT DISTINCT u.slug FROM unit_edges e JOIN units u ON u.slug = e.slug"
            " WHERE e.kind='pool' AND e.other='*'").fetchall()
    # **A POOLED CAPABILITY'S STORE IS THE PEN; ITS BRICK IS NOT.** The pooling predicate above
    # enumerates the units a department may use, and until now every one of them was a read: the
    # pooling doc says "presence and reads, never the pen", and measured 2026-11-14 that left 26
    # services declared `effect = write` with nowhere to write -- `touch capabilities/crm/.probe`
    # from inside the isolation was denied. The design's resolution is the brick/store split: the
    # brick is code and stays read-only, the store is the capability's data and is writable by the
    # service whose whole purpose is to maintain it.
    #
    # Gated on the store existing, because a grant on a directory that is not there is a promise
    # the boundary cannot keep: the split is a migration, and until a capability's data has moved
    # into `capabilities/<slug>/store` there is nothing to grant. The mechanism is here so the
    # migration only has to move files -- and re-running the plan is what applies it.
    for row in rows:
        # The store is beside the brick, and the brick's location is the manifest's `roots` -- the
        # same rule `units.store()` applies. One rule, one resolver: two derivations of the same
        # path is how a grant lands beside code that is not there.
        store = units_mod.store(k, str(row[0]))
        if store.is_dir():
            writes.add(store)
    for row in rows:
        for s in k.wconn.execute("SELECT command, health FROM unit_services WHERE slug=?",
                                 (row[0],)).fetchall():
            for key in ("command", "health"):
                raw = (s[key] or "").strip()
                if not raw:
                    continue
                token = raw.split()[0]
                found = units_mod.resolve_token(token)
                if found:
                    bin_path = Path(found).resolve()
                    reads.add(bin_path.parent)
                    reads.add(bin_path)
    for s in k.scopes():
        for raw_token in s.get("commands") or []:
            token = (raw_token or "").strip().split()
            if not token:
                continue
            found = token[0] if token[0].startswith("/") else shutil.which(token[0])
            if not found:
                continue
            bin_path = Path(found).resolve()
            if bin_path.exists():
                reads.add(bin_path.parent)
                reads.add(bin_path)
    # A granted tree's history: `git rev-parse HEAD` reads the repository that OWNS the tree, and
    # on this deployment that repository sits one or more levels ABOVE every venture directory —
    # the ventures live at `$HOME/organism/organism/ventures/<dept>` and the git dir is at
    # `$HOME/organism/.git`, so no root on the list reaches it. Measured 2026-10-27: the venture
    # roots all carried `user:<agent>:r-x` and `getfacl` on `$HOME/organism/.git` carried no agent
    # entry at all, so the `genome doctor` contract probe scored `healthy:true` for the operator
    # and reported `not a git repo — append-only and staleness checks need history` for the agent
    # user. The check's message names the wrong object (the repo is right there, readable by the
    # operator), and the real denial is two directories up.
    #
    # The second half is git's OWN gate, which the first half does not answer: since 2.35.2 git
    # refuses a repository owned by a different user ("detected dubious ownership") unless the
    # global config names it in `safe.directory`. The repo is owned by the operator (uid 1000) and
    # the agent runs as uid 956, so git returns EMPTY on rev-parse and the pool's history reads as
    # "not a git repo" — silently, which is why the message names the wrong object. The reach that
    # grants `.git` must therefore also grant the config that carries the exemption, or granting
    # the history buys nothing. Measured 2026-10-27: the operator's `~/.gitconfig` had been granted
    # `user:<agent>:---` by the deny sweep, so the agent could not read the `safe.directory = *`
    # that would have let it work.
    #
    # Read-only, the git dir plus git's global config, and nothing else: objects and refs are what
    # history reads, the config is what lets a foreign uid read them at all, and neither is a place
    # to be selective. Credentials are NOT granted — `~/.gitconfig` holds user.name, email and
    # filter drivers here, and any file that names a secret is a separate decision the operator
    # makes. A root with no repository on its parent chain grants nothing (the walk stops at the
    # filesystem root, and `rev-parse` returns nothing), which the second guard measures.
    # ASK ABOUT EACH ROOT ONCE. The loop used to walk every scope's roots in turn, so a directory
    # named by three scopes was asked about three times and the same answer was recomputed each
    # time. MEASURED 2026-11-26: a `holon doctor` run made 126 `git rev-parse --git-dir` spawns --
    # 42 root-iterations over 24 UNIQUE roots -- and the spawns cost about 4 of the doctor's 4.9
    # seconds. A subprocess per duplicate is the costliest possible way to ask a question whose
    # answer is a property of the directory, and `reach` runs three times per doctor.
    git_roots: list[Path] = []
    seen_roots: set[Path] = set()
    for s in k.scopes():
        for raw_root in (s.get("roots") or []) + (s.get("read_roots") or []):
            root = Path(raw_root).expanduser()
            if root in seen_roots:
                continue
            seen_roots.add(root)
            git_roots.append(root)
    for root in git_roots:
        if not root.is_dir():
            continue
        found = subprocess.run(["git", "rev-parse", "--git-dir"], cwd=str(root),
                               capture_output=True, text=True)
        if found.returncode != 0:
            continue
        git_dir = Path(found.stdout.strip())
        if not git_dir.is_absolute():
            git_dir = (root / git_dir).resolve()
        if git_dir.is_dir() and (git_dir / "HEAD").exists():
            reads.add(git_dir)
            for cfg in (Path("~/.gitconfig").expanduser(),
                        Path("~/.config/git/config").expanduser()):
                if cfg.is_file():
                    reads.add(cfg)

    for d in drivers.available(k.home).values():
        writes |= {Path(v) for v in d.env.values() if v.startswith("/") and Path(v).is_dir()}
        # A driver's own read trees: the harness's bundle, its posture configs — files the harness
        # loads and no driver [env] names. Measured live 2026-11-06: the adapter installer granted
        # the agent user read on its copied bundle, and the next `holon isolation apply --force`
        # undid it — the plan's deny sweep fences every tree the kernel's reach does not name, and
        # the kernel could not name the bundle (law 2: no harness named under holon/). So the
        # driver declares it, as data, and the plan grants it: the grant and the deny sweep now
        # read the same list, and the order stops mattering.
        reads |= {Path(p).expanduser() for p in (d.reads or [])}
        exe = d.command.split()[0] if d.command.split() else ""
        found = shutil.which(exe) if exe else None
        if not found and exe.startswith("/") and (Path(exe).exists() or Path(exe).is_symlink()):
            # **AN UNRESOLVED ABSOLUTE PATH IS STILL A TREE THE BODY WILL WALK.**
            #
            # `shutil.which(<launcher>)` answers only whether the file is
            # executable RIGHT NOW, and that is not a fact that holds for ever: a driver's
            # installer updates a version store by swapping a `current` symlink, and for a
            # moment the chain's tail is not there. When that happened, the driver arm skipped
            # the tree entirely, and the deny sweep -- which fences every sibling the reach does
            # not name -- FENCED the whole install. Measured live 2026-11-13: the agent lost
            # its traversal of the driver's tree and the doctor reported two `isolation.reach`
            # errors, with no cause named anywhere, more than once.
            #
            # The tree the chain walks through is resolved WITHOUT strictness and named as
            # traversal, whether or not the file is executable at this instant: a grant of `x`
            # on a directory is not access, it is the ability to walk, and the sweep's fence is
            # the thing that costs the department its body. When the binary resolves again the
            # full grant comes back on its own.
            found = str(Path(exe).resolve())
            readonly_chain_only = True
        else:
            readonly_chain_only = False
        if found:
            # The harness's reach is the tree its command resolves into, not the one path
            # `shutil.which` returns. A launcher is a file that execs siblings from its own
            # directory and often sets LD_LIBRARY_PATH to it first (measured 2026-10-23 on the
            # live harness: a 505-byte launcher beside a 171 MB payload), so granting the
            # launcher alone denies the payload and the department cannot start its body.
            # The whole directory is granted as a read: a harness install is not a place to
            # be selective, and everything in it is executable code the agent is about to
            # run anyway. Its home (`[env]`, the writes above) stays the only writable part.
            bin_path = Path(found).resolve()
            reads.add(bin_path.parent)
            reads.add(bin_path)
            # Traversal through a symlink's target chain. resolve() collapses the whole chain
            # to the final target, but the agent walks it hop by hop, and every REAL directory
            # on the way must be in the reach or the deny walk fences it. A local
            # coding-agent launcher is a ~/.local/bin symlink into a version store's
            # `current` directory: the dir the chain WALKS THROUGH (the one holding the
            # symlinked `current`) is named by no other line, so it joins the hop set and
            # setup_plan grants it traversal (measured live 2026-10-26: by-version-path
            # ran, by-symlink-path denied).
            # Pre-resolved dirs a symlink chain WALKS THROUGH. `reach()` resolves its
            # return values (the loader and the grants want real paths), but the kernel
            # path-walks the chain hop by hop, and every REAL directory on the way needs
            # `x` or the agent gets EACCES on a fully granted target (measured live
            # 2026-10-26: by-version-path ran, by-symlink-path denied). The hop dirs are
            # collected UNRESOLVED in `hops`; setup_plan grants them traversal and keeps
            # them out of the deny sweep — resolve() here would collapse them away.
            cur = Path(found)
            hops.add(cur.parent)
            n = 0
            while cur.is_symlink() and n < 8:
                raw = Path(os.readlink(cur))
                tgt = raw if raw.is_absolute() else cur.parent / raw
                partial = None
                for comp in tgt.parts[1:]:
                    partial = Path(tgt.parts[0] if partial is None else partial / comp)
                    if partial != tgt and partial.is_symlink():
                        hops.add(partial.parent)
                hops.add(tgt.parent)
                cur = tgt
                n += 1

            # A native launcher's loader path sits OUTSIDE its bin dir (RUNPATH): measured live
            # 2026-10-26, a native harness's ELF carried `RUNPATH ~/.local/lib/<vendor>` while
            # the binary lived in ~/.local/bin — the granted dir did not contain the .so, the
            # agent user got exit 127 (libonnxruntime.so.1), and the department's smoke gate
            # failed. `readelf` is the parser (a hand-rolled one missed the vaddr mapping the
            # same day); the runpath is a fact about the binary, read the way the loader reads it.
            try:
                import subprocess as _sp
                for line in _sp.run(["readelf", "-d", str(bin_path)], capture_output=True,
                                    text=True, timeout=10).stdout.splitlines():
                    if "RPATH" in line or "RUNPATH" in line:
                        raw = line.split("[", 1)[1].rsplit("]", 1)[0]
                        for part in raw.split(":"):
                            rp = part.replace("$ORIGIN", str(bin_path.parent)).strip()
                            if rp.startswith("/") and Path(rp).is_dir():
                                reads.add(Path(rp))
            except (OSError, _sp.SubprocessError):
                pass  # no readelf: the reach keeps the bin dir alone
    return {"writes": sorted(p.resolve() for p in writes if p.exists()),
            "reads": sorted(p.resolve() for p in reads if p.exists()),
            "hops": sorted(h for h in hops if h.exists()),
            "runs": k.home.runs_dir.resolve()}



def _under_dept_root(p: Path, dept_roots: set) -> bool:
    """Is this tree inside a DEPARTMENT'S OWN pool? (the pool is shared work; the agent's
    scratch is not)"""
    try:
        resolved = p.resolve()
    except OSError:
        resolved = p
    for r in dept_roots:
        try:
            rr = Path(r).resolve()
        except OSError:
            rr = Path(r)
        if resolved == rr or rr in resolved.parents:
            return True
    return False


# A login/group name is capped at 32 chars, and `useradd` does NOT refuse a longer one: it
# creates the entry, and the stock `shadow.service` (pwck/grpck) then fails on every boot.
# Measured live 2026-12-07: `holon-agent-<26-char ULID>` is 38 chars, `useradd` accepted it,
# and grpck reported `invalid group name` at every boot since. The suffix is the ULID's
# random tail — its first ten characters are the timestamp, shared by every instance booted
# in the same window — so uniqueness comes from the part that is actually random, and
# 12 + 16 = 28 stays under the limit.
_AGENT_USER_PREFIX = "holon-agent-"
_AGENT_USER_TAIL = 16


def proposed_agent_user(instance_id: str) -> str:
    """The account name `isolation plan` proposes for a fresh instance: `holon-agent-<tail>`.

    `holon-agent` is the name every record uses and the tail keeps several instances on one
    host unambiguous; the cap is what makes the tail 16 characters rather than the whole id.
    """
    tail = "".join(c for c in str(instance_id)[-_AGENT_USER_TAIL:] if c.isalnum()) or "x"
    return f"{_AGENT_USER_PREFIX}{tail}"


# ── Phase 20A: the secret-root guard ─────────────────────────────────────────
#
# Measured live: `[scope.dept.community-loo] roots` named `~/.config/holon` —
# the department needed `loo.env`, so it named the whole directory — and a scope
# root is a WRITE root, granted RECURSIVELY (`setfacl -R -m u:<agent>:rwX`, a
# recursive DEFAULT acl, and the owner's `m::rwx` mask repair). That handed the
# sandboxed agent user read AND write on `chair.key`, `keys/`, `telegram*.json`,
# `*.key`, `*.token` and every credential beside them. The deny tail could not
# save it: it names the files that exist TODAY, while the recursive DEFAULT acl
# hands `rwX` to every secret created TOMORROW.
#
# The rules below are constitutional, not advisory:
#   * a recursive grant that would descend into a credential is REFUSED BY NAME
#     (`ISOLATION_REFUSED_SECRET_ROOT`) — never widened, never silently dropped;
#   * the refused tree is scrubbed back to `---` (access AND default ACL), so a
#     stale grant laid by an older plan cannot survive the fix — and a declared
#     single-file read inside it (`loo.env`) is re-asserted by its own command
#     further down the list;
#   * `assert_plan_safe` re-checks EVERY command `setup_plan` and `apply` emit,
#     and aborts before a single `setfacl` runs if one still reaches a secret.


def _secret_files(k) -> set[Path]:
    """Every file `secrets()` names, resolved."""
    return {Path(s).expanduser().resolve() for s in secrets(k)}


def _cred_dirs(k) -> set[Path]:
    """The directories that ARE the credential store: the Chair key's own
    directory (`~/.config/holon/keys`) and its parent (`~/.config/holon`). A
    candidate that contains the instance home is not the store — it is an
    ancestor of it (a test fixture pointing the key at `<tmp>/keys` must not
    turn `<tmp>` itself into a refused root)."""
    key = Path(k.auth.chair_key_path()).expanduser().resolve()
    home_root = Path(k.home.root).expanduser().resolve()
    return {d for d in (key.parent, key.parent.parent)
            if d.is_dir() and not (home_root == d or home_root.is_relative_to(d))}


def _sensitive_leaf(path: Path) -> bool:
    """The path itself is credential-shaped, independent of instance state: the
    unified sensitive-file rules (`holon.core.secrets`), a `secrets/` or `keys/`
    segment anywhere on it, `.web-bootstrap-pw`, `*.chair`, `*.session`."""
    from holon.core.secrets import is_sensitive_path
    # `cacert.pem` is certifi's public CA bundle — `*.pem` catches it, but a
    # bundle of public roots is not a credential and refusing it would strip
    # the agent's read of every virtualenv that vendors certifi.
    hit, _ = is_sensitive_path(str(path), extra_exempt=("cacert.pem",))
    if hit:
        return True
    name = path.name.casefold()
    if name in {".web-bootstrap-pw"} or fnmatch.fnmatch(name, "*.chair") \
            or fnmatch.fnmatch(name, "*.session"):
        return True
    return any(part.casefold() in {"secrets", "keys"} for part in path.parts)


def _contains_sensitive(path: Path, budget: int = 250_000) -> bool:
    """True when the tree holds a credential-shaped name — a sensitive-file
    rule hit or a `secrets/`/`keys/` directory. Bounded, symlink-free walk;
    exceeding the budget answers True, because an unscanned tree is not proven
    clean and the plan fails closed."""
    seen = 0
    try:
        for dirpath, dirnames, filenames in os.walk(path, followlinks=False):
            dirnames[:] = [d for d in dirnames if d != ".git"]
            for d in dirnames:
                if d.casefold() in {"secrets", "keys"}:
                    return True
            for name in filenames:
                seen += 1
                if seen > budget:
                    return True
                if _sensitive_leaf(Path(dirpath) / name):
                    return True
    except OSError:
        return False
    return False


def _screen_secret_targets(k, agent: str, targets: list) -> dict:
    """Split the deduped target list into grants the plan may emit and grants it
    must refuse. A directory target is recursive exactly when its mode is
    `rwX`/`rX` (those are the `-R` grants; `x` is traverse-only); a file target
    is never recursive. Refusal is BY NAME — the plan says which config line
    caused it — and the refused tree is scrubbed back to `---` so an older
    plan's grant cannot survive."""
    secret_files = _secret_files(k)
    cred_dirs = _cred_dirs(k)
    kept: list = []
    refusals: list[dict] = []
    scrub: list[list[str]] = []
    for p, mode in targets:
        sp = Path(p)
        try:
            is_dir = sp.is_dir()
        except OSError:
            is_dir = False
        recursive = is_dir and mode in ("rwX", "rX")
        reason = ""
        if not is_dir and (sp in secret_files or _sensitive_leaf(sp)):
            reason = "the path itself is a credential"
        elif recursive:
            if any(sp == d or sp.is_relative_to(d) for d in cred_dirs):
                reason = "the credential store itself"
            elif any(s.is_relative_to(sp) for s in secret_files):
                reason = "a tree containing kernel secrets"
            elif _sensitive_leaf(sp) or _contains_sensitive(sp):
                reason = "a tree containing credential-shaped files"
        if not reason:
            kept.append((p, mode))
            continue
        refusals.append({"code": "ISOLATION_REFUSED_SECRET_ROOT", "path": str(sp),
                         "mode": mode, "reason": reason})
        # `---` on everything beneath AND as the default for whatever is created
        # later; the chain walk and the declared single-file reads inside are
        # re-asserted by their own commands further down the list (last wins).
        if is_dir:
            scrub.append(["setfacl", "-R", "-m", f"u:{agent}:---", str(sp)])
            scrub.append(["setfacl", "-R", "-d", "-m", f"u:{agent}:---", str(sp)])
        else:
            scrub.append(["setfacl", "-m", f"u:{agent}:---", str(sp)])
    return {"kept": kept, "refusals": refusals, "scrub": scrub,
            "files": secret_files, "dirs": cred_dirs}


def _grant_perms(spec: str) -> set:
    """The permission letters a `setfacl -m` spec GRANTS. `---` entries and pure
    denies contribute nothing; mask entries count — `m::rwx` is exactly the
    mask-widening this guard exists to stop."""
    out: set = set()
    for entry in str(spec).split(","):
        parts = entry.split(":")
        if len(parts) < 3:
            continue
        out |= {c for c in parts[-1] if c in "rwxX"}
    return out


def _parse_acl_cmd(cmd) -> dict | None:
    """One plan command as `{tool, paths, perms, recursive, default, removal}`.
    Only the shapes the plan emits are understood; anything else parses to
    `paths: []` and is skipped by the caller."""
    if not cmd:
        return None
    if cmd[0] == "chmod":
        return {"tool": "chmod", "mode": str(cmd[1]) if len(cmd) > 1 else "",
                "paths": [str(x) for x in cmd[2:]], "perms": set(),
                "recursive": False, "default": False, "removal": False}
    if cmd[0] != "setfacl":
        return None
    args = [str(x) for x in cmd[1:]]
    info = {"tool": "setfacl", "paths": [], "perms": set(),
            "recursive": "-R" in args, "default": "-d" in args,
            "removal": False}
    i = 0
    while i < len(args):
        a = args[i]
        if a == "-m" and i + 1 < len(args):
            info["perms"] |= _grant_perms(args[i + 1])
            info["paths"].extend(x for x in args[i + 2:] if not x.startswith("-"))
            break
        if a in ("-b", "-k", "-x"):
            info["removal"] = True
            # `-x` takes a spec argument like `-m` does; `-b`/`-k` take none.
            skip = 2 if a == "-x" and i + 2 < len(args) else 1
            info["paths"].extend(x for x in args[i + skip:] if not x.startswith("-"))
            break
        i += 1
    return info


def _secret_kind(path: str, files: set, dirs: set) -> str | None:
    """`'file'` | `'dir'` | `'above'` | `None` — where one command path sits
    relative to the credential zone. `above` is a directory that CONTAINS a
    credential beneath it (the recursive grant would descend into it)."""
    pf = Path(path)
    try:
        is_dir = pf.is_dir()
    except OSError:
        is_dir = False
    zone = Path("~/.config/holon").expanduser()
    if is_dir:
        if pf in dirs or _sensitive_leaf(pf) or pf == zone or zone in pf.parents:
            return "dir"
        if any(s != pf and s.is_relative_to(pf) for s in files | dirs):
            return "above"
        return None
    if pf in files or _sensitive_leaf(pf):
        return "file"
    return None


def _chmod_unsafe(mode: str) -> bool:
    """A `chmod` on a credential may only ever narrow it: group/other never get
    write, `other` gets nothing at all. Unparsable modes are unsafe — the plan
    emits octal only, so anything else is not a plan this guard vouches for."""
    try:
        m = int(str(mode), 8)
    except ValueError:
        return True
    return bool(m & 0o027)


def assert_plan_safe(plan: dict) -> None:
    """CONSTITUTIONAL CHECK, not a lint: abort BEFORE any `setfacl` runs if the
    plan would grant the agent read, write or mask-widening on a credential.

    Called by `setup_plan` (a plan that fails its own guard is never returned)
    and by `apply` (a tampered or stale plan dict cannot slip a grant through).
    Denies (`---`), ACL strips (`-b`/`-k`/`-x`) and traverse-only `x` grants are
    always allowed — they can only narrow the boundary.
    """
    files: set = set()
    dirs: set = set()
    for s in (plan.get("secret_paths") or {}).get("files") or []:
        files.add(Path(s))
    for s in (plan.get("secret_paths") or {}).get("dirs") or []:
        dirs.add(Path(s))
    cmds = [c for c in (plan.get("acl") or [])]
    cmds += [c for c in (plan.get("agent_repairs") or [])]
    cmds += [shlex.split(l) for l in (plan.get("root_grants") or []) if str(l).strip()]
    cmds += [shlex.split(l) for l in str(plan.get("root_script") or "").splitlines()
             if l.startswith(("setfacl ", "chmod "))]
    for cmd in cmds:
        info = _parse_acl_cmd(cmd)
        if info is None:
            continue
        if info["tool"] == "chmod":
            for raw in info["paths"]:
                if _secret_kind(raw, files, dirs) in ("file", "dir") \
                        and _chmod_unsafe(info["mode"]):
                    raise IsolationError(
                        f"ISOLATION_REFUSED_SECRET_ROOT: `chmod {info['mode']}` on "
                        f"{raw} would widen a credential's mode")
            continue
        if info["removal"] or not info["perms"]:
            continue
        perms = "".join(sorted(info["perms"]))
        for raw in info["paths"]:
            kind = _secret_kind(raw, files, dirs)
            if kind is None:
                continue
            if kind == "file":
                raise IsolationError(
                    f"ISOLATION_REFUSED_SECRET_ROOT: grant `{perms}` on credential "
                    f"file {raw}")
            if kind == "dir":
                if info["recursive"] or (info["perms"] - {"x"}):
                    raise IsolationError(
                        f"ISOLATION_REFUSED_SECRET_ROOT: grant `{perms}` on "
                        f"credential directory {raw}"
                        f"{' recursively' if info['recursive'] else ''}")
            elif kind == "above":
                if "w" in info["perms"]:
                    raise IsolationError(
                        f"ISOLATION_REFUSED_SECRET_ROOT: write grant `{perms}` on "
                        f"{raw} — an ancestor of the credential zone")
                if info["recursive"] and (info["perms"] & {"r", "X"}):
                    raise IsolationError(
                        f"ISOLATION_REFUSED_SECRET_ROOT: recursive grant `{perms}` "
                        f"on {raw} descends into the credential zone")
                if info["default"] and (info["perms"] & {"r", "w", "X"}):
                    raise IsolationError(
                        f"ISOLATION_REFUSED_SECRET_ROOT: default ACL grant `{perms}` "
                        f"on {raw} would hand files created beneath it to the agent")


def setup_plan(k) -> dict:
    """The one-time setup: a script for root (the agent user and its runner service) and the ACLs the
    kernel's user applies (`holon isolation apply`). Inside the kernel user's home, which agents must
    never read, the agent may only traverse the directories leading to what it needs.

    On the security promise, precisely, because it was overstated (measured 2026-10-23): the plan
    emits an access deny for entries that are not in the reach, but a later recursive grant on a
    directory REPLACES a named deny on a file beneath it — POSIX ACLs hold one entry per user, and
    the last `setfacl` for that user wins. Measured on a real replica, the harness's payload is
    named with `-m u:<agent>:---` and then ends `user:<agent>:r--`, because the version directory
    it sits in is granted `rX` afterwards. So the deny is inert wherever a later grant covers the
    path, and the outcome the operator gets is the one the LAST command decides.

    What that means for a reader of the plan: a line naming a deny is not a guarantee. What it
    decides is the traversal grant on the directories leading to each target, and the final mode
    on every target. The two guards that keep the outcome honest are in
    tests/test_isolation_redteam.py — one checks the last applied mode matches what `reach()`
    classifies, the other applies this plan's own commands to a real tree and reads the resulting
    ACL. Both are mutation-verified."""
    import pwd
    iso = k.isolation
    proposed = ""
    if not iso or not iso.get("agent_user"):
        # The plan that tells you which user to create must be reachable from the state the
        # plan is needed in. Measured 2026-10-23: `isolation plan` refused with "set
        # [isolation] agent_user first", so BYLAWS §11's activation sequence (`plan` → `sudo sh`
        # → `apply --force` → broker → doctor) was broken at its first step — and the live
        # instance's boundary stayed absent for a week behind it. The name is proposed here,
        # the root script ECHOES the block for the Chair to copy, and the Chair writes it
        # into holon.toml (the script runs as root; this config is the kernel user's file) —
        # and everything downstream
        proposed = proposed_agent_user(k.auth.instance_id)
        # `holon-agent-<tail>`: `holon-agent` is the name every record uses, and the id's
        # random tail keeps several instances on one host unambiguous inside the 32-char
        # name cap. A suggestion printed for the operator to write into holon.toml, not a
        # name the kernel keeps to itself.
    agent = (iso or {}).get("agent_user") or proposed
    me = pwd.getpwuid(os.getuid())
    top = Path(me.pw_dir).resolve()
    r = reach(k)
    # a department's OWN pool: the trees its scope names. The operator writes in these; the
    # agent's scratch (the runs dir, a harness home) it only reads.
    dept_roots: set = set()
    try:
        for d in k.org.depts():
            dept_roots |= {Path(x) for x in (k.scope(d["slug"]).get("roots") or [])}
    except Exception:
        pass
    # ONE PATH, ONE GRANT — the strongest mode wins.
    #
    # Measured live 2026-11-12, on the instance this department was built for: every
    # department's WRITE target carried `user:<agent>:r-x` where `rwx` was needed, and the
    # kernel said so on every apply — "the ACL's mask reduces the grant, so it is inert".
    # The cause is here: a directory that is both a department's writable root and a pooled
    # unit's READ root appeared TWICE in this list, as `rwX` and then as `rX`. setfacl
    # recalculates the mask from the named-user entry, so the second call OVERWROTE the
    # entry the first one wrote and the mask came down with it. The write was granted and
    # then taken away by a read.
    #
    # It was invisible for two reasons, which is what makes it a defect and not an
    # inconvenience: the health-gate layer was blind because the isolation runner was not
    # running, and a department with no employees has nobody to notice it. The moment
    # either changed, every write in every department failed at once.
    #
    # Deduplicating by resolved path and keeping the strongest mode is the whole fix:
    # `rwX` grants everything `rX` does and more, so the later `rX` for the same path is a
    # REGRESSION, not a second grant.
    _STRONGEST = {"x": 0, "r": 1, "rX": 2, "rwX": 3}
    _by_path: dict[Path, str] = {}
    for p, mode in ([(p, "rwX") for p in r["writes"]] + [(p, "rX") for p in r["reads"]]
                    + [(r["runs"], "x")]):
        key = Path(p).resolve() if not Path(p).is_absolute() else Path(p)
        key = key if key.is_absolute() else Path(p)
        if key not in _by_path or _STRONGEST[mode] > _STRONGEST[_by_path[key]]:
            _by_path[key] = mode
    targets = sorted(_by_path.items())
    # PHASE 20A: a target whose recursive grant would descend into a credential
    # is refused BY NAME — never widened, never silently dropped. The refused
    # tree is scrubbed back to `---` (access and default ACL) so a stale grant
    # from an older plan cannot survive the fix; declared single-file reads
    # inside it (`loo.env`) are re-asserted by their own commands further down.
    screened = _screen_secret_targets(k, agent, targets)
    targets = screened["kept"]
    secret_scrub = screened["scrub"]
    secret_refusals = screened["refusals"]
    secret_files, cred_dirs = screened["files"], screened["dirs"]
    chains: set[Path] = set()
    for p, _ in targets:
        if p.is_relative_to(top):
            chains |= set(_chain(p, top))
        else:
            # A target OUTSIDE the kernel user's home: the directory it lives in is a chain dir
            # too, because the agent needs `x` where the target IS -- not only on the way from
            # the home to it. Under the home this was already implied (the chain's last element
            # IS the target's parent); outside it, the parent joined no chain at all, so it got
            # no traversal grant, no default deny, and the deny sweep never fenced its
            # siblings. The chain stops AT the parent: a chain dir is swept, and a chain that
            # reached further would fence the machine.
            parent = p.parent
            if parent != parent.parent and parent.is_dir():
                chains.add(parent)
    # A target reached through a symlink chain is WALKED through every REAL directory on
    # the pre-resolved way, and the kernel path-walk needs `x` on each one. `reach()` returns
    # resolved paths, so the dir holding a symlinked hop is in no chain and no target set —
    # and the deny sweep then fences it by name (measured on the guard's fixture:
    # `setfacl -m u:<agent>:--- …/lib` beside a fully granted `real/v1`). reach() collects
    # the hop dirs un-resolved; they join the chains (an `x` grant, no sweep denial).
    for h in r["hops"]:
        # A hop is a directory the chain WALKS THROUGH, and the agent needs `x` on it wherever
        # it lives. This was gated on `is_relative_to(top)` -- the kernel user's home -- so a
        # harness installed anywhere else was neither granted nor *reported*: measured live
        # 2026-11-06, a harness tree under a dot-directory in the home produced two
        # `isolation.reach` errors, and the two guards for this class
        # (`test_a_symlinked_harness_target_is_traversable`,
        # `test_a_write_target_sharing_a_units_binary_directory_does_not_deny_it`) have been red
        # at HEAD since 2026-10-26 because their fixture installs the harness under /tmp.
        #
        # Traversal is not access: the deny sweep below still denies every sibling the reach
        # does not name, so widening the `x` grant to a path outside the home grants the agent
        # the ability to WALK to the harness, and nothing else. And a path the kernel's user
        # cannot set an ACL on (`apply()` returns it by name) now fails loudly instead of
        # silently fencing the department.
        if h.is_relative_to(top):
            chains |= set(_chain(h, top))
        chains.add(h)   # the hop itself is walked through, wherever it lives
    # **EVERY DIRECTORY UNDER `capabilities/` IS PATH-ADDRESSED: TRAVERSE, NEVER READ.**
    # doctor's `_capability_reach` sweep requires `x` on each direct child — a capability is
    # addressed by path and `--x` is the blessed shape — while the deny sweep below fences
    # every child the reach does not name with `---`. The two disagreed on any capability
    # dir that is not (yet) pooled: measured live 2026-12-21, `Home.ensure()` recreates
    # `capabilities/logbook` on every boot as the fallback parent of the absent
    # `logbook.db`, so `isolation.reach` errors returned after every apply. Joining the
    # chain walk grants `x` plus a default deny: the agent can walk to a granted path
    # beneath the dir while the dir's own contents stay fenced by the sweep.
    caps_root = k.home.root / "capabilities"
    if caps_root.is_dir():
        granted = {p for p, _ in targets}
        for d in sorted(caps_root.iterdir()):
            if not d.is_dir() or d.is_symlink() or d in chains or d in granted:
                continue
            if d.is_relative_to(top):
                chains |= set(_chain(d, top))
            chains.add(d)
    keep = chains | {p for p, _ in targets}
    acl: list[list[str]] = []
    # The repairs the AGENT must run: on the trees it owns, it is the only party that may set
    # an ACL (POSIX: the owner, or root). The operator's own recursive grant FAILS on an
    # agent-owned file ("Operation not permitted"), which is why the 2026-11-06 default-ACL fix
    # only ever reached the files created after it — and why the harness's own state store is
    # still unreadable to the operator six days later. The command sets the MASK (a ceiling,
    # not a grant: it restores what the named entries already say) and the owner's named entry,
    # so both the agent's write and the operator's read are what the policy intended.
    agent_repairs: list[list[str]] = []
    # the paths this plan did NOT fence because root owns them (see the chain sweep below).
    root_owned_skipped: set[str] = set()
    # the grants only ROOT may set (see the targets sweep below): they ride the root script.
    root_grant_lines: list[str] = []
    # the agent's own uid: a tree IT owns is its own to grant, and nobody else's.
    try:
        agent_uid = pwd.getpwnam(agent).pw_uid
    except KeyError:
        agent_uid = -1
    for p, mode in targets:
        if mode == "rwX" and p.is_dir():
            owner_bits = "rwx" if _under_dept_root(p, dept_roots) else "rX"
            agent_repairs.append([
                "setfacl", "-R", "-m",
                f"u:{me.pw_name}:{owner_bits},m::rwx", str(p)])
    for d in sorted(chains):
        # **A CHAIN GRANT ON A ROOT-OWNED DIRECTORY CANNOT BE SET EITHER.**
        #
        # `/` and `/usr` are chain directories -- every path is under `/` -- and they are root's.
        # The plan asked for `u:<agent>:x` and a default deny on them, and both were refused:
        # measured live 2026-11-14, 49 commands, every one `Operation not permitted`, every apply.
        #
        # The same rule as the sweep's: the OS's own mode already covers these. `/` and `/usr` are
        # 0755, so the agent traverses them through `other::r-x` and the named entry would add
        # nothing; and the DEFAULT deny on them is about files the agent creates in them, which it
        # never does (it creates files under the operator's trees, where the default deny IS set).
        #
        # So the chain command is skipped where root owns the directory, and the plan says which.
        try:
            if d.stat().st_uid != me.pw_uid:
                root_owned_skipped.add(str(d))
                continue
        except OSError:
            continue
        acl.append(["setfacl", "-m", f"u:{agent}:x", str(d)])  # -d applies to a whole command: two commands
        acl.append(["setfacl", "-d", "-m", f"u:{agent}:---", str(d)])
        others = [str(c) for c in sorted(d.iterdir()) if c not in keep and not c.is_symlink()]
        # **PATHS ROOT OWNS ARE NOT THIS PLAN'S TO FENCE, AND MOST OF THEM ARE NOT A FENCE.**
        #
        # POSIX: only the owner, or root, may `setfacl`. `/` is the top of every chain, so the sweep
        # was asked to deny `/`, `/etc`, `/home` and `/usr/bin/*` -- and `/usr/bin` is a chain
        # directory because a launcher the plan grants lives in it, so its sweep enumerates every
        # other binary on the machine.
        #
        # Measured live 2026-11-14: one `holon isolation apply --force` emitted **4,628** setfacl
        # commands for root-owned paths, every one answered `Operation not permitted`, and the apply
        # exited 1 -- so an operator reading the exit code learns "the apply failed" while the grants
        # worked and nothing on any surface said which half had not.
        #
        # And the fence they were trying to build was mostly not a fence: 4,611 of the 4,628 were
        # individual `/usr/bin` binaries, which are 0555 and world-executable, so denying them denies
        # the agent nothing it could not already run through a shell. The rest are `/etc` and
        # `/home`, which are 0750 root-owned and already give the agent nothing.
        #
        # So they are skipped, not routed: this plan's fence is over the OPERATOR'S trees -- the
        # departments, the capabilities, the run directories -- which is where the organisation lives
        # and where a confused body would actually reach. What it skipped is recorded, so the plan
        # names its own limit instead of emitting commands it cannot run.
        deny_targets: list[str] = []
        for q in (Path(x) for x in others):
            try:
                if q.stat().st_uid != me.pw_uid:
                    root_owned_skipped.add(str(q))
                    continue
            except OSError:
                continue
            deny_targets.append(str(q))
        for group in _chunk(deny_targets):
            acl.append(["setfacl", "-m", f"u:{agent}:---", *group])
    for p, mode in targets:
        # **A TARGET THE OPERATOR DOES NOT OWN CANNOT BE GRANTED BY THE OPERATOR.** Only the
        # owner of a file, or root, may `setfacl` it -- and the agent's own launchers live among
        # the system binaries, which are root's.
        #
        # Measured live 2026-11-14: the plan's verification named `/usr/bin/bash`,
        # `/usr/bin/git`, `/usr/bin/mise` and `/usr/bin/python3.14` -- the interpreter every
        # body runs on -- as granted by the plan and NOT granted by the ACL, because the
        # operator had no authority to grant them. That was invisible for as long as the
        # apply's exit code came from the command's return value rather than from the read-back.
        #
        # So these ride the ROOT SCRIPT, which is the one artifact that runs with the authority
        # to set them (`holon isolation plan` writes it, the Chair runs it once). The sweep and
        # the chain commands on root's own trees stay SKIPPED: the denies there were 4,628
        # `/usr/bin` siblings that are 0555 and world-executable, so denying them denies nothing.
        try:
            if p.stat().st_uid != me.pw_uid:
                bits = "r-x" if mode == "r-x" else ("--x" if mode == "x" else mode.replace("X", "x"))
                if p.stat().st_uid == agent_uid:
                    # THE AGENT OWNS IT, so the AGENT grants it (only the owner may setfacl).
                    # Measured live 2026-11-14: a harness home under `adapters/` is the agent's own tree,
                    # and the operator's grant on it was refused.
                    agent_repairs.append(["setfacl", "-R", "-m", f"u:{agent}:{bits}", str(p)])
                else:
                    root_grant_lines.append(f"setfacl -m u:{agent}:{bits} {shlex.quote(str(p))}")
                continue
        except OSError:
            continue
        if mode == "x":
            acl.append(["setfacl", "-m", f"u:{agent}:x", str(p)])
            acl.append(["setfacl", "-d", "-m", f"u:{agent}:---", str(p)])
        elif p.is_dir():
            acl.append(["setfacl", "-R", "-m", f"u:{agent}:{mode}", str(p)])
            acl.append(["setfacl", "-R", "-d", "-m", f"u:{agent}:{mode}", str(p)])
            if mode == "rwX":
                # The instance's owner must still be able to READ what the agent writes here.
                # `holon backup` is the kernel's own process and it copies this tree (the adapter
                # homes carry each body's working state), but a file the agent creates belongs to
                # the agent, and POSIX gives the owner of the directory no permission on it:
                # measured live 2026-11-06, every harness-owned file under the adapters tree
                # answered Permission denied to the kernel, so the backup raised shutil.Error and
                # the instance was left with NO valid backup — on the one machine where the
                # organization exists nowhere else. A DEFAULT acl is the only grant that reaches
                # the files the agent creates later (an access acl on the directory does not), so
                # the plan carries one for the kernel's own user, on every tree the agent writes.
                #
                # READ is the minimum, and on a DEPARTMENT'S OWN POOL it is not enough.
                # Measured live 2026-11-12: the credibility engine's exports are the agent's
                # deliverable — the operation writes them as the agent user — and the operator
                # re-running the engine by hand could not overwrite them, because the files
                # carried `user:<owner>:r-x` and POSIX gives a named-user entry no authority
                # over the owning-user one. The plan's own fallback ("the instrument still runs
                # by hand") failed on its own output. The same fix the 2026-11-06 measurement
                # wanted — a DEFAULT acl for the owner — is applied here as `rwx`, because a
                # department's pool is SHARED WORK: the operator's own deliverable, not the
                # agent's private scratch.
                #
                # The agent's OWN scratch (the runs directory, a harness home) stays `rX`: that
                # is the agent's working state, and the operator reads it, never corrupts it.
                owner_mode = "rwx" if _under_dept_root(p, dept_roots) else "rX"
                acl.append(["setfacl", "-R", "-d", "-m", f"u:{me.pw_name}:{owner_mode}", str(p)])
                # AND THE ACCESS GRANT, AND THE MASK THAT MAKES IT MEAN SOMETHING.
                #
                # A DEFAULT acl governs NEW files only. The files the agent created before
                # that default existed — the harness's session store and its projection cache —
                # carry `mask::---`, so every named entry on them reads `#effective:---` and
                # the operator has no access at all. Measured 2026-11-12: `holon backup` denied
                # 190 reads, every one of them a body session or its projection, and the
                # harness's own state store was unreadable to the process that owns it. The
                # 2026-11-06 fix set the default and called it done; it fixed the next file and
                # not the 190 that were already there.
                #
                # The mask is a CEILING, not a grant: `m::rwx` restores what the named entries
                # already say and grants nothing new. The owning group's own bits (`group::r-x`)
                # and `other::` are untouched, so the boundary is exactly as wide as the policy
                # says it is. And it must come AFTER the agent's own recursive grant above,
                # because that grant recalculates the mask to the union of the remaining named
                # entries — which on an agent-owned directory is `r-x`, quietly reducing the
                # agent's own write on its own state store.
                acl.append(["setfacl", "-R", "-m", f"u:{me.pw_name}:{owner_mode},m::rwx", str(p)])
        else:
            # A FILE grant is never recursive and never wider than the mode
            # says: `r` stays `r` — execute is added only when the file really
            # is executable — so a single-file read inside a credential store
            # (`loo.env`) cannot pick up `x` it does not need, and `rwX` on a
            # file is `rw`, not `rwx`.
            bits = ""
            if "r" in mode:
                bits += "r"
            if "w" in mode:
                bits += "w"
            try:
                if p.stat().st_mode & 0o111:
                    bits += "x"
            except OSError:
                pass
            acl.append(["setfacl", "-m", f"u:{agent}:{bits or '-'}", str(p)])
    # ONE UNIT, AND THE ADDRESS IS READ AT START.
    #
    # Measured 2026-11-12: the unit's NAME and its ADDRESS both carried the instance id, so
    # there was no unit that said "the holon AOS" -- only a unit that said "the runner for one
    # home". A new instance (a fresh home, a rebuilt machine) got no runner until an operator
    # re-applied the isolation, and the old unit stayed ENABLED and RUNNING, serving an address
    # nothing asked for. The machine was carrying the evidence: a second runner unit
    # (`holon-runner-01m5x4np...`, disabled) and its account (uid 955) for the instance at
    # `~/holon-test-tilde`, a test home, retired but not removed.
    #
    # So the unit is `holon-runner.service` -- ONE -- and the address it serves comes from the
    # home it is pointed at, read AT START. The apply RE-POINTS that one unit instead of adding
    # a second, and it removes any other `holon-runner*.service` it finds: with one unit, any
    # other one is a leftover from an instance that is no longer this machine's AOS, and a
    # leftover that stays enabled is exactly the failure this closes.
    unit = "holon-runner.service"
    runner_addr = (iso or {}).get("runner") or f"@holon-runner-{k.auth.instance_id}"
    # The one file the sequence depends on must be the one file that cannot disappear. Measured
    # 2026-10-25 (the Chair's live run): the docs named `/tmp/holon-isolation.sh`, and `/tmp` is
    # tmpfs (gone per boot) *and* cleared by tmpfiles.d at 10 days — the script the sequence told
    # root to run was the one file guaranteed to be missing on the day it was needed, and nothing
    # re-created or checked for it. The plan is a deterministic function of instance state, so the
    # script is a cache of the plan, not a deliverable: it belongs under `$HOLON_HOME`, which
    # `holon backup` carries to the next machine, and regenerating it is one command.
    setup_script = k.home.root / "isolation" / "setup.sh"
    # When no agent user was named yet, root records the one it creates: the kernel's own config is
    # what every later step reads, and a boundary whose user exists only in a shell transcript is
    # one reboot from being forgotten.
    config_line = ("" if not proposed else
                   "echo 'write this into holon.toml, then: holon isolation apply --force'\n"
                   f"echo '[isolation]'\n"
                   f"echo 'agent_user = \"{agent}\"'\n"
                   f"echo 'runner = \"{runner_addr}\"'\n")
    root_grants = ("\n".join(root_grant_lines) + "\n") if root_grant_lines else (
        "# (no target in the plan needs root)\n")
    root = f"""#!/bin/sh
# Holon isolation: the part only root can do, once (docs/BYLAWS.md §11). Creates the agent user and the
# runner service that starts agent processes as that user for this instance's kernel (uid {me.pw_uid}).
set -eu
id -u {agent} >/dev/null 2>&1 || useradd --system --create-home --home-dir /var/lib/{agent} --shell /usr/sbin/nologin {agent}
# Record the account so the kernel user can find it without an operator's copy-paste. The activation's
# one manual step (measured 2026-10-26) was copying the `[isolation]` block into holon.toml: this
# script runs as root, that config is the kernel user's file, so `echo` was all it could do. It writes
# the name it created instead — into `$HOLON_HOME/isolation/agent-user`, chowned to the kernel user,
# and `Kernel.isolation` adopts the record when the config is silent (the config always wins, and a
# record naming no account is refused).
install -d -o {me.pw_name} -g {me.pw_name} -m 0755 {k.home.root}/isolation
# **THE AGENT MUST BE ABLE TO READ WHAT ITS OWN UNIT READS.** The unit runs AS the agent
# and reads the address from here at start. `$HOLON_HOME` is a CHAIN directory in the
# isolation plan, and a chain directory carries a DEFAULT deny for the agent -- so this
# directory, created here, inherits `u:<agent>:---`, and a NAMED entry is checked before
# `other::`, so the 755 mode buys nothing and the agent cannot walk into the directory at
# all. Measured live 2026-11-13: the install produced a unit that could not start -- 16
# restarts, "no address for <home>", every guard green -- and the fix was one line in the
# script that writes the file.
#
# `setfacl -x` removes the inherited named entry; `|| true` because the entry may already
# be gone, and the script runs with `set -e`.
setfacl -x u:{agent} {k.home.root}/isolation 2>/dev/null || true
chmod 0755 {k.home.root}/isolation
printf '%s\\n' {agent} > {k.home.root}/isolation/agent-user
chown {me.pw_name}:{me.pw_name} {k.home.root}/isolation/agent-user
chmod 600 {k.home.root}/isolation/agent-user
# THE ADDRESS THE UNIT SERVES. The unit does not carry it: it reads this file AT START, so
# re-pointing the AOS at another home is a re-apply and a restart, not a new unit. It is 644
# because the runner runs AS THE AGENT and must read it -- and it is a separate file from
# `agent-user` (600) because a chmod 600 on a file carrying a POSIX ACL rewrites that ACL's
# mask, which is the trap that made the backup read 190 files it could not read.
printf '%s\\n' '{runner_addr}' > {k.home.root}/isolation/runner-address
chown {me.pw_name}:{me.pw_name} {k.home.root}/isolation/runner-address
chmod 644 {k.home.root}/isolation/runner-address
# and the same for the file itself: an inherited named deny on a 644 file denies the agent a
# file it is told to read, which is the whole failure this guard is about
setfacl -x u:{agent} {k.home.root}/isolation/runner-address 2>/dev/null || true
chmod 644 {k.home.root}/isolation/runner-address
# A RETIRED INSTANCE'S UNIT MUST NEVER STAY ENABLED. There is one unit now; any other
# `holon-runner*.service` on this machine belongs to an instance that is no longer this
# machine's AOS, and a leftover that keeps running is serving an address nothing asks for.
# Each one is named as it is stopped, because stopping a unit is an act an operator must see.
for old in /etc/systemd/system/holon-runner*.service; do
  [ -e "$old" ] || continue
  name=$(basename "$old")
  [ "$name" = '{unit}' ] && continue
  echo "removing the runner unit of a retired instance: $name"
  systemctl disable --now "$name" 2>/dev/null || true
  rm -f "$old"
done
systemctl daemon-reload
cat > /etc/systemd/system/{unit} <<'UNIT'
[Unit]
Description=Holon runner: agent processes as {agent} for {me.pw_name}'s AOS at {k.home.root}
After=network-online.target

[Service]
User={agent}
WorkingDirectory=/var/lib/{agent}
# No PYTHONPATH pinned to the planning checkout: the 2026-10-21 rule, applied here. The unit names
# no tree, so a moved or deleted worktree does not kill every agent process with nothing in the
# journal naming the cause.
# systemd's service PATH omits per-user bin dirs, where the `holon` launcher lives. In a USER
# unit (the tick unit) %h is the kernel user's home, but this is a SYSTEM unit: %h expands to
# User='s home — the agent user's /var/lib home, where no launcher lives — so the start shell
# finds no `holon`, prints `readlink: missing operand` and systemd crash-loops the runner while
# recording a unit that looks enabled. Measured live 2026-10-26 on the Chair's activation.
# The kernel user's home is named explicitly (the `me` this plan was generated for).
Environment=PATH={me.pw_dir}/bin:{me.pw_dir}/.local/bin:/usr/local/bin:/usr/bin:/bin
# The interpreter is resolved at START TIME, like the tree. The 2026-10-21 rule was "the unit
# names no tree"; baking `sys.executable` broke it for every deployment whose interpreter lives
# INSIDE the checkout — a venv at <checkout>/.venv is the common case, and then the unit names
# <checkout> again, in the one field the rule was about. Measured 2026-11-05 on a checkout whose
# kernel ran from its own .venv: the root script carried the checkout path and moving the tree
# would have killed every agent process with nothing in the journal naming the cause.
# `command -v python3` is resolved by the unit's own PATH, which names the operator's bin dirs
# first — so an operator whose python3 is a venv gets that one, and the distribution's launcher
# (bin/holon) resolves the same way. The kernel's own interpreter is NOT assumed: the runner
# only needs a python that can import the package the resolved H names.
#
# THE ADDRESS IS READ HERE, AT START. The unit does not carry it, and it does not carry the
# instance id: the AOS it serves is the one named by the home it is pointed at. Re-pointing the
# AOS is a re-apply (which rewrites this file) and a restart -- not a second unit that runs for
# ever beside the first, serving an address nothing asks for.
Environment=HOLON_HOME={k.home.root}
ExecStart=/bin/sh -c 'A=$(cat "$HOLON_HOME/isolation/runner-address" 2>/dev/null) || A="" ; if [ -z "$A" ]; then echo "holon runner: no address for $HOLON_HOME (run holon isolation plan, then this script as root)" >&2; exit 1; fi ; H=$(dirname $(dirname $(readlink -f $(command -v holon)))) && PYTHONPATH="$H" exec python3 -m holon.execution.isolation runner --address "$A" --allow-uid {me.pw_uid}'
Restart=always
RestartSec=10
NoNewPrivileges=yes

[Install]
WantedBy=multi-user.target
UNIT
systemctl daemon-reload
systemctl enable --now {unit}
systemctl restart {unit}
# **THE GRANTS ONLY ROOT CAN SET.** The agent's launchers live among the system binaries, and
# POSIX gives the operator no authority over a file root owns -- so a grant on `/usr/bin/python3.14`
# or `/usr/bin/git` can only be set here. Measured live 2026-11-14: the plan's read-back named
# exactly these as granted by the plan and absent from the ACL, and the operator's own
# `holon isolation apply --force` could not reach them at all.
#
# The DENY half needs no root, and needs no help here: the sweep fences the OPERATOR's trees
# (the departments, the capabilities, the run directories -- where the organisation lives), and
# the system trees are already 0750 root-owned, which gives the agent nothing. The 4,628
# `/usr/bin` siblings the old plan tried to deny were 0555 and world-executable: denying them
# denied nothing, and asked for authority nobody had.
#
# Idempotent (`-m` is a set), and it belongs to the SAME script that creates the agent user, so
# the boundary's two halves arrive together or not at all.
{root_grants}"""
    # THE SECRETS GET THE LAST WORD, AND THIS PLAN IS WHY THAT HAS TO BE EXPLICIT. MEASURED LIVE
    # 2026-11-23: `community-loo` declares `.config/holon` as a scope ROOT -- it needs `loo.env`,
    # so it named the whole directory -- and a root is granted RECURSIVELY (`setfacl -R`), which
    # handed the agent read on `telegram.json`, `model.key`, `classifier*.key` and
    # every other credential beside it. `holon isolation apply` then re-applied that grant and the
    # doctor's `isolation.secrets` rule reported TEN files the agent could read -- a boundary the
    # same plan had just opened. The plan's own docstring says why a deny elsewhere is not enough:
    # "the last setfacl for that user wins", so an earlier deny is inert under a later grant.
    #
    # So the denies go at the END of the list, after every recursive grant, where they are the last
    # command to touch each path. `secrets(k)` is the kernel's own statement of what an agent must
    # never read, and no reach grant may override it -- a root that CONTAINS a secret is a root the
    # agent may write and traverse, not a licence to read the secret inside it.
    #
    # PHASE 20A: the secret scrub goes FIRST — before the chain walk re-grants
    # traverse on a credential-store directory a declared file read needs, and
    # before every legitimate target grant. `---` beneath plus `---` as default
    # removes both the stale access grant AND the stale default grant an older
    # plan laid; the secrets deny tail below still gets the last word on files.
    acl = secret_scrub + acl
    for _s in secrets(k):
        acl.append(["setfacl", "-m", f"u:{agent}:---", _s])
    # AND THE KEY DIRECTORY ITSELF, NOT ONLY THE FILES IN IT. The recursive grant above descends
    # into `keys/` and leaves it 0o770, so denying the files was not enough: `security.key_dir`
    # came straight back after `holon keys secure` had fixed it, because the next `isolation apply`
    # re-widened the directory in one pass. A deny on the directory is what makes the two
    # mechanisms agree instead of undoing each other every other run.
    _kd = Path(k.auth.chair_key_path()).expanduser().resolve().parent
    # STRIP AND SET, RATHER THAN DENY ONE NAMED ENTRY. A named `u:agent:---` leaves the ACL's MASK at
    # `rwx`, and the mode bits follow the mask -- so the directory still reads 0o770 and
    # `security.key_dir` still fails on it. That is why `holon keys secure` uses `-b -k` plus
    # `chmod 0700`, and why `isolation apply` has to do the SAME two things: two mechanisms that
    # each fix the directory in a different way will undo each other on every other run, which is
    # exactly the loop measured here (secure -> 0700, apply -> 0770, secure -> 0700).
    acl.append(["setfacl", "-b", "-k", str(_kd)])
    acl.append(["chmod", "0700", str(_kd)])
    for _f in sorted(x for x in _kd.rglob("*") if x.is_file()):
        acl.append(["setfacl", "-b", str(_f)])
        acl.append(["chmod", "0600", str(_f)])

    plan = {"agent_user": agent, "proposed": proposed, "runner": runner_addr,
            "root_script": root, "acl": acl, "runner_unit": unit,
            # PHASE 20A: the grants the secret-root guard refused, BY NAME, and
            # the credential sets `assert_plan_safe` enforces on every command.
            "refusals": secret_refusals,
            "secret_paths": {"files": sorted(str(x) for x in secret_files),
                             "dirs": sorted(str(x) for x in cred_dirs)},
            # the paths root owns, which this plan does not fence: named, so the plan says
            # its own limit instead of emitting commands it cannot run
            "root_owned_skipped": sorted(root_owned_skipped),
            # the grants only root can set: the agent's launchers among the system binaries
            "root_grants": root_grant_lines,
            # the repairs the AGENT runs, because only the owner may set an ACL
            "agent_repairs": agent_repairs, "runner_addr": runner_addr,
            "setup_script": str(setup_script),
            **{k_: [str(x) for x in v] for k_, v in (("writes", r["writes"]), ("reads", r["reads"]),
                                                     ("chains", sorted(chains)))},
            "runs": str(r["runs"])}
    assert_plan_safe(plan)
    return plan


def secrets(k) -> list[str]:
    """What an agent must never read: the Chair key and its directory's files, the databases, the config
    and the dashboard's credentials.

    A PATH THE OPERATOR DECLARED READABLE IS NOT A SECRET FROM THE AGENT. MEASURED LIVE 2026-11-23:
    this listed every file in `~/.config/holon`, so denying the list also denied `loo.env` -- and
    community-loo's own lane authenticates with `TELEGRAM_BOT_TOKEN` from that file, by design (its
    config says so: "the lane cannot ground or post without it"). The rule was simultaneously too
    broad (it fenced a department's own credential) and too narrow (it said nothing about WHOSE
    secret a file is).

    So the declaration wins. `[isolation] reads` is the operator's explicit statement that the agent
    may read a path; a file named there is a shared credential, not the Chair's. Everything else in
    the config dir stays denied -- the Chair's bot token, the provider keys, the classifier keys.
    """
    key = k.auth.chair_key_path()
    out = {key, k.home.work_db, k.home.memory_db, k.home.config_file}
    for d in {key.parent, key.parent.parent}:
        if d.is_dir():
            out |= {p for p in d.iterdir() if p.is_file()}
    # PHASE 20A: only a declared FILE exempts its path — and never a
    # credential-shaped one. A declared DIRECTORY used to exempt every secret
    # beneath it from the deny tail, which is how naming `~/.config/holon` as a
    # read root would have stripped the deny from `chair.key` itself. Directory
    # declarations still get the plan's recursive grant screened by
    # `_screen_secret_targets`; the deny list keeps naming what is inside.
    declared = []
    for x in (k.config.get("isolation", {}).get("reads") or []):
        raw = str(x).rstrip("/")
        try:
            if Path(raw).expanduser().is_dir():
                continue
        except OSError:
            pass
        if _sensitive_leaf(Path(raw).expanduser()):
            continue
        declared.append(raw)
    return sorted(str(p) for p in out if p.exists()
                  and not any(str(p) == d or str(p).startswith(d + "/") for d in declared))


def kernel_only_dirs(k) -> set[Path]:
    """The directories that ARE the secret boundary: a kernel secret's own
    directory (`secrets()`) or the credential store itself (`_cred_dirs()`).

    The plan refuses recursive grants on exactly these trees
    (`ISOLATION_REFUSED_SECRET_ROOT` — "a tree containing kernel secrets"), so a
    reach finding against one is `intentional_kernel_only`, not a fault:
    `capabilities/memory` is the live case — kernel/broker-only, deliberately
    sealed `---`, and doctor's `_capability_reach` sweep must not page on the
    seal working as designed. Everything NOT in this set keeps reporting
    unreachable paths loudly.
    """
    out = set(_cred_dirs(k))
    for s in _secret_files(k):
        out.add(s.parent)
    # `secrets()` keeps only paths that `exists()` — and a sealed `---` dir makes
    # its own contents un-stat-able, which would drop the boundary exactly when
    # it matters. The kernel's own stores are kernel-only by construction, so
    # their parents are named whether or not the stat succeeds.
    for p in (k.home.memory_db, k.home.work_db, k.home.config_file):
        try:
            out.add(Path(p).expanduser().resolve().parent)
        except OSError:
            pass
    return out


def diagnose_workdir_access(cwd: str | Path, agent_user: str | None = None) -> dict:
    """Read-only diagnostic explaining why `cwd` cannot be entered/accessed.

    Never mutates filesystem permissions (no chmod/setfacl). Returns an actionable suggestion
    identifying the exact blocking parent directory when an execute/traverse bit is missing.
    """
    p = Path(cwd)
    target = str(p)
    if not p.exists():
        return {"ok": False, "path": target, "blocker": target,
                "reason": "directory does not exist",
                "fix_cmd": f"# verify the department working root exists: {target}"}
    if not p.is_dir():
        return {"ok": False, "path": target, "blocker": target,
                "reason": "path is not a directory",
                "fix_cmd": f"# configure a directory working root instead of {target}"}
    who = agent_user or "<agent_user>"
    blocker = None
    try:
        uid = pwd.getpwnam(agent_user).pw_uid if agent_user else None
    except KeyError:
        uid = None
    for ancestor in reversed([p, *p.parents]):
        try:
            st = os.stat(ancestor)
        except PermissionError:
            blocker = str(ancestor)
            break
        except OSError:
            continue
        if uid is not None:
            ent = _acl_entry_xattr(ancestor, "system.posix_acl_access", uid)
            if ent is not None:
                bits, mask = ent
                if not ((bits & mask) & 1):
                    blocker = str(ancestor)
                    break
            elif not (st.st_mode & 0o001) and st.st_uid != uid:
                blocker = str(ancestor)
                break
    if blocker:
        return {
            "ok": False,
            "path": target,
            "blocker": blocker,
            "reason": f"agent user cannot traverse {blocker} to enter {target}",
            "fix_cmd": f"setfacl -m u:{who}:x {shlex.quote(blocker)}",
        }
    return {"ok": True, "path": target, "blocker": None, "reason": "ok", "fix_cmd": ""}


def probe(k) -> dict:
    """Ask the runner, as the agent user, who it is and what it can reach (batched single-RPC).

    Phase 1 optimization: folds `id -un`, `readable_secrets`, `unwritable`, and `unreadable` into
    one batched runner call (splitting only when a command chunk would approach Linux's 128 KB
    argv ceiling) and deduplicates path lists before probing.
    """
    import shlex
    iso = k.isolation
    r = reach(k)

    def operational(paths):
        seen: set[str] = set()
        out = []
        for p in paths:
            s = str(p)
            if ".git" in Path(s).parts or s in seen:
                continue
            seen.add(s)
            out.append(s)
        return out

    sec_paths = list(dict.fromkeys(str(p) for p in secrets(k)))
    write_paths = operational(r["writes"])
    read_paths = operational(r["reads"])

    # Build a single batched shell script with explicit section markers.
    parts = ["echo __HOLON_USER__; id -un"]
    if sec_paths:
        for i in range(0, len(sec_paths), 200):
            q = " ".join(shlex.quote(p) for p in sec_paths[i:i + 200])
            parts.append(f'echo __HOLON_SEC__; for f in {q}; do test -r "$f" && echo "$f"; done')
    if write_paths:
        for i in range(0, len(write_paths), 200):
            q = " ".join(shlex.quote(p) for p in write_paths[i:i + 200])
            parts.append(f'echo __HOLON_UNW__; for f in {q}; do test -w "$f" || echo "$f"; done')
    if read_paths:
        for i in range(0, len(read_paths), 200):
            q = " ".join(shlex.quote(p) for p in read_paths[i:i + 200])
            parts.append(f'echo __HOLON_UNR__; for f in {q}; do test -r "$f" || echo "$f"; done')
    parts.append("true")

    user = ""
    errors: list[str] = []
    readable_secrets: list[str] = []
    unwritable: list[str] = []
    unreadable: list[str] = []

    # Send in <= 100 KB command chunks; normally exactly ONE runner RPC.
    chunks: list[list[str]] = []
    cur: list[str] = []
    cur_len = 0
    for stmt in parts:
        if cur and cur_len + len(stmt) + 2 > 100_000:
            chunks.append(cur)
            cur, cur_len = [], 0
        cur.append(stmt)
        cur_len += len(stmt) + 2
    if cur:
        chunks.append(cur)

    for chunk in chunks:
        code, o, err = run(iso["runner"], "; ".join(chunk), "/", {}, 60)
        if code and err.strip():
            errors.append(err.strip())
        section = None
        for line in (o or "").splitlines():
            if line == "__HOLON_USER__":
                section = "user"
            elif line == "__HOLON_SEC__":
                section = "sec"
            elif line == "__HOLON_UNW__":
                section = "unw"
            elif line == "__HOLON_UNR__":
                section = "unr"
            elif not line:
                continue
            elif section == "user" and not user:
                user = line.strip()
            elif section == "sec":
                readable_secrets.append(line)
            elif section == "unw":
                unwritable.append(line)
            elif section == "unr":
                unreadable.append(line)

    return {
        "user": user,
        "error": "; ".join(errors),
        "readable_secrets": readable_secrets,
        "unwritable": unwritable,
        "unreadable": unreadable,
    }


def _acl_entry_xattr(path: Path, xattr: str, uid: int) -> tuple[int, int] | None:
    """`_acl_entry` against an arbitrary ACL xattr (`..._access` or `..._default`)."""
    try:
        raw = os.getxattr(path, xattr)
    except OSError:
        return None
    if len(raw) < 8 or struct.unpack("<I", raw[:4])[0] != 2:
        return None
    mask, entries = 0, []
    i = 4
    while i + 8 <= len(raw):
        tag, perm, eid = struct.unpack("<HHI", raw[i:i + 8])
        i += 8
        if tag == 0x10:      # ACL_MASK
            mask = perm
        elif tag == 0x02:    # ACL_USER
            entries.append((eid, perm))
    for eid, perm in entries:
        if eid == uid:
            return perm, perm & mask
    return None


def _acl_entry(path: Path, uid: int) -> tuple[int, int] | None:
    """The agent's named entry on a path: (granted, effective), or None when it has no entry.

    The RAW xattr, not `getfacl`'s rendering. A POSIX ACL stores a 4-byte id per entry, and an
    entry whose id the writing process could not map is stored as ACL_UNDEFINED_ID
    (4294967295): a setfacl that exits 0 can therefore write a grant that names nobody at all.
    The mask is the second half of the same trap — a named entry of `x` under a mask of 0 is
    present, correct-looking, and worth nothing.
    """
    return _acl_entry_xattr(path, "system.posix_acl_access", uid)


def _acl_is_malformed(path: Path) -> bool:
    """Does this path's ACL carry an entry whose id could not be mapped?

    A named entry with an UNDEFINED id (4294967295) invalidates the whole extended ACL: the
    kernel falls back to the mode bits, and the agent is refused before the mask even applies.
    Measured live 2026-11-07 on a harness tree under a dot-directory in the home: two such
    entries, mode 0700, and the agent could not read what the plan had granted. Such an ACL is
    also why the plan's own `setfacl` fails there ("Malformed access ACL ... Duplicate entries"),
    so re-applying never repairs it on its own.
    """
    try:
        raw = os.getxattr(path, "system.posix_acl_access")
    except OSError:
        return False
    if len(raw) < 8 or struct.unpack("<I", raw[:4])[0] != 2:
        return False
    i = 4
    while i + 8 <= len(raw):
        tag, _perm, eid = struct.unpack("<HHI", raw[i:i + 8])
        i += 8
        # ACL_USER (0x02) and ACL_GROUP (0x08). NOT ACL_GROUP_OBJ (0x04): the object entries
        # carry ACL_UNDEFINED_ID in their id field BY DESIGN, and reading them as a malformed
        # named entry would call every healthy ACL malformed.
        if tag in (0x02, 0x08) and eid == 0xFFFFFFFF:
            return True
    return False


def _unguarded(plan: dict) -> list[str]:
    """The paths the plan granted the agent and the ACL does not actually grant it.

    A setfacl that exits 0 is not proof that the grant landed, and the two ways it can fail are
    both silent: an entry whose id could not be mapped (a process in a user namespace that does
    not carry the agent's uid), and a named entry the ACL's mask reduces to nothing (measured
    live on 2026-11-06: a harness tree under a dot-directory in the home carried
    `user:<agent>:x` with a mask of 0, so the
    agent could not traverse into the harness it was supposed to run, and the plan that had
    granted it reported success). A boundary that silently grants nothing is worse than one
    that refuses to be applied, so each granted path is read back.
    """
    import pwd
    agent = plan.get("agent_user")
    if not agent:
        return []
    try:
        uid = pwd.getpwnam(agent).pw_uid
    except KeyError:
        return [f"{agent}: the agent user does not exist, so no grant could land"]
    # What each path NEEDS, not merely whether it is granted something: a chain dir whose
    # effective bits are `r-` has been granted, and cannot be walked through. Traversal is `x`,
    # a read is `r`, a write is `w`.
    need: dict[str, str] = {}
    for path in plan.get("chains") or []:
        need[str(path)] = "x"
    for path in plan.get("reads") or []:
        need[str(path)] = "r"
    for path in plan.get("writes") or []:
        need[str(path)] = "w"
    if plan.get("runs"):
        need[str(plan["runs"])] = "x"
    out = []
    for path, bits in need.items():
        p = Path(path)
        if _acl_is_malformed(p):
            out.append(f"{path}: the ACL carries an entry whose id could not be mapped — it was "
                       "written by a process that could not represent the agent's uid, and a named "
                       "entry with an undefined id invalidates the whole ACL, so the kernel falls "
                       f"back to the mode bits. Clear it first (`setfacl -b {path}`) and re-apply.")
            continue
        entry = _acl_entry(p, uid)
        if entry is None:
            # **NO NAMED ENTRY IS NOT THE SAME AS NO ACCESS.** The plan wants the agent to reach
            # a path; the ACL may grant it through `other::` instead, and for a root-owned system
            # binary that is exactly as good: `/usr/bin/python3.14` is 0755, so `other::r-x`
            # gives the agent read and execute, and no `chmod` the operator can run will take it
            # away (root owns it).
            #
            # Measured live 2026-11-14: the verification named `/usr/bin/bash`, `/usr/bin/git`,
            # `/usr/bin/mise` and `/usr/bin/python3.14` as "the grant did not land" -- because it
            # looked for a NAMED entry and the operator cannot write one on root's files. The
            # agent could read and run every one of them the whole time.
            #
            # So the question is whether the agent can REACH the path, not whether the ACL names
            # it. The named entry is what matters only where a later `chmod` could take the
            # access away -- the agent's own trees, where the harness writes 0700.
            # The mode's `other::` counts ONLY where nobody can take it away. A root-owned
            # system binary is 0755 and stays 0755, so `other::r-x` IS the grant, and the
            # operator cannot write a named entry on it anyway. But on the OPERATOR's trees the
            # mode can be revoked by the owner's next `chmod` -- the harness writes 0700, which
            # is exactly how a named entry gets masked away -- so there the named entry is the
            # promise, and its absence is the finding.
            other = _other_bits(p)
            if p.stat().st_uid == 0 and other & _bits(bits) == _bits(bits):
                continue
            out.append(f"{path}: the ACL does not name {agent} (uid {uid}) and the mode grants "
                       f"'{_text_bits(other)}' where '{bits}' is needed — the grant did not land")
        elif entry[1] & _bits(bits) != _bits(bits):
            out.append(f"{path}: the ACL names {agent} (uid {uid}) but its effective permission is "
                       f"'{_text_bits(entry[1])}' where '{bits}' is needed — the ACL's mask reduces the "
                       "grant, so it is inert")
    return out


def _other_bits(path: Path) -> int:
    """The `other::` bits of a path's mode: the access every user gets, including the agent.

    Read from the MODE, not from the ACL's `other::` entry: a POSIX ACL's `other::` entry IS the
    mode's other bits (they are the same field, and `chmod` rewrites both), so the mode is the
    honest source and it cannot drift from what the kernel enforces.
    """
    try:
        return _bits(_text_bits(os.stat(path).st_mode & 0o7))
    except OSError:
        return 0


def _bits(perm: str) -> int:
    return (4 if "r" in perm else 0) | (2 if "w" in perm else 0) | (1 if "x" in perm else 0)


def _text_bits(perm: int) -> str:
    return ("r" if perm & 4 else "-") + ("w" if perm & 2 else "-") + ("x" if perm & 1 else "-")


# ── incremental apply: skip subtrees that are already compliant ────────────────
# `setfacl -R` recalculates every file's ACL mask as it walks. On a live instance the
# department/harness trees hold THOUSANDS of session directories bodies are writing
# into right now, so a full recursive pass is a mask-reset sweep across active work —
# the same class the 190-file backup denial came from. The steady state is compliant,
# so `apply` now PROVES compliance by reading the xattrs (no subprocess, no mutation)
# and skips the recursive command entirely when every entry already carries the
# grant. Any doubt — an unreadable entry, a missing default ACL, a tree over the cap —
# falls through to the setfacl it always ran.
_ACL_WALK_CAP = 50_000


def _mode_need(mode: str, is_dir: bool) -> int:
    """The effective permission bits a `u:agent:MODE` grant must leave on an entry.

    `X` is execute-only-for-directories (and already-executable files): for compliance
    purposes a file needs `rw` under `rwX`/`rX`, a dir needs the `x` as well.
    """
    need = 0
    if "r" in mode:
        need |= 4
    if "w" in mode:
        need |= 2
    if "x" in mode or ("X" in mode and is_dir):
        need |= 1
    return need


def _tree_compliant(path: Path, uid: int, mode: str, *, check_default: bool,
                    cap: int = _ACL_WALK_CAP) -> bool:
    """Does EVERY entry under `path` already grant the agent `mode` effectively?

    Reads `system.posix_acl_access` (and `_default` on directories when the plan's
    `-d` half is being skipped) — the same raw-xattr truth `_acl_entry` verifies with,
    so "compliant" here means exactly what `_unguarded` would measure afterwards.
    Symlinks are skipped: `setfacl -R` does not traverse them either. Returns False on
    any unreadable entry, a missing named grant, an insufficient mask, or a tree past
    `cap` — the caller then runs the recursive command as before.
    """
    try:
        if not path.is_dir():
            need = _mode_need(mode, False)
            entry = _acl_entry(path, uid)
            return entry is not None and (entry[1] & need) == need
        # the top directory is an entry too: `setfacl -R` sets it, so compliance must
        need = _mode_need(mode, True)
        entry = _acl_entry(path, uid)
        if entry is None or (entry[1] & need) != need:
            return False
    except OSError:
        return False
    seen = 0
    try:
        for dirpath, dirnames, filenames in os.walk(path, followlinks=False):
            for name in list(dirnames) + filenames:
                p = Path(dirpath) / name
                if p.is_symlink():
                    continue
                seen += 1
                if seen > cap:
                    return False
                is_dir = p.is_dir()
                need = _mode_need(mode, is_dir)
                entry = _acl_entry(p, uid)
                if entry is None or (entry[1] & need) != need:
                    return False
                if check_default and is_dir:
                    dent = _acl_entry_xattr(p, "system.posix_acl_default", uid)
                    if dent is None or (dent[1] & need) != need:
                        return False
            # the directory itself carries the default-ACL half of the grant
            if check_default:
                d = Path(dirpath)
                dent = _acl_entry_xattr(d, "system.posix_acl_default", uid)
                if dent is None or (dent[1] & _mode_need(mode, True)) != _mode_need(mode, True):
                    return False
    except OSError:
        return False
    return True


def _recursive_acl_spec(cmd: list[str]):
    """`(path, agent, mode, is_default)` for a `setfacl -R … u:AGENT:MODE path` command,
    else None — the only shape the compliance skip understands. A spec carrying a
    second entry (`m::rwx`) or several paths is left alone: partial parsing is how a
    skip becomes a hole."""
    if len(cmd) < 4 or cmd[0] != "setfacl" or "-R" not in cmd[1:-2]:
        return None
    try:
        mi = cmd.index("-m")
    except ValueError:
        return None
    is_default = "-d" in cmd[:mi]
    spec = cmd[mi + 1]
    paths = cmd[mi + 2:]
    if len(paths) != 1 or "," in spec:
        return None
    m = re.match(r"^u:([^:]+):([rwxX-]+)$", spec)
    if not m:
        return None
    return Path(paths[0]), m.group(1), m.group(2), is_default


def _skip_compliant_acl(cmd: list[str]) -> bool:
    """True when `cmd` is a recursive grant the tree already satisfies — `apply` then
    skips it, which is what keeps a re-apply from mask-resetting live session trees."""
    spec = _recursive_acl_spec(cmd)
    if spec is None:
        return False
    path, agent, mode, is_default = spec
    try:
        uid = pwd.getpwnam(agent).pw_uid
    except KeyError:
        return False
    # The `-d` half governs files CREATED LATER: it is compliant when every directory's
    # default ACL already names the agent. The `-m` half governs entries that exist.
    return _tree_compliant(path, uid, mode, check_default=is_default)


def apply(plan: dict) -> list[str]:
    """Apply the ACL plan as the kernel's user; returns the commands that failed (e.g. an entry owned by
    another user), so the caller can say so. Re-running it is harmless.

    And it VERIFIES that the grant landed, because the command's exit code is not proof of it
    (see `_unguarded`).

    THE REPAIRS THE AGENT OWNS run through the runner, as the agent. Only the owner of a file
    may set its ACL, so the operator's own grant cannot repair what the agent created — and
    the harness creates its session directories 0700, which rewrites an ACL's mask and leaves
    every named entry on them `#effective:---`. Measured 2026-11-12: 190 files denied in one
    `holon backup`, every one a body session or its projection."""
    # PHASE 20A: the constitutional check runs here too — a plan dict that did
    # not come from `setup_plan` (a stale file, a hand edit, a tampered object)
    # cannot slip a credential-reaching grant past the guard.
    assert_plan_safe(plan)
    failed = []
    skipped = 0
    for cmd in plan["acl"]:
        if _skip_compliant_acl(cmd):
            skipped += 1
            continue
        p = subprocess.run(cmd, capture_output=True, text=True)
        if p.returncode:
            failed.append(f"{' '.join(cmd)}: {p.stderr.strip()}")
    if skipped:
        # A skipped command is a fact worth one line, not silence: the apply's whole job is
        # "make the boundary true", and "already true" is the answer it should be able to give.
        plan["skipped_compliant"] = skipped
    addr = plan.get("runner_addr")
    for cmd in plan.get("agent_repairs") or []:
        if not addr:
            failed.append(f"{' '.join(cmd)}: no runner address — the agent cannot run its own repair")
            continue
        res = runner_exec(" ".join(cmd), str(cmd[-1]), addr, timeout_s=900)
        if res["exit_code"]:
            failed.append(f"{' '.join(cmd)} (as the agent): {res['stderr'].strip()[:300]}")
    # THE VERIFICATION IS MARKED, because it is the only failure that means the boundary is
    # wrong. A `setfacl` that exits non-zero usually means the file is owned by the OTHER user:
    # a tree the operator owns and the agent writes into holds both, and a recursive command
    # cannot succeed for either of them alone -- the operator's pass sets what the operator
    # owns and the agent's pass (the repairs above, run THROUGH the runner as the agent) sets
    # what the agent owns. The union is the boundary. Measured live 2026-11-14: 30 of the 30
    # failures were exactly this -- `oss-growth/scripts/__pycache__`, `data/cache`, a harness
    # session file -- and the apply exited 1, so an operator reading the exit code learned
    # "the boundary is broken" when the boundary was, in fact, complete.
    #
    # So the failures are still REPORTED (a command that could not run is a fact), and the
    # verification's findings are marked so the caller can tell the two apart.
    failed.extend("UNGUARDED: " + f for f in _unguarded(plan))
    return failed


# ── OS sandbox wrapper (bubblewrap) ──────────────────────────────────────
# A driver that does not fence its own observe posture (`read_only_enforced
# = false`) still gets an OS-level boundary when the host can provide one:
# the whole filesystem read-only, a private /tmp, and only the run's own
# directories writable. For act stages the workdir stays writable but the
# altitude's denied governance paths are re-bound read-only ON TOP, so a
# harness with no sandbox of its own still cannot touch them — the
# guardrail wall stays the enforcement of record; this is the floor under it.
#
# Honest fallback is the contract: `sandbox_backend()` probes the host once
# and reports exactly what it found, and `wrap_readonly_sandbox` returns the
# command UNWRAPPED when the probe fails — a run is never told it is
# sandboxed when it is not.

_SANDBOX_PROBE: dict | None = None


def sandbox_backend() -> dict:
    """Probe once: can this host confine a process with bubblewrap?

    Returns {"backend": "bwrap"|"none", "detail": str, "bwrap": path|None}.
    The probe runs the real thing (`bwrap --ro-bind / / -- true`), because
    "binary present" is not "userns allowed": a kernel with
    `kernel.unprivileged_userns_clone=0` has bwrap on PATH and refuses every
    sandbox, and reporting the binary's existence as capability would be the
    exact silent-pretense failure this module exists to avoid.
    """
    global _SANDBOX_PROBE
    if _SANDBOX_PROBE is not None:
        return dict(_SANDBOX_PROBE)
    exe = shutil.which("bwrap")
    if not exe:
        _SANDBOX_PROBE = {"backend": "none", "detail": "bwrap is not on PATH",
                          "bwrap": None}
        return dict(_SANDBOX_PROBE)
    try:
        p = subprocess.run(
            [exe, "--ro-bind", "/", "/", "--dev", "/dev", "--proc", "/proc",
             "--tmpfs", "/tmp", "--", "true"],
            capture_output=True, text=True, timeout=15)
    except (OSError, subprocess.TimeoutExpired) as e:
        _SANDBOX_PROBE = {"backend": "none",
                          "detail": f"bwrap probe could not run: {e}", "bwrap": exe}
        return dict(_SANDBOX_PROBE)
    if p.returncode == 0:
        _SANDBOX_PROBE = {"backend": "bwrap",
                          "detail": f"{exe}: userns sandbox probe ok", "bwrap": exe}
    else:
        err = (p.stderr or "").strip().splitlines()
        _SANDBOX_PROBE = {"backend": "none",
                          "detail": (f"{exe} present but the sandbox probe failed "
                                     f"(rc={p.returncode}): {err[-1] if err else 'no stderr'}"),
                          "bwrap": exe}
    return dict(_SANDBOX_PROBE)


def wrap_readonly_sandbox(argv, workdir, *, readable_paths=None, writable_paths=(),
                          denied_paths=(), status: dict | None = None) -> tuple:
    """Wrap a rendered driver command in bubblewrap; `(cmd, status)`.

    `argv` is the driver's rendered shell command (a string) or an argv list —
    both end up as `sh -c '<cmd>'` inside the sandbox, so the driver's own
    quoting is untouched. `workdir` is the run's cwd: it exists inside the
    sandbox because `/` is bound read-only at the same path.

    Mount plan, in order (later binds stack on earlier ones):
      --ro-bind <each readable>   the world, read-only (default: `/`)
      --dev /dev --proc /proc --tmpfs /tmp   a working device/proc/tmp
      --bind   <each writable>   the run's own directories, read-write
      --ro-bind <each denied>    governance paths re-fenced OVER a writable
                                 parent — an act stage's workdir can stay
                                 writable while `guards/`, `adrs/`,
                                 `objectives/` and friends stay immutable

    Only paths that exist are bound (a bind onto a missing source fails the
    whole sandbox). When the probe says no bwrap, the command returns
    unwrapped and the status says why — callers record it on the run's log.
    """
    st = dict(status or sandbox_backend())
    if st.get("backend") != "bwrap":
        return argv, {**st, "applied": False}
    exe = st.get("bwrap") or shutil.which("bwrap") or "bwrap"
    binds: list[str] = []
    for rp in (readable_paths or ["/"]):
        rp = str(rp)
        if rp:
            binds += ["--ro-bind", rp, rp]
    binds += ["--dev", "/dev", "--proc", "/proc", "--tmpfs", "/tmp"]
    writable, seen = [], set()
    for wp in writable_paths:
        wp = str(wp)
        if wp and wp not in seen and os.path.exists(wp):
            seen.add(wp)
            writable.append(wp)
            binds += ["--bind", wp, wp]
    denied = []
    for dp in denied_paths:
        dp = str(dp)
        if dp and os.path.exists(dp):
            denied.append(dp)
            binds += ["--ro-bind", dp, dp]
    inner = (" ".join(shlex.quote(str(a)) for a in argv)
             if isinstance(argv, (list, tuple)) else str(argv))
    wrapped = " ".join([shlex.quote(exe), *binds, "--die-with-parent",
                        "--", "sh", "-c", shlex.quote(inner)])
    return wrapped, {**st, "applied": True, "writable": writable, "denied": denied}


def main(argv: list[str] | None = None) -> int:
    """`python3 -m holon.execution.isolation runner --address @NAME --allow-uid UID`: the runner, started
    by its service as the agent user. It opens no instance: it only starts processes for the kernel."""
    import argparse
    ap = argparse.ArgumentParser(prog="holon-runner")
    ap.add_argument("role", choices=["runner"])
    ap.add_argument("--address", required=True)
    ap.add_argument("--allow-uid", type=int, action="append", required=True)
    a = ap.parse_args(argv)
    print(f"holon runner on {a.address} as uid {os.getuid()}, for uids {a.allow_uid}", flush=True)
    serve_runner(a.address, set(a.allow_uid))
    return 0


if __name__ == "__main__":
    sys.exit(main())
