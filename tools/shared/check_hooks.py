"""The one offline hook-symbol checker (all games, one gate).
Usage: python -I check_hooks.py <mcc_ap_src> <mcc_install> [--write]
Reads every hook signature (string or byte-array+mask) and the per-game fact tables (RipLoad/RipOp anchors, call-site
offsets, caller counts, struct constants, enum/kPatName/kPatText/kDetours order) from the fork's C++ and checks them
against the installed game DLL, opened `rb` only:
  1. every signature matches exactly once in the module its file scans (KNOWN_AMBIGUOUS is empty since ADR-002);
  2. for files in SPECS (kill_hook.cpp, h2_observe.cpp, h3_observe.cpp): the facts above resolve as the C++ says, and the
     resolved symbols equal the baseline data/<game>/*_symbols.json (--write re-records them after a verified MCC update).
Adding a game = one SPECS entry; the engine is shared."""
import json, pathlib, re, struct, sys
sys.path.insert(0, str(pathlib.Path(__file__).parent))
import sigscan

ROOT = pathlib.Path(__file__).parents[2]
MODULES = {'halo1': 'halo1/halo1.dll', 'halo2': 'halo2/halo2.dll', 'halo3': 'halo3/halo3.dll',
           'halo3odst': 'halo3odst/halo3odst.dll', 'haloreach': 'haloreach/haloreach.dll',
           'halo4': 'halo4/halo4.dll', 'exe': 'MCC/Binaries/Win64/MCC-Win64-Shipping.exe'}
TOKEN = r'(?:[0-9A-Fa-f]{2}|\?\??)'
STR_PAT = re.compile(r'"(%s(?: +%s){3,} *)"' % (TOKEN, TOKEN))          # "48 8B ? ..." (>= 4 tokens)
ARR_PAT = re.compile(r'(\w+)\[\]\s*=\s*\{([^}]*)\};\s*static const char (\w+)\[\]\s*=\s*((?:"[x?]*"\s*(?://[^\n]*)?\s*)+);')
KNOWN_AMBIGUOUS = set()  # add (file, module) only together with an ADR
SCAN_LIMIT = 200
EXEC = 0x20000000
LE = lambda v: struct.pack('<I', v)

# ---- per-game fact tables -------------------------------------------------------------------------------------
# funcs: pattern k<Name>Pattern -> suffix <Name> (aliases: suffix -> Name) used by RipLoad names k..From<Suffix>.
# calls: (caller, call-offset const, callee, return-offset const or None, baseline key or None): E8 at caller+off -> callee.
# callers: (callee, caller-count const, baseline key for the one undeclared caller's return address or None).
# table: (enum, pattern, kPatName entry, detour or None): the source tables must list them in exactly this order.
H3_BODY = [  # (struct const, function, bytes examined, how the const appears in the code bytes)
    ('kActorSize', 'Died', 0x200, 'le'), ('kGWon', 'Won', 0x100, 'le'), ('kGDifficulty', 'Diff', 0x30, 'le'),
    ('kTlsGlobals', 'Diff', 0x30, 'mov_edx'), ('kGMode', 'Diff', 0x30, 'cmp_cl'), ('kGActive', 'json:game_globals_valid', 0x40, 'le')]
# Reach (no difficulty / mode function among its patterns): the same kind of check against the bytes of the functions that use each constant.
REACH_BODY = [
    ('kActorSize', 'Died', 0x200, 'le'), ('kGWon', 'WonImpl', 0x100, 'le'), ('kGWinTime', 'WonImpl', 0x100, 'le'), ('kGMode', 'WonImpl', 0x40, 'cmp_r8'),
    ('kGActive', 'Globals', 0x40, 'le'), ('kTlsGlobals', 'Globals', 0x40, 'mov_r8d'), ('kGWonMark', 'Won', 0x60, 'le'),
    ('kChapterStore', 'Title', 0x100, 'le'), ('kTlsChapter', 'Title', 0x100, 'le'),
    ('kGDifficulty', 'json:game_difficulty_get', 0x40, 'le'), ('kGType', 'json:game_type_reader', 0x80, 'le'),
    # skull lock (8.REACH.SK4): options + 0x1D8 -> G + 0x1EAC8 in skull_apply; G + 0x1EAC8 in skull_enable; the options game type is the one game_type_reader reads from G
    ('kOptsSkull', 'SkullApply', 0x100, 'le'), ('kGSkull', 'SkullApply', 0x100, 'le'), ('kGSkull', 'SkullEnable', 0x60, 'le')]
