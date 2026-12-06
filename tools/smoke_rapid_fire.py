# Python 3; ROS 1.610637.617289; isolated BigWorld Python controller checks.
import ast
from pathlib import Path
from types import SimpleNamespace

root = Path(__file__).resolve().parents[1]
source = root / 'payload' / 'RosPayload.py'
tree = ast.parse(source.read_text(encoding='utf-8'))
functions = [node for node in tree.body if isinstance(node, ast.FunctionDef)
             and node.name in ('_pb_rf_restore', '_pb_rf_selected', '_pb_rf_tick')]


class GunRail:
    __module__ = 'weapon.DtsRail'

    def __init__(self):
        self.delay = 0.1

    def getShootInterval(self):
        return self.delay


player = object()
owner = [player]
rail = GunRail()
selected = [rail]
config = [0.0] * 55
config[54] = 2.0
env = dict(_PB_RF_STATE={'record': None},
           BigWorld=SimpleNamespace(player=lambda: owner[0]),
           _pb_gameplay_player=lambda me: me is player,
           _pb_aimcfg=lambda: config,
           _pb_rf_config=lambda: config,
           _pb_ar_probe=lambda me: ((0, 1, 2), 30, 30, [], selected, 1, None))
exec(compile(ast.Module(body=functions, type_ignores=[]), str(source), 'exec'), env)
tick, restore = env['_pb_rf_tick'], env['_pb_rf_restore']
tick(player, config)
assert 'getShootInterval' not in vars(rail)
config[53] = 1
tick(player, config)
assert rail.getShootInterval() == 0.05
rail.delay = 0.2
assert rail.getShootInterval() == 0.1  # Native buffs are evaluated on each call.
config[54] = 5
assert rail.getShootInterval() == 0.04
config[54] = 100
assert rail.getShootInterval() == 0.01
rail.delay = 0.01
assert rail.getShootInterval() == 0.005
rail.delay = 0.001
assert rail.getShootInterval() == 0.001
rail.delay = 0.1
for bad in (float('nan'), float('inf')):
    config[54] = bad
    assert rail.getShootInterval() == 0.1
config[54] = 2
replacement = GunRail()
selected[:] = [replacement]
assert rail.getShootInterval() == 0.1
tick(player, config)
assert 'getShootInterval' not in vars(rail)
assert replacement.getShootInterval() == 0.05
env['_pb_rf_config'] = lambda: None
assert replacement.getShootInterval() == 0.1
env['_pb_rf_config'] = lambda: config
owner[0] = None
assert replacement.getShootInterval() == 0.1
owner[0] = player
config[53] = 0
assert replacement.getShootInterval() == 0.1
tick(player, config)
assert 'getShootInterval' not in vars(replacement)
config[53] = 1
custom = lambda: 0.3
replacement.getShootInterval = custom
tick(player, config)
assert replacement.getShootInterval() == 0.15
assert restore() and replacement.getShootInterval is custom
tick(player, config)
external = lambda: 0.7
replacement.getShootInterval = external
assert restore() and replacement.getShootInterval is external
tick(player, config[:53])
assert env['_PB_RF_STATE']['record'] is None
selected[:] = [GunRail(), GunRail()]
tick(player, config)
assert env['_PB_RF_STATE']['record'] is None
selected[:] = [SimpleNamespace(getShootInterval=lambda: 0.1)]
tick(player, config)
assert env['_PB_RF_STATE']['record'] is None

class ColdWeaponRail(GunRail):
    __module__ = 'weapon.DtsRail'


# A melee rail has no gun slot or ammo probe result. Use the actual manager path.
melee = ColdWeaponRail()
manager = SimpleNamespace(_weapon=SimpleNamespace(_curRail=melee))
melee_player = SimpleNamespace(spaceID=1, GetComponent=lambda name: manager)
player = melee_player
owner[0] = player
env['_pb_ar_probe'] = lambda me: (_ for _ in ()).throw(AssertionError('ammo probe used for melee'))
config[54] = 20
tick(player, config)
assert melee.getShootInterval() == 0.005
melee.delay = 0.8
assert melee.getShootInterval() == 0.04
player.spaceID = 2
assert melee.getShootInterval() == 0.8
tick(player, config)
assert melee.getShootInterval() == 0.04

# Holstered melee immediately stops scaling; the newly equipped gun gets the hook.
gun = GunRail()
manager._weapon._curRail = gun
assert melee.getShootInterval() == 0.8
tick(player, config)
assert 'getShootInterval' not in vars(melee)
assert gun.getShootInterval() == 0.005
manager._weapon = None
assert gun.getShootInterval() == 0.1
tick(player, config)
assert 'getShootInterval' not in vars(gun)

# Throwables and charge/lock weapons have separate semantics; never broaden by duck typing.
for name in ('BombWeaponRail', 'ChargeWeaponRail', 'TrackingWeaponRail'):
    unsupported = type(name, (GunRail,), {'__module__': 'weapon.DtsRail'})()
    manager._weapon = SimpleNamespace(_curRail=unsupported)
    tick(player, config)
    assert 'getShootInterval' not in vars(unsupported)
manager._weapon = SimpleNamespace(_curRail=melee)
tick(player, config)
config[53] = 0
assert melee.getShootInterval() == 0.8
tick(player, config)
assert 'getShootInterval' not in vars(melee)
print('Rapid fire: 1-20x scaling, melee without ammo, active selection, scene changes, bounds and restoration passed')
