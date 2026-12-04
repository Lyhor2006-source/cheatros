# Python 3; ROS 1.610637.617289; isolated BigWorld Python 2 controller checks.
import ast
import sys
from pathlib import Path
from types import SimpleNamespace as NS

source = Path(__file__).resolve().parents[1] / 'payload' / 'RosPayload.py'
tree = ast.parse(source.read_text(encoding='utf-8'))
names = ('_pb_fly_tick', '_pb_fly_restore')
functions = [n for n in tree.body if isinstance(n, ast.FunctionDef) and n.name in names]
sys.modules['const'] = NS(PlayerPose=NS(STAND=1, SQUAT=2, CRAWL=3))
class Vec:
    def __init__(self, x, y, z): self.x, self.y, self.z = x, y, z
sys.modules['math3d'] = NS(vector=Vec)


class Character:
    def __init__(self):
        self.gravity = 9.8
        self.verticalVelocity = -2.0

    def setGravity(self, value):
        self.gravity = value


character = Character()
move = NS(character=character, characterParams=NS(gravity=9.8),
          chInScene=True, _active=True, _pose=1)
player = NS(spaceID=1, position=Vec(2.0, 10.0, 4.0), GetComponent=lambda name: move)
current = [player]
env = dict(_PB_FLY_STATE={'record': None},
           BigWorld=NS(player=lambda: current[0]),
           _pb_gameplay_player=lambda me: me is player)
exec(compile(ast.Module(body=functions, type_ignores=[]), str(source), 'exec'), env)
tick = env['_pb_fly_tick']
config = [0.0] * 59
config[57] = 3.0
tick(player, config)
assert character.gravity == 9.8
config[56] = 1.0
for direction in (1.0, -1.0, 0.0):
    config[58] = direction
    before = player.position.y
    if env['_PB_FLY_STATE']['record']:
        env['_PB_FLY_STATE']['record']['last_at'] -= 0.02
    tick(player, config)
    assert character.gravity == 0.0
    assert character.verticalVelocity == 0.0
    assert (player.position.y - before) * direction > 0 if direction else player.position.y == before
config[57], config[58] = 100.0, 4.0
before = player.position.y
env['_PB_FLY_STATE']['record']['last_at'] -= 0.02
tick(player, config)
assert 0.0 < player.position.y - before <= 0.5
tick(player, None)
assert character.gravity == 9.8 and character.verticalVelocity == 0.0
for bad in (float('nan'), float('inf')):
    config[57] = bad
    tick(player, config)
    assert env['_PB_FLY_STATE']['record'] is None
config[57] = 3.0
for flag in ('inVehicle', 'inLandVehicle', '_observer', '_useParachute',
             '_useGlider', 'inFollowPlaneState'):
    tick(player, config)
    setattr(move, flag, True)
    tick(player, config)
    assert character.gravity == 9.8
    setattr(move, flag, False)
tick(player, config)
character.verticalVelocity = 42.0
config[56] = 0.0
tick(player, config)
assert character.verticalVelocity == 42.0
config[56] = 1.0
tick(player, config)
current[0] = None
tick(player, config)
assert character.gravity == 9.8
current[0] = player
tick(player, config)
player.spaceID = 2
tick(player, config)
assert env['_PB_FLY_STATE']['record']['scene'] == 2
replacement = Character()
move.character = replacement
tick(player, config)
assert env['_PB_FLY_STATE']['record']['character'] is replacement
tick(player, None)
assert replacement.gravity == 9.8
move._pose = 99
tick(player, config)
assert env['_PB_FLY_STATE']['record'] is None
print('Fly: direct vertical position, controls, clamps, invalid config, traversal and lifecycle passed')