SPECS = {
    'kill_hook.cpp': dict(
        module='halo1', baseline='h1/ce_symbols.json',
        aliases={'Died': 'ActorDied', 'Cnt': 'AiCount', 'Erase': 'ActorErase', 'Unit': 'UnitDeath'}),
    'h2_observe.cpp': dict(
        module='halo2', baseline='halo2/h2_symbols.json',
        calls=[('UnitDie', 'kUnitDieCallOffset', 'Died', 'kUnitDieKillRetOffset', 'killRet'),
               ('StartForMap', 'kStartCallOffset', 'GameStart', 'kStartRetOffset', 'loadRet'),
               ('SkullClaim', 'kSkullNotifyCallOffset', 'ClaimNotify', 'kSkullNotifyRetOffset', 'claimRet')],
        callers=[('GameStart', 'kGameStartCallSites', 'resetRet'), ('ClaimNotify', 'kClaimNotifyCallSites', None),
                 ('SkullClaim', 'kSkullClaimCallSites', None), ('SkullApply', 'kSkullApplyCallSites', None),
                 ('SetSkulls', 'kSetSkullsCallSites', None)],
        table=[('P_GAME_START', 'kGameStartPattern', 'game_start', 'DetourGameStart'),
               ('P_START_FOR_MAP', 'kStartForMapPattern', 'game_start_for_map', 'DetourStartForMap'),
               ('P_COMPLETE', 'kCompletePattern', 'level_complete', 'DetourComplete'),
               ('P_TITLE', 'kTitlePattern', 'cinematic_title', 'DetourTitle'),
               ('P_SHELL', 'kShellPattern', 'shell_message', 'DetourShell'),
               ('P_DIED', 'kDiedPattern', 'actor_died', 'DetourDied'),
               ('P_SKULL_CLAIM', 'kSkullClaimPattern', 'skull_claim', 'DetourSkullClaim'),
               ('P_CLAIM_NOTIFY', 'kClaimNotifyPattern', 'claim_notify', 'DetourClaimNotify'),
               ('P_SKULL_APPLY', 'kSkullApplyPattern', 'skull_apply_opts', 'DetourSkullApply'),
               ('P_SET_SKULLS', 'kSetSkullsPattern', 'set_active_skulls', 'DetourSetSkulls'),
               ('P_UNIT_DIE', 'kUnitDiePattern', 'unit_die', 'DetourUnitDie'), ('P_CACHE', 'kCachePattern', 'cache_finish', None),
               ('P_DIFF', 'kDifficultyPattern', 'difficulty', None),
               ('P_SKULL_QUERY', 'kSkullQueryPattern', 'skull_active_query', None),
               ('P_SHELL_CMD', 'kShellStringCmdPattern', 'shell_string_cmd', None),
               ('P_SETTINGS', 'kSettingsPattern', 'settings_start', None),
               ('P_PLAYERS', 'kPlayersPattern', 'players_list', None), ('P_CINEMATIC', 'kCinematicPattern', 'cinematic_start', None)]),
    'h3_observe.cpp': dict(
        module='halo3', baseline='halo3/h3_symbols.json', facts_json='halo3/h3_base_hooks.json',
        rip_src={'kTlsIndexOp': 'Diff', 'kScnPtrOp': 'Start'},
        calls=[('Change', 'kStartFromChangeCall', 'Start', None, None), ('ResetMap', 'kStartFromResetCall', 'Start', None, None),
               ('Update', 'kChangeFromUpdateCall', 'Change', None, None), ('Ckpt', 'kChangeFromCkptCall', 'Change', None, None),
               ('Menu', 'kChangeFromMenuCall', 'Change', None, None), ('UnitDie', 'kDiedFromUnitDieCall', 'Died', None, None),
               ('AiKill', 'kDiedFromAiKillCall', 'Died', None, None), ('Erase', 'kDeleteFromEraseCall', 'Delete', None, None)],
        callers=[('Start', 'kStartCallSites', None)],
        table=[('P_START', 'kStartPattern', 'game_start', 'DetourStart'), ('P_CHANGE', 'kChangePattern', 'change_immediate', 'DetourChange'),
               ('P_REVERT', 'kRevertPattern', 'revert', 'DetourRevert'), ('P_RESTART', 'kRestartPattern', 'restart', 'DetourRestart'),
               ('P_WON', 'kWonPattern', 'game_won', 'DetourWon'), ('P_TITLE', 'kTitlePattern', 'title', 'DetourTitle'),
               ('P_SHELL', 'kShellPattern', 'shell_msg', 'DetourShell'), ('P_DIED', 'kDiedPattern', 'actor_died', 'DetourDied'),
               ('P_DELETE', 'kDeletePattern', 'actor_delete', 'DetourDelete'), ('P_UNIT_DIE', 'kUnitDiePattern', 'unit_die', 'DetourUnitDie'),
               ('P_RESET_MAP', 'kResetMapPattern', 'reset_map', None), ('P_UPDATE', 'kUpdatePattern', 'change_update', None),
               ('P_CKPT', 'kCkptPattern', 'checkpoint_apply', None), ('P_MENU', 'kMenuPattern', 'return_to_menu', None),
               ('P_DIFF', 'kDiffPattern', 'difficulty', None),
               ('P_AI_KILL', 'kAiKillPattern', 'ai_kill', None), ('P_ERASE', 'kEraseWorkerPattern', 'erase_worker', None)]),
    'odst_observe.cpp': dict(
        module='halo3odst', baseline='odst/odst_symbols.json', facts_json='odst/odst_base_hooks.json', survival='game_survival_flag',
        rip_src={'kTlsIndexOp': 'Diff', 'kScnPtrOp': 'Start'},
        calls=[('Change', 'kStartFromChangeCall', 'Start', None, None), ('ResetMap', 'kStartFromResetCall', 'Start', None, None),
               ('Update', 'kChangeFromUpdateCall', 'Change', None, None), ('Ckpt', 'kChangeFromCkptCall', 'Change', None, None),
               ('Menu', 'kChangeFromMenuCall', 'Change', None, None), ('UnitDie', 'kDiedFromUnitDieCall', 'Died', None, None),
               ('AiKill', 'kDiedFromAiKillCall', 'Died', None, None), ('GpSet', 'kGpFromSetCall', 'GpBit', None, None)],
        callers=[('Start', 'kStartCallSites', None)],
        table=[('P_START', 'kStartPattern', 'game_start', 'DetourStart'), ('P_CHANGE', 'kChangePattern', 'change_immediate', 'DetourChange'),
               ('P_REVERT', 'kRevertPattern', 'revert', 'DetourRevert'), ('P_RESTART', 'kRestartPattern', 'restart', 'DetourRestart'),
               ('P_WON', 'kWonPattern', 'game_won', 'DetourWon'), ('P_TITLE', 'kTitlePattern', 'title', 'DetourTitle'),
               ('P_SHELL', 'kShellPattern', 'shell_msg', 'DetourShell'), ('P_DIED', 'kDiedPattern', 'actor_died', 'DetourDied'),
               ('P_DELETE', 'kDeletePattern', 'actor_delete', 'DetourDelete'),
               ('P_LEVEL_ADVANCE', 'kLevelAdvancePattern', 'level_advance', 'DetourLevelAdvance'),
               ('P_GP_BIT', 'kGpBitPattern', 'gp_bit_set', 'DetourGpBitSet'), ('P_BEACON', 'kBeaconPattern', 'beacon_found', 'DetourBeacon'),
               ('P_AUDIO', 'kAudioPattern', 'audio_log', 'DetourAudio'), ('P_SEGMENT', 'kSegmentPattern', 'segment', 'DetourSegment'),
               ('P_UNIT_DIE', 'kUnitDiePattern', 'unit_die', 'DetourUnitDie'),
               ('P_RESET_MAP', 'kResetMapPattern', 'reset_map', None), ('P_UPDATE', 'kUpdatePattern', 'change_update', None),
               ('P_CKPT', 'kCkptPattern', 'checkpoint_apply', None), ('P_MENU', 'kMenuPattern', 'return_to_menu', None),
               ('P_DIFF', 'kDiffPattern', 'difficulty', None),
               ('P_AI_KILL', 'kAiKillPattern', 'ai_kill', None), ('P_GP_SET', 'kGpSetPattern', 'gp_boolean_set', None)]),
    'reach_observe.cpp': dict(
        module='haloreach', baseline='reach/reach_symbols.json', facts_json='reach/reach_base_hooks.json', body=REACH_BODY,
        rip_src={'kTlsIndexOp': 'Globals', 'kScnPtrOp': 'ResetMap'},
        calls=[('Change', 'kStartFromChangeCall', 'Start', None, None), ('ResetMap', 'kStartFromResetCall', 'Start', None, None),
               ('Update', 'kChangeFromUpdateCall', 'Change', None, None), ('Ckpt', 'kChangeFromCkptCall', 'Change', None, None),
               ('Menu', 'kChangeFromMenuCall', 'Change', None, None), ('UnitDie', 'kDiedFromUnitDieCall', 'Died', None, None),
               ('AiKill', 'kDiedFromAiKillCall', 'Died', None, None), ('Won', 'kWonFromEvalCall', 'WonImpl', None, None),
               ('Erase', 'kDeleteFromEraseCall', 'Delete', None, None)],
        callers=[('Start', 'kStartCallSites', None), ('WonImpl', 'kWonCallSites', None)],
        table=[('P_START', 'kStartPattern', 'game_start', 'DetourStart'), ('P_CHANGE', 'kChangePattern', 'change_immediate', 'DetourChange'),
               ('P_REVERT', 'kRevertPattern', 'revert', 'DetourRevert'), ('P_RESTART', 'kRestartPattern', 'restart', 'DetourRestart'),
               ('P_WON', 'kWonPattern', 'game_won', 'DetourWon'), ('P_TITLE', 'kTitlePattern', 'title', 'DetourTitle'),
               ('P_SHELL', 'kShellPattern', 'shell_msg', 'DetourShell'), ('P_DIED', 'kDiedPattern', 'actor_died', 'DetourDied'),
               ('P_DELETE', 'kDeletePattern', 'actor_delete', 'DetourDelete'), ('P_SEGMENT', 'kSegmentPattern', 'segment', 'DetourSegment'),
               ('P_UNIT_DIE', 'kUnitDiePattern', 'unit_die', 'DetourUnitDie'),
               ('P_SKULL_ENABLE', 'kSkullEnablePattern', 'skull_enable', 'DetourSkullEnable'),
               ('P_RESET_MAP', 'kResetMapPattern', 'reset_map', None), ('P_UPDATE', 'kUpdatePattern', 'change_update', None),
               ('P_CKPT', 'kCkptPattern', 'checkpoint_apply', None), ('P_MENU', 'kMenuPattern', 'return_to_menu', None),
               ('P_GLOBALS', 'kGlobalsPattern', 'globals_valid', None),
               ('P_AI_KILL', 'kAiKillPattern', 'ai_kill', None), ('P_WON_IMPL', 'kWonImplPattern', 'won_impl', None),
               ('P_SKULL_APPLY', 'kSkullApplyPattern', 'skull_apply', None), ('P_ERASE', 'kEraseWorkerPattern', 'erase_worker', None)]),
}

