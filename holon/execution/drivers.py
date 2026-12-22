"""Drivers: how a harness is invoked. One TOML file per harness; the kernel knows none by name.

    name      = "my-harness"
    command   = "my-agent --prompt {prompt} --json"   # placeholders are shell-quoted
    cwd       = "{workdir}"            # default
    timeout_s = 1800
    result    = "file"                 # "file": agent writes {result_path}; "stdout-json": last JSON object on stdout
    read_only = "--plan-only"   # substituted as {read_only} for observe-posture stages, else ""
    act_args  = "--yes"         # substituted as {act_args} for the execute stage (act posture), else ""
    stages    = ["plan", "execute"]    # optional restriction (default: every stage)
    usage_line = 'in=(?P<tokens_in>[0-9]+) out=(?P<tokens_out>[0-9]+)'   # optional: a line the harness
                                 # writes per model call; their sum is the run's usage, even when the
                                 # harness is stopped before it prints a summary
    read_only_enforced = false   # true if the harness itself denies writes on observe stages (an
                                 # observe alias/profile); the kernel's workdir guard still runs unless
                                 # the instance sets [planner] trust_harness_read_only = true
    sandbox_backend = ""         # optional OS sandbox: "bwrap" wraps every run in bubblewrap —
                                 # observe stages get a read-only world + private /tmp + the run
                                 # dir writable; act stages keep workdir writable but re-bind the
                                 # altitude's denied governance paths read-only. Empty/"none"
                                 # opts out; an unavailable bwrap falls back honestly (the run's
                                 # log records the probe, the guardrail wall still enforces).
    reads    = ["/path/its/harness/needs"]  # optional trees the harness itself must read and no
                                 driver [env] names: its bundle, its posture configs. The kernel
                                 grants them as reads (they are data, like [isolation] reads,
                                 declared by the thing that needs them), so a hand-set grant from
                                 an installer is not undone by the next `isolation apply`'s
                                 deny sweep.
    [env]                              # optional extra environment
    FOO = "bar"

Placeholders: {brief_dir} {brief_md} {context_md} {identity_md} {result_path} {workdir} {run_id}
{task_id} {stage} {role} {posture} (observe | act) {employee_id} {employee_slug} {read_only}
{prompt} (= the BRIEF.md text) {identity} (= the identity card) {briefing} (= identity card + BRIEF.md,
for harnesses that take one message) {spawn} (= a one-line spawn message pointing at BRIEF.md)
{act_args}
{holon} (= kernel command) {scope} (= the department's scope name: its slug if holon.toml has a
[scope.dept.<slug>] section, else "org"; adapters that sandbox build one sandbox per scope). `duty` is accepted as an alias of `stage`.
Search order: $HOLON_HOME/config/drivers/*.toml, then the examples shipped with the kernel.
"""

from __future__ import annotations

import json
import os
import pwd
import re
import shlex
import signal
import subprocess
import time
import tomllib
from dataclasses import dataclass, field
from importlib import resources
from pathlib import Path

from holon.core import vocab
from holon.core.paths import Home
from holon.execution.briefs import kernel_env

LEGACY_STAGE = {"review": "approve"}


class DriverError(RuntimeError):
    pass


