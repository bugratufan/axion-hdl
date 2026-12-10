"""
Module and instance names end up in output file names, so they must not be able
to point outside the output directory.
"""
import os
import subprocess
import sys
import tempfile
import unittest

ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

REGS = 'base_addr: "0x0"\nregisters:\n  - name: a\n    addr: "0x00"\n    access: RW\n'


def run_cli(workdir, *args):
    env = dict(os.environ, PYTHONPATH=ROOT)
    return subprocess.run([sys.executable, '-W', 'ignore', '-m', 'axion_hdl.cli', *args],
                          cwd=workdir, env=env, capture_output=True, text=True)


class TestModuleNameSafety(unittest.TestCase):

    def check_rejected(self, source_name, content):
        with tempfile.TemporaryDirectory() as d:
            out = os.path.join(d, 'work', 'out')
            os.makedirs(out)
            victim = os.path.join(d, 'victim')
            os.makedirs(victim)
            src = os.path.join(d, 'work', source_name)
            with open(src, 'w') as f:
                f.write(content.replace('@VICTIM@', victim))
            res = run_cli(os.path.join(d, 'work'), '-s', src, '-o', out, '--all')
            self.assertNotEqual(res.returncode, 0, res.stdout + res.stderr)
            self.assertIn('Invalid module name', res.stdout + res.stderr)
            written = [os.path.join(r, f) for r, _, fs in os.walk(d) for f in fs]
            outside = [p for p in written if not p.startswith(os.path.join(d, 'work'))]
            self.assertEqual(outside, [], 'files written outside the output directory')

    def test_relative_traversal_yaml(self):
        """SEC-001: a YAML module name with '..' is rejected and nothing is written outside the output directory"""
        self.check_rejected('a.yaml', 'module: "../../victim/pwn"\n' + REGS)

    def test_absolute_path_yaml(self):
        """SEC-001: a YAML module name that is an absolute path is rejected"""
        self.check_rejected('b.yaml', 'module: "@VICTIM@/abs"\n' + REGS)

    def test_traversal_json(self):
        """SEC-001: a JSON module name with a path is rejected"""
        self.check_rejected('c.json', '{"module": "../../victim/j", "base_addr": "0x0", "registers": '
                                      '[{"name": "a", "addr": "0x00", "access": "RW"}]}')

    def test_traversal_toml(self):
        """SEC-001: a TOML module name with a path is rejected"""
        self.check_rejected('d.toml', 'module = "../../victim/t"\nbase_addr = "0x0"\n'
                                      '[[registers]]\nname = "a"\naddr = "0x00"\naccess = "RW"\n')

    def test_traversal_xml(self):
        """SEC-001: an XML module name with a path is rejected"""
        self.check_rejected('e.xml', '<register_map module="../../victim/x" base_addr="0x0">'
                                     '<register name="a" addr="0x00" access="RW"/></register_map>')

    def test_valid_name_still_works(self):
        """SEC-001: an ordinary identifier is accepted"""
        with tempfile.TemporaryDirectory() as d:
            src = os.path.join(d, 'ok.yaml')
            with open(src, 'w') as f:
                f.write('module: my_block_2\n' + REGS)
            res = run_cli(d, '-s', src, '-o', os.path.join(d, 'out'), '--vhdl')
            self.assertEqual(res.returncode, 0, res.stdout + res.stderr)
            self.assertTrue(os.path.exists(os.path.join(d, 'out', 'my_block_2_axion_reg.vhd')))

    def test_hierarchy_instance_name(self):
        """SEC-002: a hierarchy instance name with a path is rejected"""
        with tempfile.TemporaryDirectory() as d:
            src = os.path.join(d, 'ok.yaml')
            with open(src, 'w') as f:
                f.write('module: blk\n' + REGS)
            hier = os.path.join(d, 'hier.yaml')
            with open(hier, 'w') as f:
                f.write('instances:\n  - module: blk\n    instance: "../../x"\n    base_addr: "0x1000"\n')
            res = run_cli(d, '-s', src, '--hier', hier, '-o', os.path.join(d, 'out'), '--vhdl')
            self.assertNotEqual(res.returncode, 0, res.stdout + res.stderr)
            self.assertIn('Invalid instance name', res.stdout + res.stderr)


if __name__ == '__main__':
    unittest.main()
