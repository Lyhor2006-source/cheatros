"""Host smoke check for v155 DtsProp loot classification and scan budget."""

from pathlib import Path
import sys
import tempfile
import time
import types
import unittest
from unittest.mock import patch


SCRIPT = Path(__file__).resolve().parents[1] / 'src' / 'LootEspScript.inc'


class Position:
    def __init__(self, x, y, z):
        self.x, self.y, self.z = x, y, z


class DtsProp:
    def __init__(self, prop_id, kind, x):
        self.propID = prop_id
        self.propData = types.SimpleNamespace(PROP_TYPE=type(kind, (), {})())
        self.position = Position(x, 0, 0)


class OtherEntity:
    def __init__(self):
        self.position = Position(0, 0, 0)


class LootEspTests(unittest.TestCase):
    def test_categories_distance_and_disabled_scan(self):
        source = SCRIPT.read_text(encoding='utf-8')
        source = source.split('R"POSEIDON_LOOT(\n', 1)[1].rsplit('\n)POSEIDON_LOOT"', 1)[0]
        callbacks = []
        bigworld = types.ModuleType('BigWorld')
        bigworld.player = lambda: types.SimpleNamespace(position=Position(0, 0, 0))
        bigworld.entities = {
            1: DtsProp(101, 'PropTypeGun', 10),
            2: DtsProp(102, 'PropTypeBullet', 20),
            3: DtsProp(103, 'PropTypeGunComponentAim', 30),
            4: DtsProp(104, 'PropTypeGunComponentNumeric', 40),
            5: DtsProp(105, 'PropTypeGun', 2000),
            6: OtherEntity(),
        }
        bigworld.callback = lambda delay, fn: callbacks.append((delay, fn))
        with tempfile.TemporaryDirectory() as directory, patch.dict(sys.modules, {'BigWorld': bigworld}):
            cfg = Path(directory) / 'aim_cfg.txt'

            def config(enabled):
                values = ['0'] * 100
                values[42] = str(time.time())
                values[74] = '1' if enabled else '0'
                values[75] = '100'
                cfg.write_text(' '.join(values), encoding='ascii')

            config(True)
            scope = {'_POSEIDON_DIR': directory,
                     '_pb_w2s_get': lambda: (1, lambda pos: (pos.x / 100, 0.5))}
            exec(compile(source, str(SCRIPT), 'exec'), scope)
            self.assertEqual(callbacks[0][0], 0.35)
            rows = (Path(directory) / '.loot_data.txt').read_text().splitlines()
            self.assertEqual(rows[0], '1')
            self.assertEqual([int(row.split()[0]) for row in rows[1:]], [1, 2, 3])
            self.assertEqual([int(row.split()[-1]) for row in rows[1:]], [101, 102, 103])
            config(False)
            callbacks.pop(0)[1]()
            self.assertEqual((Path(directory) / '.loot_data.txt').read_text().strip(), '0')
            self.assertEqual(callbacks[0][0], 1.0)
            self.assertEqual(scope['_PB_LOOT_STATE']['scanned'], 0)

    def test_scan_caps_entities_and_labels(self):
        source = SCRIPT.read_text(encoding='utf-8')
        source = source.split('R"POSEIDON_LOOT(\n', 1)[1].rsplit('\n)POSEIDON_LOOT"', 1)[0]
        bigworld = types.ModuleType('BigWorld')
        bigworld.player = lambda: types.SimpleNamespace(position=Position(0, 0, 0))
        bigworld.entities = {i: DtsProp(i, 'PropTypeGun', float(i))
                             for i in range(1000)}
        bigworld.callback = lambda delay, fn: None
        with tempfile.TemporaryDirectory() as directory, patch.dict(sys.modules, {'BigWorld': bigworld}):
            values = ['0'] * 100
            values[42] = str(time.time())
            values[74] = '1'
            values[75] = '1200'
            (Path(directory) / 'aim_cfg.txt').write_text(' '.join(values), encoding='ascii')
            projections = []
            def project(position):
                projections.append(position)
                return 0.5, 0.5
            scope = {'_POSEIDON_DIR': directory,
                     '_pb_w2s_get': lambda: (1, project)}
            exec(compile(source, str(SCRIPT), 'exec'), scope)
            self.assertEqual(scope['_PB_LOOT_STATE']['scanned'], 512)
            self.assertLessEqual(len(projections), 80)
            self.assertEqual(len((Path(directory) / '.loot_data.txt').read_text().splitlines()), 49)


if __name__ == '__main__':
    unittest.main()