@dataclass
class Driver:
    name: str
    command: str
    cwd: str = "{workdir}"
    timeout_s: int = 3600
    result: str = "file"
    read_only: str = ""
    act_args: str = ""
    read_only_enforced: bool = False   # the harness itself denies writes on observe stages
    sandbox_backend: str = ""          # "bwrap" opts the driver into the OS sandbox wrapper
    scope_fingerprint: str = ""        # set by an installer that built sandboxes from [scope]; doctor compares
    usage_line: str = ""               # regex with tokens_in/tokens_out groups, matched on stdout and stderr;
                                        # when it matches, it is the run's usage (else the JSON summary's)
    build_cmd: str = ""                 # a cheap command naming the harness build (a version report);
                                        # run once per driver per tick and cached, it is the build fallback (H10)
    journal_ledger: bool = False        # the log embeds the body's own session journal as
                                        # `<n>\t- <date> [tag]` ledger lines — quoted prose the
                                        # failure classifier must not let decide a class
    tokens_cumulative: bool = False      # `usage`/tokens are SESSION-cumulative, not per-run:
                                        # efficiency comparisons must not sum them as run cost
    memory_isolated: bool = True        # false when the harness shares one cross-run memory store
    instruction_file: str = ""          # optional harness instruction filename (e.g. AGENTS.md)
    binary: str = ""                    # optional executable name hint for harness probe
    dormant: bool = False               # true when adapter is shipped but not active on host
    boardroom_capable: bool = False     # true when harness supports executive boardroom sessions
    version_args: list[str] = field(default_factory=list)  # optional CLI args to query version
    stages: list[str] = field(default_factory=lambda: list(vocab.STAGES))
    reads: list[str] = field(default_factory=list)   # trees the harness must read (its bundle, its configs)
    env: dict[str, str] = field(default_factory=dict)
    # `[interactive]` (Sprint 6): the `holon enter <driver>` launch spec —
    # {command, brief_mode, env}. Carried, not interpreted, by the run path;
    # `holon.execution.session` is its only reader.
    interactive: dict = field(default_factory=dict)
    source: str = ""

    @classmethod
    def from_toml(cls, text: str, source: str) -> "Driver":
        data = tomllib.loads(text)
        unknown = set(data) - {"name", "command", "cwd", "timeout_s", "result", "read_only", "act_args",
                               "read_only_enforced", "sandbox_backend", "stages", "duties", "env", "scope_fingerprint", "usage_line",
                               "build_cmd", "reads", "journal_ledger", "tokens_cumulative", "memory_isolated",
                               "instruction_file", "binary", "dormant", "boardroom_capable", "version_args",
                               "interactive"}
        if "duties" in data:  # pre-graph drivers named four duties; observe-capable ones serve every observe stage
            stages = {LEGACY_STAGE.get(d, d) for d in data.pop("duties")}
            data["stages"] = sorted(stages | ({"research", "shape", "retro"} if "plan" in stages else set()))
        bad = set(data.get("stages", [])) - set(vocab.STAGES)
        if bad:
            raise DriverError(f"{source}: unknown stages {sorted(bad)}")
        reads = data.get("reads") or []
        if not isinstance(reads, list) or any(not isinstance(r, str) or not r.startswith("/") for r in reads):
            raise DriverError(f"{source}: reads must be a list of absolute paths")
        data["reads"] = reads
        if unknown:
            raise DriverError(f"{source}: unknown keys {sorted(unknown)}")
        if not data.get("name") or not data.get("command"):
            raise DriverError(f"{source}: 'name' and 'command' are required")
        if data.get("result", "file") not in ("file", "stdout-json"):
            raise DriverError(f"{source}: result must be 'file' or 'stdout-json'")
        inter = data.get("interactive") or {}
        if not isinstance(inter, dict):
            raise DriverError(f"{source}: [interactive] must be a table")
        if inter and not str(inter.get("command") or "").strip():
            raise DriverError(f"{source}: [interactive] needs a 'command'")
        try:
            groups = set(re.compile(data.get("usage_line", "")).groupindex)
        except re.error as e:
            raise DriverError(f"{source}: usage_line: {e}") from None
        if data.get("usage_line"):
            # A driver may report the in/out split, ONE cumulative total, or both.
            # `tokens_total` alone is the honest shape for a harness that prints a
            # single figure ("tokens used\n228,704"): faking a split would lie.
            has_split = {"tokens_in", "tokens_out"} <= groups
            if not has_split and "tokens_total" not in groups:
                raise DriverError(
                    f"{source}: usage_line needs (?P<tokens_in>…)+( ?P<tokens_out>…) "
                    "or a (?P<tokens_total>…) group")
        return cls(**data, source=source)


def available(home: Home) -> dict[str, Driver]:
    found: dict[str, Driver] = {}
    builtin = resources.files("holon.execution").joinpath("drivers")
    for f in sorted(p for p in builtin.iterdir() if p.name.endswith(".toml")):
        d = Driver.from_toml(f.read_text(), f"builtin:{f.name}")
        found[d.name] = d
    if home.drivers_dir.exists():
        for f in sorted(home.drivers_dir.glob("*.toml")):
            d = Driver.from_toml(f.read_text(), str(f))
            found[d.name] = d  # instance drivers override examples
    # OPEN-2: a plugin may declare a `driver` hook; its TOML is read by THIS loader (the only
    # reader of the driver layout), so a packaged harness is a real driver rather than a dead
    # manifest. A plugin driver overrides an instance one of the same name only if it loads; an
    # unreadable plugin hook is reported by `plugin check` / doctor `plugin.load`, never silently
    # dropped here -- a loader that cannot read a payload says so elsewhere, it does not vanish it.
    from holon.core import plugin_hooks as plugins
    for h in plugins.hooks(home, "driver"):
        if h["error"] or h["path"] is None:
            continue
        try:
            d = Driver.from_toml(h["path"].read_text(), str(h["path"]))
        except DriverError:
            continue   # `plugin check` names the broken manifest; the driver surface stays loadable
        found[d.name] = d
    return found


def get(home: Home, name: str) -> Driver:
    drivers = available(home)
    if name not in drivers:
        raise DriverError(f"no driver '{name}' (have: {', '.join(sorted(drivers)) or 'none'})")
    return drivers[name]


