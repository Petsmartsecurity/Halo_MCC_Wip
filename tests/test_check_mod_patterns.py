"""check_mod_patterns attributes a hook file to the module it scans (no MCC needed)."""
import pathlib, sys, unittest
sys.path.insert(0, str(pathlib.Path(__file__).parents[1] / 'tools' / 'shared'))
import check_mod_patterns as c

class TargetModule(unittest.TestCase):
    def test_halo2_by_get_module_handle(self):
        self.assertEqual(c.target_module('HMODULE h = GetModuleHandleA("halo2.dll");'), {'halo2'})

    def test_halo2_by_get_module_handle_ex(self):
        self.assertEqual(c.target_module('GetModuleHandleExA(0, "halo2.dll", &h);'), {'halo2'})

    def test_halo1_unchanged(self):
        self.assertEqual(c.target_module('GetModuleHandleA("halo1.dll")'), {'halo1'})

    def test_exe_unchanged(self):
        self.assertEqual(c.target_module('GetModuleHandleA(nullptr)'), {'exe'})

    def test_other_string_with_halo2_is_not_a_scan(self):
        self.assertEqual(c.target_module('printf("halo2.dll vanished"); GetModuleHandleA("halo1.dll");'), {'halo1'})

    def test_real_h2_hook_file(self):
        src = pathlib.Path(__file__).parents[1] / 'mcc-ap' / 'HaloAP_DLL' / 'hooks' / 'h2_observe.cpp'
        if src.exists():
            self.assertEqual(c.target_module(src.read_text(encoding='utf-8')), {'halo2'})

if __name__ == '__main__':
    unittest.main()