# ---- source parsing ----------------------------------------------------------------------------------------------
def join_literals(text):
    """Join C++ adjacent string literals, including across line comments."""
    return re.sub(r'"\s*(?://[^\n]*)?\s*\n\s*"', '', text)

def target_module(text):
    """A hook file scans halo1.dll / halo2.dll / halo3.dll / halo3odst.dll / haloreach.dll if it asks for it; otherwise the MCC exe (GetModuleHandleA(nullptr))."""
    mods = set()
    if re.search(r'GetModuleHandle[AW]?\(\s*L?"halo1\.dll"', text): mods.add('halo1')
    # halo2/halo3.dll by name, also through GetModuleHandleExA(flags, "halo2.dll", &h)
    if re.search(r'GetModuleHandle\w*\([^;]*?"halo2\.dll"', text): mods.add('halo2')
    if re.search(r'GetModuleHandle\w*\([^;]*?"halo3\.dll"', text): mods.add('halo3')
    if re.search(r'GetModuleHandle\w*\([^;]*?"halo3odst\.dll"', text): mods.add('halo3odst')
    if re.search(r'GetModuleHandle\w*\([^;]*?"haloreach\.dll"', text): mods.add('haloreach')
    if re.search(r'GetModuleHandle[AW]?\(\s*(?:nullptr|NULL|0)\s*\)', text): mods.add('exe')
    return mods