def spawn_message(brief: dict) -> str:
    return (f"You are {brief.get('employee_name') or 'a Holon employee'} ({brief.get('employee_id') or 'unaffiliated'}). "
            f"Load the holon-employee skill, then do the {brief['stage']} stage described in {brief['brief_md']}.")


_PLAIN_TOKEN = re.compile(r"[A-Za-z0-9_][A-Za-z0-9_.-]*")


def deadline_for(driver: "Driver", stage: str) -> float:
    """How long this harness may take on this stage: THE DRIVER'S OWN BUDGET.

    It used to be `min(driver.timeout_s, LEASE_S[stage])`, on the reasoning that "the lease
    sweep recovers the work while the harness is still running". **That reasoning was wrong.**
    The lease is RENEWED by the driver's own heartbeat for as long as the harness is alive —
    `work.heartbeat` writes `lease_until = now + LEASE_S[kind]` on every tick — so the sweep
    CANNOT fire while the harness is running. The lease is the reclaim backstop for a dispatcher
    that has died; the harness's budget is a different thing entirely, and the two were being
    confused for one number.

    So taking the min did exactly one thing: it capped every harness at the SHORTEST stage
    lease. Measured live 2026-11-12 on this machine: the model gateway answers a one-word
    prompt in **88 seconds**, so a research turn that calls it several times needs far more
    than the 1800 seconds a `research` lease allows — and the run was killed at exactly 1800,
    with empty stdout, recorded `no_output`. The harness had declared 3600. The stage lease
    overrode it.

    The driver declares how long a turn may take, and the kernel honours it. The stage lease
    stays what it was always for: how long the kernel waits before it reclaims a work item
    whose dispatcher has died.

    `stage` is kept in the signature because it is the stage's own budget question, and the
    answer is now the same for every stage: the driver's.
    """
    return float(driver.timeout_s)


def render(driver: Driver, brief: dict) -> tuple[str, str]:
    stage = brief["stage"]
    values = {
        "brief_dir": str(Path(brief["brief_md"]).parent), "brief_md": brief["brief_md"],
        "context_md": brief["context_md"], "identity_md": brief.get("identity_md") or "",
        "result_path": brief["result_path"], "workdir": brief["workdir"], "run_id": brief["run_id"],
        "task_id": brief["task_id"], "stage": stage, "duty": stage, "role": vocab.STAGE_ROLE[stage],
        "posture": vocab.POSTURE[stage], "employee_id": brief.get("employee_id") or "",
        "employee_slug": brief.get("employee_slug") or "", "holon": brief["holon"],
        "prompt": Path(brief["brief_md"]).read_text(), "spawn": spawn_message(brief),
        "scope": (brief.get("scope") or {}).get("name") or "org",
    }
    values["identity"] = Path(brief["identity_md"]).read_text() if brief.get("identity_md") else ""
    values["briefing"] = (values["identity"] + "\n\n---\n\n" if values["identity"] else "") + values["prompt"]
    # OS-11: employee_slug and scope ride unquoted inside larger tokens (alias names), so they must be plain
    for k in ("employee_slug", "scope"):
        if values[k] and not _PLAIN_TOKEN.fullmatch(values[k]):
            raise DriverError(f"driver {driver.name}: {k} {values[k]!r} is not a plain token")
    quoted = {k: shlex.quote(v) for k, v in values.items()}
    quoted["holon"] = values["holon"]  # already a shell-ready command
    for k in ("stage", "duty", "role", "posture", "employee_slug", "scope"):
        quoted[k] = values[k]  # identifiers: safe, and used inside larger tokens (e.g. alias names)
    # The posture fragments take the SAME placeholders as the command, shell-quoted
    # the same way: `--add-dir {brief_dir}` in act_args must resolve to THIS run's
    # directory, not sit literal in the rendered command (measured need 2026-12-22:
    # a sandboxed harness whose writable set is its own flag surface could not be
    # told the run dir per-run any other way).
    posture_vals = {k: v for k, v in quoted.items()}
    try:
        quoted["read_only"] = (driver.read_only.format(**posture_vals)
                               if vocab.POSTURE[stage] == "observe" else "")
        quoted["act_args"] = (driver.act_args.format(**posture_vals)
                              if vocab.POSTURE[stage] == "act" else "")
    except (KeyError, IndexError, ValueError) as e:
        raise DriverError(f"driver {driver.name}: bad placeholder in posture args: {e}") from None
    try:
        cmd = driver.command.format(**quoted)
        cwd = driver.cwd.format(**values)
    except KeyError as e:
        raise DriverError(f"driver {driver.name}: unknown placeholder {e}") from None
    return cmd, cwd


