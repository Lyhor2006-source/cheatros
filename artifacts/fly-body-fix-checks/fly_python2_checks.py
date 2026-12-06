
import sys,time,types
class Obj(object):
    def __init__(self,**values): self.__dict__.update(values)
class Vec(object):
    def __init__(self,x,y,z): self.x,self.y,self.z=x,y,z
class Character(object):
    def __init__(self):
        self.gravity=9.8
        self.verticalVelocity=-2.0
        self._position=Vec(5.0,12.0,7.0)
        self.accept_position=True
    @property
    def position(self): return self._position
    @position.setter
    def position(self,value):
        if self.accept_position: self._position=value
    def setGravity(self,value): self.gravity=value
class Move(object):
    def __init__(self):
        self.character=Character()
        self.characterParams=Obj(gravity=9.8)
        self.chInScene,self._active,self._pose=True,True,1
    def setCharacterPosNoTeleport(self,pos):
        raise AssertionError('Flight must stay in native body coordinates')
move=Move()
player=Obj(spaceID=1,position=Vec(5.0,10.0,7.0),GetComponent=lambda name:move)
current=[player]
BigWorld=Obj(player=lambda:current[0])
_pb_gameplay_player=lambda me: me is player
_PB_FLY_STATE={'record':None}
_pb_publish=lambda *args:None
_RYOMENX_DIR='test'
clock=[1000.0]
time.time=lambda:clock[0]
const=types.ModuleType('const')
const.PlayerPose=Obj(STAND=1,SQUAT=2,CRAWL=3)
sys.modules['const']=const
math3d=types.ModuleType('math3d')
math3d.vector=Vec
sys.modules['math3d']=math3d

def _pb_fly_restore():
    record = _PB_FLY_STATE.get('record')
    if not record:
        return True
    try:
        move = record['move']
        character = record['character']
        # Destroyed/replaced controllers no longer own a live physics body.
        if getattr(move, 'character', None) is character:
            character.setGravity(record['gravity'])
            if character.verticalVelocity == record.get('velocity'):
                character.verticalVelocity = 0.0
        _PB_FLY_STATE['record'] = None
        return True
    except Exception:
        return False

