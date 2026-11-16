---
status: proposed
date: 2026-11-17
description: "The money model for the material/systemic axis: assets, liabilities and the flows between them defined as stocks and flows kept apart by construction; what the 997 logged money rows can and cannot answer today, measured; the schema additions with their tier, cost and alternative; the mechanics of combining; the figures with their formulas and computability; eleven identity checks and the guards that catch them; the migration of the 997 rows and the Runway snapshot; the build order; the falsifier; the deferrals. Ratification requested."
tags: [life-os, money, alm, cashflow, stocks-and-flows, schema, material-systemic]
refines: 2026-11-17-the-ratified-axes-and-the-core-thesis
---

# The financial subsystem — money model, schema, mechanics

Serves `axis-material-systemic`, cells `mat-stock` (balances) and `mat-flow` (movements),
with `mat-operations` named where it bounds the model. Cell definitions are taken from
`2026-11-17-sub-axes-for-ratification.md` §2.3/§3, not re-derived here.

**Not in scope:** dashboards beyond what the model requires; the axis/line taxonomy.

## Sources, and which numbers are measured

| source | what it gave | date |
|---|---|---|
| `_kernel/verify_trajectory.txt:99-110` | the live verifier's money-spine output: class counts, income, expense, gross movement | 2026-11-12 |
| `_kernel/streams/logbook_rows.json` (7,984 rows) | the pre-migration row cache; re-derives all three money totals to the paisa | snapshot ≤2026-11-01 |
| `_kernel/streams/streams_rows.json` (33 streams) | the four money streams' own declarations | ≤2026-11-07 |
| `_kernel/lifeos_schema.md` | the live property contracts for Logbook, Atlas, Areas, Trajectory | 2026-11-12 |
| `_kernel/rows_cache.json` | Atlas 77 rows, Trajectory 1,071 rows, Areas | 2026-11-12 |
| `_kernel/db_inventory.json` (33 dbs) | the six finance-adjacent databases and their property lists | 2026-11-12 |
| `_kernel/round1_gaps_measured2.json` | `area × dimension`: `resources \| Finance` = 997 | 2026-11-12 |

**The derivation cross-checks.** Reading each money row's sign out of its title with the
migration's own function (`migrate_logbook_schema.py:162` `money_value`) reproduces the live
verifier exactly: income `254305.37`, expense `-382611.53`, gross movement `639588.24`. Three
independent numbers agreeing means the arithmetic below is the live arithmetic, not a model of it.

**Not verified live.** `curl https://api.notion.com/v1/users` → HTTP `000`, exit 7 (connection
refused). Everything about the live workspace is read from the caches above; every live figure is
named with the query that would confirm it.

---

## 1 · The money model

### 1.0 The one rule the model is built on

A **stock** is measured at a date. A **flow** is measured over an interval. They are different
kinds of object and no arithmetic crosses between them except one identity (§1.4, I4), which is
subtraction, never addition.

The log already carries the declaration that separates them: `Streams.Money Class`
(`lifeos_rules.py:31-32`) with four values — `income`, `expense`, `transfer`, `balance`. This
model adds no fifth class. It adds **two classes of entity** (asset, liability) and **one
attribution edge** (which entity a flow is about), and keeps every stored number inside the four
existing classes.

### 1.1 Asset — a stock

| | |
|---|---|
| **what it is** | a balance-sheet position with a positive sign from the owner's perspective: cash, bank, brokerage, fund, property, receivable |
| **row shape** | an **Atlas** row: `Type=Account`, `Key=acct:<slug>`, `Access=Sealed`, `Summary` naming it in words. Its **value series** is Logbook rows in stream `Asset balance` with `Involves` → that Atlas row |
| **what the value means** | what the asset was worth at the row's `Date`, in INR, positive |
| **stock or flow** | **stock.** A Logbook row of class `balance`. Never summed within a date; summed *across* entities at their own latest date |

Both halves of that shape already exist in contract. `lifeos_schema.md:238`: *"Canonical ladder:
Person \| Organization \| Community \| **Account** \| Place. Account = Financial-Account."*
`lifeos_schema.md:222`: *"Stable machine key (e.g. person:first-last, org:slug,
**acct:hdfc-savings**)."* `lifeos_schema.md:219`: *"Use Sealed for **Financial-Account balances**."*

Measured: Atlas holds **77 rows — 63 Person, 14 Community, 0 Account.** The mechanism is
specified, enforced by nothing, and has never been used.

### 1.2 Liability — a stock

Identical shape to an asset, distinguished **structurally by which stream the row is in**, not by
the sign of the number.

| | |
|---|---|
| **what it is** | a position with a claim against the owner: a loan, a credit-card balance, money owed to a person |
| **row shape** | Atlas row `Type=Account`, `Key=liab:<slug>`, `Access=Sealed`; value series in stream `Liability balance`, `Involves` → that row |
| **what the value means** | what was owed at the row's `Date`, in INR, **stored positive** |
| **stock or flow** | **stock** |

**Why two streams and not a signed convention.** If assets and liabilities shared one stream and
were separated by sign, then an overdrawn account, a negative brokerage cash balance or a
mis-signed row would silently convert an asset into a liability, and no test could tell. With two
streams the side is declared in the Streams table — the same place `Money Class` is declared, and
for the same reason: *"a rule the operator can correct in a table is a rule; a rule only a tool
knows is a secret"* (`lifeos_rules.py:20-21`). Cost: one extra stream. Alternative rejected: a
`Side` select on Atlas, which would sit on 77 person and community rows to serve ~10 accounts.

### 1.3 Flows — three kinds, one attribution

| class | what it is | row shape | value means | stock or flow |
|---|---|---|---|---|
| **income** | money arriving, **produced by an asset** | Logbook row, Stream `Income`, `Involves` → the Atlas Account that produced it, `Account` → the account it landed in | INR, positive = money in | **flow** |
| **expense** | money leaving, **consumed by** an asset (a cost of holding it), a liability (debt service), or neither (living cost) | Logbook row, Stream `Expense`, `Involves` → the entity it was for | INR, negative = money out | **flow** |
| **transfer** | money moving between two of the owner's own balances | Logbook row, Stream `Transfer`; **the two legs are two rows**, each naming the account it left in `Account` | INR, sign as written. **Never summed into Expense or Income** | **flow, but not a gain or a loss** |