def agent_home(isolation: dict | None) -> str | None:
    """The agent user's own home for an isolated run's HOME, or None.

    `kernel_env` hands every run `os.environ["HOME"]` — the OPERATOR's. For a body the
    runner spawns as the agent user that is wrong twice over. Measured live 2026-12-22:
    a harness whose startup probes the service manager resolves `~/.config/systemd/user`
    under the operator's home, takes EACCES on the private config tree (an lstat that is
    not FileNotFoundError), and reports `service_manager_unavailable` — every run that
    found no live gateway to attach to died in ~3 s. The same leak hands the agent the
    operator's dotfile reach, which is the credential boundary isolation exists to hold.
    The agent account is provisioned with `--create-home`, so its pw_dir exists; a driver
    may still override HOME in its own [env], which is applied after this."""
    name = (isolation or {}).get("agent_user")
    if not name:
        return None
    try:
        return pwd.getpwnam(name).pw_dir
    except (KeyError, OSError):
        return None


def run_env(home: Home, brief: dict, token: str | None, broker: str | None = None) -> dict[str, str]:
    """The environment every push-mode run gets (docs/CONTRACT.md §1 lists it; `holon lint` checks that).
    Driver [env] values are formatted with the run's placeholders, so a driver can declare per-run
    paths like {run_memory} (the harness's own working-memory dir under the instance's adapter home).
    Unknown placeholders are an error, as in command rendering."""
    stage = brief["stage"]
    env = {**kernel_env(home), "HOLON_RUN_ID": brief["run_id"], "HOLON_TASK_ID": brief["task_id"],
           "HOLON_STAGE": stage, "HOLON_ROLE": vocab.STAGE_ROLE[stage], "HOLON_POSTURE": vocab.POSTURE[stage],
           "HOLON_EMPLOYEE_ID": brief.get("employee_id") or "",
           "HOLON_RUN_DIR": str(Path(brief["brief_md"]).parent),
           "HOLON_BRIEF_DIR": str(Path(brief["brief_md"]).parent),
           "HOLON_RESULT_PATH": brief["result_path"],
           "HOLON_WORKER": "1"}
    # The causal id, end to end: work -> task -> run -> this process's environment. A body, its
    # broker calls and the runtime log lines it causes all name the same trace (0046).
    if brief.get("trace_id"):
        env["HOLON_TRACE_ID"] = brief["trace_id"]
    if token:
        env["HOLON_RUN_TOKEN"] = token
    # The shard this run's rows live on. Without it every `holon` call the body makes —
    # broker-forwarded or in-process MCP — resolves HOLON_RUN_TOKEN against the holding
    # DB and is refused `run token is unknown or its run has ended` (measured live
    # 2026-12-22 on a venture approve run, which then had no writable result.json to
    # fall back to). `holding`/`legacy`/absent means the default DB: no variable.
    shard = brief.get("shard")
    if shard and ":" in str(shard):
        env["HOLON_SCOPE"] = str(shard)
    if broker:  # isolation: the agent's `holon` talks to the broker, not to the databases
        env["HOLON_BROKER"] = broker
    env.update(brief.get("secrets") or {})   # G8: the department's key files, resolved at claim
    return env


def driver_env(driver: "Driver", brief: dict) -> dict[str, str]:
    """The driver's own [env], with every value formatted against the run's values (KB-8): a
    value may name {run_memory} — the run dir's own memory/ — so a push-mode harness's working
    memory is one bank per run, inside the run's files, never one shared bank. Unknown
    placeholders are an error, as in command rendering."""
    if not driver.env:
        return {}
    run_dir = Path(brief["brief_md"]).parent
    values = {
        "run_id": brief["run_id"], "task_id": brief["task_id"], "stage": brief["stage"],
        "employee_id": brief.get("employee_id") or "",
        "run_memory": str(run_dir / "memory"),
    }
    try:
        return {k: v.format(**values) for k, v in driver.env.items()}
    except KeyError as e:
        raise DriverError(f"driver {driver.name}: unknown [env] placeholder {e}") from None


