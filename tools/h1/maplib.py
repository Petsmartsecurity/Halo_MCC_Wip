"""Read-only Halo CE (MCC, map version 13) cache-file reader. Never writes to map files."""
import struct

class H1Map:
    def __init__(self, path):
        with open(path, 'rb') as f:
            self.d = f.read()
        magic, self.version, _, _, self.tag_off, self.tag_size = struct.unpack_from('<4sIIIII', self.d, 0)
        assert magic == b'daeh', 'not a CE cache file'
        self.name = self.d[0x20:0x40].split(b'\0')[0].decode()
        self.tag_array_ptr, self.scenario_id, _, self.tag_count = struct.unpack_from('<IIII', self.d, self.tag_off)
        self.base = self.tag_array_ptr - 0x28  # tags header is 40 bytes
        self.tags = []
        for i in range(self.tag_count):
            o = self.off(self.tag_array_ptr) + i * 32
            cls = self.d[o:o + 4][::-1].decode('latin1')
            tid, name_ptr, data_ptr = struct.unpack_from('<III', self.d, o + 12)
            self.tags.append({'cls': cls, 'id': tid, 'name': self.cstr(name_ptr), 'ptr': data_ptr})

    def off(self, ptr):
        return ptr - self.base + self.tag_off

    def cstr(self, ptr):
        o = self.off(ptr)
        return self.d[o:self.d.index(b'\0', o)].decode('latin1')

    def tag_by_id(self, tid):
        return self.tags[tid & 0xFFFF]

    def reflexive(self, struct_off, field_off):
        """Return (count, file_offset) of a reflexive (count, ptr, 0) at struct_off+field_off."""
        count, ptr, _ = struct.unpack_from('<III', self.d, struct_off + field_off)
        return count, (self.off(ptr) if count else None)
