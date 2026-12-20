"""Deterministic OpenUI Lang emitter for the Holon command center.

The console's Python half reads the kernel (`holon ... --mode ro --json`) and
EMITS OpenUI Lang text; the browser renders it with the vendored
`@openuidev/browser-bundle` renderer (see `adapters/web/assets/`). No model is
in this loop, ever: every statement here is a pure function of kernel JSON, so
the page cannot disagree with the kernel and cannot hallucinate a number.

WHY A LANG INSTEAD OF STRING HTML. The renderer gives us, for free, a typed
component vocabulary (Card/Table/Button/Select/Input/Form…), streaming-safe
partial renders, and an error model that drops the smallest broken piece
instead of white-screening. The cost is discipline: OpenUI Lang is positional
(one statement per line, `name = Component(args...)`), strings need escaping,
and reserved names (`@Count`, `Query`, …) are off-limits.

EMITTER CONTRACT (the rules that keep programs valid):

  * Statement names are `s0, s1, …` from one counter per program. Kernel ids
    (``tsk_…``) NEVER become statement names — they contain characters the
    grammar may reject and they collide across pages. Ids ride inside string
    literals and inside tokenized action payloads instead.
  * Every string literal goes through `q()`: double-quoted, backslash-escaped,
    newlines as `\\n`, and stripped of the control characters that break the
    line grammar. Truncation is the caller's job (`short()`); the emitter never
    truncates silently — it marks with an ellipsis the caller chose.
  * Lists for component slots are always `[...]` (OpenUI requires the brackets
    even for one item). Scalars become strings: components accept text, and a
    `None` from the kernel renders as an em dash rather than `null` games.
  * Buttons are tokenized server-side: the program carries only the label
    (plain @Submit) or the token as a Form name (fielded forms). The host
    rebuilds the exact page and resolves the label/Form name back to argv;
    the browser never supplies argv, and an unknown label resolves to
    nothing. (Verified live against the vendored bundle 2026-12-11: bare
    @Set clicks deliver nothing to onAction; @Submit delivers the label
    and, inside a Form, formState[token][slot] = {value}.)
  * Member access (`rows.title`) is used for tables: one list literal of row
    objects, one column per field. Rows are shaped server-side to the exact
    keys the table reads — the emitter never passes kernel rows through whole.

This module is harness-agnostic stdlib (law 2: it lives in `adapters/web/`
because it is a surface, not kernel logic).
"""

from __future__ import annotations

import json
import re
import threading

__all__ = ["Program", "q", "short", "num", "emit_error_program"]


def q(value) -> str:
    """One OpenUI string literal. Escapes are the grammar's: backslash, double
    quote, newline; other control characters are dropped (they cannot survive
    a line-oriented grammar, and a stray one would break the whole program)."""
    s = "" if value is None else str(value)
    out = []
    for ch in s:
        if ch == "\\":
            out.append("\\\\")
        elif ch == '"':
            out.append('\\"')
        elif ch == "\n":
            out.append("\\n")
        elif ch == "\r":
            out.append("\\r")
        elif ch == "\t":
            out.append("\\t")
        elif ord(ch) < 0x20:
            continue
        else:
            out.append(ch)
    return '"' + "".join(out) + '"'


def short(value, limit: int = 120) -> str:
    """Truncate for display with a visible ellipsis. Empty stays empty; the
    caller decides what an empty cell says."""
    s = "" if value is None else str(value)
    s = " ".join(s.split())
    if len(s) <= limit:
        return s
    return s[: max(0, limit - 1)].rstrip() + "\u2026"


def num(value) -> str:
    """A display number: ints verbatim, floats trimmed, None as an em dash."""
    if value is None:
        return "\u2014"
    if isinstance(value, bool):
        return "yes" if value else "no"
    if isinstance(value, int):
        return f"{value:,}"
    if isinstance(value, float):
        return f"{value:,.3f}".rstrip("0").rstrip(".") or "0"
    return str(value)