def signatures(text):
    """Yield (signature string, kind) for string-literal and byte-array+mask signatures."""
    for s in STR_PAT.findall(join_literals(text)):
        yield ' '.join(s.split()), 'str'
    for _, body, _, mask_src in ARR_PAT.findall(text):
        body = re.sub(r'//[^\n]*', '', body)
        bytes_ = [int(b, 16) for b in re.findall(r'0x([0-9A-Fa-f]{1,2})', body)]
        mask = ''.join(re.findall(r'"([x?]*)"', mask_src))
        if len(mask) != len(bytes_):
            raise ValueError(f'byte-array signature and mask lengths differ ({len(bytes_)} vs {len(mask)})')
        yield ' '.join('%02X' % b if m == 'x' else '?' for b, m in zip(bytes_, mask)), 'arr'

def parse_source(text):
    """-> pats {kXPattern: sig}, loads {name: (offset, opcode bytes)} (RipLoad: 3 bytes, RipOp: its own length),
    ints {kName: value} (every `kName = number`), arrs {kName: bytes} (constexpr uint8_t kX[n] = {..})."""
    j = join_literals(text)
    pats = {n: ' '.join(m.split()) for n, m in re.findall(r'const char\* (k\w+Pattern)\s*=\s*"([^"]+)"', j)}
    loads = {}
    for n, off, b0, b1, b2 in re.findall(r'constexpr RipLoad (k\w+)\s*=\s*\{\s*(0x[0-9A-Fa-f]+),\s*\{\s*(0x[0-9A-Fa-f]+),\s*(0x[0-9A-Fa-f]+),\s*(0x[0-9A-Fa-f]+)\s*\}\s*\}', text):
        loads[n] = (int(off, 16), bytes(int(x, 16) for x in (b0, b1, b2)))
    for n, off, ops, ln in re.findall(r'constexpr RipOp (k\w+)\s*=\s*\{\s*(0x[0-9A-Fa-f]+),\s*\{([^}]*)\},\s*(\d)\s*\}', text):
        loads[n] = (int(off, 16), bytes(int(x, 16) for x in re.findall(r'0x([0-9A-Fa-f]{1,2})', ops))[:int(ln)])
    ints = {n: int(v, 0) for n, v in re.findall(r'\b(k[A-Z]\w*)\s*=\s*(0x[0-9A-Fa-f]+|\d+)\b', text)}
    arrs = {n: bytes(int(x, 16) for x in re.findall(r'0x([0-9A-Fa-f]{1,2})', body))
            for n, body in re.findall(r'\b(k[A-Z]\w*)\[\d*\]\s*=\s*\{([^}]*)\}', text)}
    return pats, loads, ints, arrs

