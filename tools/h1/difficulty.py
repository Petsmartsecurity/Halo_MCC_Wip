"""Campaign difficulty of a telemetry run (PLAN 5.5). The launcher writes a `difficulty` field on `mission_load` lines
("easy"/"normal"/"heroic"/"legendary", or the raw number for any other value; absent when unreadable or in logs
written before PLAN 5.5). A log without the field is a Normal run (the user played Normal). Easy counts equal Normal
in the engine but stays its own group here: the field says what was played."""
NAMES = ('easy', 'normal', 'heroic', 'legendary')
DEFAULT = 'normal'


def run_difficulty(e):
    """Group name for a mission_load event."""
    v = e.get('difficulty')
    if isinstance(v, bool) or v is None:
        return DEFAULT
    if isinstance(v, int):
        return NAMES[v] if 0 <= v < len(NAMES) else str(v)
    if isinstance(v, str) and v.strip():
        return v.strip().lower()
    return DEFAULT


def run_difficulties(events):
    """{(file, gen): group} for every mission_load run in `events`."""
    return {(e.get('_file'), e.get('gen')): run_difficulty(e) for e in events if e.get('ev') == 'mission_load'}


def filter_events(events, difficulty=DEFAULT):
    """Events of the runs played on `difficulty`, plus events outside any run (session, pipe before the first load).
    Needs a list (two passes)."""
    runs = run_difficulties(events)
    return [e for e in events if runs.get((e.get('_file'), e.get('gen')), difficulty) == difficulty]