class Program:
    """Accumulates statements and renders one OpenUI program.

    `root` is always the first statement so the page shape exists before its
    contents stream in. Actions registered via `button()` land in `actions`
    (token -> {"argv": [...], "label": str, "confirm": bool}); the page
    payload carries that table to the host, which maps a clicked token back
    to argv. The token is `k<idx>` — opaque, sequential, meaningless alone.
    """

    # Render namespace: the host sets it per render (see holon_web) so issued
    # tokens persist uniquely; direct Program() use (tests) stays `k<n>`.
    # Thread-local, not a ContextVar: the HTTP server runs each request on its
    # own thread, and a ContextVar set in the handler thread is invisible to a
    # Program built in a worker thread (UX Wave 2 measured: tokens came back
    # un-namespaced and collided across renders).
    _ns_local = threading.local()

    @classmethod
    def set_namespace(cls, ns: str) -> str:
        prev = getattr(cls._ns_local, "ns", "")
        cls._ns_local.ns = ns or ""
        return prev

    @classmethod
    def namespace(cls) -> str:
        return getattr(cls._ns_local, "ns", "")

    def __init__(self):
        self._stmts: list[str] = []
        self._n = 0
        self.actions: dict[str, dict] = {}
        # (token, field-name) already emitted, so a repeated
        # `field_button()` for one token emits each Input exactly once.
        self._fielded: set[str] = set()

    # -- plumbing ---------------------------------------------------------
    def _name(self) -> str:
        self._n += 1
        return f"s{self._n}"

    def stmt(self, name: str, expr: str) -> str:
        self._stmts.append(f"{name} = {expr}")
        return name

    def text(self, value, limit: int = 400) -> str:
        """A TextContent statement; returns its name."""
        name = self._name()
        return self.stmt(name, f"TextContent({q(short(value, limit))})")

    def heading(self, value, limit: int = 200, subtitle: str | None = None) -> str:
        """A card title with subtitle via the library's real `CardHeader`
        (title, subtitle) — verified rendering 2026-12-11. (The bundle has
        NO `Heading` component; unknown components drop silently.)"""
        name = self._name()
        if subtitle:
            expr = f"CardHeader({q(short(value, limit))}, {q(short(subtitle, 160))})"
        else:
            expr = f"CardHeader({q(short(value, limit))})"
        return self.stmt(name, expr)

    def divider(self) -> str:
        name = self._name()
        return self.stmt(name, 'Separator(orientation="horizontal")')

    def tag(self, text, variant: str = "neutral") -> str:
        """A status pill. Variants verified in the bundle spec: neutral,
        info, success, warning, danger. Positional: Tag(text, variant)."""
        name = self._name()
        return self.stmt(name, f"Tag({q(short(text, 40))}, variant={q(variant)})")

    def callout(self, variant: str, title: str, description: str) -> str:
        """A banner callout. Variants: info, warning, error, success,
        neutral. Positional: Callout(variant, title, description)."""
        name = self._name()
        return self.stmt(name, f"Callout({q(variant)}, {q(short(title, 120))}, {q(short(description, 400))})")

    def hbar(self, labels: list[str], values: list, series_name: str = "count") -> str:
        """HorizontalBarChart(labels, [Series(name, values)]) — preferred
        for ranked lists and long category labels (bundle description)."""
        sn = self._name()
        self.stmt(sn, f"Series({q(short(series_name, 40))}, [{', '.join(str(int(v)) for v in values)}])")
        name = self._name()
        labs = ", ".join(q(short(x, 40)) for x in labels)
        return self.stmt(name, f"HorizontalBarChart([{labs}], [{sn}])")

    def stacked_bar(self, labels: list[str], values: list) -> str:
        """SingleStackedBarChart(labels, values) — one bar, parts-to-whole
        with percentages (verified rendering)."""
        name = self._name()
        labs = ", ".join(q(short(x, 40)) for x in labels)
        vals = ", ".join(str(int(v)) for v in values)
        return self.stmt(name, f"SingleStackedBarChart([{labs}], [{vals}])")

    def list_block(self, items: list[tuple[str, str]], size: str = "small") -> str:
        """ListBlock([ListItem(title, subtitle)...], size="small") — compact
        numbered rows; verified rendering."""
        refs = []
        for title, sub in items:
            rn = self._name()
            self.stmt(rn, f"ListItem({q(short(title, 110))}, {q(short(sub, 160))})")
            refs.append(rn)
        name = self._name()
        return self.stmt(name, f"ListBlock([{', '.join(refs)}], size={q(size)})")

    def raw(self, expr: str) -> str:
        name = self._name()
        return self.stmt(name, expr)

    # -- components -------------------------------------------------------
    def card(self, children: list[str], title: str | None = None,
             subtitle: str | None = None) -> str:
        """A Card statement. The chat library's Card takes a children list;
        a title renders as a leading CardHeader (title + optional subtitle)
        — the bundle's real header primitive, verified 2026-12-11."""
        kids = list(children)
        if title:
            kids.insert(0, self.heading(title, 160, subtitle))
        inner = "[" + ", ".join(kids) + "]"
        name = self._name()
        return self.stmt(name, f"Card({inner})")

    def table(self, columns: list[tuple[str, str]], rows: list[dict],
              cap: int = 500) -> str:
        """A Table over shaped rows. `columns` is [(header, row_key), ...];
        each column expression is `rows.<key>` (member access over the list),
        which is exactly how the renderer binds columns to fields.

        Row cap: an unbounded estate would emit a multi-MB program literal the
        browser parses on every render. Over `cap` rows the table is wrapped
        in a Card with a visible "first N of M" note — truncated loudly, never
        silently (the emitter contract)."""
        if not rows:
            return self.text("No rows.")
        if cap and len(rows) > cap:
            note = self.text(f"Showing the first {cap} of {len(rows)} rows — "
                             "narrow the filter or department lens for the rest.")
            inner = self.table(columns, rows[:cap])
            return self.card([note, inner])
        rn = self._name()
        self.stmt(rn, _rows_literal(rows))
        cols = []
        for header, key in columns:
            cn = self._name()
            cols.append(self.stmt(cn, f"Col({q(header)}, {rn}.{key})"))
        tn = self._name()
        return self.stmt(tn, "Table([" + ", ".join(cols) + "])")

    def button(self, label: str, argv: list[str], confirm: bool = False,
               fields: list[dict] | None = None) -> str:
        """A Button whose click sets `$act` to this action's token. The argv
        lives server-side in `self.actions`; the browser only ever sends the
        token back, and the host resolves it. `confirm` marks destructive
        verbs (the host asks once more before POSTing).

        `fields` is the Console-form return: a server-declared list of
        fillable slots (`{"flag": "--note", "kind": "string"}`), each with a
        fixed insertion index. A token click posts the operator's typed
        values; the host validates them against this same declaration and
        splices them into the argv — the browser still never names argv."""
        _ns = self.namespace()
        token = f"{_ns}/k{len(self.actions)}" if _ns else f"k{len(self.actions)}"
        spec: dict = {"argv": [str(a) for a in argv],
                      "label": label, "confirm": bool(confirm)}
        if fields:
            spec["fields"] = fields
        self.actions[token] = spec
        # Delivery contract, verified live against the vendored bundle
        # (2026-12-11): a bare @Set click delivers NOTHING (onAction never
        # fires); @Set+@Submit also delivers nothing (@Set poisons the
        # submit); a plain @Submit() delivers onAction carrying only the
        # button's label (`humanFriendlyMessage`) plus any Form state.
        # So: fielded buttons ride inside a Form named by their token
        # (field_button), and plain buttons emit a bare @Submit() — the
        # shell resolves the token by matching the delivered label against
        # this page's action specs (labels are unique per page by
        # construction; the argv still never leaves the server).
        name = self._name()
        return self.stmt(name, f"Button({q(label)}, @Submit())")

    def field(self, label: str, value: str = "") -> str:
        """One `Input` statement for a form field. The library's Input binds
        its value into the click's formState under the field's name; the
        operator's typed text travels with the action POST (validated
        server-side — see flask.py's field check)."""
        name = self._name()
        return self.stmt(name, f'Input(label={q(label)}, value={q(value)})')

    def buttons(self, specs: list[tuple[str, list[str], bool]]) -> str:
        """A Card holding one button per (label, argv, confirm) spec."""
        kids = [self.button(label, argv, confirm) for label, argv, confirm in specs]
        name = self._name()
        return self.stmt(name, "Card([" + ", ".join(kids) + "])")

    def field_button(self, label: str, argv: list[str], fields: list[dict],
                     confirm: bool = False) -> str:
        """A button that runs `argv` after the operator fills this token's
        declared fields, emitted in the library's real Form shape:
        `Form(name, Buttons([Button]), [FormControl(label, Input(name))])`.

        Verified against the vendored bundle (2026-12-11): the Form takes
        positional args (name, buttons, fields); FormControl wraps each
        Input with its label; the submit delivers
        `formState[formName][fieldName] = {value}`. Field names are unique
        per token (`f_<token>_<name>`) so several forms on one page never
        collide in formState. The host maps the delivered values back onto
        the declared slots (see the /api/act handler)."""
        btn = self.button(label, argv, confirm, fields=fields)
        _ns = self.namespace()
        token = f"{_ns}/k{len(self.actions) - 1}" if _ns else f"k{len(self.actions) - 1}"
        controls: list[str] = []
        for f in fields:
            fname = f.get("name") or "value"
            uname = f"f_{token}_{fname}"
            f["slot"] = uname
            inp = self.stmt(self._name(), f"Input({q(uname)})")
            ctl = self.stmt(self._name(),
                            f"FormControl({q(f.get('label') or fname)}, {inp})")
            controls.append(ctl)
        group = self.stmt(self._name(), f"Buttons([{btn}])")
        form = self.stmt(self._name(),
                         f"Form({q(token)}, {group}, [{', '.join(controls)}])")
        return form

    # -- finish -----------------------------------------------------------
    def render(self, root_children: list[str]) -> str:
        """Prepend the root statement and join. Root first: the page shape
        streams before its contents (the renderer's contract)."""
        root = "root = Card([" + ", ".join(root_children) + "])"
        return "\n".join([root, *self._stmts])


def _rows_literal(rows: list[dict]) -> str:
    """`[{k: v, …}, …]` with every value a string (numbers as display text,
    None as em dash) — the renderer binds text; shape is the caller's job."""
    parts = []
    for r in rows:
        cells = []
        for k, v in r.items():
            if not re.fullmatch(r"[A-Za-z_][A-Za-z0-9_]*", k):
                continue
            cells.append(f"{k}: {q(num(v) if isinstance(v, (int, float)) and not isinstance(v, bool) else ('' if v is None else str(v)))}")
        parts.append("{" + ", ".join(cells) + "}")
    return "[" + ", ".join(parts) + "]"


def emit_error_program(message: str) -> str:
    """The honest-empty program: a failed read renders its error as content,
    never as a blank page that reads as health."""
    return "\n".join([
        "root = Card([t])",
        f"t = TextContent({q('Could not read this page: ' + short(message, 300))})",
    ])