# ---- PE helpers ---------------------------------------------------------------------------------------------------
class Image:
    def __init__(self, data):
        self.d = data
        pe = struct.unpack_from('<I', data, 0x3C)[0]
        n, opt = struct.unpack_from('<H', data, pe + 6)[0], struct.unpack_from('<H', data, pe + 20)[0]
        self.secs = []
        for i in range(n):
            h = pe + 24 + opt + i * 40
            vsize, va, rsize, raw = struct.unpack_from('<IIII', data, h + 8)
            self.secs.append((data[h:h + 8].rstrip(b'\0').decode(), va, vsize, raw, rsize, struct.unpack_from('<I', data, h + 36)[0]))
    def off(self, rva):
        return next(raw + rva - va for _, va, vs, raw, rs, _c in self.secs if va <= rva < va + min(rs, vs))
    def section(self, rva):  # virtual sizes: globals often sit in the uninitialised tail past the raw data
        return next((n for n, va, vs, *_ in self.secs if va <= rva < va + vs), '?')
    def callers_of(self, target):
        found = []
        for _n, va, vs, raw, rs, ch in self.secs:
            if not ch & EXEC:
                continue
            end = raw + min(rs, vs)
            i = self.d.find(b'\xe8', raw)
            while 0 <= i <= end - 5:
                if va + (i - raw) + 5 + struct.unpack_from('<i', self.d, i + 1)[0] == target:
                    found.append(va + (i - raw))
                i = self.d.find(b'\xe8', i + 1)
        return found

class Scans:
    """Scan results shared by every check on one binary: (sig) -> RVAs (limit SCAN_LIMIT)."""
    def __init__(self, data):
        self.d, self.c = data, {}
    def hits(self, sig):
        if sig not in self.c:
            self.c[sig] = sigscan.scan(self.d, sig, limit=SCAN_LIMIT)
        return self.c[sig]

# ---- check 1: uniqueness ----------------------------------------------------------------------------------------
def check_unique(fname, text, sigs, scans):
    """scans: {module: Scans}. Returns error strings for signatures that are missing or ambiguous in their module."""
    errors = []
    mods = target_module(text) or {'exe'}
    for sig, kind in sigs:
        counts = {m: len(scans[m].hits(sig)) for m in mods if m in scans}
        hit = {m: n for m, n in counts.items() if n}
        if len(hit) == 1 and list(hit.values())[0] == 1:
            continue
        status = 'MISSING' if not hit else 'WARN' if all((fname, m) in KNOWN_AMBIGUOUS for m in hit) else 'AMBIGUOUS'
        if status != 'WARN':
            errors.append(f'{status} {fname} {kind} {counts} {sig[:44]}')
    return errors

# ---- check 2: per-game facts --------------------------------------------------------------------------------------
def check_table(text, spec):
    """enum Pat, kPatName, kPatText, kDetours, kHookCount and each detour's Orig<>(P_x) index must follow spec['table']."""
    errors, table = [], spec['table']
    m = re.search(r'enum Pat \{([^}]*)\}', text)
    enum = [x.strip() for x in m.group(1).split(',')] if m else []
    if enum != [t[0] for t in table] + ['P_COUNT']:
        errors.append(f'enum Pat order {enum}')
    m = re.search(r'kPatName\[[^\]]*\]\s*=\s*\{([^}]*)\}', text)
    if (re.findall(r'"([^"]*)"', m.group(1)) if m else []) != [t[2] for t in table]:
        errors.append('kPatName order')
    m = re.search(r'kPatText\[[^\]]*\]\s*=\s*\{([^}]*)\}', text)
    if (re.findall(r'&(k\w+)', m.group(1)) if m else []) != [t[1] for t in table]:
        errors.append('kPatText order')
    m = re.search(r'kDetours\[[^\]]*\]\s*=\s*\{([^}]*)\}', text)
    if (re.findall(r'reinterpret_cast<void\*>\((\w+)\)', m.group(1)) if m else []) != [t[3] for t in table if t[3]]:
        errors.append('kDetours order')
    m = re.search(r'kHookCount\s*=\s*(P_\w+)', text)
    if not m or m.group(1) != next(t[0] for t in table if not t[3]):
        errors.append(f'kHookCount {m.group(1) if m else None} is not the first non-detour pattern')
    for enum_name, _p, _n, det in table:
        if det:
            body = re.search(r'\w+ ' + det + r'\([^)]*\)\s*\{(.*?)\n        \}', text, re.S)
            idx = set(re.findall(r'Orig<\w+>\((P_\w+)\)', body.group(1))) if body else set()
            if idx != {enum_name}:
                errors.append(f'{det} calls Orig for {sorted(idx)}, expected {enum_name}')
    return errors

