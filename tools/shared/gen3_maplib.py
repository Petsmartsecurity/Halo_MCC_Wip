"""Read-only reader for MCC gen3-engine cache files: Halo 3, ODST and Reach (header magic 'daeh', version 13). Never writes.
The shared implementation (8.REACH.1); tools/h3/maplib.py (H3Map) and tools/reach/maplib.py (ReachMap) are thin wrappers.

Facts are cited as file:line in upstream/ (read-only GPL-3.0 references; nothing is copied) and are re-checked on
every campaign map by tests/test_h3_maplib.py.  R = upstream/Reclaimer/Reclaimer.Blam/Blam, A = upstream/Assembly.
Unlike Halo 2 MCC, Halo 3 MCC maps are NOT compressed: file size == header +8, tag data is read in place, so
we mmap the file (largest campaign map is ~590 MB).  Stdlib only.

Generic over gen3 caches: every field that differs between builds is validated (self-consistent section table) or a
constructor parameter: index_bits (stringid), header_len (H3/ODST 0x4000, Reach 0xA000: R/MccHaloReach/CacheFileU8.cs
[FixedSize(40960)]) and ptr_magic (added after the <<2 pointer expansion: 0 for H3/ODST, 0x50000000 for Reach,
R/MccHaloReach/PointerExpander.cs).
"""
import mmap
import struct

HEADER_LEN = 0x4000           # default; R/MccHalo3/CacheFileU6.cs:56 [FixedSize(16384)]
H3_BLOCK = 12                 # tag block = {i32 count, i32 pointer, 4 B}: R/Common/TagBlock.cs:8 FixedSize(12)
TAG_INDEX_LEN = 72            # R/MccHalo3/CacheFile.cs:~215 TagIndex [FixedSize(72)]


