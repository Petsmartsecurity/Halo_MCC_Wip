"""Halo: Reach MCC campaign cache reader (8.REACH.1): the shared Gen3Map (tools/shared/gen3_maplib.py) with Reach's
parameters. Reach differs from H3 only in the header length (0xA000, R/MccHaloReach/CacheFileU8.cs [FixedSize(40960)]),
tag-pointer expansion ((u32 << 2) + 0x50000000, R/MccHaloReach/PointerExpander.cs) and UTF-8 locale text; stringids
use 16 index bits. Read-only (mmap). Facts: docs/research/reach-scoping.md section 3."""
import importlib.util, pathlib, sys

_p = pathlib.Path(__file__).resolve().parents[1] / 'shared' / 'gen3_maplib.py'
_spec = importlib.util.spec_from_file_location('gen3_maplib', _p)
_gen3 = sys.modules.get('gen3_maplib') or importlib.util.module_from_spec(_spec)
if 'gen3_maplib' not in sys.modules:
    sys.modules['gen3_maplib'] = _gen3
    _spec.loader.exec_module(_gen3)

HEADER_LEN = 0xA000
PTR_MAGIC = 0x50000000
# the 12 campaign maps in <MCC>/haloreach/maps (docs/research/reach-scoping.md section 2)
CAMPAIGN = ['m05', 'm10', 'm20', 'm30', 'm35', 'm45', 'm50', 'm52', 'm60', 'm70', 'm70_a', 'm70_bonus']


class ReachMap(_gen3.Gen3Map):
    def __init__(self, path, index_bits=16):
        super().__init__(path, index_bits=index_bits, header_len=HEADER_LEN, ptr_magic=PTR_MAGIC)