def prepare_run_dir(run_dir: Path, driver: "Driver") -> None:
    """The directories a driver's own environment names, created before the harness starts.

    Measured live 2026-10-30 on the Chair's instance, the incident the digest called "runs keep
    failing": a driver may declare `OPERANT_MEMORY_DIR = "{run_memory}"`, and the kernel resolves
    it to `<run_dir>/memory` — and nothing created it. No run directory on the instance carried a
    memory dir at all. The harness, handed a path that does not exist, falls back SILENTLY to its
    shared per-install store, so every run on the instance shared ONE memory bank: colleagues'
    working contexts mutually readable, and (measured by reproducing the run's real command
    through the runner) the shared bank's FTS index rebuild hangs the harness, so the stage reads
    as a run that keeps failing rather than a body that cannot start.

    The formatting guard (`test_the_kernel_formats_the_per_run_memory_placeholder`) passes
    throughout that: it checks the resolved value is right, which it was. Only the directory was
    missing. So this walks the driver's resolved [env] and creates any value that names a path
    under the run's own directory — a value that names a path ANYWHERE else is not ours to
    create, and is left for the harness to fail on honestly.
    """
    brief_dir = Path(run_dir)
    for key, value in (driver.env or {}).items():
        values = {"run_id": brief_dir.name, "task_id": "", "stage": "",
                  "employee_id": "", "run_memory": str(brief_dir / "memory")}
        try:
            resolved = value.format(**values)
        except (KeyError, IndexError):
            continue  # not a placeholder we know: the spawn formats it and reports a bad one
        if resolved == value or not resolved.startswith("/") or "{" in resolved:
            continue  # not a path, or a template this helper cannot resolve without the brief
        path = Path(resolved)
        # only under the run's own directory: creating elsewhere is not the kernel's to do
        if path != brief_dir and brief_dir not in path.parents:
            continue
        if not path.exists():
            path.mkdir(parents=True, exist_ok=True)


def _denied_overlay_paths(roots: list, altitude: str | None) -> list[str]:
    """Concrete paths under `roots` the altitude's denied globs cover, for OS-level
    `--ro-bind` overlays on an act stage. Only LITERAL prefixes become binds —
    `**/objectives/**` yields `<root>/objectives`, `external_actions.contract.toml`
    yields the file itself — while glob-file patterns (`signing_key*`, `checks.toml`)
    cannot name one path and stay with the guardrail wall, which is the enforcement
    of record anyway. A `**/` glob is checked at the root and one level down, which
    covers a scope root's own subtree without a full walk."""
    from holon.execution import policy as run_policy
    prefixes = []
    for g in run_policy.denied_write_globs(altitude):
        rel = g[3:] if g.startswith("**/") else g
        nested = g != rel
        segs = []
        for seg in rel.split("/"):
            if any(c in seg for c in "*?["):
                break
            segs.append(seg)
        if segs:
            prefixes.append(("/".join(segs), nested))
    out = []
    for root in roots:
        root = Path(root)
        for rel, nested in prefixes:
            cand = root / rel
            if cand.exists():
                out.append(str(cand))
            if nested and root.is_dir():
                try:
                    for child in root.iterdir():
                        c2 = child / rel
                        if child.is_dir() and c2.exists():
                            out.append(str(c2))
                except OSError:
                    pass
    return list(dict.fromkeys(out))


def sandbox_wrap(driver: "Driver", cmd: str, cwd: str, brief: dict, *,
                 altitude: str | None = None) -> tuple[str, dict]:
    """The driver's `sandbox_backend` decision, applied to a rendered command.

    Returns `(command, status)`; `status["applied"]` is the honest answer — False
    means the command runs exactly as rendered (no backend opted in, unknown
    backend, or bwrap unusable on this host), and `status["detail"]` says which.
    Callers put the status on the run's log so a sandbox that silently did not
    happen cannot be mistaken for one that did.

    Posture decides the writable set: an observe stage gets the run's own
    directory (its result has to land somewhere) plus HOME — the harness's own
    state dirs live there and the process's real uid still fences them — while
    act stages add the workdir and the scope's roots, with the denied governance
    paths re-bound read-only over them."""
    backend = (driver.sandbox_backend or "").strip().lower()
    if backend in ("", "none", "off", "false"):
        return cmd, {"backend": "none", "applied": False,
                     "detail": "driver does not opt in (sandbox_backend unset)"}
    if backend != "bwrap":
        return cmd, {"backend": backend, "applied": False,
                     "detail": f"unknown sandbox_backend {driver.sandbox_backend!r}"}
    from holon.execution import policy as run_policy
    st = run_policy.sandbox_backend()
    if st.get("backend") != "bwrap":
        return cmd, {**st, "applied": False}
    run_dir = str(Path(brief["brief_md"]).parent)
    writable = [run_dir, os.environ.get("HOME") or ""]
    denied: list[str] = []
    if vocab.POSTURE[brief["stage"]] == "act":
        scope = brief.get("scope") or {}
        writable += [str(brief.get("workdir") or cwd)] + [str(r) for r in scope.get("roots") or []]
        denied = _denied_overlay_paths(
            [str(brief.get("workdir") or cwd)] + [str(r) for r in scope.get("roots") or []],
            altitude)
    return run_policy.wrap_readonly_sandbox(cmd, cwd, writable_paths=writable,
                                            denied_paths=denied, status=st)