def check_constants_h2(pats, ints, tail):
    """Struct constants must agree with the instruction bytes inside the signatures that pin them (Halo 2)."""
    errors = []
    imul = re.findall(r'\b(?:48|4C) 69 [0-9A-F]{2} ([0-9A-F]{2}) ([0-9A-F]{2}) ([0-9A-F]{2}) ([0-9A-F]{2})', pats.get('kDiedPattern', ''))
    if not imul:
        errors.append('kDiedPattern has no imul r,r,imm32 to pin kActorSize')
    elif int(''.join(reversed(imul[-1])), 16) != ints.get('kActorSize'):
        errors.append(f'kActorSize {ints.get("kActorSize")} != imul immediate {int("".join(reversed(imul[-1])), 16):#x} in kDiedPattern')
    diff = pats.get('kDifficultyPattern', '')
    m = re.search(r'\b83 78 ([0-9A-F]{2}) 01\b', diff)
    if not m or int(m.group(1), 16) != ints.get('kGMode'):
        errors.append(f'kGMode {ints.get("kGMode")} != cmp [rax+disp8],1 in kDifficultyPattern ({m.group(1) if m else None})')
    m = re.search(r'\b0F B7 80 ([0-9A-F]{2}) ([0-9A-F]{2}) ([0-9A-F]{2}) ([0-9A-F]{2})\b', diff)
    if not m or int(''.join(reversed(m.groups())), 16) != ints.get('kGDifficulty'):
        errors.append(f'kGDifficulty {ints.get("kGDifficulty")} != movzx disp32 in kDifficultyPattern')
    m = re.search(r'\b63 D9 83 FB ([0-9A-F]{2}) 77\b', pats.get('kSkullQueryPattern', ''))
    if not m or int(m.group(1), 16) + 1 != ints.get('kSkullCount'):
        errors.append(f'kSkullCount {ints.get("kSkullCount")} != cmp ebx,imm8 + 1 in kSkullQueryPattern ({m.group(1) if m else None})')
    m = re.search(r'\b48 8B 59 ([0-9A-F]{2})\b', pats.get('kSkullApplyPattern', ''))
    if not m or int(m.group(1), 16) != ints.get('kApplyMaskOffset'):
        errors.append(f'kApplyMaskOffset {ints.get("kApplyMaskOffset")} != mov rbx,[rcx+disp8] in kSkullApplyPattern ({m.group(1) if m else None})')
    if len(tail) != 4 or tail[2] != ints.get('kTimeTickOffset'):
        errors.append('kTimeTail missing or its disp8 differs from kTimeTickOffset')
    return errors

