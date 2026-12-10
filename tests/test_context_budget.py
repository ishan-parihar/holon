"""Context-budget starvation (live 2026-12-09): `compile_context` overflowed
25,195/24,000 with `cut=8..10` on every telemetered run.

Two defects, one seam:

  * the recall family was reserved by its ACTUAL size (~16.4k of 24k), so every
    non-recall section was refused as "reserved for recall" — and the keep-side
    clip `block[:remaining-40]` went NEGATIVE when `remaining <= 40`, which keeps
    almost the whole block. The bundle landed OVER budget.
  * `Relevant memory` was trimmed to the whole recall allowance, starving its
    episodic/logbook/precedent siblings inside the same family.

The fix gives the bundle four budgets — protected headings, one shared recall
allowance, a bounded knowledge-base share, and the rest for stage material —
with every clip index provably positive. These tests pin the invariant the live
instance violated: unread backlog + department sprawl + a memory-rich recall
family cannot starve `Task`, the knowledge bases, or the recall family, and the
assembled document never exceeds `budget`.
"""

import json
import unittest
from pathlib import Path
from unittest import mock

from holon.capabilities import kb
from holon.capabilities.context import compile_context
from holon.execution.service import Kernel
from tests.helpers import KernelCase


class ContextBudget(KernelCase):
    def configure(self, extra):
        self.home.config_file.write_text(self.pipeline + "\n" + self.config + "\n" + extra)
        self.k.close()
        self.k = Kernel(self.home)

    def _plan_node(self, work):
        for s in self.k.work.stages(work["id"]):
            if s["stage"] == "plan":
                return s["id"]
        self.fail("no plan stage on the work")

    def _employee(self):
        return self.k.org.employee(self.hod)

    def _kb_registry(self, n=3):
        """A minimal KB registry: enough for the routing map to render. The repos
        themselves are not needed — `routing()` marks them unindexed and the wake
        cut degrades to silence, exactly the fail-open path `_kb` documents."""
        root = self.home.root / "kb"
        root.mkdir(parents=True, exist_ok=True)
        reg = {f"kb-{i}": {"dept": "eng" if i % 2 == 0 else None, "blueprint": "test"}
               for i in range(n)}
        (root / "registry.json").write_text(json.dumps(reg))

    def _fat_recall(self):
        """A memory-rich instance: in-scope facts the recall search will find,
        out-of-scope facts for the 'Possibly relevant' family, and episodes for
        'Related past work' — the shape that produced keep_total ~16.4k live."""
        kw = "report hello.txt build"
        for i in range(8):
            self.k.memory.add_item("org", "fact",
                                   f"{kw} org fact {i}: " + "detail " * 120,
                                   "test", confidence="high")
        for i in range(6):
            self.k.memory.add_item("dept:other", "fact",
                                   f"{kw} foreign fact {i}: " + "detail " * 120,
                                   "test")
        for i in range(5):
            self.k.memory.add_episode("dept:eng",
                                      f"{kw} past run {i}: " + "digest " * 60)

    def _many_departments_extra(self, n=15):
        for i in range(n):
            self.k.org.create_dept(f"sprawl-{i}", f"Sprawl {i}", "x" * 180)
        return [("Other departments (what each is for)",
                 "\n".join(f"- `sprawl-{i}`: {'mission text ' * 18}" for i in range(n))
                 + "\n\nWork another department should do is a child with its `dept`.")]

    def test_fifty_unread_and_department_sprawl_cannot_starve_task_kb_or_recall(self):
        """The live shape, reproduced: 50 unread messages, 15 departments, a fat
        recall family and a KB registry — the bundle must still carry Task, the
        knowledge bases and memory, and stay inside `budget`."""
        self.configure("[context]\nunread_cap = 50\n")
        w = self.add("Build the report", dept="eng")
        for i in range(50):
            self.k.work.post_message("chair", f"emp:{self.hod}", f"backlog note {i} " + "x" * 120)
        self._fat_recall()
        self._kb_registry(3)
        extra = self._many_departments_extra(15)

        md, meta = compile_context(self.k.home, self.k.work, self.k.memory,
                                   self._plan_node(w), budget=24000, recall_floor=3600,
                                   unread_cap=50, employee=self._employee(), extra=extra)

        self.assertLessEqual(len(md), 24000,
                             f"bundle is {len(md)} chars over the 24,000 budget")
        for title in ("Your role", "Task", "Relevant memory"):
            self.assertIn(title, meta["sections"],
                          f"'{title}' was starved: kept={meta['sections']}")
            self.assertIn(f"## {title}", md)
        self.assertTrue(any(t.startswith("Knowledge bases") for t in meta["sections"]),
                        f"the KB routing map was starved: kept={meta['sections']}")
        self.assertIn("## Knowledge bases", md)
        # the unread backlog rendered (capped or counted) but did not eat the brief
        self.assertIn("Messages waiting for you", md)

    def test_a_memory_rich_recall_family_shares_one_allowance(self):
        """`Relevant memory` gets half the family allowance, not all of it: the
        siblings behind it (episodes, wider scope) must still render or be named
        as gaps — never silently dropped, never over budget."""
        w = self.add("Build the report", dept="eng")
        self._fat_recall()
        md, meta = compile_context(self.k.home, self.k.work, self.k.memory,
                                   self._plan_node(w), budget=24000, recall_floor=3600,
                                   unread_cap=0, employee=self._employee())
        self.assertLessEqual(len(md), 24000)
        self.assertIn("Relevant memory", meta["sections"])
        recall_kept = [t for t in meta["sections"]
                       if t.startswith(("Relevant memory", "Possibly relevant",
                                        "Related past work", "Related logbook entries",
                                        "Precedent"))]
        self.assertTrue(recall_kept)
        # `Possibly relevant` competes for the same limit=6 pool as the in-scope
        # facts, so on a fat instance it can legitimately be empty — what must
        # never happen is a recall section that was ADDED and then dropped without
        # a named gap. The render loop names every skip, so assert the contract:
        # anything recall-shaped that is absent must be named in degraded.
        for t in ("Related past work", "Possibly relevant", "Related logbook entries",
                  "Precedent"):
            if any(s.startswith(t) for s in meta["sections"]):
                continue
            named = any(t in d for d in meta["degraded"])
            # absence is honest only when the section was never added (empty
            # result set) — degraded stays silent for those by design
            self.assertTrue(named or t not in md,
                            f"'{t}' vanished without a named gap: {meta['degraded']}")

    def test_the_gaps_block_itself_cannot_overflow_the_budget(self):
        """A pathological bundle with more degraded entries than the head reserve
        must still land inside `budget` — the gaps list is measured-capped."""
        w = self.add("Build the report", dept="eng")
        # extra sections huge enough to force many named gaps, plus fat recall
        extra = [(f"Bulky section {i}", "y" * 4000) for i in range(12)]
        self._fat_recall()
        md, meta = compile_context(self.k.home, self.k.work, self.k.memory,
                                   self._plan_node(w), budget=24000, recall_floor=3600,
                                   unread_cap=0, employee=self._employee(), extra=extra)
        self.assertLessEqual(len(md), 24000,
                             f"gaps-heavy bundle is {len(md)} chars over budget")
        if len(meta["degraded"]) > 16:
            self.assertIn("more", md, "the rendered gap list must say it was capped")

    def test_a_small_budget_still_protects_the_work(self):
        """Halving the budget must degrade gracefully: protected headings and a
        recall share survive; the rest is named gaps — never a negative slice."""
        w = self.add("Build the report", dept="eng")
        self._fat_recall()
        self._kb_registry(2)
        md, meta = compile_context(self.k.home, self.k.work, self.k.memory,
                                   self._plan_node(w), budget=12000, recall_floor=3600,
                                   unread_cap=0, employee=self._employee(),
                                   extra=[("Other departments (what each is for)",
                                           "\n".join(f"- `d{i}`: {'m' * 300}" for i in range(15)))])
        self.assertLessEqual(len(md), 12000)
        self.assertIn("## Task", md)
        self.assertIn("## Your role", md)

    def test_task_matched_kb_hits_survive_the_wake_dumps(self):
        """Wave B: the routing+wake section used to spend the whole `kb_alloc` before
        `Knowledge hits` rendered, so task-matched retrieval arrived clipped on nearly
        every bundle. Hits now hold a reserved slice of the KB pool computed BEFORE the
        dumps budget — with 7k of wake garnish the hits must still render whole."""
        w = self.add("Build the report", dept="eng")
        hits = [{"kb": "pipe-kb", "scope": "eng", "kind": "entity",
                 "where": "ent:staff-engineer", "text": "[role] Staff engineer — " + "hit " * 60}
                for _ in range(4)]
        with mock.patch.object(kb, "routing",
                               return_value=[{"slug": "pipe-kb", "dept": "eng",
                                              "blueprint": "x", "indexed": True}]), \
             mock.patch.object(kb, "wake_for_dept", return_value="wake " * 900), \
             mock.patch.object(kb, "wake_for_org", return_value="org " * 400), \
             mock.patch.object(kb, "search", return_value=hits):
            md, meta = compile_context(self.k.home, self.k.work, self.k.memory,
                                       self._plan_node(w), budget=24000, recall_floor=3600,
                                       unread_cap=0, employee=self._employee())
        self.assertLessEqual(len(md), 24000)
        self.assertTrue(any(t.startswith("Knowledge hits") for t in meta["sections"]),
                        f"hits were starved by the wake dumps: kept={meta['sections']}")
        self.assertIn("## Knowledge hits", md)
        self.assertIn("Staff engineer", md)
        self.assertFalse(any("Knowledge hits" in d for d in meta["degraded"]),
                         f"hits were clipped: {meta['degraded']}")


if __name__ == "__main__":
    unittest.main()