def run(home: Home, driver: Driver, brief: dict, token: str | None = None, alive=None,
        alive_every_s: float = 15.0, isolation: dict | None = None,
        altitude: str | None = None) -> dict:
    """Invoke the harness and return {'exit_code', 'envelope' | None, 'log_path', 'stdout_tail'}.
    `alive()` is called every `alive_every_s` while the harness process runs (the kernel renews the
    run's lease with it), so a lease expires only when the dispatcher itself has died. When it returns
    False (the agent already handed in its result, or the run was reclaimed) the harness is stopped:
    whatever it does after that cannot change the outcome and only holds the department's slot.
    `isolation` ({"runner", "broker"}): the harness starts through the runner, as the agent user, with only
    the run's environment (never the kernel's), and reaches the organization through the broker."""
    if brief["stage"] not in driver.stages:
        raise DriverError(f"driver {driver.name} does not serve the '{brief['stage']}' stage")
    # The per-run directories the driver's own environment names, BEFORE the harness looks for
    # them: a placeholder that resolves to a path that does not exist is a silent fallback to a
    # shared store (measured 2026-10-30: one shared memory bank for every run on the instance).
    prepare_run_dir(Path(brief["brief_md"]).parent, driver)
    cmd, cwd = render(driver, brief)
    if not Path(cwd).is_dir():
        cwd = str(Path(brief["brief_md"]).parent)
    cmd, sandbox_status = sandbox_wrap(driver, cmd, cwd, brief, altitude=altitude)
    log_path = Path(brief["brief_md"]).parent / "driver.log"
    # A harness that buffers its stdout when the pipe is not a terminal loses everything it had
    # written when it is killed before a flush — which is exactly the output a stall must leave.
    # Set on both paths: the child sees it whether the kernel spawns it or the runner does.
    started = time.monotonic()
    if isolation:
        from holon.execution import agent_io as iso
        base = run_env(home, brief, token, isolation["broker"])
        ahome = agent_home(isolation)
        if ahome:
            base["HOME"] = ahome
        env = {**base, **driver_env(driver, brief), "PYTHONUNBUFFERED": "1"}
        exit_code, stdout, stderr = iso.run(isolation["runner"], cmd, cwd, env,
                                            deadline_for(driver, brief["stage"]), alive, alive_every_s)
    else:
        clean = {k: v for k, v in os.environ.items() if k not in ("HOLON_CHAIR_KEY", "HOLON_KEY")}
        env = {**clean, **run_env(home, brief, token), **driver_env(driver, brief), "PYTHONUNBUFFERED": "1"}
        exit_code, stdout, stderr = execute(cmd, cwd, env,
                                            deadline_for(driver, brief["stage"]), alive, alive_every_s)
    out = collect_output(driver, result_path=brief["result_path"], log_path=log_path,
                         cmd=cmd, cwd=cwd, exit_code=exit_code, stdout=stdout, stderr=stderr,
                         started=started)
    # The sandbox decision is part of the run's record: `applied: false` with the
    # probe's detail is how a reader tells "no OS sandbox on this host" from
    # "the sandbox silently did nothing".
    try:
        log_path.write_text(log_path.read_text() +
                            f"\n[sandbox] backend={sandbox_status.get('backend')} "
                            f"applied={sandbox_status.get('applied')} "
                            f"{sandbox_status.get('detail') or ''}\n")
    except OSError:
        pass
    return out


