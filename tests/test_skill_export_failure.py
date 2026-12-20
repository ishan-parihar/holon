"""R2: an export that cannot write must fail LOUD, not report success.

THE DEFECT THIS GUARDS (found live 2026-11-23 while clearing `skills.export_stale`).
A harness's adapter-home skills directory is AGENT-OWNED (the trust boundary grants it as a write
root for the agent user), so the kernel cannot create files there directly. The export routes each
write through `isolation.run` — as the agent user, the one identity that can write it. Measured
live: `holon skill export --to <harness home>` printed `exported …` for the whole library, three
of fourteen skills never appeared, and `doctor skills.export_stale` counted 783 stale files.
`isolation.run` had reported the truth and the writer had thrown the answer away.

This is the failure mode the writer's own docstring set out to prevent, arriving by a new route:
the Errno 13 was fixed by routing the write, and the routed write's exit code was then never read.
A silent failure on this path is worse than the error it replaced, because a harness on missing or
stale skills looks exactly like a harness with no new skills — nothing anywhere says the skill is
not there. A write that cannot land must stop the export.
"""
from __future__ import annotations

import contextlib
import unittest
from pathlib import Path
from unittest import mock

from tests.helpers import KernelCase


class _Combined:
    """Enter two patches as one context manager."""
    def __init__(self, *patches):
        self._patches = patches
    def __enter__(self):
        self._stack = contextlib.ExitStack()
        for p in self._patches:
            self._stack.enter_context(p)
        return self
    def __exit__(self, *exc):
        return self._stack.__exit__(*exc)


def _routed(k, address):
    """Force the export's writer down the routed path: the destination is agent-owned, so the
    kernel uid cannot write it and the write must cross the boundary."""
    import contextlib
    import unittest.mock as _m
    from holon.execution.service import Kernel
    import holon.execution.kernel_skills as _ks
    k.__dict__["_iso_forced"] = True
    iso_patch = _m.patch.object(Kernel, "isolation",
                                property(lambda self: {"runner": address, "agent_user": "holon-agent-test"}))
    # and make the destination read as NOT the kernel's, which is the condition the routing exists
    # for: a harness home the agent owns (ACLs give the kernel r-x, never write). The lookup lives
    # in kernel_skills since the F6 split -- patching service._kernel_owns patches a name the
    # writer never reads, and the export silently takes the plain-write path (measured: the routed
    # write never ran and no exception was raised).
    owns_patch = _m.patch.object(_ks, "_kernel_owns", lambda p: False)
    return _Combined(iso_patch, owns_patch)


class AnExportThatCannotWriteMustSaySo(KernelCase):
    def _export(self, k, dest):
        # THROUGH `export_skills`, not `skills.export`: the kernel's export supplies the writer that
        # routes an agent-owned destination through the boundary. Calling the capability directly
        # takes the plain `write_text` writer and never exercises the path under test.
        return k.export_skills(Path(dest), {"holon": "${HOLON:-holon}"})

    def test_a_plain_write_lands_the_file(self):
        import tempfile
        dest = Path(tempfile.mkdtemp()) / "skills"
        out = self._export(self.k, dest)
        self.assertTrue(out, "the export produced at least one skill")
        first = out[0]
        self.assertTrue((first / "SKILL.md").exists(), "the rendered SKILL.md is on disk")

    def test_a_refused_boundary_write_fails_the_export(self):
        # THE GUARD. An agent-owned destination routes each write through `isolation.run`; when the
        # runner refuses (exit != 0) the file is not written, and the export must raise rather than
        # return the list of skills it believes it materialised.
        import tempfile
        dest = Path(tempfile.mkdtemp()) / "skills"
        k = self.k
        _routed(k, "fake://runner")                        # force the routed write path
        with _routed(k, "fake://runner"), mock.patch("holon.execution.isolation.run",
                                                return_value=(1, "", "Permission denied")) as ran:
            with self.assertRaises(Exception) as caught:
                self._export(k, dest)
        self.assertGreater(ran.call_count, 0, "the export actually attempted a routed write")
        msg = str(caught.exception)
        self.assertIn("export", msg.lower(),
                      "the failure must say it is an export failure, not just any error")
        self.assertIn("Permission denied", msg,
                      "the runner's own stderr must reach the operator who has to act on it")

    def test_a_write_into_a_directory_that_does_not_exist_yet_succeeds(self):
        # THE cwd DEFECT. The runner spawns the command IN `cwd`, and a skill's own directory is
        # what the command is about to create -- so `cwd = p.parent` refused with exit 127 on a
        # harness home the kernel cannot mkdir in itself. Measured live: three of fourteen skills
        # never appeared anywhere and nothing said so. The cwd must be an ancestor that EXISTS, and
        # the command's own `mkdir -p` creates the rest.
        import shutil
        import tempfile
        root = Path(tempfile.mkdtemp()) / "skills"
        root.mkdir(parents=True)                       # the export root exists (agent-owned)
        k = self.k
        cwds = []

        def _fake_run(address, cmd, cwd, env, timeout_s):
            import shlex
            cwds.append(cwd)
            toks = shlex.split(cmd)
            dest = Path(toks[-1])
            dest.parent.mkdir(parents=True, exist_ok=True)
            dest.write_text(env.get("HOLON_EXPORT_BODY", ""))
            return (0, "", "")

        try:
            with _routed(k, "fake://runner"), \
                    mock.patch("holon.execution.isolation.run", side_effect=_fake_run):
                out = k.export_skills(root, {"holon": "${HOLON:-holon}"})
            self.assertTrue(out)
            for skill_dir in out:
                self.assertTrue((skill_dir / "SKILL.md").exists(),
                                f"every skill landed, even its own directory {skill_dir.name}/")
            self.assertTrue(cwds, "the routed writes actually ran")
            for c in cwds:
                self.assertTrue(Path(c).is_dir(),
                                f"the runner's cwd must be a directory that exists: {c}")
        finally:
            shutil.rmtree(root.parent, ignore_errors=True)

    def test_a_write_that_landed_is_not_flagged(self):
        # the other half: a routed write that SUCCEEDS must still work, so the fix is a check and
        # not a refusal to route.
        import tempfile
        dest = Path(tempfile.mkdtemp()) / "skills"
        k = self.k
        _routed(k, "fake://runner")
        calls = []

        def _fake_run(address, cmd, cwd, env, timeout_s):
            # emulate the agent doing exactly what the command says: `mkdir -p <dir> && printf %s
            # "$HOLON_EXPORT_BODY" > <file>`. The last shell token is the destination, quoted.
            import shlex
            calls.append(cmd)
            toks = shlex.split(cmd)
            dest = Path(toks[-1])
            dest.parent.mkdir(parents=True, exist_ok=True)
            dest.write_text(env.get("HOLON_EXPORT_BODY", ""))
            return (0, "", "")

        with _routed(k, "fake://runner"), mock.patch("holon.execution.isolation.run", side_effect=_fake_run):
            out = self._export(k, dest)
        self.assertTrue(out)
        self.assertTrue((out[0] / "SKILL.md").exists(),
                        "a routed write that succeeds must still land the file")


if __name__ == "__main__":
    unittest.main()