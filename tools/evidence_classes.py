"""The evidence-class taxonomy (2026-11-18), as data and a few functions.

WHY THIS EXISTS. The four journal genres were induced from an 86-entry markdown journal and then
generalised to the whole Logbook. Measured against the live schema, the genre model's actual
coverage is 2 rows in 4,871 (0.04%) -- the seven mind/spirit streams hold two rows, both Dream.
The journal corpus it came from is markdown with `channel: mind` and is not in those streams at all.

WHAT REPLACES THEM. Three slots, of which the first two are DERIVED and the third is a
sub-vocabulary:

  evidence class    measured | mixed | narrated            derived, f(stream, has_prose)
  reading plan      axis (4) . line (15) . unit (5) . role (2)   derived, f(stream)
  narrative kind    review | dream | relapse | practice      derived from the stream; one operator
                                                              flag where no stream owns it

THE POINT OF DERIVING IT. Every row is exactly one class, and no row's class is an operator
choice. That deletes a capture-time decision rather than adding one: the operator picks a stream
and the class follows. A rule the operator can correct in a table is a rule; a rule only a tool
knows is a secret (lifeos_rules.py:20-21).

THE STREAMS BELOW ARE THE SPEC'S OWN MAPPING, NOT MINE. Every tuple is transcribed from
docs/design/2026-11-18-the-evidence-class-taxonomy.md section 3, which measured 19 measured /
16 mixed / 6 narrated and flags three rows as resting on judgement rather than measurement.
check_stream_map.py re-derives the counts from the document so the table cannot drift silently.

WHAT IS NOT SETTLED. The spec says plainly that the class of the 16 mixed streams is the least
secure part of the document (its section 8). This module encodes the mapping as specified; it does
not claim the mapping is correct.
"""

from __future__ import annotations

MEASURED, MIXED, NARRATED = "measured", "mixed", "narrated"
EVIDENCE_CLASSES = (MEASURED, MIXED, NARRATED)

# stream -> (axis, line, unit, evidence_class, role)
STREAM_PLAN = {
    'Sleep': ("A1", 'vitality', 'span', 'measured', 'owns'),
    'Nap': ("A1", 'vitality', 'span', 'measured', 'owns'),
    'Sleep session': ("A1", 'vitality', 'span', 'mixed', 'owns'),
    'Workout': ("A1", 'form', 'event', 'measured', 'owns'),
    'Meal': ("A1", 'vitality', 'event', 'mixed', 'owns'),
    'Vitals': ("A1", 'vitality', 'event', 'measured', 'owns'),
    'Symptom': ("A1", 'vitality', 'event', 'mixed', 'owns'),
    'Recreation': ("A1", 'rest', 'event', 'measured', 'owns'),
    'Travel': ("A1", 'rest', 'event', 'measured', 'owns'),
    'Chores': ("A4", 'operations', 'span', 'mixed', 'owns'),
    'Reels': ("A2", 'attention', 'event', 'measured', 'derives'),
    'Videos': ("A2", 'attention', 'event', 'measured', 'derives'),
    'Anime': ("A2", 'attention', 'event', 'measured', 'derives'),
    'Series': ("A2", 'attention', 'event', 'measured', 'derives'),
    'Gaming': ("A2", 'attention', 'event', 'measured', 'derives'),
    'Social Media': ("A2", 'attention', 'event', 'measured', 'derives'),
    'Media': ("A2", 'attention', 'event', 'measured', 'derives'),
    'Mood': ("A2", 'emotion', 'day', 'mixed', 'owns'),
    'Reflection': ("A2", 'cognition', 'episode', 'narrated', 'owns'),
    'Learning': ("A2", 'cognition', 'span', 'mixed', 'owns'),
    'Decision': ("A2", 'conation', 'episode', 'narrated', 'owns'),
    'Friction': ("A2", 'conation', 'episode', 'narrated', 'owns'),
    'Practice': ("A2", 'conation', 'episode', 'narrated', 'owns'),
    'Meditation': ("A2", 'meaning', 'event', 'mixed', 'owns'),
    'Dream': ("A2", 'meaning', 'episode', 'narrated', 'owns'),
    'Frame revision': ("A2", 'meaning', 'episode', 'narrated', 'owns'),
    'Socialize': ("A3", 'bond', 'span', 'mixed', 'owns'),
    'Connection': ("A3", 'bond', 'event', 'mixed', 'owns'),
    'Meeting': ("A3", 'bond', 'span', 'mixed', 'owns'),
    'Community': ("A3", 'community', 'event', 'mixed', 'owns'),
    'Income': ("A4", 'earning', 'event', 'measured', 'owns'),
    'Expense': ("A4", 'stewardship', 'event', 'measured', 'owns'),
    'Transfer': ("A4", 'stewardship', 'event', 'measured', 'owns'),
    'Runway snapshot': ("A4", 'stewardship', 'balance', 'measured', 'owns'),
    'Skill': ("A4", 'craft', 'event', 'measured', 'owns'),
    'Work session': ("A4", 'craft', 'span', 'mixed', 'owns'),
    'Build or audit': ("A4", 'craft', 'span', 'mixed', 'owns'),
    'Milestone': ("A4", 'craft', 'event', 'mixed', 'owns'),
    'System build': ("A4", 'operations', 'span', 'mixed', 'owns'),
    'Agent run': ("A4", 'operations', 'event', 'measured', 'owns'),
    'World': ("A4", 'operations', 'event', 'mixed', 'owns'),
}


def plan_for(stream):
    """(axis, line, unit, evidence_class, role) for a stream.

    Raises KeyError on an unknown stream rather than guessing: a stream with no mapping has no
    reading plan, and inventing one would put rows on a line nobody chose.
    """
    try:
        return STREAM_PLAN[stream]
    except KeyError:
        raise KeyError(
            "%r is not one of the %d mapped streams; a stream with no mapping has no reading plan"
            % (stream, len(STREAM_PLAN))) from None


def evidence_class(stream):
    """The class of every row in this stream: measured, mixed or narrated.

    Not a per-row choice. The row inherits its stream's class, which is what makes the parse
    mechanism decidable without asking the operator anything at capture time.
    """
    return STREAM_PLAN[stream][3]


def line_for(stream):
    """The developmental line this stream's rows are evidence for."""
    return STREAM_PLAN[stream][1]


def axis_for(stream):
    """The quadrant (A1-A4) this stream's rows report on."""
    return STREAM_PLAN[stream][0]


def unit_for(stream):
    """What one row of this stream counts. Not week, which no stream needs (0 of 41)."""
    return STREAM_PLAN[stream][2]


def role_for(stream):
    """owns (the stream is the primary evidence) or derives (a subtractor).

    The subtractors are all attention: Reels, Videos, Anime, Series, Gaming, Social Media, Media.
    They derive the line's reading by subtraction -- hours not spent on a chosen object -- so they
    are evidence for attention while not being something the operator chose to do.
    """
    return STREAM_PLAN[stream][4]


def split(streams):
    """Map each class to the streams in it, so a caller can report the distribution."""
    out = dict((c, []) for c in EVIDENCE_CLASSES)
    for s in streams:
        out[evidence_class(s)].append(s)
    return out