def collect_output(driver: Driver, *, result_path: str, log_path: Path, cmd: str, cwd: str,
                   exit_code: int, stdout: str, stderr: str, started: float) -> dict:
    """Everything `run` does AFTER the body exits: the driver.log record, the envelope
    resolution (result.json first, then the harness's own stdout fallbacks) and the usage
    extraction. Shared with the supervisor's pool path (`run_prepared`), which spawns the
    same prepared command but through the isolation runner — without this the pool's runs
    left `runs.tokens_*` NULL forever (measured live 2026-12-09: every post-cutover pool run,
    including ones whose `--trace` stderr held 23 `token_usage` lines) and a body that
    answered only on stdout was a contract breach the detached path would have recovered."""
    log_path.write_text(f"$ {cmd}\n[cwd] {cwd}\n[exit] {exit_code}\n--- stdout ---\n{stdout}\n--- stderr ---\n{stderr}\n")
    envelope = None
    outer = extract_last_json(stdout) if driver.result == "stdout-json" else None
    # A RESULT THE KERNEL CANNOT READ IS THE WHOLE FAILURE, AND IT USED TO BE INVISIBLE. Measured
    # live 2026-11-23: 520 of 538 `result.json` files (97%) were written by the agent user with mode
    # 640 and no ACL for the operator, so `read_agent_file` raised EACCES, this `except` swallowed
    # it, and the run fell through to "no envelope" -- a contract breach for a submission the agent
    # made CORRECTLY. Every one of the ~9 incidents a day and the 93 open "runs keep failing" rows
    # came from here. The fallbacks below still run (a stdout envelope is better than nothing), but
    # the log must say WHY the primary path failed, or the next reader re-derives this from scratch.
    envelope = None
    try:
        from holon.execution.agent_io import read_agent_file
        # settle_s: the agent may still be writing. Measured live 2026-11-23, a result.json
        # written at 03:03:20 was read at 03:03:21, parsed as invalid JSON, and the run was
        # recorded failed for a submission the agent had made correctly.
        text = read_agent_file(result_path, settle_s=2.0)
        envelope = json.loads(text) if text is not None else None
    except (ValueError, OSError, RuntimeError) as e:
        # Name the cause in the log: a permission refusal and an absent file are different repairs.
        try:
            log_path.write_text(log_path.read_text()
                                + f"\n[result unreadable] {type(e).__name__}: {e}\n")
        except OSError:
            pass
        envelope = None
    # Where the envelope came from, recorded on the run's log so a reader can tell a
    # harness that submitted from one the kernel recovered. `result.json` is the body's
    # own hand-in and always wins; the stdout paths are fallbacks, in this order:
    #   "final message"  the body ended with the JSON object and wrote no result.json —
    #                    the path the brief names ("end your final message with that
    #                    JSON object") and the shape both real harnesses end in when
    #                    they do not stop (measured 2026-10-20: one ran 36 tool calls with
    #                    0 submits, the other 66 tool calls and 40 iterations with 0 —
    #                    both cut holding a well-formed result, and both discarded it).
    #   "stdout-json"    a bare JSON summary with no reply field inside it.
    # A body that printed no JSON at all stays a contract breach: nothing here
    # manufactures an envelope, and the log records which path each run took.
    source = "result.json" if envelope is not None else None
    if envelope is None and outer is not None:
        envelope = outer
        reply = next((outer[k] for k in ("result", "text") if isinstance(outer.get(k), str)), None)
        if reply is not None:
            # harnesses that wrap the model reply in {"result": "..."} or {"text": "..."}
            envelope, source = extract_last_json(reply) or envelope, "final message"
        else:
            source = "stdout-json"
    elif envelope is None and driver.result == "stdout-json" and extract_last_json(stdout) is not None:
        envelope, source = extract_last_json(stdout), "final message"
    if source and source != "result.json":
        log_path.write_text(log_path.read_text() + f"\n[envelope from] {source}\n")

    usage, calls = usage_of(outer), usage_from_lines(
        driver.usage_line, stdout + "\n" + stderr,
        cumulative=bool(getattr(driver, "tokens_cumulative", False)))
    if calls:  # every call, counted the harness's way (some count cached input inside input, some apart)
        usage = {**calls, "cost": (usage or {}).get("cost")}
    # The kernel's own wall clock is the one measurement EVERY driver produces: a harness
    # that never reports usage still leaves a real duration on the run row.
    usage = {**(usage or {}), "duration_s": round(time.monotonic() - started, 3)}
    return {"exit_code": exit_code, "envelope": envelope, "log_path": str(log_path), "stdout_tail": stdout[-4000:],
            "stderr_tail": stderr[-2000:], "usage": usage, "envelope_source": source or "none"}


def execute(cmd: str, cwd: str, env: dict, timeout_s: float, alive=None, alive_every_s: float = 15.0
            ) -> tuple[int, str, str]:
    """Run a shell command in its own process group as this user; (exit code, stdout, stderr).

    `timeout_s` is the hard wall-clock bound. Two ways out, and they are different: a harness that
    finished its work and was told to stop goes quietly, while one that ran out of budget is killed
    with the reason recorded on stderr so the kernel can tell "the body stopped early" from "the
    body died" — the difference decides whether its remaining output is worth salvaging.

    `PYTHONUNBUFFERED` is set for the child (by `run`, above): a Python harness buffers its stdout
    when the pipe is not a terminal, so a harness killed before it flushed loses everything it had
    reasoned, which is exactly the output a stall needs to leave behind."""
    proc = subprocess.Popen(cmd, shell=True, cwd=cwd, env=env, stdout=subprocess.PIPE, stderr=subprocess.PIPE,
                            text=True, start_new_session=True)
    deadline = time.monotonic() + timeout_s
    while True:
        try:
            stdout, stderr = proc.communicate(timeout=max(0.1, min(alive_every_s, deadline - time.monotonic())))
            exit_code = proc.returncode
            break
        except subprocess.TimeoutExpired:
            if time.monotonic() >= deadline:
                os.killpg(proc.pid, signal.SIGKILL)  # the shell and the harness it started
                stdout, partial = proc.communicate()
                exit_code = 124
                # APPEND, DO NOT OVERWRITE. The kill discards the harness's own last words, and
                # those are exactly what the `deadline` and `no_output` classes need to tell a
                # hung harness from a silent one. `stderr = "driver timed out"` erased them, so
                # the two classes the timeout exists to distinguish were indistinguishable after
                # the fact — the record said "timed out" and nothing about what it was doing.
                stderr = (partial or "") + f"\ndriver timed out after {timeout_s}s"
                break
            if alive and alive() is False:
                os.killpg(proc.pid, signal.SIGTERM)
                try:
                    stdout, stderr = proc.communicate(timeout=10)
                except subprocess.TimeoutExpired:
                    os.killpg(proc.pid, signal.SIGKILL)
                    stdout, stderr = proc.communicate()
                exit_code, stderr = 0, (stderr or "") + "\n[stopped: the run's result was already in]"
                break
    return exit_code, stdout, stderr


