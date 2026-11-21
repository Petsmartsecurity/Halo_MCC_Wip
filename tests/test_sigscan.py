import struct, sys, unittest, pathlib
sys.path.insert(0, str(pathlib.Path(__file__).parents[1] / 'tools' / 'shared'))
import sigscan

def tiny_pe(body):
    """Minimal PE: one .text section at VA 0x1000, raw 0x200."""
    d = bytearray(0x200 + len(body))
    d[0:2] = b'MZ'; struct.pack_into('<I', d, 0x3C, 0x40)
    d[0x40:0x44] = b'PE\0\0'; struct.pack_into('<HH', d, 0x46, 1, 0); struct.pack_into('<H', d, 0x54, 0)
    o = 0x40 + 24
    d[o:o + 8] = b'.text\0\0\0'; struct.pack_into('<IIII', d, o + 8, len(body), 0x1000, len(body), 0x200)
    d[0x200:] = body
    return bytes(d)

class SigScan(unittest.TestCase):
    def test_wildcards_and_rva(self):
        pe = tiny_pe(b'\x90' * 16 + b'\x48\x89\x5C\x24\x08\x57' + b'\x90' * 8)
        self.assertEqual(sigscan.scan(pe, '48 89 5C 24 ? 57'), [0x1010])
        self.assertEqual(sigscan.scan(pe, '? 89 5C'), [0x1010])

    def test_no_match(self):
        self.assertEqual(sigscan.scan(tiny_pe(b'\x90' * 32), '48 89'), [])

    def test_multiple_hits(self):
        self.assertEqual(sigscan.scan(tiny_pe(b'\xAA\xBB\x00\xAA\xBB'), 'AA BB'), [0x1000, 0x1003])

    def test_all_wildcard_is_rejected(self):
        with self.assertRaises(ValueError):
            sigscan.scan(tiny_pe(b'\x90' * 8), '? ??')

if __name__ == '__main__':
    unittest.main()
