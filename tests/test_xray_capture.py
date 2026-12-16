"""Host checks of render routing; these cannot observe iOS screenshots/ReplayKit."""
import ast
import os
from pathlib import Path
import shutil
import subprocess
import tempfile
import types
import unittest


ROOT = Path(__file__).resolve().parents[1]


class XRayRuntimeChecks(unittest.TestCase):
    def setUp(self):
        source = ROOT / 'python' / '0xposeidon_hariki.py'
        tree = ast.parse(source.read_text(encoding='utf-8'))
        definitions = [node for node in tree.body if isinstance(node, (ast.FunctionDef, ast.ClassDef))]
        self.runtime = {}
        exec(compile(ast.Module(body=definitions, type_ignores=[]), str(source), 'exec'), self.runtime)

    def test_protected_body_forces_native_effect_off_even_with_conflicting_flag(self):
        cfg = [0.] * 100
        cfg[68] = cfg[69] = 1.
        controller = self.runtime['_PbXRayController']()
        controller.active = True
        controller.sync(cfg, types.SimpleNamespace(deadInGame=False), {})
        self.assertFalse(controller.active)

    def test_overlay_gets_bones_without_esp_master_or_aim_distance(self):
        cfg = [0.] * 100
        cfg[26] = cfg[69] = 1.
        cfg[8] = cfg[9] = 200.
        cfg[45], cfg[46] = 5., 600.
        detail = self.runtime['_pb_esp_detail']
        self.assertTrue(detail((100.,160.), (100.,40.), cfg, 1000.))
        self.assertFalse(detail((100.,160.), (100.,40.), cfg, 7000.))
        cfg[69] = 0.
        self.assertFalse(detail((100.,160.), (100.,40.), cfg, 1000.))


class XRayRendererChecks(unittest.TestCase):
    def test_production_config_and_renderer(self):
        compiler = os.environ.get('CXX') or shutil.which('c++') or shutil.which('g++')
        imgui = Path(os.environ.get('IMGUI', ROOT / 'third_party' / 'imgui'))
        if not compiler or not (imgui / 'imgui.cpp').is_file():
            self.skipTest('C++17 compiler and IMGUI=v1.90.9 checkout required')
        with tempfile.TemporaryDirectory(prefix='poseidon-xray-') as directory:
            executable = Path(directory) / ('check.exe' if os.name == 'nt' else 'check')
            sources = [ROOT / 'tests' / 'xray_capture_check.cpp', ROOT / 'src' / 'CheatConfig.cpp',
                       ROOT / 'src' / 'ESPRenderer.mm']
            sources.extend(imgui / name for name in ('imgui.cpp', 'imgui_draw.cpp',
                                                    'imgui_tables.cpp', 'imgui_widgets.cpp'))
            subprocess.run([compiler, '-std=c++17', '-x', 'c++', '-I' + str(ROOT / 'src'),
                            '-I' + str(imgui), *(str(source) for source in sources),
                            '-o', str(executable)], check=True)
            subprocess.run([str(executable)], check=True)


if __name__ == '__main__':
    unittest.main()
