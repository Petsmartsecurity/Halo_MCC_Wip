"""Halo 3 / ODST MCC cache reader: thin wrapper over tools/shared/gen3_maplib.py (the implementation, with the sources
and field notes). H3Map is the shared Gen3Map with the H3/ODST defaults (16 KiB header, plain <<2 tag pointers);
ODST passes index_bits=17. Read-only (mmap)."""
import importlib.util, pathlib, sys

_p = pathlib.Path(__file__).resolve().parents[1] / 'shared' / 'gen3_maplib.py'
_spec = importlib.util.spec_from_file_location('gen3_maplib', _p)
_gen3 = sys.modules.get('gen3_maplib') or importlib.util.module_from_spec(_spec)
if 'gen3_maplib' not in sys.modules:
    sys.modules['gen3_maplib'] = _gen3
    _spec.loader.exec_module(_gen3)

HEADER_LEN = _gen3.HEADER_LEN
H3_BLOCK = _gen3.H3_BLOCK
TAG_INDEX_LEN = _gen3.TAG_INDEX_LEN
H3Map = _gen3.Gen3Map