def usage_of(outer: dict | None) -> dict | None:
    """Tokens and cost from a harness's JSON summary ({"usage": {"input_tokens", "output_tokens"}, and
    "total_cost_usd" or "cost"}), when it prints one."""
    if not isinstance(outer, dict) or not isinstance(outer.get("usage"), dict):
        return None
    u = outer["usage"]
    tin = u.get("input_tokens") if isinstance(u.get("input_tokens"), int) else None
    if tin is not None and isinstance(u.get("cache_read_input_tokens"), int):
        tin += u["cache_read_input_tokens"]
    tout = u.get("output_tokens") if isinstance(u.get("output_tokens"), int) else None
    ttotal = u.get("total_tokens") if isinstance(u.get("total_tokens"), int) else None
    cost = next((outer[k] for k in ("total_cost_usd", "cost") if isinstance(outer.get(k), (int, float))), None)
    return {"tokens_in": tin, "tokens_out": tout, "tokens_total": ttotal, "cost": cost}


def usage_from_lines(pattern: str, text: str, cumulative: bool = False) -> dict | None:
    """Tokens over a harness's per-call usage lines: complete even when the harness was stopped
    (its agent had already submitted) before it could print its own summary.

    `cumulative=True` (the driver declares `tokens_cumulative`): each line already carries
    the session total so far, so the run's usage is the LAST line alone — summing
    cumulative lines counts every early call once per subsequent line. The raw lines stay
    in the run log for audit either way."""
    hits = list(re.finditer(pattern, text)) if pattern else []
    if not hits:
        return None

    def _num(m, name):
        """One named group's integer, comma/underscore-stripped; None when the
        pattern does not declare the group or the line left it empty."""
        if name not in m.re.groupindex:
            return None
        raw = m[name]
        if raw is None:
            return None
        try:
            return int(str(raw).replace(",", "").replace("_", ""))
        except ValueError:
            return None

    def _row(m):
        return {"tokens_in": _num(m, "tokens_in"),
                "tokens_out": _num(m, "tokens_out"),
                "tokens_total": _num(m, "tokens_total"),
                "cost": (float(m["cost"]) if (m.re.groupindex.get("cost") and m["cost"]) else None)}
    # A COST GROUP IS OPTIONAL, AND WHEN THE HARNESS PRINTS ONE IT IS THE ONLY COST THERE IS.
    # Measured 2026-11-24: 2360 runs, 0 with a cost, and `metrics.unpriced` on 10 departments --
    # because this returned a hardcoded None and `run` takes cost from the JSON envelope only when
    # per-call lines matched. A harness stopped before its summary (the documented case: the agent
    # already submitted) therefore yielded tokens and never a cost, so
    # `cost_per_verified_result` had no sample and its bound could not fire.
    if cumulative:
        return _row(hits[-1])
    costs = [r["cost"] for r in (_row(m) for m in hits) if r["cost"] is not None]
    tin = [_num(m, "tokens_in") for m in hits]
    tout = [_num(m, "tokens_out") for m in hits]
    ttot = [_num(m, "tokens_total") for m in hits]
    return {"tokens_in": sum(v for v in tin if v is not None) if any(v is not None for v in tin) else None,
            "tokens_out": sum(v for v in tout if v is not None) if any(v is not None for v in tout) else None,
            # A per-call TOTAL line cannot be summed into a run total any more honestly
            # than the split can: cumulative drivers take the LAST line above. For a
            # non-cumulative pattern the total is only meaningful as a single final
            # figure, so it is recorded only when the pattern matched exactly once.
            "tokens_total": (ttot[-1] if len(ttot) == 1 and ttot[0] is not None else None),
            "cost": sum(costs) if costs else None}


def extract_last_json(text: str) -> dict | None:
    """Best effort for harnesses that print instead of writing result.json: the last top-level JSON
    object in the text."""
    decoder = json.JSONDecoder()
    found, i = None, 0
    while True:
        start = text.find("{", i)
        if start < 0:
            return found
        try:
            obj, end = decoder.raw_decode(text, start)
            if isinstance(obj, dict):
                found = obj
            i = end
        except json.JSONDecodeError:
            i = start + 1