def facts(fname, text, dll, scans, root=ROOT):
    """Resolve one game's facts on its DLL. Returns (resolved {name: hex}, errors)."""
    spec = SPECS[fname]
    img, errors, out, fn = Image(dll), [], {}, {}
    pats, loads, ints, arrs = parse_source(text)
    suffix = {p[1:-7]: p for p in pats}                                   # kDiedPattern -> Died
    suffix.update({s: 'k%sPattern' % n for s, n in spec.get('aliases', {}).items()})
    for key, pname in suffix.items():
        if pname not in pats:
            errors.append(f'{pname}: not found in source')
            continue
        hits = scans.hits(pats[pname])
        if len(hits) != 1:
            errors.append(f'{pname}: {len(hits)} matches')
        else:
            fn[key] = hits[0]
            out[pname] = hex(hits[0])

    def call_target(site, label):
        o = img.off(site)
        if img.d[o] != 0xE8:
            errors.append(f'{label}: no E8 at {site:#x} (found {img.d[o]:02x})')
            return None
        return site + 5 + struct.unpack_from('<i', img.d, o + 1)[0]

    if fname == 'h2_observe.cpp':   # tick anchor: unit_die+kUnitDieTimeCallOffset calls game_time_get = `mov rax,[rip+d]; mov eax,[rax+8]; ret`
        errors += check_constants_h2(pats, ints, arrs.get('kTimeTail', b''))
        if 'UnitDie' in fn and 'kUnitDieTimeCallOffset' in ints:
            t = call_target(fn['UnitDie'] + ints['kUnitDieTimeCallOffset'], 'unit_die time call')
            if t is not None:
                tail = arrs.get('kTimeTail', b'')
                if img.d[img.off(t) + 7:img.off(t) + 11] != tail:
                    errors.append(f'game_time_get at {t:#x}: tail bytes {img.d[img.off(t)+7:img.off(t)+11].hex()} != {tail.hex()}')
                else:
                    fn['GameTime'] = t
                    out['tickFn'] = hex(t)
        elif 'kUnitDieTimeCallOffset' not in ints:
            errors.append('kUnitDieTimeCallOffset: constant not found in source')
        if 'kTimeFromGameTime' not in loads:
            errors.append('kTimeFromGameTime: not found in source')

    # RIP-relative loads: opcode at fn+offset, target in .data/.bss
    declared = len(re.findall(r'constexpr Rip(?:Load|Op) k\w+', text))
    if declared != len(loads):  # a declaration the regex misses must not be skipped silently
        errors.append(f'{declared} RipLoad/RipOp declarations but {len(loads)} parsed')
    for lname, (offset, opcode) in loads.items():
        src = spec.get('rip_src', {}).get(lname) or next((k for k in suffix.keys() | {'GameTime'} if lname.endswith('From' + k)), None)
        if src is None:
            errors.append(f'{lname}: no From<Func> suffix')
            continue
        if src not in fn:
            continue
        o = img.off(fn[src] + offset)
        if img.d[o:o + len(opcode)] != opcode:
            errors.append(f'{lname}: expected {opcode.hex()} at fn+{offset:#x}, found {img.d[o:o+len(opcode)].hex()}')
            continue
        target = fn[src] + offset + len(opcode) + 4 + struct.unpack_from('<i', img.d, o + len(opcode))[0]
        out[lname] = hex(target)
        if not img.section(target).startswith('.data'):
            errors.append(f'{lname}: resolves outside .data ({img.section(target)})')

    # call sites: E8 rel32 at caller+offset reaches the callee; return offset = call offset + 5
    known = {}
    for caller, cconst, callee, rconst, okey in spec.get('calls', []):
        if cconst not in ints:
            errors.append(f'{cconst}: constant not found in source')
        elif caller in fn and callee in fn:
            site = fn[caller] + ints[cconst]
            t = call_target(site, f'{cconst} call')
            if t is not None and t != fn[callee]:
                errors.append(f'{cconst}: {caller}+{ints[cconst]:#x} calls {t:#x}, not {callee} {fn[callee]:#x}')
            elif t is not None:
                known.setdefault(callee, []).append(site)
                if rconst:
                    if ints.get(rconst) != ints[cconst] + 5:
                        errors.append(f'{rconst} is not {cconst} + 5')
                    out[okey] = hex(fn[caller] + ints.get(rconst, 0))
    if 'kCallLen' in ints and ints['kCallLen'] != 5:
        errors.append('kCallLen is not 5')
    for callee, ccount, okey in spec.get('callers', []):
        if ccount not in ints:
            errors.append(f'{ccount}: constant not found in source')
        elif callee in fn:
            callers = img.callers_of(fn[callee])
            if len(callers) != ints[ccount]:
                errors.append(f'{ccount}: {callee} has {len(callers)} direct callers, source says {ints[ccount]}')
            elif any(s not in callers for s in known.get(callee, [])):
                errors.append(f'{callee}: a declared call site is not among its callers')
            elif okey:
                others = [c for c in callers if c not in known.get(callee, [])]
                out[okey] = hex(others[0] + 5) if len(others) == 1 else None
                if len(others) != 1:
                    errors.append(f'{callee}: cannot identify exactly one undeclared caller ({okey})')

    if fname == 'h2_observe.cpp' and 'SkullQuery' in fn:  # skull-active array: image-relative movzx; the whole array must sit inside .data
        op, disp_off, op_bytes = ints.get('kSkullArrOpOffset'), ints.get('kSkullArrDispOffset'), arrs.get('kSkullArrOp', b'')
        if op is None or disp_off is None or not op_bytes:
            errors.append('kSkullArrOpOffset / kSkullArrDispOffset / kSkullArrOp: not found in source')
        else:
            o = img.off(fn['SkullQuery'] + op)
            if img.d[o:o + 4] != op_bytes:
                errors.append(f'skull array load: expected {op_bytes.hex()} at skull_active_query+{op:#x}, found {img.d[o:o+4].hex()}')
            elif disp_off != op + 4:
                errors.append('kSkullArrDispOffset is not op offset + 4')
            else:
                disp = struct.unpack_from('<i', img.d, o + 4)[0]
                last = disp + ints.get('kSkullCount', 1) - 1
                if disp <= 0 or not img.section(disp).startswith('.data') or not img.section(last).startswith('.data'):
                    errors.append(f'skull array {disp:#x} is not inside .data ({img.section(disp)})')
                else:
                    out['skullArray'] = hex(disp)

    if fname == 'kill_hook.cpp':   # CE: the actor table must be the one actor_erase loads, and the swarm hook's globals the ones actor_died uses
        if 'Erase' in fn and 'kActorsFromDied' in out:
            o = img.off(fn['Erase'] + 0x14)
            if img.d[o:o + 3] != bytes.fromhex('488b05'):
                errors.append('erase-actors cross-check: expected 488b05 at fn+0x14')
            elif hex(fn['Erase'] + 0x14 + 7 + struct.unpack_from('<i', img.d, o + 3)[0]) != out['kActorsFromDied']:
                errors.append('actor table mismatch: died vs erase')
        for lname in [n for n in out if n.endswith('FromUnit')]:
            base = lname[:-len('FromUnit')] + 'FromDied'
            if base in out and out[base] != out[lname]:
                errors.append(f'{lname} {out[lname]} differs from {base} {out[base]}')

    if 'facts_json' in spec:   # (Halo 3, ODST, Reach) struct constants against the code bytes of the functions that use them
        jfn = {f['name']: int(f['rva'], 16) for f in json.loads((root / 'data' / spec['facts_json']).read_text())['functions']}
        for const, func, n, how in spec.get('body', H3_BODY):
            rva = jfn.get(func[5:]) if func.startswith('json:') else fn.get(func)
            if rva is None or const not in ints:
                errors.append(f'{const}: function or constant not available')
                continue
            v = ints[const]
            want = (LE(v) if how == 'le' else bytes([0xBA, v, 0, 0, 0]) if how == 'mov_edx' else bytes([0x41, 0xB8, v, 0, 0, 0]) if how == 'mov_r8d'
                    else bytes([0x41, 0x80, 0x78, v, 0x01]) if how == 'cmp_r8' else bytes([0x38, 0x41, v]))   # cmp_cl: cmp [rcx+v],cl
            if want not in img.d[img.off(rva):img.off(rva) + n]:
                errors.append(f'{const} {ints[const]:#x} not found in the first {n:#x} bytes of {func}')

    if 'survival' in spec:   # ODST: Firefight = mode 1 + options byte 0x163, i.e. G[0x10 + 0x163] (QA 8.ODST.O m8): pinned in the code bytes of the survival test
        rva = {f['name']: int(f['rva'], 16) for f in json.loads((root / 'data' / spec['facts_json']).read_text())['functions']}.get(spec['survival'])
        o_s, g_s = ints.get('kOptsSurvival'), ints.get('kGSurvival')
        if rva is None or o_s is None or g_s is None:
            errors.append('kOptsSurvival / kGSurvival / survival function not available')
        else:
            want = bytes([0x80, 0xB9]) + LE(o_s) + bytes(1)   # cmp byte [rcx+disp32],0
            if want not in img.d[img.off(rva):img.off(rva) + 0x60]:
                errors.append(f'kOptsSurvival {o_s:#x}: no `cmp byte [rcx+disp32],0` with it in {spec["survival"]}')
            if g_s != ints.get('kGMode', -1) + o_s:
                errors.append(f'kGSurvival {g_s:#x} != kGMode + kOptsSurvival')
            out['kOptsSurvival'], out['kGSurvival'] = hex(o_s), hex(g_s)

    if 'table' in spec:
        errors += check_table(text, spec)
        missing = [t[1] for t in spec['table'] if t[1] not in pats]
        if missing or len(pats) != len(spec['table']):
            errors.append(f'patterns in source {len(pats)} vs table {len(spec["table"])}: {missing}')
    return out, errors

