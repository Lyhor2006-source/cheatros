# Python 3; ROS 1.610637.617289; isolated BigWorld Python 2 controller checks.
import ast
import sys
from pathlib import Path
from types import SimpleNamespace as NS
from unittest.mock import patch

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
        self._position = Vec(2.0, 12.0, 4.0)
        self.accept_position = True
        self.position_writes = 0

    @property
    def position(self):
        return self._position

    @position.setter
    def position(self, value):
        self.position_writes += 1
        if self.accept_position:
            self._position = value

    def setGravity(self, value):
        self.gravity = value


character = Character()
class Move:
    def __init__(self):
        self.character = character
        self.characterParams = NS(gravity=9.8)
        self.chInScene, self._active, self._pose = True, True, 1
        self._offsetHeight = 2.0
        self.setter_calls = 0
    def setCharacterPosNoTeleport(self, pos):
        # v146 adds the capsule offset; the old decoder mislabeled opcode 0x43.
        self.setter_calls += 1
        self.character.position = Vec(pos.x, pos.y + self._offsetHeight, pos.z)
move = Move()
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
    before = character.position.y
    if env['_PB_FLY_STATE']['record']:
        env['_PB_FLY_STATE']['record']['last_at'] -= 0.02
    tick(player, config)
    assert character.gravity == 0.0
    assert character.verticalVelocity == 0.0
    assert (character.position.y - before) * direction > 0 if direction else character.position.y == before
    assert player.position.y == 10.0, 'Must move the physics body rather than the entity transform'
config[57], config[58] = 100.0, 4.0
before = character.position.y
env['_PB_FLY_STATE']['record']['last_at'] -= 0.02
tick(player, config)
assert 0.0 < character.position.y - before <= 0.5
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
move._pose = 1
replacement.accept_position = False
tick(player, config)
assert 'write rejected' in env['_PB_FLY_STATE']['detail']
assert replacement.gravity == 9.8
replacement.accept_position = True
# Flight uses body coordinates, so an absent entity setter is not a failure.
move.setCharacterPosNoTeleport = None
tick(player, config)
assert env['_PB_FLY_STATE']['record'] is not None
assert replacement.gravity == 0.0
assert move.setter_calls == 0
config[58] = -1.0
replacement.position = Vec(2.0, -1.0, 4.0)
tick(player, config)
assert replacement.position.y < -1.0
tick(player, None)
assert replacement.gravity == 9.8

# Exact displacement must not depend on capsule offset, pose height or sign.
for offset in (-2.0, 0.0, 2.0):
    move._offsetHeight = offset
    replacement.position = Vec(5.0, 12.0, 7.0)
    config[57:59] = [3.0, 0.0]
    with patch('time.time', return_value=1000.0):
        tick(player, config)
    for step, direction in enumerate((1.0, 0.0, -1.0), 1):
        config[58] = direction
        before = replacement.position.y
        with patch('time.time', return_value=1000.0 + step * 0.02):
            tick(player, config)
        assert env['_PB_FLY_STATE']['record'] is not None
        assert abs(replacement.position.y - before - 0.06 * direction) < 1e-6
        assert (replacement.position.x, replacement.position.z) == (5.0, 7.0)
    tick(player, None)
    assert replacement.gravity == 9.8
del move._offsetHeight
config[58] = 1.0
tick(player, config)
assert env['_PB_FLY_STATE']['record'] is not None
assert move.setter_calls == 0
tick(player, None)
assert replacement.gravity == 9.8
print('Fly: direct native body writes, exact displacement, offset independence, rejected writes, controls, clamps and restoration passed')
