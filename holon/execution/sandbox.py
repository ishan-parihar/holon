"""Optional stdlib OCI container runner (`docker` / `podman`) with fail-closed hardening."""

from __future__ import annotations

import shutil
import subprocess
from pathlib import Path

SENSITIVE_ENV_KEYS = frozenset({
    "HOLON_CHAIR_KEY",
    "HOLON_CHAIR_KEY_FILE",
    "HOLON_KEY",
    "HOLON_RUN_TOKEN",
    "HOLON_MCP_KEY",
})


def build_oci_command(
    argv: list[str],
    workdir: Path | str,
    *,
    runtime: str = "docker",
    image: str = "python:3.12-slim",
    env: dict[str, str] | None = None,
) -> list[str]:
    """Construct a hardened OCI invocation (`--network=none`, `--read-only`, `--cap-drop=ALL`)."""
    if runtime not in ("docker", "podman"):
        raise ValueError(f"unsupported OCI runtime: {runtime!r}")
    if not argv:
        raise ValueError("argv must be non-empty")
    ws = str(Path(workdir).expanduser().resolve())
    cmd = [
        runtime,
        "run",
        "--rm",
        "--network=none",
        "--read-only",
        "--cap-drop=ALL",
        "--security-opt=no-new-privileges",
        "-v",
        f"{ws}:/workspace:rw",
        "-w",
        "/workspace",
    ]
    for k, v in sorted((env or {}).items()):
        if k in SENSITIVE_ENV_KEYS or "CHAIR" in k.upper() or not isinstance(v, str):
            continue
        cmd.extend(["-e", f"{k}={v}"])
    cmd.append(image)
    cmd.extend(argv)
    return cmd


def run_isolated(
    argv: list[str],
    workdir: Path | str,
    *,
    runtime: str = "docker",
    image: str = "python:3.12-slim",
    env: dict[str, str] | None = None,
    timeout_s: int = 300,
) -> tuple[int, str, str]:
    """Run `argv` inside an OCI container when available; raise FileNotFoundError if runtime missing."""
    if shutil.which(runtime) is None:
        raise FileNotFoundError(f"OCI runtime {runtime!r} not found on PATH")
    cmd = build_oci_command(argv, workdir, runtime=runtime, image=image, env=env)
    proc = subprocess.run(cmd, capture_output=True, text=True, timeout=timeout_s)
    return proc.returncode, proc.stdout, proc.stderr
