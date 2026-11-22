"""Read-only Halo 2 (MCC) campaign cache-file reader (map version 13, 'daeh'). Never writes to map files.

Facts below are cited as file:line in upstream/ (read-only GPL-3.0 references; nothing is copied) and were
re-checked on all 15 campaign maps by tests/test_h2_maplib.py. R = upstream/Reclaimer/Reclaimer.Blam/Blam/Halo2.
Stdlib only. Whole image is held in memory (largest campaign map ~160 MB): open one map at a time.
"""
import struct
import zlib

HEADER_LEN = 0x380          # R/Config/CacheFile.config.cs:66 (MccHalo2U1 HasFixedSize(896))
SCNR_SQUAD_GROUPS = 0x158   # upstream/Assembly/src/Assembly/Plugins/Halo2MCC/scnr.xml:1608 (36 B elements)
SCNR_SQUADS = 0x160         # scnr.xml:1613 (116 B elements)
SCNR_ZONES = 0x168          # scnr.xml:1726 (56 B elements)


def parse_chunk_table(buf, table_off, count):
    """EOF table of `count` {i32 size, u32 file_offset}; size<0 = stored chunk of -size bytes.
    R/MccCompressedCacheStream.cs:46-52 (read int32 size, int32 address, negative = uncompressed)."""
    return [struct.unpack_from('<iI', buf, table_off + 8 * i) for i in range(count)]


def inflate_chunks(buf, entries, chunk_size):
    """Concatenate chunks: zlib-wrapped streams (wbits=15, LESSONS 2026-11-21) or stored bytes (size<0).
    Stored data starts exactly at file_offset (no 2-byte skip as R/MccCompressedCacheStream.cs:56 suggests:
    on 06b the next chunk begins at offset+|size|, see report)."""
    out = []
    for size, off in entries:
        if size < 0:
            data = bytes(buf[off:off - size])
            if len(data) != -size:
                raise ValueError('stored chunk past EOF')
        else:
            data = zlib.decompress(buf[off:off + size])
        if len(data) > chunk_size:
            raise ValueError('chunk inflates past chunk size')
        out.append(data)
    return b''.join(out)


class H2Map:
    def __init__(self, path):
        with open(path, 'rb') as f:   # read-only, always
            raw = f.read()
        magic, self.version, self.image_size = struct.unpack_from('<4sII', raw, 0)
        if magic != b'daeh' or self.version != 13:
            raise ValueError('not an MCC Halo 2 cache file')
        # header: R/CacheFile.cs / Config/CacheFile.config.cs:66-90 (MccHalo2U1 offsets)
        self.index_off, self.index_size = struct.unpack_from('<II', raw, 0x10)     # config.cs:69-70
        self.tag_count = struct.unpack_from('<I', raw, 0x20)[0]                    # :72 FileCount
        names_off, _, names_idx_off = struct.unpack_from('<III', raw, 0x24)        # :73-75
        self.scenario_path = raw[0xD0:0x1D0].split(b'\0')[0].decode('latin1')      # :81 (256 B)
        chunk_size, _, table_off, n_chunks = struct.unpack_from('<IIII', raw, 0x308)  # :87-90
        self.chunk_table = parse_chunk_table(raw, table_off, n_chunks)
        body = inflate_chunks(raw, self.chunk_table, chunk_size)
        self.image = raw[:HEADER_LEN] + body   # R/MccCompressedCacheStream.cs:42 chunk 0 = header
        del raw, body
        # tag index header {groups_off, group_count, tags_off, scenario_id, globals_id, crc, tag_count, 'sgat'}:
        # R/CacheFile.cs:137-147 (class off +0, class count +4, tag data off +8, tag count +24); 32 B header
        _, _, tags_off, self.scenario_id, _, _, n = struct.unpack_from('<IIIIIII', self.image, self.index_off)
        if n != self.tag_count:
            raise ValueError('index tag count != header tag count')
        self.tags = []
        for i in range(n):
            # 16 B entry {class 4CC reversed, id, offset, size}: R/CacheFile.cs:256-267
            cls, tid, off, size = struct.unpack_from('<4sIII', self.image, self.index_off + tags_off + 16 * i)
            # name table: u32 offsets at header+0x2C, strings at header+0x24 (R/CacheFile.cs:186-192)
            noff = struct.unpack_from('<i', self.image, names_idx_off + 4 * i)[0]
            self.tags.append({'cls': cls[::-1].decode('latin1'), 'id': tid, 'off': off, 'size': size,
                              'name': self.cstr(names_off + noff) if noff >= 0 else ''})

    def cstr(self, abs_off):
        """NUL-terminated string at an absolute image offset."""
        return self.image[abs_off:self.image.index(b'\0', abs_off)].decode('latin1')

    def find(self, cls, name=None):
        """Tags of a class (e.g. 'scnr'), optionally by exact name. Returns a list."""
        return [t for t in self.tags if t['cls'] == cls and (name is None or t['name'] == name)]

    def scnr(self):
        """The (single) scenario tag."""
        (t,) = self.find('scnr')
        return t

    def tag_base(self, tag):
        """Absolute image offset of a tag's data (tag offsets are relative to the index start; R config
        MetadataAddressMask is 0 here so R/TagAddressTranslator.cs:14,24 reduces to index_off + offset)."""
        return self.index_off + tag['off']

    def reflexive(self, tag, field_off):
        """(count, absolute offset) of a {u32 count, u32 offset} reflexive at tag data + field_off."""
        count, off = struct.unpack_from('<II', self.image, self.tag_base(tag) + field_off)
        return count, self.index_off + off

    def elements(self, tag, field_off, elem_size):
        """Raw bytes of every element of a reflexive."""
        count, base = self.reflexive(tag, field_off)
        return [self.image[base + i * elem_size: base + (i + 1) * elem_size] for i in range(count)]