def _pb_fly_tick(me, config):
    import math, time
    state = _PB_FLY_STATE
    try:
        if not config or len(config) <= 58:
            _pb_fly_restore()
            state['detail'] = 'Waiting for fresh flight input'
            return
        if not config[56] >= 0.5:
            state['detail'] = 'OFF' if _pb_fly_restore() else 'Gravity restoration pending'
            return
        if not _pb_gameplay_player(me) or BigWorld.player() is not me:
            _pb_fly_restore()
            state['detail'] = 'Enter a playable scene'
            return
        speed, direction = float(config[57]), float(config[58])
        if any(math.isnan(v) or math.isinf(v) for v in (speed, direction)):
            _pb_fly_restore()
            state['detail'] = 'Invalid flight speed or input'
            return
        speed = max(1.0, min(10.0, speed))
        direction = max(-1.0, min(1.0, direction))
        move = me.GetComponent('MoveUnit')
        character = getattr(move, 'character', None)
        scene = getattr(me, 'spaceID', None)
        record = _PB_FLY_STATE.get('record')
        if record and (record['player'] is not me or record['move'] is not move or
                       record['character'] is not character or record['scene'] != scene):
            if not _pb_fly_restore():
                state['detail'] = 'Previous gravity restoration pending'
                return
            record = None
        import const
        poses = const.PlayerPose
        safe_poses = (poses.STAND, poses.SQUAT, poses.CRAWL)
        # Ordinary jumping/falling is allowed; scripted traversal owns its physics.
        # Private movement flags differ across v146 builds. Only reject an
        # explicitly reported invalid state; missing fields remain usable.
        ch_in_scene = getattr(move, 'chInScene', None)
        active = getattr(move, '_active', None)
        pose = getattr(move, '_pose', None)
        if (character is None or ch_in_scene is False or active is False or
                (pose is not None and pose not in safe_poses) or
                any(getattr(move, name, False) for name in
                    ('inVehicle', 'inLandVehicle', '_observer', '_useParachute',
                     '_useGlider', 'inFollowPlaneState')) or
                getattr(me, 'isVaulting', False)):
            _pb_fly_restore()
            state['detail'] = 'Waiting for walking controller; pose=' + str(pose)
            return
        if record is None:
            gravity = float(move.characterParams.gravity)
            velocity = float(character.verticalVelocity)
            if any(math.isnan(v) or math.isinf(v) for v in (gravity, velocity)):
                state['detail'] = 'Invalid controller gravity or velocity'
                return
            record = dict(player=me, move=move, character=character, scene=scene,
                          gravity=gravity, velocity=None, last_at=time.time())
            _PB_FLY_STATE['record'] = record
        character.setGravity(0.0)
        record['velocity'] = 0.0
        character.verticalVelocity = 0.0
        now = time.time()
        elapsed = max(0.005, min(0.05, now - record['last_at']))
        record['last_at'] = now
        state['detail'] = 'Hover; input=0'
        if abs(direction) > 0.01:
            # The native observer lift writes character.position in body space.
            # Avoid the entity setter: its capsule offset is already included in
            # this position, so converting it again can reject every movement.
            pos = character.position
            coords = (float(pos.x), float(pos.y), float(pos.z))
            if any(math.isnan(v) or math.isinf(v) for v in coords):
                raise ValueError('Invalid physics body position')
            body_y = coords[1] + speed * direction * elapsed
            try:
                import math3d
                target = math3d.vector(coords[0], body_y, coords[2])
            except Exception:
                target = type(pos)(coords[0], body_y, coords[2])
            character.position = target
            tolerance = max(0.001, abs(body_y - coords[1]) * 0.25)
            actual_y = float(character.position.y)
            if math.isnan(actual_y) or math.isinf(actual_y) or abs(actual_y - body_y) > tolerance:
                raise ValueError('Physics body position write rejected')
            state['detail'] = '%s; body Y=%.2f; speed=%.1f' % (
                'UP' if direction > 0 else 'DOWN', actual_y, speed)
    except Exception as error:
        _pb_fly_restore()
        state['detail'] = 'Fly failed: ' + type(error).__name__ + ': ' + str(error)[:160]
    finally:
        now = time.time()
        if now - state.get('status_at', 0.0) >= 0.5:
            state['status_at'] = now
            try:
                _pb_publish(_RYOMENX_DIR + '/fly_status.txt', state.get('detail', 'Waiting'))
            except Exception:
                pass

config=[0.0]*59
config[56:59]=[1.0,3.0,0.0]
for offset in (-2.0,0.0,2.0):
    move._offsetHeight=offset
    _pb_fly_tick(player,config)
    assert move.character.gravity==0.0
    for direction in (1.0,0.0,-1.0):
        config[58]=direction
        before=move.character.position.y
        clock[0]+=0.02
        _pb_fly_tick(player,config)
        assert _PB_FLY_STATE['record'] is not None
        assert abs(move.character.position.y-before-0.06*direction)<1e-6
        assert (move.character.position.x,move.character.position.z)==(5.0,7.0)
        assert player.position.y==10.0
    _pb_fly_tick(player,None)
    assert move.character.gravity==9.8
    config[58]=0.0
del move._offsetHeight
move.setCharacterPosNoTeleport=None
config[58]=1.0
clock[0]+=0.02
_pb_fly_tick(player,config)
assert _PB_FLY_STATE['record'] is not None
move.character.accept_position=False
clock[0]+=0.02
_pb_fly_tick(player,config)
assert 'write rejected' in _PB_FLY_STATE['detail']
assert move.character.gravity==9.8
move.character.accept_position=True
clock[0]+=0.02
_pb_fly_tick(player,config)
current[0]=None
_pb_fly_tick(player,config)
assert move.character.gravity==9.8
assert _PB_FLY_STATE['record'] is None
print('Python 2.7 production flight: exact UP/DOWN, hover, X/Z, offset independence, rejected writes and restoration passed')
