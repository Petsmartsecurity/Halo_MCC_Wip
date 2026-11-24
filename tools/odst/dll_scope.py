"""Static look at an MCC engine DLL (halo3odst.dll / halo3.dll): PE layout, exports, script-function-table entries for
chosen names (string -> 8-byte pointer to it in .rdata -> neighbouring qwords). Read-only; stdlib only.
Usage: python -I dll_scope.py <dll> [name ...]   (default names: the set below)"""
import struct, sys

NAMES = ['game_won', 'game_lost', 'ai_kill', 'ai_kill_silent', 'ai_erase', 'ai_erase_all', 'ai_place', 'ai_living_count',
         'unit_kill', 'object_destroy', 'cinematic_set_title', 'game_level_advance', 'game_level_prepare',
         'prepare_game_level', 'data_mine_set_mission_segment', 'gp_notify_beacon_found', 'gp_notify_audio_log_accessed',
         'game_insertion_point_unlock', 'switch_zone_set', 'game_save', 'player_check_for_location_achievement',
         'pda_activate_beacon', 'achievement_grant_to_player', 'game_award_level_complete_achievements']


def pe_info(d):
    pe = struct.unpack_from('<I', d, 0x3C)[0]
    nsec, = struct.unpack_from('<H', d, pe + 6)
    ts, = struct.unpack_from('<I', d, pe + 8)
    opt = struct.unpack_from('<H', d, pe + 20)[0]
    base, = struct.unpack_from('<Q', d, pe + 24 + 24)
    entry, = struct.unpack_from('<I', d, pe + 24 + 16)
    soi, = struct.unpack_from('<I', d, pe + 24 + 56)
    secs = []
    o = pe + 24 + opt
    for i in range(nsec):
        nm = d[o:o + 8].rstrip(b'\0').decode()
        vs, va, rs, raw = struct.unpack_from('<IIII', d, o + 8)
        secs.append((nm, va, vs, raw, rs)); o += 40
    exp_rva, exp_sz = struct.unpack_from('<II', d, pe + 24 + 112)
    return pe, ts, base, entry, soi, secs, exp_rva


def rva2off(secs, rva):
    for nm, va, vs, raw, rs in secs:
        if va <= rva < va + max(vs, rs):
            return rva - va + raw
    return None


def exports(d, secs, exp_rva):
    o = rva2off(secs, exp_rva)
    n, = struct.unpack_from('<I', d, o + 24)
    names_rva, = struct.unpack_from('<I', d, o + 32)
    out = []
    for i in range(n):
        r, = struct.unpack_from('<I', d, rva2off(secs, names_rva) + 4 * i)
        p = rva2off(secs, r)
        out.append(d[p:d.index(b'\0', p)].decode())
    return out


def main(argv):
    d = open(argv[0], 'rb').read()
    pe, ts, base, entry, soi, secs, exp = pe_info(d)
    print(f'size {len(d)} ts {ts} base {base:#x} entry {entry:#x} sizeofimage {soi:#x}')
    for s in secs:
        print('  sec %-8s rva %#x vsize %#x raw %#x rsize %#x' % s)
    print('exports', exports(d, secs, exp))
    rd = next(s for s in secs if s[0] == '.rdata')
    rd_off, rd_sz, rd_va = rd[3], rd[4], rd[1]
    for nm in (argv[1:] or NAMES):
        needle = b'\0' + nm.encode() + b'\0'
        i = d.find(needle, rd_off, rd_off + rd_sz)
        if i < 0:
            print(f'{nm}: string MISSING'); continue
        srva = rd_va + (i + 1 - rd_off)
        ptr = struct.pack('<Q', base + srva)
        j = d.find(ptr, rd_off, rd_off + rd_sz)
        hits = []
        while j >= 0 and len(hits) < 4:
            hits.append(j); j = d.find(ptr, j + 1, rd_off + rd_sz)
        line = f'{nm}: str rva {srva:#x}; table refs ' + ', '.join(f'{rd_va + h - rd_off:#x}' for h in hits)
        if hits:
            h = hits[0]
            q = struct.unpack_from('<8Q', d, h - 8)
            line += ' | qwords@-8: ' + ' '.join(f'{x:#x}' for x in q)
        print(line)


if __name__ == '__main__':
    main(sys.argv[1:])
