"""Host tests for ROS Hariki proximity grenade warning logic."""

from pathlib import Path
import sys
import tempfile
import time
import types
import unittest
from unittest.mock import patch


SCRIPT = Path(__file__).resolve().parents[1] / 'src' / 'GrenadeWarningScript.inc'


class Vec3:
    def __init__(self, x, y, z):
        self.x, self.y, self.z = float(x), float(y), float(z)


class DtsBombSummonEntity:
    def __init__(self, eid, x, y, z, explode_data=None, bomb_data=None,
                 lifespan=4.0, has_exploded=False, bomb_id=0, explode_id=0):
        self.id = eid
        self.gameObject = types.SimpleNamespace(
            transform=types.SimpleNamespace(position=Vec3(x, y, z))
        )
        self.position = Vec3(x, y, z)
        self.lifespan = lifespan
        self.hasExploded = has_exploded
        self.damageFlowControlTimer = None
        self.flowLeftTime = 0.0
        if explode_data is not None:
            self.explodeData = explode_data
        if bomb_data is not None:
            self.bombData = bomb_data
        if bomb_id:
            self.bombID = bomb_id
        if explode_id:
            self.explodeID = explode_id

    def doExploedAndNotifyServer(self, pos=None):
        pass


class AutoRoyaleSmoke:
    def __init__(self, eid, x, y, z):
        self.id = eid
        self.position = Vec3(x, y, z)


class PlayerEntity:
    def __init__(self, x, y, z):
        self.id = 1
        self.deadInGame = False
        self.gameObject = types.SimpleNamespace(
            transform=types.SimpleNamespace(position=Vec3(x, y, z))
        )
        self.position = Vec3(x, y, z)

    def getViewPos(self):
        return self.position

    def getViewDirection(self):
        return Vec3(0, 0, 1)


def load_source():
    text = SCRIPT.read_text(encoding='utf-8')
    return text.split('R"POSEIDON_GRENADE(\n', 1)[1].rsplit('\n)POSEIDON_GRENADE"', 1)[0]


