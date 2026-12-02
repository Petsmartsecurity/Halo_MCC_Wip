"""Shared scenario-script helpers (8.REACH.1): the script-node walk and the English locale read that H2/H3 (walk) and
H3/ODST (locale) each had a copy of. Per-game files keep their block offsets and node struct layouts. Stdlib only."""
import struct

NULL = 0xFFFFFFFF
NODE_GROUP = 8
# node tuple: (salt, opcode, value type, node type, next datum, string offset, value, ...); indexes 3/4/6 are used here


def script_owners(scripts, nodes, node_group=NODE_GROUP, follow_types=None):
    """{node index: set(script idx)} for every node reachable from a script's root: follow `next` (nd[4]) and, for the
    node types in `follow_types` (default: the group type 8), the value as a child (nd[6]). Reach also follows type 10
    (script call), pass follow_types=(8, 10)."""
    follow = tuple(follow_types) if follow_types else (node_group,)
    ec = len(nodes)
    owners = {}
    for s in scripts:
        stack = [s['root'] & 0xFFFF] if s['root'] != NULL else []
        seen = set()
        while stack:
            q = stack.pop()
            if q in seen or q >= ec:
                continue
            seen.add(q)
            owners.setdefault(q, set()).add(s['idx'])
            nd = nodes[q]
            if nd[4] != NULL:
                stack.append(nd[4] & 0xFFFF)
            if nd[3] in follow and nd[6] != NULL:
                stack.append(nd[6] & 0xFFFF)
    return owners


def english(m, locale_off=24, encoding='latin1'):
    """{stringid value: text} of the English locale table (language 0) of a Gen3Map: matg + locale_off = {count, size,
    indices offset, strings offset} (section-3 addresses), entries {stringid, offset}; first entry per id wins.
    Reach: encoding='utf-8' (reach-scoping section 3)."""
    (g,) = m.find('matg')
    cnt, _size, io, so = struct.unpack_from('<4i', m.m, g['off'] + locale_off)
    fio, fso = m.s2f(3, io), m.s2f(3, so)
    out = {}
    for i in range(cnt):
        sid, o = struct.unpack_from('<Ii', m.m, fio + 8 * i)
        if o >= 0 and sid not in out:
            out[sid] = m.cstr(fso + o, 4096, encoding)
    return out