The transfer's declared meaning is *"Money moved between the owner's own accounts. Neither income
nor expense"* (`streams_rows.json`, Transfer Summary). Measured against that declaration: **84 of
181 transfer rows (46.4%) name one of four people** — KONARK 33, RAKESH K 22, SHOURYA 11,
KUSHAGRA 11, plus five spelling variants. A movement to a person is not a movement between the
owner's own accounts; it is either spending or lending. The stream is therefore **declared
correctly and populated incorrectly**, and no arithmetic can repair it — only the operator can,
row by row. This is recorded, not fixed: §7.

Also measured: **0 of 181 transfer rows pair.** No two rows share a date and carry opposite signs
of equal magnitude. So either each row is already the net with one counterparty, or only one leg of
each movement was ever logged. The stream's own words — *"one leg each"* — are unverifiable from
the log. Consequence for §5: **transfer volume is reportable as a count and a gross; a transfer
total is not a quantity this system may produce**, and the `+131,462.24` that the 181 rows sum to
is exactly the number the stream forbids.

### 1.4 The identities that must hold

Let, at date `t`:
- `A(t) = Σ_a latest(Value)` over `Asset balance` rows, one per account `a`, at that account's
  latest `Date ≤ t`
- `L(t) = Σ_l latest(Value)` over `Liability balance` rows, same rule
- `NW(t) = A(t) − L(t)` — **net worth**
- over interval `(t₀, t₁]`: `I = Σ Value` of income rows, `E = Σ Value` of expense rows
  (negative), `T = ` transfers, counted and measured gross, never summed

| # | identity | checkable from the log today? |
|---|---|---|
| **S1** | `NW(t) = A(t) − L(t)` | **No** — no balance row carries a Value; 0 Atlas Account rows |
| **S2** | `A(t₁) = A(t₀) + (flows into asset-accounts in (t₀,t₁]) + (valuation change in (t₀,t₁])` | **No** — needs `Account` on flow rows (0/997) *and* a valuation series (does not exist) |
| **S3** | `L(t₁) = L(t₀) + (new borrowing) − (principal repaid)` | **No** — no liability registered; only 4/744 expense rows match a debt-service name |
| **S4** | `NW(t₁) − NW(t₀) = (I + E) + (valuation change) + (transfers that cross the owner's boundary)` | **Partly.** `I + E` is computable (§2). The other two terms are not, so the identity can be *stated* but not *closed* |
| **S5** | `Σ flows in (t₀,t₁] + stock(t₀) = stock(t₁)`, **per account** | **No** — this is the leak detector and it needs `Account` |
| **S6** | `I` and `E` are period sums of flows; `A`, `L`, `NW` are point-in-time and are **never** summed across dates | **Yes**, by construction: `lifeos_rules.money_totals` already takes `max()` over balance dates and never adds them |

S6 is the only identity the system can enforce today, and it is the one that matters most, because
it is the one the retired `Amount` column died of.

### 1.5 What the model deliberately does not have

No category field on an expense. Measured: **744 expense rows carry 460 distinct names, 388 of them
(84%) appearing exactly once**, and the twenty most common names cover only 237 rows (32%). A
category column over that tail is a second uncontrolled vocabulary — the `Amount` failure repeated
with strings instead of numbers. The model attributes a flow to a **balance-sheet entity** (of which
there will be roughly 5–10), never to a spend category. The operator's own declaration already says
so: *"The spend category stays in Name"* (Expense `Value Means`).

---

## 2 · What the log already gives you — measured

All 997 money rows are classified: the live verifier reads
`{'balance': 1, 'expense': 744, 'transfer': 181, 'income': 71}` and **0 rows with no declared
class**. The corpus-wide classification problem that affects other subsystems does not bite inside
the money spine.

### 2.1 The money spine as it stands

| stream | class | rows | sign split | net as reported | Σ\|Value\| |
|---|---|---|---|---|---|
| `Income` | income | 71 | 70 positive, **1 negative** | 254,305.37 | 257,705.37 |
| `Expense` | expense | 744 | **733 negative, 11 positive** | −382,611.53 | 437,129.53 |
| `Transfer` | transfer | 181 | 96 negative, 85 positive | *131,462.24 — must never be produced* | 639,588.24 |
| `Runway snapshot` | balance | 1 | — | **Value is null** | — |
| | | **997** | | | |

Rows: `_kernel/verify_trajectory.txt:101-107`. Sign splits and gross magnitudes: re-derived from
`_kernel/streams/logbook_rows.json` under the migration's own sign rule, matching the verifier to
the paisa on all three streams.

### 2.2 The sign defect, quantified

The migration moved the sign out of the retired `Amount` formula and into `Value` by parsing the
row's own title (`migrate_logbook_schema.py:162-169`, `:482-515`). The title is never rewritten, so
whatever sign the operator typed is now the stored sign. What was typed:

| | rows | sum | what the stream's `Value Means` intends |
|---|---|---|---|
| expense rows carrying a **positive** value | 11 | **+27,259.00** | money out, so negative |
| income rows carrying a **negative** value | 1 | **−1,700.00** | money in, so positive |

The eleven: `Feb, March and Expenses Installment | 10000` (×2), `House Expenses | 1000` (×2),
`Gym Money | 1000`, `Doc Expenses | 1500`, `Electricity Bills | 1500`, `Food Money | 500`,
`Vegetables Expenses | 500`, `Ali Expenses | 200`, `Swiggy Food Delivery | 59.00`. The one:
`Savita Salary | -1700`.

**Consequence.** The reported figures are nets, not the quantities their streams declare:

| | reported | what the stream intends | error |
|---|---|---|---|
| money in | 254,305.37 | 256,005.37 over 70 rows | understated 1,700 |
| money out | −382,611.53 | −409,870.53 over 733 rows | understated 27,259 |
| net, all-time | −128,306.16 | **−153,865.16** | **understates the drain by 25,559.00** |