def main(argv):
    src, inst, write = pathlib.Path(argv[0]), pathlib.Path(argv[1]), '--write' in argv
    bins = {k: Scans((inst / v).read_bytes()) for k, v in MODULES.items() if (inst / v).exists()}
    errors, nsig, nsym = [], 0, 0
    for f in sorted(src.rglob('*.cpp')):
        if {'minhook', 'thirdparty', 'tests'} & set(f.parts):  # tests use byte-looking literals as scan inputs
            continue
        text = f.read_text(encoding='utf-8', errors='replace')
        sigs = list(signatures(text))
        if not sigs:
            continue
        nsig += len(sigs)
        spec = SPECS.get(f.name)
        if spec and spec['module'] in bins:
            known = set(parse_source(text)[0].values())   # named patterns are covered (with the match count) by the facts
            errors += check_unique(f.name, text, [s for s in sigs if s[0] not in known], bins)
            out, errs = facts(f.name, text, bins[spec['module']].d, bins[spec['module']])
            errors += [f'{f.name}: {e}' for e in errs]
            nsym += len(out)
            base = ROOT / 'data' / spec['baseline']
            if write and not errs and not (base.exists() and json.loads(base.read_text(encoding='utf-8')) == out):   # unchanged baselines are not rewritten (no key-order churn)
                base.write_bytes((json.dumps(out, indent=1) + '\n').encode('utf-8'))
            elif not base.exists():
                errors.append(f'{f.name}: baseline {base.name} is missing (run once with --write after verifying)')
            elif json.loads(base.read_text(encoding='utf-8')) != out:
                errors.append(f'{f.name}: differs from baseline {base.name}: re-verify (MCC update or hook change), then --write')
        else:
            errors += check_unique(f.name, text, sigs, bins)
    for e in errors:
        print('FAIL', e)
    print(f'{len(errors)} error(s); {nsig} signatures, {nsym} symbols resolved')
    return len(errors)

if __name__ == '__main__':
    sys.exit(1 if main(sys.argv[1:]) else 0)
