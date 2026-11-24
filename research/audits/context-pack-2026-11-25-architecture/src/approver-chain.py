--- lines 438-446 ---
    def ceo(self) -> dict | None:
        r = self.conn.execute("SELECT head_id FROM departments WHERE slug=?", (EXECUTIVE,)).fetchone()
        return self.employee(r["head_id"]) if r and r["head_id"] else None

    def head_of(self, dept_id: str | None) -> dict | None:
        if not dept_id:
            return None
        r = self.conn.execute("SELECT head_id FROM departments WHERE id=?", (dept_id,)).fetchone()
        return self.employee(r["head_id"]) if r and r["head_id"] else None
--- lines 658-664 ---
    def authority_of(self, approver: str, task_class: str | None) -> int:
        rows = {r["task_class"]: r["max_grade"] for r in self.conn.execute(
            "SELECT task_class, max_grade FROM authority WHERE approver=? AND task_class IN (?, '*')",
            (approver, task_class or "*"))}
        if task_class and task_class in rows:
            return rows[task_class]
        return rows.get("*", -1)
--- lines 717-738 ---
    def resolve_approver(self, task: dict, grade: int, author: str | None) -> str:
        """The lowest authority in the chain (HOD → CEO → Chair) whose ceiling covers the grade.
        Nobody approves their own plan."""
        chain = []
        hod = self.head_of(task.get("dept_id"))
        if hod and hod["status"] in ("active", "probation"):
            chain.append(hod)
        ceo = self.ceo()
        if ceo and ceo["status"] in ("active", "probation") and all(c["id"] != ceo["id"] for c in chain):
            chain.append(ceo)
        # The author may be named bare ("emp_01…") or prefixed ("emp:emp_01…") — the plan body's
        # `author` is bare, while a CLI's principal actor is prefixed. They are the SAME person, and
        # "nobody approves their own plan" has to hold for both. Comparing the strings meant the
        # prefixed form never matched, so the rule quietly stopped applying to any path that
        # passed a principal: a department head could author a command and approve it themselves.
        author_id = (author or "").removeprefix("emp:") or None
        for emp in chain:
            if emp["id"] == author_id or "approve" not in emp["stages"]:
                continue
            if self.authority_of(approver_ref(emp["id"]), task.get("task_class")) >= grade:
                return approver_ref(emp["id"])
        return CHAIR