Arithmetic: `−409,870.53 + 27,259.00 = −382,611.53` ✓ and `256,005.37 − 1,700.00 = 254,305.37` ✓.

**The guard does not catch it.** `verify_trajectory.py:335-337` asserts `signed > 0` — that some
row is negative. It passes with 830 negatives and twelve wrong-signed rows. This is the single
highest-value fix in the plan and it costs one test (§6, I7).

**Which of the twelve are reversals and which are typos is not derivable from the log.** A
`Swiggy Food Delivery | 59.00` with no minus is a typo; `Feb, March and Expenses Installment |
10000` may be a real outflow with a missing minus, or a real inflow typed under Expense. The
operator decides, row by row. Do not auto-flip.

### 2.3 What can be classified into the model today

| target | rows classifiable | evidence |
|---|---|---|
| into income / expense / transfer / balance | **997 of 997** | `Streams.Money Class`, verifier line 101 |
| into a **period** (for a flow statement) | **997 of 997** carry a `Date`; 569 distinct days, 2022-08-30 .. 2026-07-13 | re-derived |
| into **which asset produced it** | **0 of 71** income rows | `Involves` empty on 997/997 |
| into **which liability consumed it** | **0 of 744** expense rows | same |
| into **which account it moved through** | **0 of 997** | no property exists |
| into an **asset or liability at all** | **0 of 997** — 0 Atlas rows have `Type=Account` | `rows_cache.json` |
| into a **value at a date** | **0 of 1** balance rows | the Runway row's `Value` is null |

### 2.4 What is not computable, and the missing input

| figure | not computable because | the missing input, named |
|---|---|---|
| net worth | no balance row has a Value | one number per account per date |
| any asset or liability total | no account entities exist | the Atlas `Account` rows |
| income *by producing asset* | `Involves` empty | one relation value per income row |
| expense *by consuming liability* | `Involves` empty | one relation value per expense row |
| per-account reconciliation | no vehicle attribution | a second relation (`Account`) on flow rows |
| liquidity coverage | numerator missing (denominator is fine) | the liquid-asset series |
| debt service | numerator not identifiable | which expense rows are debt service; 4 candidates in 744 |
| valuation change / returns | no market-price series anywhere in the log | a price per holding per date, from outside the log |
| the last 127 days | **the money log stops at 2026-07-13** (2026-W29); today is 2026-W47 | 127 days of rows, and 18 missed weekly snapshots |

### 2.5 Coverage and the area column

- 997 money rows, all dated, **569 distinct days over four years** — an average of 1.75 money rows
  per active day. Monthly flow counts run 4–52 expense rows; **2025-10 has no money rows at all**,
  and 2026-07 has one.
- `Area` is set on **997 of 997** money rows and is the **same area on all of them** —
  `resources | Finance = 997` (`round1_gaps_measured2.json`). Area therefore carries **no
  discriminating power for money** and cannot serve as the asset/liability attribution.
- `Involves` is set on **0 of 997**. `Streams.Needs Involves` — *"when checked, an event in this
  stream must name its Atlas entity in Involves before it can be Filed"* (`schema_articulation.json:57-59`)
  — is **unchecked on all four money streams**. The enforcement slot exists and is switched off.

---

## 3 · The schema decision

Preference order as instructed: (a) new property on an existing database, (b) new stream, (c) new
view, (d) new database. Six additions; **none is a database.**

### A1 — `Logbook.Account` (relation → Atlas) · **tier (a)**

- **what it is for.** The *vehicle*: which balance a flow passed through. `Involves` answers
  *about* (which asset produced this income, which liability this expense served); `Account`
  answers *through*. Both are needed, because a dividend is *about* a fund and *through* a bank.
- **what it costs.** One relation property on the busiest database (7,984 rows), null everywhere at
  creation. Additive: no reader changes, no row changes, no formula depends on it. Optionally a dual
  `Atlas.Flows Through` for symmetry with the existing `Logbook.Involves ↔ Atlas.Subject Of` pair.
- **what it breaks.** Nothing. A null relation reads as "unattributed", which is the truth today.
- **the alternative, and why it is worse.** Overload `Involves` for both senses: then the
  per-account identity (S5) cannot be written at all, and the leak detector — the operational form
  of the thesis's *healing* test for money — does not exist. Encode the vehicle in `Key`: that is
  parsing a number out of prose, which is what killed `Amount`.
- **graceful degradation if the operator declines it.** Adopt `Involves` alone. The aggregate
  identity `Σ flows + Σ opening = Σ closing` still holds and still catches a global leak; only the
  *per-account* resolution is lost.

### A2 — `Asset balance` (stream) · **tier (b)**

```
Name          Asset balance
Type          Money            (so Dimension derives to resources; no formula touched)
Unit          INR
Shape         Point
Money Class   balance          (the existing class; no fifth class introduced)
Value Means   INR, what this asset was worth at Date. A stock, never a flow.
Summary       One asset's value at a date. Involves names the account. Not a transaction.
Expected Every Weekly
Access        (empty)          — the rows are Sealed by their Atlas target's guidance
Needs Involves   ☑  ← enforced from the first row
```

- **cost.** Two rows in the Streams table. Zero migration.
- **breaks.** `lifeos_rules.money_totals` will read these rows as `balance` and take `max()` of
  them — which for a multi-account series picks *one arbitrary account's* balance, not the total.
  **This is a real breakage and it must be fixed in the same change** (§4.1, `stock_total`). Until
  `stock_total` exists, no `Asset balance` row may be written.
- **alternative.** Reuse `Runway snapshot` for per-account rows: rejected, because that stream's
  declared meaning is *the total* liquid balance, and mixing a total with its own components in one
  stream makes S6 (`Σ liquid accounts = snapshot`) unstateable.

### A3 — `Liability balance` (stream) · **tier (b)**

Identical declaration, `Summary` reading *"One liability's outstanding at a date. Stored positive.
Involves names the account."* Same cost, same breakage, same fix. **Why a second stream rather than
negative values in A2:** §1.2. The sign of a stored number is not a safe place to keep the
difference between an asset and a liability.

