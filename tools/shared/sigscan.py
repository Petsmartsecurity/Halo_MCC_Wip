"""Offline IDA-style signature scan over a PE file on disk (never touches the running game).
Usage: python -I sigscan.py <pe_file> "48 89 5C 24 ? 57"   -> prints RVA of every match (max 5)."""
import struct, sys

def parse(sig):
    toks = sig.split()
    return bytes(0 if t.startswith('?') else int(t, 16) for t in toks), [not t.startswith('?') for t in toks]

def sections(data):
    pe = struct.unpack_from('<I', data, 0x3C)[0]
    assert data[pe:pe + 4] == b'PE\0\0', 'not a PE file'
    nsec, opt = struct.unpack_from('<H', data, pe + 6)[0], struct.unpack_from('<H', data, pe + 20)[0]
    o = pe + 24 + opt
    for i in range(nsec):
        name = data[o:o + 8].rstrip(b'\0').decode()
        vsize, va, rsize, raw = struct.unpack_from('<IIII', data, o + 8)
        yield name, va, raw, min(rsize, vsize) if vsize else rsize
        o += 40

def regions(data):
    """(va, raw, size) for the PE headers and every section with file data.
    shortcut: .bss/uninitialised data isn't on disk, so a pattern can only be 'unique on disk'; runtime scans
    (pattern_scan.cpp) also see heap-free initialised data. Good enough for code signatures; upgrade if a data
    signature is ever added."""
    pe = struct.unpack_from('<I', data, 0x3C)[0]
    if struct.unpack_from('<H', data, pe + 20)[0] >= 64:  # optional header present and holds SizeOfHeaders
        yield 0, 0, struct.unpack_from('<I', data, pe + 24 + 60)[0]
    for _, va, raw, size in sections(data):
        if raw and size:
            yield va, raw, size

def scan(data, sig, limit=5):
    pat, mask = parse(sig)
    if not any(mask):
        raise ValueError('signature has no fixed bytes')
    anchor = next(i for i, m in enumerate(mask) if m)  # first fixed byte, for fast find()
    hits = []
    for va, raw, size in regions(data):
        start, end = raw, raw + size - len(pat)
        i = data.find(pat[anchor:anchor + 1], start + anchor)
        while 0 <= i - anchor <= end:
            p = i - anchor
            if all(not m or data[p + j] == pat[j] for j, m in enumerate(mask)):
                hits.append(p - raw + va)
                if len(hits) >= limit:
                    return hits
            i = data.find(pat[anchor:anchor + 1], i + 1)
    return hits

if __name__ == '__main__':
    data = open(sys.argv[1], 'rb').read()
    for rva in scan(data, sys.argv[2]):
        print(hex(rva))