class Gen3Map:
    """One H3-engine cache file. `m.tags` = list of dicts {index, cls, name, ptr, off} (ptr = 64-bit virtual address,
    off = absolute file offset of the tag's data, or None for the null tag)."""

    def __init__(self, path, index_bits=16, header_len=HEADER_LEN, ptr_magic=0):
        self.path = str(path)
        self.header_len, self.ptr_magic = header_len, ptr_magic
        self._f = open(path, 'rb')            # read-only, always
        self.m = mmap.mmap(self._f.fileno(), 0, access=mmap.ACCESS_READ)
        m = self.m
        magic, self.version, self.file_size, self.header_flags = struct.unpack_from('<4sIII', m, 0)
        if magic != b'daeh' or self.version != 13 or len(m) < header_len:
            raise ValueError('not an MCC gen3 cache file')
        if self.file_size != len(m):
            raise ValueError('file size != header +8 (compressed or truncated?)')
        u = lambda o, f='<I': struct.unpack_from(f, m, o)[0]       # noqa: E731
        # R/MccHalo3/CacheFileU6.cs:59-125 (CacheHeaderU6 offsets)
        self.tag_data_addr = u(16)            # :64 TagDataAddress (section-2 address)
        self.virtual_size = u(20)             # :68
        self.file_count = u(32)               # :72 FileCount = tag name count
        name_tab, name_idx = u(36), u(44)     # :75 FileTablePointer, :84 FileTableIndexPointer (section-0 addresses)
        self.string_count = u(48)             # :82
        str_tab, str_idx = u(52), u(60)       # :85 StringTablePointer, :91 StringTableIndexPointer
        self.ns_count, self.ns_ptr = u(64), u(68)   # :94-97 string namespace table
        self.build = m[160:192].split(b'\0')[0].decode('latin1')        # :101 BuildString (32 B)
        self.scenario_path = m[224:480].split(b'\0')[0].decode('latin1')  # :105 ScenarioName (256 B)
        self.virtual_base = u(736, '<Q')      # :108
        index_ptr = u(744, '<Q')              # :111 IndexPointer (64-bit virtual address)
        self.partitions = [(u(768 + 16 * i, '<Q'), u(776 + 16 * i, '<Q')) for i in range(6)]   # :114 PartitionTable64 x6
        # SectionOffsetTable (4 x u32) then SectionTable (4 x {addr,size}); R/CacheFileU6.cs:116-126 puts them at
        # 1196/1212 or 1228/1244 depending on build.  Pick the pair whose section 0 lands on file offset header_len
        # (R/Common/Gen3/SectionAddressTranslator.cs:10: file = address + offset, 32-bit wrap).
        for so_at, st_at in ((1228, 1244), (1196, 1212)):
            so = [u(so_at + 4 * i) for i in range(4)]
            st = [(u(st_at + 8 * i), u(st_at + 8 * i + 4)) for i in range(4)]
            if (st[0][0] + so[0]) & 0xFFFFFFFF == header_len:
                break
        else:
            raise ValueError('cannot locate the section table')
        self.sec_off, self.sections = so, st
        self.tag_file_base = (st[2][0] + so[2]) & 0xFFFFFFFF   # file offset of section 2 (tag data), R/.../TagAddressTranslator.cs:8
        self.index_off = self.v2f(index_ptr)

        # tag index header (72 B): R/MccHalo3/CacheFile.cs TagIndex offsets 0 classCount, 8 classData ptr64, 16 tagCount, 24 tagData ptr64
        self.class_count, _, class_ptr, self.tag_count, _, tags_ptr = struct.unpack_from('<IIQIIQ', m, self.index_off)
        self.classes = []
        for i in range(self.class_count):       # TagClass 16 B {class id (BE 4CC as i32), parent, parent2, stringid}: CacheFile.cs TagClass
            cid, _p, _p2, _n = struct.unpack_from('<I4s4sI', m, self.v2f(class_ptr) + 16 * i)
            self.classes.append(cid.to_bytes(4, 'big').decode('latin1'))
        names = self._file_table(name_tab, name_idx, self.tag_count)
        self.tags = []
        base = self.v2f(tags_ptr)
        for i in range(self.tag_count):          # IndexItem 8 B {i16 class, i16 unk, u32 meta pointer (<<2)}: CacheFile.cs IndexItem
            ci, _unk, mp = struct.unpack_from('<hhI', m, base + 8 * i)
            if ci < 0:
                self.tags.append({'index': i, 'cls': None, 'name': None, 'ptr': 0, 'off': None})
                continue
            ptr = self.expand(mp)                  # R/MccHalo3/PointerExpander.cs:14 Expand
            self.tags.append({'index': i, 'cls': self.classes[ci], 'name': names[i], 'ptr': ptr, 'off': self.v2f(ptr)})
        self._str_tab, self._str_idx, self._index_bits = str_tab, str_idx, index_bits
        self._strings = None
        self._ns_start = None

    # -- address translation -------------------------------------------------------------------------------------
    def expand(self, p):
        """Stored 32-bit tag pointer -> 64-bit virtual address: (p << 2) + ptr_magic (magic 0 for H3/ODST)."""
        return (p << 2) + self.ptr_magic

    def v2f(self, ptr):
        """64-bit virtual address -> absolute file offset (tag data section). R/Common/Gen3/TagAddressTranslator.cs:8,15."""
        return ptr - self.virtual_base + self.tag_file_base

    def s2f(self, section, addr):
        """Section-relative 32-bit address -> file offset. R/Common/Gen3/SectionAddressTranslator.cs:10,20."""
        return (addr + self.sec_off[section]) & 0xFFFFFFFF

    def _file_table(self, tab, idx, n):
        """Tag name table: i32 offsets at `idx`, NUL-terminated strings from `tab` (R/MccHalo3/CacheFile.cs ReadItems)."""
        m = self.m
        ib, tb = self.s2f(0, idx), self.s2f(0, tab)
        out = []
        for i in range(n):
            o = struct.unpack_from('<i', m, ib + 4 * i)[0]
            out.append(None if o == -1 else self.cstr(tb + o))
        return out

    def cstr(self, off, maxlen=1024, encoding='latin1'):
        end = self.m.find(b'\0', off, off + maxlen)
        return self.m[off:end].decode(encoding)

    # -- strings -------------------------------------------------------------------------------------------------
    def strings(self):
        """The map's string-id string table (list indexed by table position)."""
        if self._strings is None:
            ib, tb = self.s2f(0, self._str_idx), self.s2f(0, self._str_tab)
            out = []
            for i in range(self.string_count):
                o = struct.unpack_from('<i', self.m, ib + 4 * i)[0]
                out.append(self.cstr(tb + o) if o >= 0 else None)
            self._strings = out
        return self._strings

    def stringid(self, sid):
        """StringId value -> string.  Namespace layout from the map's own namespace table,
        R/Common/StringIdTranslator.cs:50-92 (index bits = 16 for Halo 3; ODST uses 17: pass index_bits=)."""
        if sid in (0, 0xFFFFFFFF):
            return ''
        if self._ns_start is None:
            ib = self._index_bits
            mask = (1 << ib) - 1
            ns = [v & mask for v in struct.unpack_from('<%dI' % self.ns_count, self.m, self.s2f(0, self.ns_ptr))]
            start, starts = ns[0], {}
            for i in range(1, self.ns_count):
                starts[i] = (0, start)
                start += ns[i]
            starts[0] = (ns[0], start)
            self._ns_start = starts
        ib = self._index_bits
        index = sid & ((1 << ib) - 1)
        nsid = (sid >> ib) & 0xFF
        while nsid not in self._ns_start and nsid > 0:
            nsid -= 1
        mn, st = self._ns_start[nsid]
        i = index if index < mn else index - mn + st
        s = self.strings()
        return s[i] if 0 <= i < len(s) else None

    # -- tags ----------------------------------------------------------------------------------------------------
    def find(self, cls, name=None):
        return [t for t in self.tags if t['cls'] == cls and (name is None or t['name'] == name)]

    def scnr(self):
        """The map's scenario tag (name == header scenario path; R/MccHalo3/CacheFile.cs ReadItems Single(...))."""
        (t,) = [t for t in self.find('scnr') if (t['name'] or '').lower() == self.scenario_path.lower()]
        return t

    def tag_by_id(self, tid):
        """Tag from a tag-reference id (low 16 bits = index), or None for null (0xFFFFFFFF)."""
        if tid in (0xFFFFFFFF, -1):
            return None
        i = tid & 0xFFFF
        return self.tags[i] if i < len(self.tags) else None

    def read(self, off, n):
        return self.m[off:off + n]

    def block(self, tag, field_off):
        """(count, absolute file offset) of the 12-byte tag block at tag data + field_off. Pointer is stored >>2:
        R/Common/TagBlock.cs:32-33 + R/MccHalo3/PointerExpander.cs:14."""
        count, ptr = struct.unpack_from('<iI', self.m, tag['off'] + field_off)
        if count <= 0 or ptr == 0:
            return 0, None
        return count, self.v2f(self.expand(ptr))

    def block_at(self, abs_off):
        """Same, for a block sitting at an absolute file offset (nested blocks)."""
        count, ptr = struct.unpack_from('<iI', self.m, abs_off)
        if count <= 0 or ptr == 0:
            return 0, None
        return count, self.v2f(self.expand(ptr))

    def elements(self, tag, field_off, elem_size):
        """Raw bytes of every element of a top-level tag block."""
        count, base = self.block(tag, field_off)
        return [self.m[base + i * elem_size: base + (i + 1) * elem_size] for i in range(count)]

    def close(self):
        self.m.close()
        self._f.close()

    def __enter__(self):
        return self

    def __exit__(self, *a):
        self.close()
