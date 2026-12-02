"""Shared mission-table helpers (8.REACH.1): the parts of tools/h2|h3|odst/build_missions.py that were copies.
Per-game files keep their layout tables, K_ORDER and rules. Stdlib only; loaded by path (python -I has no sys.path)."""
import json, pathlib


def strip_line_comments(text):
    """The MCC BuiltInData json files have // comments; a string-aware scan keeps URLs intact."""
    out, i, in_str = [], 0, False
    while i < len(text):
        c = text[i]
        if in_str:
            out.append(c)
            if c == chr(92):
                out.append(text[i + 1]); i += 1
            elif c == '"':
                in_str = False
        elif c == '"':
            in_str = True; out.append(c)
        elif text.startswith('//', i):
            while i < len(text) and text[i] != '\n':
                i += 1
            continue
        else:
            out.append(c)
        i += 1
    return ''.join(out)


def campaign(mcc, json_name):
    """The 'CampaignMaps' list of <MCC>/data/BuiltInData/<json_name> (MCC menu order)."""
    raw = (pathlib.Path(mcc) / 'data' / 'BuiltInData' / json_name).read_bytes().decode('utf-8-sig')
    return json.loads(strip_line_comments(raw))['CampaignMaps']


def display_name(prefix, map_id, overrides=None):
    """'_map_id_halo3_' + 'the_ark' -> 'The Ark'; `overrides` maps a full map id to a fixed name."""
    if not map_id.startswith(prefix):
        raise ValueError(map_id)
    if overrides and map_id in overrides:
        return overrides[map_id]
    return map_id[len(prefix):].replace('_', ' ').title()


def to_json(data):
    return json.dumps(data, indent=1, sort_keys=True, ensure_ascii=True) + '\n'


def write_or_check(text, out, check):
    """--check: exit code 1 if `out` differs from `text` (bytes); else write it. Returns the exit code."""
    out = pathlib.Path(out)
    if check:
        if not out.exists() or out.read_bytes() != text:
            print(f'DRIFT: {out} differs from the maps')
            return 1
        print('ok: missions.json up to date')
        return 0
    out.write_bytes(text)
    return 0