class GrenadeWarningTests(unittest.TestCase):
    def test_warns_inside_damage_radius_and_disappears_outside(self):
        source = load_source()
        callbacks = []
        player = PlayerEntity(0, 0, 0)
        frag = DtsBombSummonEntity(
            101, 50, 0, 0,  # 5.0m away; max range = 100 units = 10.0m
            explode_data={'EXPLODE_RANGE_STATE_LIST': [{'RANGE': 40.0}, {'RANGE': 100.0}]},
            bomb_data={'BOMB_TYPE': 'frag'},
            lifespan=4.0,
        )
        bigworld = types.ModuleType('BigWorld')
        bigworld.player = lambda: player
        bigworld.entities = {1: player, 101: frag}
        bigworld.callback = lambda delay, fn: callbacks.append((delay, fn))

        with tempfile.TemporaryDirectory() as directory, patch.dict(sys.modules, {'BigWorld': bigworld}):
            cfg = Path(directory) / 'aim_cfg.txt'

            def write_cfg(enabled):
                values = ['0'] * 100
                values[42] = str(time.time())
                values[79] = '1' if enabled else '0'
                cfg.write_text(' '.join(values), encoding='ascii')

            write_cfg(True)
            scope = {
                '_POSEIDON_DIR': directory,
                '_pb_w2s_get': lambda: (1, lambda p: (0.6, 0.5)),
            }
            exec(compile(source, str(SCRIPT), 'exec'), scope)
            self.assertEqual(callbacks[0][0], 0.016)

            # Inside radius (5.0m <= 10.0m): warning is emitted.
            lines = (Path(directory) / '.grenade_data.txt').read_text().splitlines()
            self.assertEqual(len(lines), 2)
            parts = lines[1].split('|')
            nums = parts[0].split()
            self.assertEqual(parts[1], 'GRENADE')
            self.assertAlmostEqual(float(nums[4]), 5.0, places=2)
            self.assertAlmostEqual(float(nums[5]), 10.0, places=2)

            # Player moves until bomb won't affect or damage them (10.5m > 10.0m): warning disappears.
            player.gameObject.transform.position = Vec3(-55, 0, 0)
            callbacks.pop(0)[1]()
            lines = (Path(directory) / '.grenade_data.txt').read_text().splitlines()
            self.assertEqual(len(lines), 1)
            self.assertEqual(scope['_PB_GRENADE_STATE']['active'], 0)

            # Move back into edge of blast radius (9.5m <= 10.0m): warning reappears.
            player.gameObject.transform.position = Vec3(-45, 0, 0)
            callbacks.pop(0)[1]()
            lines = (Path(directory) / '.grenade_data.txt').read_text().splitlines()
            self.assertEqual(len(lines), 2)
            self.assertAlmostEqual(float(lines[1].split()[4]), 9.5, places=2)

            # Turning feature off clears file and backs off to idle poll.
            write_cfg(False)
            callbacks.pop(0)[1]()
            self.assertEqual((Path(directory) / '.grenade_data.txt').read_text().strip(), '0')
            self.assertEqual(callbacks[0][0], 0.25)

    def test_ignores_smoke_and_finished_explosions_and_resolves_legacy_properties(self):
        source = load_source()
        callbacks = []
        player = PlayerEntity(0, 0, 0)
        smoke_entity = AutoRoyaleSmoke(201, 10, 0, 0)
        smoke_bomb = DtsBombSummonEntity(
            202, 20, 0, 0,
            explode_data={'EXPLODE_RANGE_STATE_LIST': []},
            bomb_data={'BOMB_TYPE': 'smoke'},
        )
        done_bomb = DtsBombSummonEntity(
            203, 20, 0, 0,
            explode_data={'EXPLODE_RANGE_STATE_LIST': [{'RANGE': 90.0}]},
            has_exploded=True,
        )
        dot_bomb = DtsBombSummonEntity(
            204, 30, 0, 0,
            bomb_id=501,
        )
        dot_bomb.hasExploded = True
        dot_bomb.damageFlowControlTimer = 99
        dot_bomb.flowLeftTime = 2.5
        dot_bomb.explodePos = Vec3(30, 0, 0)

        legacy = types.ModuleType('legacyProperties')
        legacy.getDtsBombData = lambda bid: {'EXPLODE_ID': 601, 'BOMB_TYPE': 'molotov'} if bid == 501 else None
        legacy.getDtsExplodeData = lambda eid: {'EXPLODE_RANGE_STATE_LIST': [{'RANGE': 80.0}]} if eid == 601 else None

        bigworld = types.ModuleType('BigWorld')
        bigworld.player = lambda: player
        bigworld.entities = {1: player, 201: smoke_entity, 202: smoke_bomb, 203: done_bomb, 204: dot_bomb}
        bigworld.callback = lambda delay, fn: callbacks.append((delay, fn))

        with tempfile.TemporaryDirectory() as directory, patch.dict(
                sys.modules, {'BigWorld': bigworld, 'legacyProperties': legacy}):
            values = ['0'] * 100
            values[42] = str(time.time())
            values[79] = '1'
            (Path(directory) / 'aim_cfg.txt').write_text(' '.join(values), encoding='ascii')

            scope = {'_POSEIDON_DIR': directory, '_pb_w2s_get': lambda: (0, None)}
            exec(compile(source, str(SCRIPT), 'exec'), scope)
            lines = (Path(directory) / '.grenade_data.txt').read_text().splitlines()
            self.assertEqual(len(lines), 2)
            self.assertIn('204|MOLOTOV', lines[1])
            self.assertEqual(float(lines[1].split()[4]), 3.0)
            self.assertEqual(float(lines[1].split()[5]), 8.0)

            # Moving outside 8.0m radius hides the active DoT hazard too.
            player.gameObject.transform.position = Vec3(-60, 0, 0)  # 9.0m away
            callbacks.pop(0)[1]()
            lines = (Path(directory) / '.grenade_data.txt').read_text().splitlines()
            self.assertEqual(len(lines), 1)


if __name__ == '__main__':
    unittest.main()
