# Python 3; ROS 1.610637.617289; isolated BigWorld Python controller checks.
import ast
from pathlib import Path
from types import SimpleNamespace

root = Path(__file__).resolve().parents[1]
source = root / 'payload' / 'RosPayload.py'
tree = ast.parse(source.read_text(encoding='utf-8'))
functions = [node for node in tree.body if isinstance(node, ast.FunctionDef)
             and node.name in ('_pb_rf_restore', '_pb_rf_tick')]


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
assert rail.getShootInterval() == 0.04
rail.delay = 0.01
assert rail.getShootInterval() == 0.01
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
print('Rapid fire: scaling, native updates, bounds, swaps, disable, owner loss, restoration passed')