### A4 — check `Needs Involves` on `Income` and `Expense` · **tier (a), zero new properties**

- **what it does.** Makes "Filed" unreachable for a money row that names no entity. Converts the
  attribution from a convention the tools hope for into a precondition the workspace enforces.
- **cost.** Four checkboxes. The filing pass already reports unfileable rows rather than guessing
  (`test_filing_pass.py:90-93`), so the pass degrades correctly.
- **breaks.** 997 existing money rows are already `Filed`; checking the box does not retroactively
  unfile them, so the debt is grandfathered rather than created. Say so in the migration note.
- **alternative.** A verifier check only — weaker, because it reports after the fact.

### A5 — four views · **tier (c)**

Specified as queries, not writes (the API is unreachable). The model requires exactly these:
1. `Asset balance` by `Involves`, latest per account, with the as-of date visible.
2. `Liability balance` by `Involves`, latest per account.
3. `Income` and `Expense` for a date range, grouped by `Involves` — the attribution statement.
4. `Asset balance` + `Liability balance` rows whose `Involves` is empty — the unattributed queue.
No dashboard is designed here; these are the reads the figures in §5 are defined over.

### A6 — `lifeos_rules.stock_total()` and a `verify_money.py` · **code, not Notion**

- A **new function beside** `money_totals`, never a branch inside it: group rows by their
  `Involves` target, take the latest `Date` per group, sum across groups, split by stream.
  `money_totals` is not modified.
- **why a new function and not a parameter.** A tool that can sum a balance into a flow must have
  no code path that does. Two functions, two call sites, two guards.
- **cost.** ~40 lines plus tests. No Notion write, so this is executable while the API is down.

### A7 — a new database · **tier (d), examined and not recommended**

**The case for it, stated at full strength.** The brief requires stocks and flows be kept apart *by
construction, not by convention*. Two streams in one table is still convention: `Money Class`
becomes the only thing between a balance and a sum, and the retired `Amount` column is the
documented result of trusting exactly that kind of declaration
(`docs/REGRESSION.md:175`). A separate `Positions` database makes the mixing structurally
impossible — a flow query cannot reach a stock table.

**Why it loses today.**

1. **It buys one thing, and that thing can be had more cheaply.** The construction available
   without a new database is: separate streams, separate functions, and guards that fail when a
   flow stream is passed to `stock_total` or a balance stream to `money_totals` (§6, I2). That is
   a construction — enforced by tests, not by hope — at the cost of ~40 lines instead of a new
   relation, a new data source, a new reader and a migration.
2. **A new database does not remove the "latest per entity" rule.** A positions table has the same
   many-rows-per-entity shape and needs the same grouping logic. It removes the *accidental sum*,
   not the *rule*.
3. **It costs a second relation on the Logbook anyway.** `Logbook.Involves` points at one data
   source. A positions database needs its own relation property on 7,984 rows, a new entry in
   `lifeos_client.DS`, a new reader in `lifeos_rules`, and new guards — plus a decision about which
   of two relations a money row must fill.
4. **The existing finance databases are not a register.** Measured (`db_inventory.json`):
   `Paper Assets` 1 row / 60 props, `Mutual Funds Analyzer` 9 / 50, `Real Estate Evaluator` 2 / 26,
   `Financial Strategies` 29 / 11, `Value Analyzer` 0 / 9. Every one is a **screener or a
   calculator** — inputs and outputs for evaluating one instrument. **None holds a dated series of
   what is owned.** So "reuse one of those instead of a new database" is not available either; the
   choice is genuinely between the Logbook+Atlas route and a new table.

**The trigger that would change this recommendation.** Any one of:
- a balance stream row and a flow row are found summed in any tool's output (a regression guard
  fires, or a number in a reading does not reconcile);
- the operator needs a liability's **maturity or interest rate**, which has no home on an Atlas
  person-and-community table and would otherwise be added there;
- more than ~20 accounts are registered, at which point the per-account latest-date grouping stops
  being readable in a Notion view.

At that point the register becomes a database, and the justification will have evidence behind it
rather than an argument.

**Naming hazard, recorded.** `Profile.Type` is a multi-select that already contains **`Asset`** as
a *trait* (`lifeos_schema.md:44-45`: *"Trait absorbs Capacity and Asset"*). A financial asset must
never be filed as a Profile row called Asset. Hence `Atlas.Type=Account`, per its own contract.

---

## 4 · The mechanics

### 4.1 Stocks

