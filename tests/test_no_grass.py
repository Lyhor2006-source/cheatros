"""Host smoke check for v155 No Grass flag toggling, model hiding, and restore."""

from pathlib import Path
import sys
import tempfile
import time
import types
import unittest
from unittest.mock import patch


SCRIPT = Path(__file__).resolve().parents[1] / 'src' / 'NoGrassScript.inc'


class FakeModel:
    def __init__(self, filename, visible=True):
        self.filename = filename
        self.visible = visible


class FakeScene:
    def __init__(self, models):
        self._models = models
        self.render_grass_calls = []
        self.enable_grass = True
        self.terrain = types.SimpleNamespace(grass_visible=True)

    def enable_render_grass(self, enabled):
        self.render_grass_calls.append(enabled)

    def get_models(self):
        return self._models


class NoGrassTests(unittest.TestCase):
    def test_disable_and_restore_grass(self):
        source = SCRIPT.read_text(encoding='utf-8')
        source = source.split('R"POSEIDON_NOGRASS(\n', 1)[1].rsplit('\n)POSEIDON_NOGRASS"', 1)[0]
        callbacks = []
        bigworld = types.ModuleType('BigWorld')
        bigworld.callback = lambda delay, fn: callbacks.append((delay, fn))

        grass_model = FakeModel('res/scene/foliage/grass_01.gim', True)
        weed_model = FakeModel('res/scene/weed_patch.gim', True)
        house_model = FakeModel('res/scene/house_01.gim', True)
        scene = FakeScene([grass_model, weed_model, house_model])
        world = types.ModuleType('world')
        world.get_active_scene = lambda: scene

        with tempfile.TemporaryDirectory() as directory, patch.dict(
                sys.modules, {'BigWorld': bigworld, 'world': world}):
            cfg = Path(directory) / 'aim_cfg.txt'

            def write_cfg(enabled):
                values = ['0'] * 100
                values[42] = str(time.time())
                values[77] = '1' if enabled else '0'
                cfg.write_text(' '.join(values), encoding='ascii')

            write_cfg(True)
            scope = {'_POSEIDON_DIR': directory}
            exec(compile(source, str(SCRIPT), 'exec'), scope)

            self.assertEqual(scene.render_grass_calls, [False])
            self.assertFalse(scene.enable_grass)
            self.assertFalse(scene.terrain.grass_visible)
            self.assertFalse(grass_model.visible)
            self.assertFalse(weed_model.visible)
            self.assertTrue(house_model.visible)
            self.assertEqual(scope['_PB_NOGRASS_STATE']['models_hidden'], 2)

            # Turn No Grass off -> cleanly restores flags and models.
            write_cfg(False)
            callbacks.pop(0)[1]()
            self.assertEqual(scene.render_grass_calls, [False, True])
            self.assertTrue(scene.enable_grass)
            self.assertTrue(scene.terrain.grass_visible)
            self.assertTrue(grass_model.visible)
            self.assertTrue(weed_model.visible)
            self.assertEqual(scope['_PB_NOGRASS_STATE']['models_hidden'], 0)


if __name__ == '__main__':
    unittest.main()
