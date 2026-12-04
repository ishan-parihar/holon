---
status: built
date: 2026-11-05
---

# 2026-11-05: the Command Center's forms, its bases and its widgets

**Status:** shipped. The first round is
[2026-11-05-the-command-center-management-surface.md](2026-11-05-the-command-center-management-surface.md),
the second [2026-11-05-the-command-center-entity-surface.md](2026-11-05-the-command-center-entity-surface.md):
this is the third — what the pages still could not *do* once they could show and name.

## 1. What the third audit found

The second round bound every object the dashboard shows to the kernel's own commands. It did not
make those commands *usable*: a command the browser offers may still be a command the Chair has
to complete by hand, a page may still show one thing while the kernel's answer sits unread, and
the surface may still be a fixed set of cards the organization cannot arrange.

Measured, against the kernel's 132-command registry and the running instance:

| gap | measured |
|---|---|
| the configuration panel's own values: a list was rendered as comma-joined text, and `config set` types a list as JSON | the Chair's channel list read as `telegram:123456789` — a value the kernel refuses ("is not a list: … is not JSON"), and a value the panel's own change check called unchanged |
| commands a form could not complete: a bylaws profile, a driver, a department slug, a knowledge-base blueprint, a knowledge-base verb | free text — every one of them a value the kernel already holds and the browser could not see |
| knowledge-base actions reachable from the browser | **0**: the console withheld every command with a free-form tail, and `kb run SLUG VERB ARGS…` is the kernel's only one |
| the kernel's approval-authority table | unreachable: `charter authority` reads unless it is asked to write, but the registry declares the whole command mutating, so the read-only mode refused it |
| metrics the kernel publishes | 12 published, **8 shown**: the overview's metric cards were a hand-written list |
| the incident-guard registry | fetched on every poll of the operations page, **never rendered** |
| the operations page's widgets | a fixed set, in a fixed order, that the Chair could not change |
| a department's depth | its people, its slots (which one is empty), its profile, its autonomy and its reach were reachable only by typing commands into the console |

Three of those were found by running the thing, not by reading it: the configuration panel's
value, the knowledge-base tail (which sent the literal string `undefined` as an argument), and
the console's treatment of a command that answers in prose.

## 2. What was built

### 2.1 The configuration panel speaks the kernel's shape

`config set` types the new value by the value already in force: a list is JSON, a boolean is
`true`/`false`. The panel now renders each value in the shape the kernel accepts, and a boolean
is a choice rather than free text. The nested tables the file carries (`[scope.dept.<slug>]`)
are named, so a key the panel cannot edit is at least visible.

### 2.2 A form offers the values the kernel holds

The Host reads the kernel's own lists when it builds the catalogue (`lib/console.js`): the
departments, the drivers, the bylaws profiles, the blueprint catalog, and the verbs of a
knowledge base (the manifest's own help for that argument). Each is published as the argument's
`choices`, and the browser renders a choice. **The manifest's own choices always win** — the
kernel's list is the law; the live lists only fill what the manifest leaves open.

### 2.3 A free-form tail is not a fence

`nargs=REMAINDER` means "the verb's own arguments", not "anything the browser likes". The
command stays offered, the tail reaches argv as one element per token, and a token argparse
would read as an option is refused. A tail marked `path` or `shell` stays a fence and its
command is not offered at all. A command that answers in **prose** — the knowledge-base verbs
print the genome CLI's own output whatever `--json` says — is an answer, not a refusal.

### 2.4 A department is managed, not described

The department drawer now carries the kernel's own answers: the staff (each one opening the
employee drawer), the slots from `dept roles` with the **empty** slot marked, the bylaws
profile with a change action whose form offers the kernel's profiles, the department's
autonomy policy, and its reach. The hire action is prefilled with the department.

### 2.5 A knowledge base is managed through its own verbs

Each base opens a drawer: what it holds (`kb run SLUG wake`), whether it is clean
(`kb run SLUG lint`), and the verbs the kernel offers on it — each one a console command whose
form is the manifest's, so a write is confirmed the way every other write is.

### 2.6 The operations page's widgets are the Chair's

Each widget names the kernel command it reads, so a widget whose capability the kernel drops
is marked unavailable instead of showing an empty card. The Chair chooses which widgets the
page shows and in what order; the choice is this browser's (`localStorage`), and a widget the
code gained since the layout was saved appears last. Two widgets that the page already fetched
but never showed — the incident guards and the approval authority — are now rendered.

## 3. What it does not do

- **The widget layout is per browser.** It is not instance state, so a second browser sees the
  default arrangement.
- **The knowledge-base tail is the only free-form argument the kernel registers.** A future
  command whose tail reaches a shell must mark that argument `shell`; the fence then withholds
  the command, as it does for a required path.
- **The kernel still owns the gaps**: there is no `kb retire`, no `dept show`, no `objective
  list`, no skill or playbook delete, and no `run cancel`. The dashboard surfaces what the
  kernel offers; it does not invent a command.
- **The verbs of a knowledge base are read from the manifest's own help text.** A kernel that
  rewords that help without listing the verbs would leave the drawer without its choices.

## 4. How it was measured

- The guards: `test_a_form_offers_the_values_the_kernel_holds`,
  `test_the_console_refuses_what_the_kernel_would_resolve_as_a_file_or_a_command`,
  `test_the_operating_surface_reads_what_the_kernel_reads`,
  `test_the_client_renders_the_commands_that_belong_to_the_object`.
- A live probe against a running instance: the catalogue's choices, the operations surface, a
  knowledge base read by its own verbs, the configuration write (on a scratch instance, with
  the scratch instance and its Chair key removed afterwards), the confirmation gate, and the
  tail — with the token, without the confirmation, and with a token that names an option.