- A balance row is written **once per (entity, date)**. `Key = bal:<account-slug>:<YYYY-MM-DD>`,
  matching the Logbook `Key` contract (*"stable machine key for upsert/dedupe; agents must upsert
  on Key, never insert twice"*, `schema_articulation.json:152-155`). The key makes the duplicate a
  schema fact rather than a hope.
- `stock_total(rows, classes)` → `{asset: X, liability: Y, net: X−Y, per_account: {...}, stale: [...]}`.
  Group by `Involves[0]`; within a group take the row with the greatest `Date ≤ t`; sum across
  groups; **split by the stream's declared class, never by the sign of the value.** A group with no
  `Involves` is returned in `unattributed` and never silently dropped.
- **Staleness is part of the answer.** Each account's as-of date travels with its value. A total
  built from accounts whose latest dates differ by six months is reported with those dates, not as
  a single number. This is the visible-UNKNOWN rule: an assumption written down is fine, the same
  assumption left unstated is a defect.
- `money_totals` is not modified. Its balance branch already does the only correct thing with a
  single-stream balance (`max(balances)[1]`, `lifeos_rules.py:219`) and must remain unable to see
  more than one balance stream.

### 4.2 Flows

- **A transfer is never a gain and never a loss.** It is counted and its gross is reported
  (`money_totals` already does exactly this: `lifeos_rules.py:207-209`). Two rows, one per leg,
  each naming the account it left in `Account`. No transfer row enters the income or expense line —
  guarded at `verify_trajectory.py:359-364`.
- **Where a transfer is actually spending or lending, it stays a transfer.** The 84 person-named
  rows are not reclassified by a tool. The model's answer is that `Involves` on a transfer row
  names the *person* (an Atlas Person), which makes the movement legible as a receivable without
  inventing a new class.
- **Income is attributed to its producer; expense to its consumer.** Both via `Involves`. An
  expense with an empty `Involves` is *living cost* — which is a legitimate value, not a gap; but
  an expense whose `Involves` names a liability is debt service, and one that names an asset is a
  cost of holding it. The three-way split is derivable from the edge and the Atlas target's `Type`.
- **The vehicle is `Account`.** The stock-flow identity is stated per account (S5), which is what
  turns reconciliation from an aggregate claim into a local test.

### 4.3 How a balance relates to the flows around it

The one permitted crossing, and it is subtraction:

```
stock(t₁) = stock(t₀) + Σ flows(t₀, t₁] + valuation_change(t₀, t₁]
```

`valuation_change` has **no source in this system** (§10). So the identity is checked in the only
form available: the **residual**

```
residual = [stock(t₁) − stock(t₀)] − Σ flows(t₀, t₁]
```

is reported as a number, never hidden. A residual of zero over a period means the flows explain the
whole movement. A non-zero residual is either a valuation change or a leak, and the model does not
pretend to know which — it says *"unexplained"*. **The residual is the operational form of the
axis's healing test** ("the accounts reconcile and nothing is leaking"): entropy in the money
substrate is measured as the size of that number.

### 4.4 Amortisation — explicitly deferred, with the boundary stated

**Deferred.** An amortisation schedule needs principal, rate, tenure and EMI. None is held anywhere
in the workspace. The nearest evidence is **4 of 744 expense rows** matching a debt-service name
pattern (`Feb, March and Expenses Installment` ×2, `Final EMI of Power Supply`, and one false
positive on a restaurant name) — too thin to reverse-engineer a schedule from, and inventing one
would be fabrication.

**Not deferred, and the reason it costs nothing:** the *liability balance series* is the same
mechanism as the asset series (A3), and a scheduled repayment simply produces two flows — interest
to `Expense`, principal to `Transfer` — plus a lower `Liability balance` row at the next date. The
schedule lives in the operator's head or a document; the system holds the balance and the flows,
and reconciliation (S3) will show whether they agree. When a real schedule exists, that is the
moment to consider tier (d) for maturity and rate (§3, A7).

### 4.5 Money Class for every stream in the model

| stream | Money Class | why |
|---|---|---|
| `Income` | `income` | unchanged |
| `Expense` | `expense` | unchanged |
| `Transfer` | `transfer` | unchanged; the person-named rows are a population defect, not a class change |
| `Runway snapshot` | `balance` | unchanged; becomes the control total for the liquid subset (I6) |
| `Asset balance` *(new)* | `balance` | a stock at a date |
| `Liability balance` *(new)* | `balance` | a stock at a date, positive, side carried by the stream |

No fifth class. No new `Unit`. No new `Type` — both new streams are `Type=Money`, so the existing
`Dimension` formula derives `resources` with no edit (`schema_articulation.json:113`).

---

## 5 · The figures the system should produce

For each: the formula, the data it needs, and whether it is computable **today**.
Period `P = (t₀, t₁]`. "Today" means from the 997 logged rows, API unreachable.

### 5.1 Net worth — `NW(t)`

```
NW(t) = Σ_a latest(Asset balance Value, a, ≤ t)  −  Σ_l latest(Liability balance Value, l, ≤ t)
```

Needs: ≥1 `Asset balance` row per asset; ≥1 `Liability balance` row per liability; ≥1 Atlas
`Account` per entity. **Computable today: NO.** Zero balance rows carry a Value; zero Atlas
Account rows exist. Missing input: the accounts and one opening value each.

### 5.2 Cashflow over a period

**Stated alternative to operating/investing/financing, and why.** The standard three-way split needs
a purpose classification per row (is this an operating cost or a capitalised one?). The log carries
no such field, and inventing one is the 460-name problem again. The split this system can support
is by **attribution**, which is exactly what the operator asked for:

```
money_in(P)        = Σ Value over Income rows in P                      [produced by asset]
money_out(P)       = Σ Value over Expense rows in P                     [consumed by …]
  ├ consumed by an asset     (Involves → Atlas Account, asset)
  ├ consumed by a liability  (Involves → Atlas Account, liability)   ← debt service
  └ consumed by neither      (Involves empty)                        ← living cost
net_flow(P)        = money_in(P) + money_out(P)
transfer_count(P)  = count of Transfer rows in P
transfer_gross(P)  = Σ |Value| over Transfer rows in P               [never a net]
```

| | computable today |
|---|---|
| `money_in`, `money_out` (all-time and per month) | **YES** — 254,305.37 / −382,611.53 all-time; per-month table in §2.5. **Both are wrong-signed nets** (§2.2): the corrected all-time pair is 256,005.37 / −409,870.53 |
| the attribution split | **NO** — `Involves` is 0/997. Missing input: one relation value per money row |
| `transfer_count`, `transfer_gross` | **YES** — 181 rows, 639,588.24 gross. The gross is the honest number; the net (131,462.24) must never be produced |
| any figure for the last 127 days | **NO** — the log stops at 2026-07-13 |

### 5.3 Liquidity coverage

```
liquidity_coverage(P) = liquid_assets(t₁) / ( |money_out(P)| / months(P) )
```

"Runway, in months." Needs a liquid-asset total (cash + bank + brokerage, i.e. the `Runway
snapshot` concept) and an outflow rate. **Computable today: NO.** The denominator is available
(mean monthly outflow is computable from §5.2); the **numerator is not**, because the single
`Runway snapshot` row's `Value` is null and its amount exists only as prose in its `Summary`
(`"Cron: liquid=Rs 10,074 (SBI 74 + Trading 10,000)."`). Missing input: that one number, and the
series it belongs to.

### 5.4 Debt service

```
debt_service(P) = Σ |Value| over Expense rows in P whose Involves names a liability
debt_service_ratio(P) = debt_service(P) / money_in(P)
```

**Computable today: NO.** 0 of 744 expense rows name a liability; 4 rows match a debt-service *name*
pattern and one of those is a false positive, so even the proxy is 3 rows. Missing input: the
liability entities and the attribution.

### 5.5 Trend

```
trend(figure) = the last k period values with their dates, k ≥ 4, no interpolation
```

**Computable today: NO for any stock** (one balance row exists, undated by value). **YES for the
flow**, over 2022-08 .. 2026-07, with three caveats that must travel with the number: 2025-10 has
no rows at all; 2026-07 has one; and 127 days have elapsed since the last row. A trend drawn
through a four-month gap and a zero-month is not a trend.

### 5.6 How each figure reads against the thesis's three processes

One statement per figure, tested three ways — not three sections, and not three of anything.

| figure | healing (is entropy falling?) | evolution (is throughput rising?) | sophistication (did the subject become the object?) |
|---|---|---|---|
| net worth `NW(t)` | is the residue positive and solvent? | — | — |
| `net_flow(P)` | is the rate covering the drain? | is inflow rising against outflow? | — |
| `residual` (§4.3) | **is it shrinking toward zero?** | — | the residual becoming a tracked number *is* the transition: the accounts stop being kept and start being read |
| attribution split | is debt service falling as a share? | is the share produced by assets rising? | the split itself is the new object — the operator inspects the statement rather than the transactions |
| `mat-operations` link | — | is the machinery producing more residue per unit input? | — |

**Measured today: money has a healing test that cannot be run.** The flow exists (997 rows) but
never reconciles against a stock, because there is no stock. That is the gap this plan closes
first, and it is why the sub-axes document's placement of `resource-systems` (0 evidenced rows) in
`mat-stock` is the independent argument for the register: **the corpus has a stock line and no
evidence under it.**

---

## 6 · The identity checks

A list a test could enforce. "Guard" names what catches a violation today; **NEW** marks a guard
this plan adds.

| # | assertion | guard |
|---|---|---|
| **I1** | every Money row's stream declares a `Money Class` ∈ {income, expense, transfer, balance}; none reads `—` | **exists** — `verify_trajectory.py:330`, backed by `lifeos_rules.stream_class_of` |
| **I2** | no code path sums a balance with a flow, or reads a flow stream through `stock_total` | **exists in part** — `test_each_stream_is_summed_under_its_own_rule` (`tests/test_weekly_rollup.py:111`) asserts `assertNotIn("net", cell)` and `assertNotIn("Runway snapshot", cell["money"])`. **NEW** — `test_stock_total_refuses_a_flow_stream` |
| **I3** | no transfer row contributes to the income line or the expense line | **exists** — `verify_trajectory.py:359-364`; `test_a_movement_is_a_count_and_a_gross_never_a_net` (`tests/test_filing_pass.py:158`) |
| **I4** | `stock(t₁) − stock(t₀) = Σ flows(t₀,t₁] + residual`, and the residual is reported | **NEW** — `verify_money.py`. Unverifiable until a balance series exists |
| **I5** | the net-worth figure is computed by the same function the verifier calls, not recomputed independently | **NEW** — the report and the verifier must both call `stock_total`; a second arithmetic path is the `Amount` failure |
| **I6** | `Σ (liquid Asset balance rows at date d) = Runway snapshot Value at d`, where both exist | **NEW** — `test_the_snapshot_is_the_control_total_for_the_liquid_subset` |
| **I7** | every `Expense` row's Value < 0 and every `Income` row's Value > 0, unless its `Summary` states a reversal | **NEW — and this is the defect fix.** `verify_trajectory.py:336` today asserts only `signed > 0`, which passes with 12 wrong-signed rows and a 25,559.00 misstatement. **This is step 0 of the build order** |
| **I8** | no `(Account, Date)` appears twice in a balance stream; `Key = bal:<slug>:<date>` is unique | **NEW** — key-uniqueness check in `verify_money.py` |
| **I9** | every balance row has exactly one `Involves`, and that Atlas row exists with `Type=Account` | **NEW** — and unenforceable at write time unless `Needs Involves` is checked on A2/A3 |
| **I10** | the four money streams' row counts sum to the money-row count; no money row has two streams | **exists** — `verify_trajectory.py:330` reads the distribution and prints it; the single-stream invariant is the Logbook contract (`schema_articulation.json:139-141`) |
| **I11** | a `balance` stream row is never passed to `money_totals` for summation, and `stock_total` returns the as-of date per account alongside the value | **NEW** — part of I2 |

**The one to build first is I7.** It is the only check on this list that would have caught a live
wrong number, and the number is wrong right now.

---

## 7 · The migration

### 7.1 The 997 rows

**Nothing about their classification migrates.** They already carry `Stream`, `Money Class`,
`Unit`, `Type`, `Date`, `Value` and a `Key` on every row. Three things must happen, in this order:

1. **The twelve wrong-signed rows (§2.2) — operator decision, not a script.** The title is the only
   evidence and it is ambiguous. `migrate_logbook_schema.py:485-488` states the governing rule:
   *"the title is the operator's own text and is never rewritten."* Present the twelve rows with
   their titles and let the operator rule on each. **Do not auto-flip**: a wrong flip is worse than
   the current state because it is invisible.
2. **The `Runway snapshot` row's Value.** Set `10074` from its `Summary`
   (`"Cron: liquid=Rs 10,074 (SBI 74 + Trading 10,000)."`), dated 2026-07-13. This is the **one
   number in the model that a human transcribed from a sentence** and it must be marked as such —
   `Source` is the field for how a row got here, so `Source=Legacy` with the Summary preserved
   verbatim. Do not delete the Summary: it is the audit trail for the only balance figure that
   exists.
3. **Attribution back-fill: mostly impossible, and this must be said plainly.** The log **never
   captured which account a transaction passed through**. It cannot be recovered by a rule. The one
   row that names accounts is the Runway snapshot (SBI, Trading). A merchant→account mapping does
   not exist and cannot be inferred: nothing in a `Zepto Grocery | -80` row says which card paid.
   So: **the attribution series starts forward, not backward.** Back-fill only where a row's own
   `Summary` names the account; leave the rest empty and report the count as the unattributed queue
   (A5 view 4). The classifier precedent is explicit — *"anything the rule cannot place is left
   alone and reported — never guessed, because a wrong subcategory is worse than an empty one"*
   (`stage-diagnostics/tools/classify_streams.py:16-17`).

### 7.2 The `Runway snapshot` stream

**Is it the beginning of a balance series?** It is the beginning of the *control total* series and
it is also, so far, the whole of it. Its declaration: `Value Means` = *"INR liquid balance at the
time of the snapshot."* `Summary` = *"A periodic snapshot of liquid balance, **written by the
weekly cron**. Not a transaction."* `Expected Every` = **`Weekly`**.

**Measured: 1 row, ever — at 2026-07-13, 2026-W29.** Today is 2026-W47. **Eighteen weekly
snapshots are missing**, and the stream has been permanently overdue against its own declared
cadence for four months. Per the Streams contract, `Expected Every` *"drives the Overdue streams
view"* (`schema_articulation.json:61-64`) — so this is already visible to the operator as an
overdue stream, which is the correct behaviour and not a defect in the tooling.

**What it lacks:**

| lacks | consequence | where it is supplied |
|---|---|---|
| a `Value` | the only balance figure in the system is prose | §7.1 step 2 |
| a per-account breakdown in machine-readable form | `SBI 74 + Trading 10,000` is a sentence, so the components cannot be summed, compared or reconciled | `Asset balance` rows (A2) + Atlas accounts |
| a liability side | net worth is unstateable; only "liquid" is | `Liability balance` rows (A3) |
| a cadence | 1 row against a declared `Weekly`; 18 missing | operator, weekly, from the first `Asset balance` date |
| a successor | as a *total* it is the liquid subset, not the whole balance sheet | it is **kept** as the liquid control total, checked by I6 |

**Recommendation: keep the stream, keep its declaration, fix its Value, and stop expecting it to be
the balance series.** It is the one number that can validate the new series (I6). Retiring it would
delete the only independent check on `A(t)` that exists.

---

## 8 · The build order

Smallest sequence that yields a working statement. Steps 0, 3 and 5 are code and **can be done now**;
steps 1, 2 and 4 need the Notion API (`curl` → `000`).

| # | change | tier | makes possible | needs API |
|---|---|---|---|---|
| **0** | Add guard **I7** (sign per class) to `verify_trajectory.py`; it fails on the 12 rows and the failure is the operator's worklist | code | **trustworthy money-in / money-out.** Every later figure reads the expense line; until this lands, every later figure inherits a 25,559.00 error | no |
| **1** | Add `Logbook.Account` (A1); create streams `Asset balance` (A2) and `Liability balance` (A3) with `Money Class=balance`, `Needs Involves` checked; check `Needs Involves` on `Income`/`Expense` (A4) | (a)+(b) | the stock is expressible and the attribution is enforceable at Filing | yes |
| **2** | `lifeos_rules.stock_total()` + `test_stock_total_refuses_a_flow_stream` + `verify_money.py` with I4, I5, I6, I8, I9 | code | **the stock is readable without being summable into a flow.** This is the step that makes the stock/flow split a construction rather than a convention | no |
| **3** | Register the Atlas accounts: one row per account, `Type=Account`, `Key=acct:<slug>` / `liab:<slug>`, `Access=Sealed`. **Seed from the one document that names them** — the Runway Summary names SBI and Trading. Expect **5–10 rows, not 460** | data | the entities the whole model hangs off. The count is small because the *account* set is small even though the *name* set is not (§1.5) | yes |
| **4** | Write the opening position: one `Asset balance` row per account at one date, one `Liability balance` row per liability. **Liabilities come only from the operator** — the transfer log's 84 person-named rows are the only evidence of lending that exists, and they are not proof of a balance | data | `A(t₀)`, `L(t₀)` and **the first net-worth figure this system has ever produced** | yes |
| **5** | The statement tool: per period, `money_in`, `money_out`, the three-way attribution split, `transfer_count/gross`, `A(t)`, `L(t)`, `NW(t)`, and the **residual** | code | the statement exists, and with it the healing test (`residual → 0`) becomes runnable | no |
| **6** | Only now: liquidity coverage (§5.3), debt service (§5.4), per-account reconciliation (S5), and the maturity gap *if* the operator names a decision it changes | code | ALM as a managed gap rather than a reported balance | no |

**Why step 0 is first and not last.** It is one test, it needs no API, and every figure downstream
reads the number it corrects. A statement built on an expense line that silently nets +27,259 of
inflows against outflows is the `Amount` failure in a new place.

**Why step 3 is not "create a category taxonomy".** The measured tail — 460 expense names, 84%
singletons — is a *spending* vocabulary, and this model does not need one. The *balance-sheet*
vocabulary is five to ten accounts. Building the small one first is what keeps the model from
growing a second uncontrolled column.

---

## 9 · The falsifier

An observable result that would show this model is wrong. Four, in descending strength.

1. **The per-account reconciliation never fails.** If `stock(t₁) − stock(t₀) − Σ flows(t₀,t₁] = 0`
   at every date for every account, with no intervention, then the `Account` property (A1) is
   detecting nothing and should be deleted — the aggregate check is the same check at lower cost.
   A guard that has never been seen to fail is not a guard; the same standard applies to an
   attribution that has never been seen to matter.
2. **Two classifications that always agree.** If `Σ (liquid Asset balance at d)` equals the
   `Runway snapshot` Value at every date `d` where both exist, and no decision ever turns on the
   per-account breakdown, then the per-account asset layer carries no information beyond the total
   and collapses to one row per date. I6 is the test; **it must be mutation-tested** — break one
   account's balance, confirm I6 fails, restore it, confirm it passes.
3. **A figure no decision turns on.** After eight periods of `Asset balance` / `Liability balance`
   rows: if no Transfer row, no Expense row, no Trajectory row and no Cadence review references the
   net-worth figure, the liability stream is deadweight and `mat-stock` is being read by nobody.
   The observable is a search, not an opinion.
4. **The attribution cannot be filled.** If the operator cannot, for one month, name which asset
   produced that month's income using only `Involves` values, then "which asset" is the wrong
   question at that resolution — most likely the account set is too fine, or income genuinely has no
   single producer. The model's answer would then be a coarser attribution, not a bigger one.

**The structural falsifier for the whole subsystem:** the thesis says wealth is the residue of
systems that work. If `mat-stock` is positive and rising while `mat-operations` shows no throughput
gain — the machinery is not what produced the residue — then this model is measuring the residue
correctly and attributing it wrongly, and the join between §5 and `mat-operations` is the defect.

---

## 10 · What is deferred, and why

| deferred | reason | what it depends on |
|---|---|---|
| **Investment portfolio analytics** (returns, alpha, beta, XIRR, allocation) | requires a **valuation change** term, which requires a price series per holding per date. The workspace holds none. The six finance-adjacent databases (`Paper Assets` 1 row, `Mutual Funds Analyzer` 9, `Real Estate Evaluator` 2, `Financial Strategies` 29, `Value Analyzer` 0) are **screeners and calculators**, not registers, and hold no dated series of what is owned | a price/NAV source outside the log, and a register to attach it to |
| **Tax** | no tax rows, no jurisdiction or assessment-year field, no TDS or deduction attribution. `Period` is an ISO week, which is not a tax period. Computing a liability from the log would be invention | a tax-year dimension and a rule set, neither of which the log carries |
| **Multi-currency** | measured: **996 of 997 money rows carry `Unit=INR`; 1 carries no unit at all.** A second currency has no rate source in the log and no date-of-conversion rule. Adding one now would create a mixed-unit sum — the exact class of error `Unit` exists to prevent | a rate source and a conversion-date rule |
| **Forecasting** (runway projection, cashflow prediction) | the balance series will begin at one date. A forecast fitted to one point is fabrication, and a forecast fitted to 18 missed weekly snapshots is worse | ≥ 2 periods of `Asset balance` rows, and a cadence actually kept |
| **Amortisation schedules** | needs principal, rate, tenure, EMI; the log holds none; 4 of 744 expense rows even name debt service | §4.4, and the tier-(d) trigger in §3 A7 |
| **Maturity gap / interest-rate gap analytics** | the ALM *gap* needs a maturity date per liability. No such field exists on Atlas, and adding `Maturity`/`Rate` to a person-and-community table to serve ~10 accounts is the wrong trade | the tier-(d) decision. **This is the most likely first trigger for a new database** |
| **`mat-operations` attribution of flows** | expressible — `Involves` accepts any Atlas entity — but Atlas has no *project* kind (`Type` = Person \| Organization \| Community \| Account \| Place), and `Area` is a constant `Finance` on all 997 money rows. So flows can be attributed to a person or an organisation today, and to a project only once a project has an entity | a project entity kind, which is the **taxonomy sibling's** decision, not mine |
| **A spend-category taxonomy** | 460 distinct names, 84% singletons, top-20 covering 32%. A category column over that tail is an uncontrolled second vocabulary — the `Amount` failure with strings | nothing; it should stay deferred. The operator's own declaration puts the category in `Name` |
| **Repairing the 84 person-named transfer rows** | a transfer between the owner's own accounts and a movement to a person are different objects, and only the operator knows which each row was | an operator ruling per row, or 84 rulings. Not a script's decision |
| **Back-filling attribution on the 997 rows** | the log never captured the account; it is unrecoverable, not merely unparsed (§7.1.3) | re-supply, going forward |

### 10.1 Dependencies on the sibling records

- **Taxonomy.** This document assumes `mat-stock` = *"assets over liabilities at a date"* and
  `mat-flow` = *"inflow against outflow per period"*, with both carrying the **healing** test
  (`2026-11-17-sub-axes-for-ratification.md` §3). The model needs no distinction those three cells
  lack **except one**: there is no cell for *"which balance-sheet entity"*. That is not a missing
  sub-axis — it is a **relation, not a coordinate** — so it is added as `Involves`/`Account`
  rather than as a taxonomy change. Recorded here because it is the one place the model reaches
  outside the ratified cells.
- **The three processes are questions, not sections.** This document has **one statement per
  figure** (§5.6), tested three ways. It creates no healing/evolution/sophistication split in the
  schema, no three streams, no three views. Money's *healing* reading is the residual (§4.3);
  *sophistication* is the residual becoming a tracked number rather than an unnoticed one.
- **Denominators.** Every share in this document names its base. The 997 money rows are the base
  for all money percentages, and they are **997 of 7,984 Logbook rows** — a different denominator
  from the classified-rows figure used elsewhere, and the money spine is fully classified
  (997/997 carry a `Money Class`), so the classified/unclassified split does not apply inside it.
- **Command centre.** The four views in A5 are the only surfaces this model requires. Anything
  beyond them belongs to the command-centre record.

### 10.2 What this document does not do

It writes nothing to Notion (API unreachable, verified `000`). It creates no new `Money Class`, no
new `Type`, no new `Unit`, no new database. It does not classify a single existing row, does not
repair the twelve wrong-signed rows, and does not estimate net worth, liquidity or debt service.
Every figure it reports as uncomputable is reported with the input that would make it computable.

---

## 11 · What this document asks the operator for

1. **Ratify the six additions** (§3): `Logbook.Account`; streams `Asset balance` and
   `Liability balance`; `Needs Involves` on `Income`/`Expense`; the four views; and
   `stock_total()` with its guards.
2. **Rule on the twelve wrong-signed rows** (§2.2) — reversal or typo, per row.
3. **Name the accounts.** Five to ten. The Runway Summary already names two.
4. **Name the liabilities**, with an opening balance each. This is the input nothing in the
   workspace can supply.
5. **Note the tier-(d) trigger** (§3 A7) and confirm that a maturity/rate field belongs off Atlas
   when the first liability is registered — which is the most likely point at which the register
   becomes a database.

## 12 · Revisions

- 2026-11-17: created.