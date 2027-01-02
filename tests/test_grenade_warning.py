"""Verify Grenade Warning Python scanner classification, timer tracking, and config slot 69."""
import ast
import os
from pathlib import Path
import tempfile
import types
import unittest

SOURCE = Path(__file__).resolve().parents[1] / 'python' / '0xposeidon_hariki.py'


class Vec3:
    def __init__(self, x, y, z):
        self.x, self.y, self.z = x, y, z


class DtsBombSummonEntity:
    def __init__(self, eid, pos, lifespan=4.0, model='frag.gim', sfx='explode.sfx',
                 rlist=None, has_exploded=False, in_world=True):
        self.id = eid
        self.gameObject = types.SimpleNamespace(transform=types.SimpleNamespace(position=pos))
        self.lifespan = lifespan
        self._model = model
        self._sfx = sfx
        self._rlist = rlist or [{'RANGE': 90.0}]
        self.hasExploded = has_exploded
        self.inWorld = in_world

    def bombData(self):
        return {'BOMB_MODEL': self._model}

    def explodeData(self):
        return {'EXPLODE_SFX': self._sfx, 'EXPLODE_RANGE_STATE_LIST': self._rlist}


class AutoRoyaleLandmine:
    def __init__(self, eid, pos):
        self.id = eid
        self.position = pos
        self.hasExploded = False
        self.inWorld = True


class GrenadeWarningTests(unittest.TestCase):
    def setUp(self):
        tree = ast.parse(SOURCE.read_text(encoding='utf-8'))
        defs = [n for n in tree.body if isinstance(n, (ast.FunctionDef, ast.ClassDef)) or (
            isinstance(n, ast.Assign) and any(isinstance(t, ast.Name) and t.id == '_PB_GRENADE_CLASSES' for t in n.targets)
        )]
        self.tmp = tempfile.TemporaryDirectory(prefix='poseidon-grenade-')
        self.out_path = Path(self.tmp.name) / '.grenade_data.txt'
        self.ns = {
            'os': os,
            'time': __import__('time'),
            '_PB_GRENADE_PATH': str(self.out_path),
            '_PB_GRENADE_SEEN': {},
            '_PB_GRENADE_LAST_EMPTY': [False],
        }
        exec(compile(ast.Module(body=defs, type_ignores=[]), str(SOURCE), 'exec'), self.ns)

    def tearDown(self):
        self.tmp.cleanup()

    def test_grenade_classification_and_clear(self):
        cfg = [0.0] * 100
        cfg[69] = 1.0
        mp = Vec3(0.0, 0.0, 0.0)
        ents = {
            1: DtsBombSummonEntity(10, Vec3(60.0, 0.0, 0.0), lifespan=3.5),
            2: DtsBombSummonEntity(11, Vec3(120.0, 0.0, 0.0), lifespan=5.0, model='smoke_grenade.gim'),
            3: DtsBombSummonEntity(12, Vec3(150.0, 0.0, 0.0), lifespan=2.5, sfx='flash_bang.sfx'),
            4: DtsBombSummonEntity(13, Vec3(50.0, 0.0, 0.0), has_exploded=True),
            5: AutoRoyaleLandmine(14, Vec3(40.0, 0.0, 0.0)),
            6: DtsBombSummonEntity(15, Vec3(2000.0, 0.0, 0.0)), # > 120m -> skipped
        }
        self.ns['_pb_grenades_tick'](cfg, ents, mp, 2, lambda p: (0.4, 0.6))
        lines = self.out_path.read_text(encoding='utf-8').strip().splitlines()
        self.assertEqual(lines[0], '2')
        self.assertEqual(len(lines), 5) # header + 4 valid items
        self.assertIn('|FRAG', lines[1])
        self.assertIn('|SMOKE', lines[2])
        self.assertIn('|FLASH', lines[3])
        self.assertIn('|MINE', lines[4])

        # Disable cfg[69] -> clears to '0'
        cfg[69] = 0.0
        self.ns['_pb_grenades_tick'](cfg, ents, mp, 2, lambda p: (0.4, 0.6))
        self.assertEqual(self.out_path.read_text(encoding='utf-8').strip(), '0')


if __name__ == '__main__':
    unittest.main()
