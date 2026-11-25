---
status: proposed
date: 2026-11-25
description: "The suite's red rows at a clean HEAD, so a change can be told from the baseline."
tags: [baseline, tests]
---

# The baseline: 44 red rows at a clean HEAD

Measured at **`34c664e`** in a `git worktree` (a clean checkout, no dirty files), with
`python3 -m unittest discover -s tests -t .`: **3501 tests, 25 failures + 20 errors + 26 skipped**
in the working tree, and **44** red rows at HEAD. The working tree's 45th is a peer's in-flight
change, not the baseline.

**The rule this file carries:** a row may not add a red that is not on this list. A row not on the
list that appears after `34c664e` is new; one that was already there is **unknown, not new** — the
manifest is a floor, not a ceiling.

Regenerate with:

```sh
git worktree add -q --detach /tmp/holon-head HEAD
cd /tmp/holon-head && python3 -m unittest discover -s tests -t . 2>&1 | grep -E '^(FAIL|ERROR):' | sort
```

## How to read the rows, not just count them

The 44 are not one problem. Read by the family the test name belongs to, they cluster into five
classes, and only two of them are load-bearing:

| class | rows | what it means when it moves |
|---|---|---|
| **index / knowledge-base corpus** (`test_the_index_*`, `test_precedents_*`, `test_find_retrieves_*`, `test_the_build_*`, `test_a_brief_carries_the_precedent_*`) | 9 | a change to `holon/capabilities/memory.py` or its schema. |
| **schema, authority and install** (`test_is_production_*`, `test_every_command_declares_*`, `test_planners_*`, `test_the_distribution_passes_*`, `test_the_bots_answerer_*`, the Chair-key rows) | 17 | the kernel's own contract. The largest class, and the one that gates a deploy. |
| **agnosticism pack** (`test_a_literal_*`, `test_a_collision_word_*`, `test_prose_inside_an_fstring_*`, the flag and learning rows) | 8 | prose that reads as a literal it is not, and the memory flags. |
| **memory lifecycle sweep** (`test_a_sweep_*`, `test_the_sweep_*`, `test_by_state_groups_rows`) | 6 | the retention sweep's behaviour, not its structure. |
| **doctor / heartbeat** (`test_a_healthy_instance_*`, `test_a_stamp_younger_*`, `test_a_skipped_firing_*`) | 4 | what the heartbeat sees every two minutes. |

**The two that matter:** `test_the_distribution_passes_its_own_rubric` and
`test_every_command_declares_an_actor_class`. Neither can be waived by a scrub or a fixture fix,
so if either appears in a new red, the change is yours to answer. The other 42 may be set aside
until a real run makes them matter — which is the whole difference between a floor and a ceiling.

## The rows

```
ERROR: test_a_brief_carries_the_precedent_section_and_a_missing_index_fails_open
ERROR: test_a_collision_word_is_still_skipped
ERROR: test_a_literal_that_has_a_constant_is_reported_and_names_it
ERROR: test_a_literal_with_no_importable_member_is_not_reported
ERROR: test_a_row_whose_runs_still_succeed_keeps_the_flag
ERROR: test_a_row_with_no_successful_runs_loses_the_flag
ERROR: test_a_sweep_with_one_row_does_not_spin
ERROR: test_by_state_groups_rows
ERROR: test_find_retrieves_by_mechanism_and_show_resolves_the_hit
ERROR: test_is_production_is_false_while_testing
ERROR: test_is_production_is_true_after_the_flip
ERROR: test_nothing_tracked_is_also_ignored
ERROR: test_precedents_is_a_capped_cut_not_the_corpus
ERROR: test_prose_inside_an_fstring_is_still_skipped
ERROR: test_the_build_counts_the_corpus_it_actually_indexed
ERROR: test_the_build_refuses_a_ledger_row_naming_a_missing_guard
ERROR: test_the_exemption_downgrades_even_on_a_universal_checkout
ERROR: test_the_index_is_derived_and_rebuildable
ERROR: test_the_precedent_cut_respects_the_recall_floor
ERROR: test_the_real_schema_has_reads
ERROR: test_the_sweep_is_a_noop_before_the_interval_elapses
ERROR: test_the_sweep_is_disabled_when_every_h_is_zero
ERROR: test_the_sweep_quarantines_an_orphan_when_due
ERROR: test_the_sweep_visits_every_row_eventually
FAIL: test_a_closed_departments_vacancy_is_not_an_error
FAIL: test_a_dispatch_that_dies_leaves_a_row_saying_so
FAIL: test_a_doctor_incident_closed_by_hand_is_waived_not_warned
FAIL: test_a_healthy_instance_is_clean_once_the_chair_key_exists
FAIL: test_a_malformed_learning_is_dropped
FAIL: test_a_skipped_firing_is_read_by_the_doctor
FAIL: test_a_stamp_younger_than_the_threshold_is_not_stale
FAIL: test_a_widened_head_picks_up_the_plans_already_waiting
FAIL: test_every_command_declares_an_actor_class
FAIL: test_no_remediation_names_a_command_whose_gate_would_refuse_it
FAIL: test_no_test_process_writes_chair_keys_into_the_real_key_dir
FAIL: test_no_test_reads_a_repository_tree_through_a_relative_path
FAIL: test_open_mode_until_init_then_the_chair_key_is_required
FAIL: test_planners_are_told_the_grade_floor_and_the_approver
FAIL: test_the_bots_answerer_is_read_only
FAIL: test_the_distribution_passes_its_own_rubric
FAIL: test_the_install_template_for_cloudflared_has_one_too
FAIL: test_the_live_schema_is_what_the_answerer_sees
FAIL: test_the_pack_is_registered_and_the_real_corpus_has_no_pair
FAIL: test_the_round_sequence_has_no_gaps
```
