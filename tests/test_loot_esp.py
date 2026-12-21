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
        names = types.ModuleType('dts_appearance_utils')
        names.getDtsPropName = lambda prop_id: {101: 'AK-47', 102: 'Rifle ammo',
                                                103: '4x Scope'}.get(prop_id, '')
        with tempfile.TemporaryDirectory() as directory, patch.dict(
                sys.modules, {'BigWorld': bigworld, 'dts_appearance_utils': names}):
            cfg = Path(directory) / 'aim_cfg.txt'
            selection = Path(directory) / '.loot_select.txt'
            selection.write_text('101\n103\n', encoding='ascii')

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
            self.assertEqual(callbacks[0][0], 0.016)
            rows = (Path(directory) / '.loot_data.txt').read_text().splitlines()
            self.assertEqual(rows[0], '1')
            self.assertEqual([int(row.split()[0]) for row in rows[1:]], [1, 3])
            self.assertEqual([int(row.split('|')[0].split()[-1]) for row in rows[1:]], [101, 103])
            self.assertEqual([row.split('|')[1] for row in rows[1:]], ['AK-47', '4x Scope'])
            catalog = (Path(directory) / '.loot_catalog.txt').read_text()
            self.assertIn('2 102|Rifle ammo', catalog)
            selection.write_text('102\n', encoding='ascii')
            callbacks.pop(0)[1]()
            rows = (Path(directory) / '.loot_data.txt').read_text().splitlines()
            self.assertEqual(len(rows), 2)
            self.assertIn('102|Rifle ammo', rows[1])
            config(False)
            callbacks.pop(0)[1]()
            self.assertEqual((Path(directory) / '.loot_data.txt').read_text().strip(), '0')
            self.assertEqual(callbacks[0][0], 0.5)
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
            (Path(directory) / '.loot_select.txt').write_text(
                '\n'.join(str(i) for i in range(1, 513)), encoding='ascii')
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

    def test_teleport_selected_and_all_loot(self):
        source = SCRIPT.read_text(encoding='utf-8')
        source = source.split('R"POSEIDON_LOOT(\n', 1)[1].rsplit('\n)POSEIDON_LOOT"', 1)[0]
        callbacks = []

        class FakePlayer:
            def __init__(self):
                self.position = Position(50, 5, 10)
                self.refresh_count = 0

            def getGroundProps(self):
                return []

            def refreshDtsPackage(self):
                self.refresh_count += 1

        player = FakePlayer()
        bigworld = types.ModuleType('BigWorld')
        bigworld.player = lambda: player
        gun = DtsProp(101, 'PropTypeGun', 100)
        ammo = DtsProp(102, 'PropTypeBullet', 120)
        scope_item = DtsProp(103, 'PropTypeGunComponentAim', 140)
        far_gun = DtsProp(105, 'PropTypeGun', 12500)  # 1245m away -> beyond 1200m range
        mid_gun = DtsProp(106, 'PropTypeGun', 8000)   # 795m away -> within 1200m range
        other = OtherEntity()
        bigworld.entities = {1: gun, 2: ammo, 3: scope_item, 4: far_gun, 5: mid_gun, 6: other}
        bigworld.callback = lambda delay, fn: callbacks.append((delay, fn))
        with tempfile.TemporaryDirectory() as directory, patch.dict(sys.modules, {'BigWorld': bigworld}):
            cfg = Path(directory) / 'aim_cfg.txt'
            selection = Path(directory) / '.loot_select.txt'
            selection.write_text('101\n103\n106\n', encoding='ascii')

            def write_cfg(tp_enabled):
                values = ['0'] * 100
                values[42] = str(time.time())
                values[74] = '0'
                values[75] = '1200'
                values[76] = '1' if tp_enabled else '0'
                cfg.write_text(' '.join(values), encoding='ascii')

            write_cfg(True)
            scope = {'_POSEIDON_DIR': directory}
            exec(compile(source, str(SCRIPT), 'exec'), scope)
            self.assertEqual(callbacks[0][0], 0.15)
            self.assertEqual(scope['_PB_LOOT_STATE']['teleported'], 3)
            self.assertEqual(player.refresh_count, 1)
            # Teleported props appear in getGroundProps() so the Pickup UI lists them.
            ground = player.getGroundProps()
            self.assertEqual({item.propID for item in ground}, {101, 103, 106})
            # Placed near player (within 1m) with natural offset, not stacked identically.
            for item in (gun, scope_item, mid_gun):
                dist = ((item.position.x - 50.0) ** 2 + (item.position.z - 10.0) ** 2) ** 0.5
                self.assertGreater(dist, 3.0)
                self.assertLess(dist, 8.0)
                self.assertEqual(item.position.y, 5.0)
            self.assertEqual(ammo.position.x, 120)
            self.assertEqual(far_gun.position.x, 12500)
            self.assertEqual(other.position.x, 0)

            # Empty selection pulls remaining in-range loot (ammo) after interval elapses.
            selection.write_text('', encoding='ascii')
            scope['_PB_LOOT_TP_LAST'][0] = 0.0
            callbacks.pop(0)[1]()
            self.assertEqual(scope['_PB_LOOT_STATE']['teleported'], 4)
            self.assertEqual({item.propID for item in player.getGroundProps()}, {101, 102, 103, 106})
            ammo_dist = ((ammo.position.x - 50.0) ** 2 + (ammo.position.z - 10.0) ** 2) ** 0.5
            self.assertLess(ammo_dist, 8.0)
            self.assertEqual(far_gun.position.x, 12500)

            # Disabling teleport clears pickup list and restores original coordinates.
            write_cfg(False)
            callbacks.pop(0)[1]()
            self.assertEqual(scope['_PB_LOOT_STATE']['teleported'], 0)
            self.assertEqual(player.getGroundProps(), [])
            self.assertEqual((gun.position.x, gun.position.y, gun.position.z), (100.0, 0.0, 0.0))
            self.assertEqual((ammo.position.x, ammo.position.y, ammo.position.z), (120.0, 0.0, 0.0))
            self.assertEqual((scope_item.position.x, scope_item.position.y, scope_item.position.z), (140.0, 0.0, 0.0))

    def test_remote_pickup_blinks_to_true_server_position_and_returns(self):
        source = SCRIPT.read_text(encoding='utf-8')
        source = source.split('R"POSEIDON_LOOT(\n', 1)[1].rsplit('\n)POSEIDON_LOOT"', 1)[0]
        callbacks = []
        moved_positions = []
        picked = []

        class FakeMoveUnit:
            def setCharacterPosNoTeleport(self, vec):
                moved_positions.append((vec.x, vec.y, vec.z))

        class FakePlayer:
            def __init__(self):
                self.position = Position(50, 5, 10)
                self.moveUnit = FakeMoveUnit()

            def getGroundProps(self):
                return []

            def refreshDtsPackage(self):
                pass

        class PickableProp(DtsProp):
            def __init__(self, prop_id, kind, x):
                super().__init__(prop_id, kind, x)
                self.gameObject = types.SimpleNamespace(
                    transform=types.SimpleNamespace(position=Position(x, 0, 0)))

            def tryPickUp(self, isSmart=False):
                picked.append((self.propID, isSmart, list(moved_positions)))
                return True

        player = FakePlayer()
        bigworld = types.ModuleType('BigWorld')
        bigworld.player = lambda: player
        gun = PickableProp(101, 'PropTypeGun', 250)  # 20m away on server
        bigworld.entities = {1: gun}
        bigworld.callback = lambda delay, fn: callbacks.append((delay, fn))
        with tempfile.TemporaryDirectory() as directory, patch.dict(sys.modules, {'BigWorld': bigworld}):
            values = ['0'] * 100
            values[42] = str(time.time())
            values[74] = '0'
            values[75] = '1200'
            values[76] = '1'
            (Path(directory) / 'aim_cfg.txt').write_text(' '.join(values), encoding='ascii')
            (Path(directory) / '.loot_select.txt').write_text('101\n', encoding='ascii')

            scope = {'_POSEIDON_DIR': directory}
            exec(compile(source, str(SCRIPT), 'exec'), scope)
            # Visual transform moved near player while true server entity.position stayed at x=250.
            self.assertEqual(gun.position.x, 250)
            self.assertLess(abs(gun.gameObject.transform.position.x - 50.0), 8.0)

            callbacks.clear()
            gun.tryPickUp(True)
            # Moved player to true server prop pos (250, 0, 0), scheduled 0.15s pickup.
            self.assertEqual(moved_positions, [(250.0, 0.0, 0.0)])
            self.assertEqual(callbacks[0][0], 0.15)
            callbacks.pop(0)[1]()
            self.assertEqual(len(picked), 1)
            self.assertEqual(picked[0][0], 101)
            # Scheduled 0.12s return to original player pos (50, 5, 10).
            self.assertEqual(callbacks[0][0], 0.12)
            callbacks.pop(0)[1]()
            self.assertEqual(moved_positions[-1], (50.0, 5.0, 10.0))


if __name__ == '__main__':
    unittest.main()
