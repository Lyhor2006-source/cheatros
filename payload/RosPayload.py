

# -*- coding: utf-8 -*-

import BigWorld

import os

try:

    unicode

except NameError:

    unicode = str

_PB_PATH = _RYOMENX_DIR + '/esp.txt'

_PB_STAT = _RYOMENX_DIR + '/esp_stat.txt'

class _PBNotBattle(Exception):

    pass

_PB_ACTION_TS = 0.0

_PB_DIAG_TS = 0.0

_PB_EMPTY = False

def _pb_world_position(entity):
    import math
    try:
        point = entity.position
        return all(not math.isnan(v) and not math.isinf(v) for v in (point.x, point.y, point.z))
    except Exception:
        return False

def _pb_gameplay_player(entity):
    if entity is None or not _pb_world_position(entity):
        return False
    name = type(entity).__name__.lower()
    if 'battleground' in name:
        return True
    if any(word in name for word in ('account', 'login', 'lobby', 'preview', 'selection')):
        return False
    view = callable(getattr(entity, 'getViewPos', None))
    camera = getattr(entity, 'camCtrlComp', None) is not None
    weapons = (hasattr(entity, 'dtsCurWeapon') and hasattr(entity, 'dtsWeaponMagazineBullets')) or any(
        getattr(entity, key, None) is not None for key in ('weapon_mgr', 'weapon_bag', 'weaponManager'))
    space = getattr(entity, 'space', None)
    space_id = getattr(entity, 'spaceID', None)
    world = space is not None or space_id not in (None, 0)
    mode_name = name + ' ' + type(space).__name__.lower()
    training = any(word in mode_name for word in ('rostopia', 'rostopt', 'training', 'sandbox', 'ugc', 'playground'))
    return bool(world and ((weapons and camera) or (training and (camera or weapons or view))))

def _pb_combat_entity(entity):
    if entity is None or not _pb_world_position(entity):
        return False
    classes = [cls.__name__.lower() for cls in type(entity).__mro__]
    name = ' '.join(classes)
    if any(word in name for word in ('space', 'projectile', 'vehicle', 'bicycle', 'bike', 'motorcycle',
                                     'boat', 'helicopter', 'aircraft', 'truck', 'jeep', 'buggy', 'sedan',
                                     'dropitem', 'pickup', 'trigger', 'camera', 'account')):
        return False
    if any(cls.endswith(('car', 'bus', 'suv', 'van', 'kart', 'plane')) or
           cls.startswith(('car', 'battlegroundcar', 'dtscar')) for cls in classes):
        return False
    if _pb_flag((entity,), ('isVehicle', 'isCar', 'isBike', 'isBoat')):
        return False
    health = any(hasattr(entity, key) for key in ('hp', 'health', 'isAlive', 'isWounded', 'maxHp'))
    body = getattr(entity, 'model', None) is not None or any(callable(getattr(entity, key, None)) for key in ('getModelCenter', 'getViewPos'))
    avatar = any(word in name for word in ('player', 'avatar', 'character', 'robot', 'dummy'))
    return bool(health and body and (avatar or _pb_flag((entity,), ('isPlayer', 'isTrainingTarget'))))


def _pb_local_entity(me, entity):
    if entity is me:
        return True
    if me is None or entity is None:
        return False
    # Entity wrappers can differ while referring to the same local rider.
    # Never use nickname, team or vehicleEntID: those are shared by other players.
    for key in ('id', 'playerID', 'playerId', 'roleID', 'roleId', 'accountID', 'accountId'):
        try:
            mine, other = getattr(me, key, None), getattr(entity, key, None)
            if mine not in (None, '', 0, -1) and other not in (None, '', 0, -1) and str(mine) == str(other):
                return True
        except Exception:
            pass
    return False

def _pb_runtime_context(me):
    import time
    now = getattr(time, 'monotonic', time.time)()
    if now - globals().get('_PB_CONTEXT_TS', -100) < 1.0:
        return
    globals()['_PB_CONTEXT_TS'] = now
    fields = ['Runtime entity=%s.%s | gameplay=%d' % (type(me).__module__, type(me).__name__, int(_pb_gameplay_player(me)))]
    for key in ('spaceID', 'space', 'isEditMode', 'isEditor', 'isPlayMode', 'gameMode', 'playMode', 'mode', 'sceneType', 'dtsCurWeapon'):
        try:
            value = getattr(me, key, None)
            text = repr(value)[:96] if value is None or isinstance(value, (bool, int, float, str, unicode)) else '<%s>' % type(value).__name__
            fields.append('%s=%s' % (key, text))
        except Exception:
            fields.append('%s=<unavailable>' % key)
    fields.append('capabilities position=%d camera=%d view=%d magazineSlots=%d' % (
        int(_pb_world_position(me)), int(getattr(me, 'camCtrlComp', None) is not None),
        int(callable(getattr(me, 'getViewPos', None))), int(hasattr(me, 'dtsWeaponMagazineBullets'))))
    _pb_publish(_RYOMENX_DIR + '/runtime_context.txt', '\n'.join(fields))

def _pb_health_value(entity, fields):

    import math

    for field in fields:

        try:

            value = getattr(entity, field, None)

            if value is None:

                continue

            value = value() if callable(value) else value

            if isinstance(value, bool):

                continue

            value = float(value)

            if not math.isnan(value) and not math.isinf(value) and value >= 0:

                return value

        except Exception:

            pass

    return None



def _pb_health(entity):

    import math

    hp = _pb_health_value(entity, ('hp', 'HP', 'health', 'curHp', 'getHp', 'getHP', 'getHealth'))

    maximum = _pb_health_value(entity, ('maxHp', 'maxHP', 'maxHealth', 'hpMax', 'getMaxHp', 'getMaxHP', 'getMaxHealth'))

    if hp is None:

        return -1, 100

    if maximum is None or maximum <= 0:

        maximum = 100.0

    if maximum <= 1.0 and hp <= 1.0:

        hp *= 100.0

        maximum *= 100.0

    return int(math.ceil(min(hp, maximum))), max(1, int(math.ceil(maximum)))



def _pb_publish(path, text):

    import os

    pending = path + '.new'

    with open(pending, 'w') as output:

        output.write(text)

    os.rename(pending, path)



def _pb_empty():

    global _PB_EMPTY
    globals().pop('_PB_LOOT', None)
    globals().pop('_PB_CONSUMABLES', None)

    if '_PB_INC' in globals():
        _PB_INC.update(owner=None, last_slot=None, pending=None, since=0.0, observations=[])

    if '_PB_TARGET_SESSION' in globals():
        _PB_TARGET_SESSION['owner'] = None
    if '_PB_SIL' in globals():
        _PB_SIL.update(t=None, tv=0, entity=None, session=None, healer=False)
    if '_PB_HEAL' in globals():
        _PB_HEAL.update(target=None, owner=None)
    if '_PB_AIM' in globals():
        _PB_AIM.update(target=None, owner=None, key=None, last=None)
    if '_PB_TRG' in globals():
        _PB_TRG.update(aim=0, selected=0, rotated=0, line=None)

    if '_PB_AR_STATE' in globals():
        _PB_AR_STATE['unlim_on'] = False
        _pb_ar_restore_local_ammo()

    if not _PB_EMPTY:

        _pb_publish(_PB_PATH, '0')

        _PB_EMPTY = True



_PB_GEN = globals().get('_PB_GEN', 0) + 1

def _pb_wrap(f, conv):

    def w2s(v):

        r = f(conv(v))

        if r is None:

            return None

        z = getattr(r, 'z', 1.0)

        if z is not None and float(z) <= 0:

            return None

        try:

            return float(r[0]), float(r[1])

        except Exception:

            return float(r.x), float(r.y)

    return w2s

def _pb_space():

    try:

        sp = BigWorld.player().space

        if sp is not None:

            return sp

    except Exception:

        pass

    for k in list(BigWorld.entities.keys()):

        e = BigWorld.entities[k]

        if 'Space' in type(e).__name__:

            return e

    return None

def _pb_w2s_get():

    me = BigWorld.player()

    test = me.position

    tries = []

    sp = _pb_space()

    if sp is not None:

        for cn in ['camera', '_camera', 'cam']:

            c = getattr(sp, cn, None)

            if c is None:

                continue

            for ec in [getattr(c, 'engine_camera', None), c]:

                if ec is None:

                    continue

                for fn in ['GetScreenPointFromWorldPoint', 'world_to_screen', 'WorldToScreenPoint']:

                    f = getattr(ec, fn, None)

                    if f is not None and callable(f):

                        tries.append((2, f, lambda v: v))

    try:

        import world, math3d

        c = world.get_active_scene().active_camera

        tries.append((3, c.world_to_screen, lambda v: math3d.vector(v.x, v.y, v.z)))

        tries.append((4, c.world_to_screen, lambda v: v))

    except Exception:

        pass

    for mode, f, conv in tries:

        try:

            w = _pb_wrap(f, conv)

            w(test)

            return mode, w

        except Exception:

            pass

    return 0, None

def _pb_feet(e):

    try:

        v = e.model.position

        if v is not None:

            return v

    except Exception:

        pass

    return e.position

def _pb_veh_pos(e):

    for an in ['vehicle', 'curVehicle', 'driveVehicle', 'ridingVehicle', 'carrier']:

        try:

            v = getattr(e, an, None)

            if v is not None and hasattr(v, 'position'):

                return v.position

        except Exception:

            pass

    for an in ['vehicleID', 'vehicleId', 'curVehicleID', 'driveVehicleId', 'rideVehicleId']:

        try:

            vid = getattr(e, an, None)

            if vid:

                ve = BigWorld.entities.get(vid)

                if ve is not None:

                    return ve.position

        except Exception:

            pass

    return None

def _pb_feet_s(e, w2s):

    for get in (lambda: e.model.position, lambda: e.position, lambda: _pb_veh_pos(e)):

        try:

            v = get()

            if v is None:

                continue

            r = w2s(v)

            if r is not None:

                return r

        except Exception:

            pass

    return None

def _pb_head(e):

    for b in ['biped Head', 'Bip001 Head', 'head', 'Head']:

        try:

            v = e.model.GetBoneWorldPosition(b)

            if v is not None:

                return v

        except Exception:

            pass

    return None

def _pb_head_pos(e, y_off=1.0):

    for get in (lambda: _pb_head(e), lambda: _pb_boneworld(e, 'head')):

        try:

            v = get()

            if v is not None:

                try:

                    import math3d

                    return math3d.vector(v.x, v.y + y_off, v.z)

                except Exception:

                    pass

                try:

                    v.y += y_off

                    return v

                except Exception:

                    pass

                return v

        except Exception:

            pass

    return None

_PB_CFG = _RYOMENX_DIR + '/aim_cfg.txt'

_PB_AC = {'t': 0, 'c': None}

def _pb_aimcfg():

    _PB_AC['t'] += 1

    if _PB_AC['c'] is None or _PB_AC['t'] % 15 == 0:

        try:

            _PB_AC['c'] = [float(x) for x in open(_PB_CFG).read().split()]

        except Exception:

            pass

    return _PB_AC['c']

_PB_TRG = {'aim': 0, 'selected': 0, 'rotated': 0}
_PB_HEAL = {'target': None, 'owner': None}
_PB_AIM = {'target': None, 'owner': None, 'key': None, 'last': None}
_PB_TARGET_SESSION = {'owner': None, 'token': 0}

def _pb_target_session(me):
    import time
    space_id = getattr(me, 'spaceID', None)
    edit = getattr(me, 'isEditMode', None)
    play = getattr(me, 'isPlayMode', None)
    scene = (space_id if isinstance(space_id, (int, str)) else None,
             edit if isinstance(edit, bool) else None, play if isinstance(play, bool) else None)
    if _PB_TARGET_SESSION['owner'] is not me or _PB_TARGET_SESSION.get('scene') != scene:
        _PB_TARGET_SESSION['owner'] = me
        _PB_TARGET_SESSION['scene'] = scene
        _PB_TARGET_SESSION['token'] = max(_PB_TARGET_SESSION['token'] + 1, int(time.time() * 1000000))
    return _PB_TARGET_SESSION['token']

def _pb_target_mode(c):
    return bool(c and len(c) > 47 and c[47] >= 0.5)

def _pb_target_match(me, c, entity):
    if not _pb_target_mode(c) or len(c) < 50 or c[48] <= 0 or c[49] <= 0:
        return False
    try:
        return (int(c[49]) == _pb_target_session(me) and
                int(getattr(entity, 'id', 0)) == int(c[48]))
    except Exception:
        return False

def _pb_target_silent_active(me, c):
    import time
    if not _pb_target_mode(c) or len(c) < 50:
        return False
    state = globals().get('_PB_SIL', {})
    entity = state.get('entity')
    return bool(state.get('t') is not None and state.get('player') is me and
                state.get('session') == int(c[49]) and _pb_target_match(me, c, entity) and
                0 <= getattr(time, 'monotonic', time.time)() - state.get('ts', 0) <= 0.3)

def _pb_choose_bone(entity, feet, head, position, c):
    import math
    # Dynamic Crosshair compares projected bone points, without changing the
    # player's input or snapping every target to a fixed body part.
    W, H = c[8], c[9]
    dynamic = int(c[7]) == 3
    indices = (0, 1, 2) if dynamic else (min(2, max(0, int(c[7]))),)
    choices = []
    for index in indices:
        try:
            point = _pb_boneworld(entity, ('head', 'chest', 'pelvis')[index])
        except Exception:
            point = None
        if point is None:
            try:
                point = type(position)(position.x, position.y + (17.2, 11.0, 7.5)[index], position.z)
            except Exception:
                continue
        try:
            if any(math.isnan(v) or math.isinf(v) for v in (point.x, point.y, point.z)):
                continue
        except Exception:
            continue
        screen = None
        project = globals().get('_PB_FRAME_W2S')
        if dynamic and callable(project):
            try:
                projected = project(point)
                if projected is not None:
                    screen = _pb_aim_screen(projected, W, H, c[16:22])
                    if any(math.isnan(v) or math.isinf(v) for v in screen):
                        screen = None
            except Exception:
                pass
        if screen is None and feet is not None and head is not None:
            fx, fy = _pb_aim_screen(feet, W, H, c[16:22])
            hx, hy = _pb_aim_screen(head, W, H, c[16:22])
            screen = (hx, hy + (0.0, 0.30, 0.55)[index] * (fy - hy))
        distance = ((screen[0] - W * 0.5)**2 + (screen[1] - H * 0.5)**2) if screen else float(index)
        choices.append((distance, index, point, screen))
    if not choices:
        return None, None, 0
    distance, index, point, screen = min(choices, key=lambda row: (row[0], row[1]))
    return point, screen, index

def _pb_aim_line_preview(me, c, cands, allc, tm_cands):
    # Preview eligibility is separate from firing/scoping. It never writes
    # camera angles, firing flags, target locks or the silent ray snapshot.
    if _pb_healer_active(me, c):
        chosen = _pb_healer_select(me, c, tm_cands)
        if chosen:
            rank, entity, point, distance = chosen
            return (getattr(entity, 'id', 0), (point.x, point.y, point.z), 3)
        return None
    if _pb_healer_equipped(me):
        return None  # A healer never previews an enemy, even with assistance off.
    target_mode = _pb_target_mode(c)
    silent = target_mode or (len(c) > 14 and (c[13] >= 0.5 or c[14] >= 0.5))
    maxd = c[46] if silent and len(c) > 46 else c[10]
    candidates = []
    if target_mode or (len(c) > 14 and c[14] >= 0.5):
        for e, kn, vis, p, dist in (allc or []):
            if target_mode and not _pb_target_match(me, c, e):
                continue
            if _pb_enemy(me, e) != 1 or dist / 10.0 > maxd or (c[6] >= 0.5 and kn):
                continue
            row = next((row for row in (cands or []) if row[0] is e), None)
            point, screen, bone = _pb_choose_bone(e, row[1] if row else None, row[2] if row else None, p, c)
            if point is not None and (c[5] < 0.5 or _pb_healer_visible(me, e, me.getViewPos(), point, vis)):
                candidates.append((dist, e, point, 2))
        if candidates:
            rank, e, point, kind = min(candidates, key=lambda item: item[0])
            return (getattr(e, 'id', 0), (point.x, point.y, point.z), kind)
        if not target_mode:
            return None
    if c[0] < 0.5 and not (silent and not target_mode):
        return None
    # No selected silent target: use the normal camera candidate for preview.
    maxd = c[10] if target_mode or not silent else maxd
    for e, fs, hs, kn, vis, p, dist in (cands or []):
        if _pb_enemy(me, e) != 1 or dist / 10.0 > maxd or (c[6] >= 0.5 and kn):
            continue
        point, screen, bone = _pb_choose_bone(e, fs, hs, p, c)
        if point is None or screen is None:
            continue
        x, y = screen
        d = ((x-c[8]/2)**2 + (y-c[9]/2)**2)**0.5
        if not (0 <= x <= c[8] and 0 <= y <= c[9] and d <= c[2]):
            continue
        if c[5] >= 0.5 and not _pb_healer_visible(me, e, me.getViewPos(), point, vis):
            continue
        candidates.append((d, e, point, 2 if silent and not target_mode else 1))
    if candidates:
        rank, e, point, kind = min(candidates, key=lambda item: item[0])
        return (getattr(e, 'id', 0), (point.x, point.y, point.z), kind)
    return None

def _pb_aim_line_frame(me, c, mode, w2s, cands=None, allc=None, tm_cands=None):
    import math, time, sys
    empty = (0, 0, 0.0, 0.0, 0)
    if not c or len(c) <= 50 or c[50] < 0.5 or c[8] <= 0 or c[9] <= 0:
        return empty
    line_mode = int(c[51]) if len(c) > 51 else 0
    if line_mode not in (0, 1, 2):
        return empty
    # Visual trigger is independent of the aiming trigger. Firing Only includes
    # scoped firing; Firing or Scoped accepts either action.
    if not _pb_aim_trigger(me, getattr(me, 'camCtrlComp', None), (0, 4, 3)[line_mode]):
        return empty
    line = _PB_TRG.get('line')
    state = _PB_SIL
    healer = _pb_healer_active(me, c)
    if _pb_healer_equipped(me) and not healer:
        return empty
    if line and ((line[2] == 3) != healer or (line[2] == 3 and
            _PB_HEAL.get('weapon_key') != _pb_aim_weapon_key(me))):
        line = None
    # Drawing consumes a fresh target snapshot, not ray-hook installation state.
    silent_enabled = not healer and (_pb_target_mode(c) or c[13] >= 0.5 or c[14] >= 0.5)
    healer_snapshot = False
    if ((silent_enabled or healer_snapshot) and not state.get('healer') and state.get('t') is not None and state.get('player') is me and
            (bool(state.get('healer')) == healer or healer_snapshot) and
            0 <= getattr(time, 'monotonic', time.time)() - state.get('ts', 0) <= 0.3):
        if state.get('weapon_key') == _pb_aim_weapon_key(me) and (
                state.get('healer') or not _pb_target_mode(c) or _pb_target_silent_active(me, c)):
            line = (getattr(state.get('entity'), 'id', 0), state['t'], 3 if state.get('healer') else 2)
    if not line:
        line = _pb_aim_line_preview(me, c, cands, allc, tm_cands)
    if not line or not line[0]:
        return empty
    entity_id, point, kind = line
    try:
        if not all(math.isfinite(float(value)) for value in point):
            return empty
    except AttributeError:
        if any(math.isnan(value) or math.isinf(value) for value in point):
            return empty
    if mode >= 1 and callable(w2s):
        try:
            vectors = []
            try: vectors.append(type(me.position)(*point))
            except Exception: pass
            for module_name, constructor in (('Math', 'Vector3'), ('math3d', 'vector')):
                create = getattr(sys.modules.get(module_name), constructor, None)
                if callable(create):
                    try: vectors.append(create(*point))
                    except Exception: pass
            projected = None
            for vector in vectors:
                try: projected = w2s(vector)
                except Exception: continue
                if projected is not None: break
            if projected is not None:
                x, y = _pb_aim_screen(projected, c[8], c[9], c[16:22])
                x, y = x / c[8], y / c[9]
                if not (math.isnan(x) or math.isnan(y) or math.isinf(x) or math.isinf(y)):
                    return (kind, int(entity_id), x, y, int(0 <= x <= 1 and 0 <= y <= 1))
        except Exception:
            pass
    # Targets behind the camera have no valid screen projection. Publish a
    # bearing for the screen-edge endpoint instead of inventing an on-screen point.
    try:
        origin = me.getViewPos()
        direction = me.getViewDirection()
        angle = math.atan2(point[0] - origin.x, point[2] - origin.z) - math.atan2(direction.x, direction.z)
        return (kind, int(entity_id), 0.5 + math.sin(angle), 0.5 - math.cos(angle), 0)
    except Exception:
        return empty

def _pb_flag(objects, names):

    for obj in objects:

        if obj is None:

            continue

        for name in names:

            try:

                v = getattr(obj, name, False)

                if callable(v):

                    v = v()

                if bool(v):

                    return True

            except Exception:

                pass

    return False

def _pb_aim_trigger(me, camera, mode):
    mode = int(mode)
    if mode == 0:
        return True
    scoped = _pb_flag((camera, me), ('_gunSightOpened', 'isGunSightOpened', 'gunSightOpened', 'isScoped'))
    firing = _pb_flag((me, camera), ('isShooting', 'fireBtnPressed', 'isFiring', 'isAttacking', '_isFiring'))
    # Probe returns only the equipped weapon and rail; holstered rails cannot
    # activate the trigger through a stale firing flag.
    try:
        result = _pb_ar_probe(me)
        objects = result[4] if result and result[0] is not None else ()
        if not firing:
            firing = _pb_flag(objects, ('isShooting', 'fireBtnPressed', 'isFiring', 'isAttacking', '_isFiring'))
        if not scoped:
            scoped = _pb_flag(objects, ('_gunSightOpened', 'isGunSightOpened', 'gunSightOpened', 'isScoped'))
    except Exception:
        pass
    _PB_TRG.update(scoped=int(scoped), firing=int(firing))
    if mode == 1:
        return scoped
    if mode == 2:
        return firing and not scoped
    if mode == 3:
        return firing or scoped
    if mode == 4:
        return firing
    return False


def _pb_aim_screen(pt, W, H, metrics):

    x, y = float(pt[0]), float(pt[1])

    if abs(x) <= 2.0 and abs(y) <= 2.0:

        return x * W, y * H

    if len(metrics) >= 6:

        fbw, fbh, vpx, vpy, vpw, vph = metrics[:6]

        if fbw > 0.0 and fbh > 0.0:

            vp_top = fbh - (vpy + vph)

            return (vpx + x) * W / fbw, (vp_top + y) * H / fbh

    return x, y

def _pb_healer_equipped(me):
    # Weapon role is independent of feature toggles and rail-settle timing.
    slot = _pb_ar_active_slot(me)
    weapon = getattr(me, 'dtsWeapon%d' % slot, None) if slot is not None else None
    if weapon is None: return False
    wid = (_pb_ar_read(weapon, 'weaponID') or _pb_ar_read(weapon, 'weaponId') or
           _pb_ar_read(weapon, 'itemID'))
    return _pb_healer_gun(wid, weapon)


def _pb_healer_active(me, c):
    if not c or len(c) <= 45 or c[45] < 0.5:
        return False
    slot = _pb_ar_active_slot(me)
    rails = getattr(me, 'slot2CurRailID', None)
    if rails is not None:
        try:
            if rails[slot] != getattr(me, 'dtsCurRailID', None):
                return False
        except (KeyError, IndexError, TypeError):
            return False
    return _pb_healer_equipped(me)


def _pb_aim_weapon_key(me):
    slot = _pb_ar_active_slot(me)
    weapon = getattr(me, 'dtsWeapon%d' % slot, None) if slot is not None else None
    getter = getattr(weapon, 'get', None)
    values = tuple(getter(key) if callable(getter) else getattr(weapon, key, None)
                   for key in ('weaponID', 'weaponId', 'itemID'))
    return slot, getattr(me, 'dtsCurRailID', None), next((value for value in values if value), None)


def _pb_healer_select(me, c, tm_cands):
    import math
    eligible = []
    origin = me.getViewPos()
    maxd = max(10.0, min(1000.0, c[46] if len(c) > 46 else c[10]))
    width, height, radius = c[8], c[9], c[2]
    if any(math.isnan(v) or math.isinf(v) or v<=0 for v in (width, height, radius)):
        return None
    project = globals().get('_PB_FRAME_W2S')
    for entity, feet, head, knocked, visible, position, distance, hp, maximum in (tm_cands or []):
        if (_pb_local_entity(me, entity) or _pb_enemy(me, entity) != 0 or
                not _pb_trackable(entity) or distance < 0 or distance / 10.0 > maxd):
            continue
        point = _pb_healer_point(entity, position)
        if point is None or any(math.isnan(v) or math.isinf(v) for v in (point.x, point.y, point.z, distance)):
            continue
        # The same chest point drives healer selection, the shot and Aim Line.
        # Healer stays independent of enemy Silent Aim, but never targets outside FOV.
        try:
            if callable(project):
                projected = project(point)
                if projected is None: continue
                x, y = _pb_aim_screen(projected, width, height, c[16:22])
            elif feet is not None and head is not None:
                fx, fy = _pb_aim_screen(feet, width, height, c[16:22])
                hx, hy = _pb_aim_screen(head, width, height, c[16:22])
                x, y = hx + .35*(fx-hx), hy + .35*(fy-hy)
            else:
                continue
            if (math.isnan(x) or math.isnan(y) or math.isinf(x) or math.isinf(y) or
                    not (0<=x<=width and 0<=y<=height) or
                    (x-width*.5)**2+(y-height*.5)**2>radius*radius):
                continue
        except Exception:
            continue
        if not _pb_healer_visible(me, entity, origin, point, visible):
            continue
        priority = 0 if knocked else (1 if 0 <= hp < maximum else 2)
        eligible.append(((priority, distance), entity, point, distance))
    if not eligible:
        return None
    chosen = min(eligible, key=lambda row: row[0])
    # Retain an eligible teammate of the same health priority through small
    # distance jitter. Only teammates still inside FOV remain eligible.
    for row in eligible:
        if (getattr(row[1], 'id', None) == _PB_HEAL.get('target') and
                row[0][0] == chosen[0][0] and row[3] <= chosen[3] + 24.0):
            return row
    return chosen


def _pb_healer_point(entity, position):
    try:
        point = _pb_boneworld(entity, 'chest')
    except Exception:
        point = None
    if point is not None:
        return point
    try:
        return entity.getModelCenter()
    except Exception:
        try:
            return type(position)(position.x, position.y + 11.0, position.z)
        except Exception:
            return None


def _pb_healer_visible(me, entity, origin, point, head_visible=False):
    import sys
    if origin is None or point is None:
        return False
    checked = False
    utils = sys.modules.get('shoot_utils')
    check = getattr(utils, 'isCanBeShot', None) if utils else None
    if callable(check):
        try:
            visible = check(origin, point)
            checked = True
            if visible:
                return True
        except Exception:
            pass
    try:
        space = _pb_space()
        if space is not None and callable(getattr(space, 'RawRaycast', None)):
            result = space.RawRaycast(origin, 150.0, 19, with_trigger=False, to_pos=point)
            checked = True
            if result is None:
                return True
            body = getattr(result, 'Body', None)
            if body is None:
                return getattr(result, 'Flags', 0) == 7
            owner = getattr(body, 'ownerid', None) or getattr(body, 'entity_id', None)
            return owner is not None and owner == getattr(entity, 'id', None)
    except Exception:
        pass
    # Use head visibility only when no native torso query is available.
    return False if checked else bool(head_visible)


def _pb_healer_lock(me, c, tm_cands):
    import math
    if _PB_HEAL.get('owner') is not me: _PB_HEAL['target'] = None
    chosen = _pb_healer_select(me, c, tm_cands)
    _PB_HEAL.update(target=None, owner=me, weapon_key=_pb_aim_weapon_key(me))
    _PB_AIM.update(target=None, owner=me, key=None, last=None)
    cc = getattr(me, 'camCtrlComp', None)
    if chosen is None or cc is None: return
    rank, entity, point, distance = chosen
    try:
        origin = _pb_cam_pos(me)
    except Exception:
        origin = me.getViewPos()
    try:
        dx, dy, dz = point.x-origin.x, point.y-origin.y, point.z-origin.z
        length = math.sqrt(dx*dx+dy*dy+dz*dz)
        if length<.001: return
        direction = me.getViewDirection()
        yaw = math.atan2(dx,dz)-math.atan2(direction.x,direction.z)
        pitch = math.asin(max(-1.0,min(1.0,dy/length)))-math.asin(max(-1.0,min(1.0,direction.y)))
        yaw = (yaw+math.pi)%(2*math.pi)-math.pi
        pitch = (pitch+math.pi)%(2*math.pi)-math.pi
        if any(math.isnan(v) or math.isinf(v) for v in (yaw,pitch)): return
        factor_x = max(.001,abs(float(getattr(cc,'_rotate_factor_x',.2) or .2)))
        factor_y = max(.001,abs(float(getattr(cc,'_rotate_factor_y',factor_x) or factor_x)))
        # Full correction, independent of the enemy Aim Assist percentage.
        ux = max(-45.0,min(45.0,math.degrees(yaw)))/factor_x
        uy = -max(-45.0,min(45.0,math.degrees(pitch)))/factor_y
    except Exception:
        return
    target_id = getattr(entity,'id',0)
    _PB_HEAL['target'] = target_id
    _PB_AIM['target'] = target_id
    _PB_TRG.update(selected=1, aim=1, line=(target_id,(point.x,point.y,point.z),3))
    if abs(ux)+abs(uy)<.005: return
    calls = [lambda:cc.onRotateCameraFromUser((ux,uy)),
             lambda:cc.onRotateCameraFromUser((ux,uy),0),
             lambda:cc.onRotateCameraFromUser(ux,uy)]
    try:
        import math3d
        calls.append(lambda:cc.onRotateCameraFromUser(math3d.vector2(ux,uy)))
    except Exception:
        pass
    for call in calls:
        try:
            call(); _PB_TRG['rotated']=1; break
        except Exception:
            pass


def _pb_aim(me, cands, allc=None, tm_cands=None):

    import math, time

    _PB_TRG['aim'] = 0; _PB_TRG['selected'] = 0; _PB_TRG['rotated'] = 0; _PB_TRG['line'] = None

    c = _pb_aimcfg()

    if not c or len(c) < 11:
        _PB_AIM.update(target=None, owner=None, key=None, last=None)
        return

    if _pb_healer_active(me, c):
        _pb_healer_lock(me, c, tm_cands)
        return
    _PB_HEAL.update(target=None, owner=None)
    if _pb_healer_equipped(me):
        _PB_AIM.update(target=None, owner=None, key=None, last=None)
        return
    if c[0] < 0.5 or _PB_AIM.get('owner') is not me:
        _PB_AIM.update(target=None, owner=None, key=None, last=None)
    target_mode = _pb_target_mode(c)
    silent_active = (_pb_target_silent_active(me, c) if target_mode else
                     ((len(c) > 13 and c[13] >= 0.5) or (len(c) > 14 and c[14] >= 0.5)))
    if c[0] < 0.5 or silent_active:
        _PB_AIM.update(target=None, owner=None, key=None, last=None)
        return

    en, mode, fov, smooth, power, vischk, ignkn, bone, W, H, maxd = c[:11]

    metrics = c[16:22] if len(c) >= 22 else []

    cc = getattr(me, 'camCtrlComp', None)

    if cc is None:

        return

    if not _pb_aim_trigger(me, cc, mode):
        _PB_AIM.update(target=None, key=None, last=None)
        return
    weapon_key = (_pb_ar_active_slot(me), getattr(me, 'dtsCurRailID', None), int(bone), int(mode))
    if _PB_AIM.get('key') != weapon_key:
        _PB_AIM.update(target=None, last=None, key=weapon_key)
    _PB_AIM['owner'] = me

    cx = W * 0.5; cy = H * 0.5

    fr = 0.0 if int(bone) == 0 else (0.30 if int(bone) == 1 else 0.55)

    best = None; bd = fov

    try:

        cam = _pb_cam_pos(me)

    except Exception:

        cam = me.position

    eligible = []
    aim_key = ['head', 'chest', 'pelvis'][min(2, max(0, int(bone)))]
    for e, fs, hs, kn, vis, p, dist in cands:
        if _pb_enemy(me, e) != 1 or (ignkn >= 0.5 and kn) or dist / 10.0 > maxd:
            continue
        fx, fy = _pb_aim_screen(fs, W, H, metrics)
        hx, hy = _pb_aim_screen(hs, W, H, metrics)
        ax, ay = hx, hy + fr * (fy - hy)
        dynamic_point = None
        if int(bone) == 3:
            dynamic_point, dynamic_screen, chosen_bone = _pb_choose_bone(e, fs, hs, p, c)
            if dynamic_point is None or dynamic_screen is None:
                continue
            ax, ay = dynamic_screen
        d = ((ax - cx) ** 2 + (ay - cy) ** 2) ** 0.5
        if not (0.0 <= ax <= W and 0.0 <= ay <= H and d <= fov):
            continue
        try:
            point = dynamic_point if int(bone) == 3 else _pb_boneworld(e, aim_key)
        except Exception:
            point = None
        visible = vis
        if vischk >= 0.5:
            if point is not None:
                visible = _pb_healer_visible(me, e, cam, point, vis)
            if not visible:
                continue
        eligible.append((d, e, p, point, visible))
    if eligible:
        chosen = min(eligible, key=lambda item: item[0])
        for item in eligible:
            if (getattr(item[1], 'id', id(item[1])) == _PB_AIM.get('target') and
                    item[0] <= chosen[0] + min(16.0, fov * 0.1)):
                chosen = item
                break
        d, e, p, point, visible = chosen
        best = (e, p, point, visible)
        _PB_AIM['target'] = getattr(e, 'id', id(e))
    else:
        _PB_AIM.update(target=None, last=None)

    if best is None:

        return

    e, p = best[:2]

    _PB_TRG['selected'] = 1

    try:

        _PB_TRG['aim'] = (_pb_healer_visible(me, e, cam, best[2], best[3])
                          if (vischk >= 0.5 and best[2] is not None)
                          else _pb_vis(me, e, cam))

    except Exception:

        _PB_TRG['aim'] = 0 if (vischk >= 0.5) else 1



    if (vischk >= 0.5) and not _PB_TRG['aim']:
        return

    key = ['head', 'chest', 'pelvis'][min(2, max(0, int(bone)))]

    target = best[2]

    if target is not None:

        tx, ty, tz = target.x, target.y, target.z

    else:

        try:

            center = e.getModelCenter()

            top = p.y + 2.0 * (center.y - p.y)

            tx, tz = center.x, center.z

            ty = top - fr * (top - p.y)

        except Exception:

            tx, ty, tz = p.x, p.y + (17.5 * (1.0 - fr)), p.z

    dx = tx - cam.x; dy = ty - cam.y; dz = tz - cam.z

    length = (dx * dx + dy * dy + dz * dz) ** 0.5

    if length < 0.001:

        return

    try:

        vd = me.getViewDirection()

        cur_yaw = math.atan2(vd.x, vd.z)

        cur_pitch = math.asin(max(-1.0, min(1.0, vd.y)))

    except Exception:

        return

    want_yaw = math.atan2(dx, dz)

    want_pitch = math.asin(max(-1.0, min(1.0, dy / length)))

    yaw_error = want_yaw - cur_yaw

    pitch_error = want_pitch - cur_pitch

    while yaw_error > math.pi: yaw_error -= 2.0 * math.pi

    while yaw_error < -math.pi: yaw_error += 2.0 * math.pi

    while pitch_error > math.pi: pitch_error -= 2.0 * math.pi

    while pitch_error < -math.pi: pitch_error += 2.0 * math.pi

    if math.isnan(yaw_error) or math.isnan(pitch_error) or math.isinf(yaw_error) or math.isinf(pitch_error):

        return

    _PB_TRG['line'] = (getattr(e, 'id', 0), (tx, ty, tz), 1)



    raw_p = float(power) if power is not None else 100.0

    if raw_p > 1.0:

        assist_ratio = max(10.0, min(100.0, raw_p)) / 100.0

    else:

        assist_ratio = max(0.10, min(1.0, raw_p))

    factor_x = abs(float(getattr(cc, '_rotate_factor_x', 0.2) or 0.2))

    factor_y = abs(float(getattr(cc, '_rotate_factor_y', factor_x) or factor_x))

    factor_x = max(0.001, factor_x); factor_y = max(0.001, factor_y)



    # Aim Assist percentage is the only strength multiplier.

    ux = (math.degrees(yaw_error) / factor_x) * assist_ratio

    uy = (-math.degrees(pitch_error) / factor_y) * assist_ratio



    ux = max(-45.0 / factor_x, min(45.0 / factor_x, ux))

    uy = max(-45.0 / factor_y, min(45.0 / factor_y, uy))

    if abs(ux) + abs(uy) < 0.005:

        return



    calls = [lambda: cc.onRotateCameraFromUser((ux, uy)),

             lambda: cc.onRotateCameraFromUser((ux, uy), 0),

             lambda: cc.onRotateCameraFromUser(ux, uy)]

    try:

        import math3d

        calls.append(lambda: cc.onRotateCameraFromUser(math3d.vector2(ux, uy)))

    except Exception:

        pass

    for call in calls:

        try:

            call(); _PB_TRG['rotated'] = 1; break

        except Exception:

            pass



_PB_AF = {'on': False, 'owner': None}

def _pb_logic_objs(me):

    result = []; seen = set()

    def add(obj):

        if obj is None: return

        oid = id(obj)

        if oid in seen: return

        seen.add(oid); result.append(obj)

    if me is None:

        return result

    add(me)

    # 1. Hariki/client verified holders: logic_ctrls, state_machine, weapon_mgr, weapon_bag, physics, character, gameObject

    for name in ('logic_ctrls', 'logicCtrls', 'state_machine', 'stateMachine', 'player_machine',

                 'weapon_mgr', 'weaponMgr', 'weapon_bag', 'weaponBag', 'speed_mgr', 'speedMgr',

                 'weaponComp', 'weaponLogicComp', 'shootWeaponComp', 'weaponManager',

                 'gunCtrlComp', 'shootComp', 'camCtrlComp', 'physics', 'character', 'charCtrl',

                 'characterController', 'actor', 'avatar', 'gameObject', 'cell', 'base'):

        try:

            v = getattr(me, name, None)

            if callable(v) and name not in ('cell', 'base'):

                try: v = v()

                except Exception: v = None

            add(v)

            if isinstance(v, dict):

                for dv in v.values(): add(dv)

            elif isinstance(v, (list, tuple)):

                for lv in v: add(lv)

        except Exception:

            pass

    # 2. Try GetComponent on me / gameObject (verified in client WeaponStates: holder.GetComponent('SpeedManager'))

    for holder in list(result):

        gc = getattr(holder, 'GetComponent', None) or getattr(holder, 'getComponent', None)

        if callable(gc):

            for cname in ('SpeedManager', 'DTSSpeedManager', 'CharacterController', 'Physics',

                          'WeaponManager', 'WeaponMachine', 'PlayerMachine'):

                try: add(gc(cname))

                except Exception: pass

        gcs = getattr(holder, 'GetComponents', None) or getattr(holder, 'getComponents', None)

        if callable(gcs):

            try:

                for comp in (gcs() or ()): add(comp)

            except Exception: pass

    # 3. Inspect nested _global / current_state / _cur_state / speed_mgr / weapon_mgr / controller attrs

    for obj in list(result):

        for sub in ('_global', 'global_data', 'current_state', 'cur_state', '_cur_state',

                    'speed_mgr', 'weapon_mgr', 'weapon_bag', 'DTSSpeedManager',

                    'characterController', 'charController', 'physics', 'transform'):

            try:

                sv = getattr(obj, sub, None)

                if sv is not None and not isinstance(sv, (int, float, bool, str, unicode)):

                    add(sv)

            except Exception:

                pass

    return result



def _pb_fire_objects(me, active_only=False):

    result = _pb_logic_objs(me)

    seen = set([id(o) for o in result])

    def add(obj):

        if obj is None: return

        oid = id(obj)

        if oid in seen: return

        seen.add(oid); result.append(obj)

    if not active_only:

        for slot in (0, 1, 2, 6, 8, 9):

            try: add(getattr(me, 'dtsWeapon%d' % slot, None))

            except Exception: pass

    for owner in list(result):

        for name in ('curWeapon', 'currentWeapon', 'activeWeapon', 'holdingWeapon',

                     'weapon', 'getCurWeapon', 'getCurrentWeapon', '_curRail', 'curRail',

                     'getCurRail', 'rail', 'magazine', '_magazine', 'getCurMagazine'):

            try:

                value = getattr(owner, name, None)

                if callable(value):

                    try: value = value()

                    except Exception: value = None

                add(value)

                if value is not None:

                    r = getattr(value, '_curRail', None) or getattr(value, 'curRail', None)

                    add(r)

            except Exception:

                pass

    return result

def _pb_fire_invoke(objects, starting):

    if starting:

        names = ('startFire', 'StartFire', 'startFireSimple', 'StartFireSimple',

                 'startShooting', 'beginFire', 'onFireButtonDown', 'onFireKeyDown',

                 'pressFire', 'requestStartFire')

        signatures = ((), (0,), (True,))

    else:

        names = ('stopFire', 'StopFire', 'stopShooting', 'endFire',

                 'onFireButtonUp', 'onFireKeyUp', 'releaseFire', 'requestStopFire')

        signatures = ((), (0,), (False,))

    for obj in objects:

        for name in names:

            try:

                fn = getattr(obj, name, None)

                if fn is None or not callable(fn):

                    continue

                for args in signatures:

                    try:

                        fn(*args)

                        return obj

                    except Exception:

                        pass

            except Exception:

                pass

    return None

def _pb_autofire(me, cands):

    c = _pb_aimcfg()

    if not c or len(c) < 11 or c[0] < 0.5:

        return

    enabled = bool(len(c) >= 24 and c[22] >= 0.5)

    max_range = max(5.0, min(500.0, c[23] if c and len(c) >= 24 else 80.0))

    should_fire = False

    if enabled and cands:

        fov, W, H = c[2], c[8], c[9]

        metrics = c[16:22] if len(c) >= 22 else []

        cx, cy = W * 0.5, H * 0.5

        for e, fs, hs, kn, vis, p, dist in cands:

            if _pb_enemy(me, e) != 1:

                continue

            if kn or not vis or dist / 10.0 > max_range:

                continue

            hx, hy = _pb_aim_screen(hs, W, H, metrics)

            fx, fy = _pb_aim_screen(fs, W, H, metrics)

            import math

            if any(math.isnan(v) or math.isinf(v) for v in (hx, hy, fx, fy, dist)):

                continue

            height = max(12.0, abs(fy - hy))

            half_width = height * 0.275

            body_x = (hx + fx) * 0.5

            nearest_x = max(body_x - half_width, min(cx, body_x + half_width))

            nearest_y = max(min(hy, fy), min(cy, max(hy, fy)))

            if (nearest_x - cx) ** 2 + (nearest_y - cy) ** 2 <= max(0.0, fov) ** 2:

                should_fire = True

                break

    objects = _pb_fire_objects(me)

    if should_fire:

        if not _PB_AF['on']:

            cc = getattr(me, 'camCtrlComp', None)

            if not _pb_flag((me, cc), ('isShooting', 'fireBtnPressed', 'isFiring', 'isAttacking', '_isFiring')):

                owner = _pb_fire_invoke(objects, True)

                if owner is not None:

                    _PB_AF['on'] = True; _PB_AF['owner'] = owner

    elif _PB_AF['on']:

        ordered = [_PB_AF['owner']] + [obj for obj in objects if obj is not _PB_AF['owner']]

        _pb_fire_invoke(ordered, False)

        _PB_AF['on'] = False; _PB_AF['owner'] = None



_PB_BONES = [('head', 'biped Head'), ('neck', 'biped Neck'), ('chest', 'biped Spine2'),

    ('spine', 'biped Spine'), ('pelvis', 'biped Pelvis'),

    ('limbs_l_shoulder', 'biped L UpperArm'), ('limbs_r_shoulder', 'biped R UpperArm'),

    ('limbs_l_elbow', 'biped L Forearm'), ('limbs_r_elbow', 'biped R Forearm'),

    ('limbs_l_hand', 'biped L Hand'), ('limbs_r_hand', 'biped R Hand'),

    ('limbs_l_hip', 'biped L Thigh'), ('limbs_r_hip', 'biped R Thigh'),

    ('limbs_l_knee', 'biped L Calf'), ('limbs_r_knee', 'biped R Calf'),

    ('limbs_l_foot', 'biped L Foot'), ('limbs_r_foot', 'biped R Foot')]

_PB_BONE_NAME = dict(_PB_BONES)

_PB_SKEL = ['head', 'neck', 'chest', 'pelvis',

    'limbs_l_shoulder', 'limbs_l_elbow', 'limbs_l_hand',

    'limbs_r_shoulder', 'limbs_r_elbow', 'limbs_r_hand',

    'limbs_l_hip', 'limbs_l_knee', 'limbs_l_foot',

    'limbs_r_hip', 'limbs_r_knee', 'limbs_r_foot']

_PB_BS = {'s': None, 'fail': 0}

_PB_BMAP = {}

_PB_PARTPAT = {'head': [' head '], 'neck': [' neck '],

    'chest': [' spine2 ', ' spine 2 ', ' spine1 ', ' spine 1 ', ' chest '], 'spine': [' spine '],

    'pelvis': [' pelvis ', ' hips '], 'shoulder': [' upperarm ', ' upper arm ', ' uparm ', ' shoulder '],

    'elbow': [' forearm ', ' lowerarm ', ' fore arm ', ' elbow '], 'hand': [' hand ', ' wrist '],

    'hip': [' thigh ', ' upleg ', ' upper leg ', ' hip '],

    'knee': [' calf ', ' lowerleg ', ' lower leg ', ' shin ', ' knee '], 'foot': [' foot ', ' ankle ']}

def _pb_norm(n):

    return ' ' + str(n).lower().replace('_', ' ').replace('-', ' ').replace('.', ' ') + ' '

def _pb_model(e):

    try:

        m = e._mesh.underlyingModel

        if m is not None:

            return m

    except Exception:

        pass

    try:

        return e.appear.mesh.underlyingModel

    except Exception:

        return None

def _pb_bonemap(e, m):

    k = getattr(e, 'id', 0)

    try:

        token = (id(m), int(m.get_bone_count()))

    except Exception:

        token = (id(m), 0)

    c = _PB_BMAP.get(k)

    if c is not None and c[0] == token:

        return c[1]

    names = []

    try:

        for i in range(int(m.get_bone_count())):

            names.append((i, _pb_norm(m.get_bone_name(i))))

    except Exception:

        pass

    mp = {}

    for key, bn in _PB_BONES:

        exact = _pb_norm(bn)

        exact_hit = [i for i, n in names if n == exact]

        if exact_hit:

            mp[key] = exact_hit[0]

            continue

        if key.startswith('limbs_'):

            sd = key[6]; part = key[8:]

            for i, n in names:

                if 'nub' in n or 'twist' in n or 'end' in n:

                    continue

                if not any(pt in n for pt in _PB_PARTPAT[part]):

                    continue

                if (' %s ' % sd) in n or (sd == 'l' and ' left ' in n) or (sd == 'r' and ' right ' in n):

                    mp[key] = i

                    break

        else:

            for pt in _PB_PARTPAT[key]:

                hit = [i for i, n in names if pt in n and 'nub' not in n and 'end' not in n]

                if hit:

                    mp[key] = hit[0]

                    break

    if len(_PB_BMAP) > 400:

        _PB_BMAP.clear()

    _PB_BMAP[k] = (token, mp)

    return mp

def _pb_bw_try(m, b, s):

    import world

    if s == 0:

        return m.get_bone_matrix(b, world.SPACE_TYPE_WORLD).translation

    if s == 1:

        return m.get_bone_matrix(b, 1).translation

    if s == 2:

        return m.get_bone_matrix(b, 2).translation

    return None

def _pb_boneworld(e, key):

    primary = _PB_BONE_NAME.get(key)

    if primary is not None:

        for bone_name in (primary, primary.replace('biped', 'Bip001'), primary.replace('biped ', '')):

            try:

                v = e.model.GetBoneWorldPosition(bone_name)

                if v is not None:

                    return v

            except Exception:

                pass

    s = _PB_BS['s']

    m = _pb_model(e)

    if m is None:

        return None

    mp = _pb_bonemap(e, m)

    b = mp.get(key)

    if b is None:

        return None

    if s is None:

        hb = mp.get('head')

        try:

            c = e.getModelCenter()

        except Exception:

            return None

        if hb is None:

            return None

        for i in range(3):

            try:

                v = _pb_bw_try(m, hb, i)

                d = ((v.x - c.x) ** 2 + (v.y - c.y) ** 2 + (v.z - c.z) ** 2) ** 0.5

                if d < 30.0 and v.y > c.y:

                    _PB_BS['s'] = i; s = i

                    break

            except Exception:

                pass

        if s is None:

            _PB_BS['fail'] += 1

            return None

    try:

        return _pb_bw_try(m, b, s)

    except Exception:

        _PB_BS['s'] = None

        return None

def _pb_joint_screen(e, key, w2s):

    if w2s is None:

        return None

    try:

        import math

        v = _pb_boneworld(e, key)

        if v is None:

            return None

        xyz = (float(v.x), float(v.y), float(v.z))

        if any(math.isnan(q) or math.isinf(q) or abs(q) > 100000000.0 for q in xyz):

            return None

        try:

            root = e.position

            d2 = (v.x - root.x) ** 2 + (v.y - root.y) ** 2 + (v.z - root.z) ** 2

            if d2 > 1000000.0:

                return None

        except Exception:

            pass

        s = w2s(v)

        if s is None:

            return None

        sx, sy = float(s[0]), float(s[1])

        if math.isnan(sx) or math.isnan(sy) or math.isinf(sx) or math.isinf(sy):

            return None

        if abs(sx) > 100000000.0 or abs(sy) > 100000000.0:

            return None

        return sx, sy

    except Exception:

        return None

_PB_NRS = {'cls': None, 'try': 0, 'nr': False, 'ns': False, 'sil': False, 'idq': None}

_PB_SIL = {'t': None, 'ts': 0.0, 'cam': None, 'n': 0, 'tv': 0, 'dist': 0.0}

def _pb_idq(q):

    c = _PB_NRS['idq']

    if c is not None:

        return c

    Q = type(q)

    for mk in (lambda: Q.identity, lambda: Q(0.0, 0.0, 0.0, 1.0), lambda: Q()):

        try:

            v = mk()

            if abs(v.x) < 1e-6 and abs(v.y) < 1e-6 and abs(v.z) < 1e-6:

                _PB_NRS['idq'] = v

                return v

        except Exception:

            pass

    return None

def _pb_wq(orig, flag):

    def w(self, *a, **k):

        r = orig(self, *a, **k)

        if _PB_NRS[flag]:

            try:

                i = _pb_idq(r)

                if i is not None:

                    return i

            except Exception:

                pass

        return r

    return w

def _pb_wv(orig, flag, val):

    def w(self, *a, **k):

        if _PB_NRS[flag]:

            return val

        return orig(self, *a, **k)

    return w

def _pb_isvec(v):

    return hasattr(v, 'x') and hasattr(v, 'y') and hasattr(v, 'z') and not hasattr(v, 'w')

def _pb_ray_pack(original, items):
    if type(original) is tuple:
        return tuple(items)
    if type(original) is list:
        return list(items)
    try:
        if isinstance(original, tuple) and hasattr(original, '_fields'):
            return type(original)(*items)
        return type(original)(items)
    except Exception:
        return original


def _pb_redir(value, target, origin):
    import math
    if _pb_isvec(value):
        values = (value.x, value.y, value.z) + tuple(target) + tuple(origin)
        if any(math.isnan(float(x)) or math.isinf(float(x)) for x in values):
            return value
        dx, dy, dz = target[0]-origin[0], target[1]-origin[1], target[2]-origin[2]
        distance = (dx*dx + dy*dy + dz*dz) ** 0.5
        vx, vy, vz = value.x-origin[0], value.y-origin[1], value.z-origin[2]
        length = (vx*vx + vy*vy + vz*vz) ** 0.5
        if distance < 1e-6 or length < 1e-6:
            return value
        magnitude = (value.x*value.x + value.y*value.y + value.z*value.z) ** 0.5
        if 0.9 < magnitude < 1.1:
            return type(value)(dx/distance, dy/distance, dz/distance)
        # Close endpoints need redirection too. The old 50-unit cutoff left
        # nearby targets untouched even though a target had been selected.
        reach = max(length, distance + 1e-3)
        return type(value)(origin[0]+dx/distance*reach,
                           origin[1]+dy/distance*reach,
                           origin[2]+dz/distance*reach)
    if isinstance(value, (tuple, list)):
        return _pb_ray_pack(value, [_pb_redir(item, target, origin) for item in value])
    return value


def _pb_origin(value, camera):
    if not isinstance(value, (tuple, list)) or camera is None:
        return camera
    vectors = [item for item in value if _pb_isvec(item)]
    if len(vectors) >= 2:
        first = vectors[0]
        if abs(first.x-camera[0])+abs(first.y-camera[1])+abs(first.z-camera[2]) < 60.0:
            return first.x, first.y, first.z
    return camera


def _pb_ray_changed(before, after):
    if _pb_isvec(before) and _pb_isvec(after):
        return any(abs(getattr(before,a)-getattr(after,a)) > 1e-6 for a in ('x','y','z'))
    if isinstance(before, (tuple, list)) and isinstance(after, (tuple, list)):
        return len(before) != len(after) or any(_pb_ray_changed(x,y) for x,y in zip(before,after))
    return False


def _pb_ray_result(value, target, camera):
    if camera is None:
        return value
    if isinstance(value, (tuple, list)):
        if any(_pb_isvec(item) for item in value):
            return _pb_redir(value, target, _pb_origin(value, camera))
        return _pb_ray_pack(value, [_pb_ray_result(item,target,camera) for item in value])
    if _pb_isvec(value):
        return _pb_redir(value,target,camera)
    return value


def _pb_silgen(generator, target, camera, valid=None):
    origin = camera
    first_vector = True
    for item in generator:
        try:
            if valid is not None and not valid():
                yield item
                continue
            if _pb_isvec(item) and first_vector and camera is not None:
                first_vector = False
                magnitude = (item.x*item.x+item.y*item.y+item.z*item.z)**0.5
                if not 0.9 < magnitude < 1.1 and abs(item.x-camera[0])+abs(item.y-camera[1])+abs(item.z-camera[2]) < 60.0:
                    origin = item.x,item.y,item.z
                    yield item
                    continue
            changed = _pb_ray_result(item,target,origin)
            if _pb_ray_changed(item,changed):
                _PB_SIL['n'] = _PB_SIL.get('n',0)+1
            yield changed
        except Exception:
            yield item


def _pb_wray(original):
    def wrapped(self, *args, **kwargs):
        result = original(self,*args,**kwargs)
        try:
            import time
            now = getattr(time,'monotonic',time.time)()
            target = _PB_SIL.get('t')
            if not _PB_NRS['sil'] or target is None or not 0 <= now-_PB_SIL['ts'] <= 0.3:
                return result
            world = globals().get('BigWorld')
            me = world.player() if world is not None else None
            healer = bool(_PB_SIL.get('healer'))
            if healer: return result  # Reject legacy healer ray snapshots.
            def valid_snapshot():
                try:
                    valid = (_PB_NRS.get('sil') and _PB_SIL.get('t') is target and
                             0 <= getattr(time, 'monotonic', time.time)() - _PB_SIL.get('ts', 0) <= 0.3)
                    if valid and world is not None:
                        latest = _pb_aimcfg()
                        entity = _PB_SIL.get('entity')
                        valid = (world.player() is me and me is _PB_SIL.get('player') and
                                 _pb_aim_weapon_key(me) == _PB_SIL.get('weapon_key') and
                                 bool(_pb_healer_active(me, latest)) == healer)
                        if valid and not healer and _pb_healer_equipped(me):
                            valid = False
                        if valid and healer:
                            valid = (_pb_local_entity(me, entity) is False and _pb_trackable(entity) and
                                     _pb_enemy(me, entity) == 0 and
                                     _pb_healer_select(me, latest, [(entity, None, None, _pb_wounded(entity),
                                         _PB_SIL.get('tv', 0), entity.position,
                                         ((entity.position.x-me.position.x)**2 + (entity.position.y-me.position.y)**2 +
                                          (entity.position.z-me.position.z)**2)**0.5, 0, 100)]) is not None)
                        elif valid:
                            valid = (latest and (_pb_target_mode(latest) or latest[13] >= 0.5 or latest[14] >= 0.5) and
                                     _pb_trackable(entity) and _pb_enemy(me, entity) == 1 and
                                     _pb_aim_trigger(me, getattr(me, 'camCtrlComp', None), latest[1]))
                            if valid and (_pb_target_mode(latest) or _PB_SIL.get('session') is not None):
                                valid = _pb_target_silent_active(me, latest)
                    if not valid and healer and _PB_SIL.get('t') is target:
                        _PB_SIL.update(t=None, tv=0, entity=None, healer=False)
                        _PB_HEAL.update(target=None, owner=None)
                        _PB_TRG.update(aim=0, selected=0, rotated=0, line=None)
                    return bool(valid)
                except Exception:
                    return False
            if not valid_snapshot():
                return result
            camera = _PB_SIL.get('cam')
            if isinstance(result,(tuple,list)) or _pb_isvec(result):
                changed = _pb_ray_result(result,target,camera)
                if _pb_ray_changed(result,changed):
                    _PB_SIL['n'] = _PB_SIL.get('n',0)+1
                return changed
            if result is not None and iter(result) is result:
                return _pb_silgen(result,target,camera,valid_snapshot)
        except Exception:
            pass
        return result
    return wrapped


def _pb_silent(me, cands, allc, tm_cands=None):

    import time

    _PB_SIL['t'] = None
    _PB_SIL['tv'] = 0
    _PB_SIL['entity'] = None
    _PB_SIL['session'] = None
    _PB_SIL['healer'] = False

    c = _pb_aimcfg()
    # Healer uses camera aimlock and native shots, never ray redirection.
    if _pb_healer_equipped(me):
        return
    _PB_HEAL.update(target=None, owner=None)
    if not _PB_NRS['sil'] or not c or len(c)<14:
        return

    target_mode = _pb_target_mode(c)
    if not (target_mode or c[13] >= 0.5 or (len(c) > 14 and c[14] >= 0.5)):
        return
    if not _pb_aim_trigger(me, getattr(me, 'camCtrlComp', None), c[1]):
        return

    fov, vischk, ignkn, bone, W, H, maxd = c[2], c[5], c[6], c[7], c[8], c[9], c[10]
    maxd = max(10.0, min(1000.0, c[46] if len(c) > 46 else c[10]))

    s360 = target_mode or (len(c) >= 15 and c[14] >= 0.5)

    cx = W * 0.5; cy = H * 0.5

    fr = 0.0 if int(bone) == 0 else (0.30 if int(bone) == 1 else 0.55)

    best = None; bd = fov

    if s360:

        bd2 = 1e18

        for (e2, kn2, vis2, p2, dist2) in allc:

            if target_mode and not _pb_target_match(me, c, e2):
                continue

            if _pb_enemy(me, e2) != 1:

                continue

            if vischk >= 0.5 and not vis2:

                continue

            if ignkn >= 0.5 and kn2:

                continue

            if dist2 / 10.0 > maxd:

                continue

            if dist2 < bd2:

                bd2 = dist2; best = (e2, p2, dist2)

    for (e, fs, hs, kn, vis, p, dist) in ([] if s360 else cands):

        if _pb_enemy(me, e) != 1:

            continue

        if ignkn >= 0.5 and kn:

            continue

        if vischk >= 0.5 and not vis:

            continue

        if dist / 10.0 > maxd:

            continue

        metrics = c[16:22] if len(c) >= 22 else []

        fx, fy = _pb_aim_screen(fs, W, H, metrics)

        hx, hy = _pb_aim_screen(hs, W, H, metrics)

        ax = hx; ay = hy + fr * (fy - hy)
        if int(bone) == 3:
            dynamic_point, dynamic_screen, chosen_bone = _pb_choose_bone(e, fs, hs, p, c)
            if dynamic_point is None or dynamic_screen is None:
                continue
            ax, ay = dynamic_screen

        d = ((ax - cx) ** 2 + (ay - cy) ** 2) ** 0.5

        if d < bd:

            bd = d; best = (e, p, dist)

    if best is None:

        _PB_SIL['t'] = None

        _PB_SIL['tv'] = 0

        return

    e, p, edist = best

    try:

        _PB_SIL['tv'] = _pb_vis(me, e, me.getViewPos())

    except Exception:

        _PB_SIL['tv'] = 0

    if vischk >= 0.5 and not _PB_SIL['tv']:
        return

    if int(bone) == 3:
        row = next((row for row in cands if row[0] is e), None)
        point, screen, chosen_bone = _pb_choose_bone(e, row[1] if row else None, row[2] if row else None, p, c)
        if point is None:
            return
        t = (point.x, point.y, point.z)
    elif int(bone) == 0:

        hp = _pb_head_pos(e, 1.0)

        if hp is not None:

            t = (hp.x, hp.y, hp.z)

        else:

            mc = None

            try:

                mc = e.getModelCenter()

            except Exception:

                pass

            if mc is not None:

                top = p.y + 2.0 * (mc.y - p.y)

                t = (mc.x, top - 0.05 * (top - p.y), mc.z)

            else:

                t = (p.x, p.y + 17.2, p.z)

    else:

        bw = _pb_boneworld(e, ['head', 'chest', 'pelvis'][min(2, max(0, int(bone)))])

        if bw is not None:

            t = (bw.x, bw.y, bw.z)

        else:

            mc = None

            try:

                mc = e.getModelCenter()

            except Exception:

                pass

            if mc is not None:

                top = p.y + 2.0 * (mc.y - p.y)

                t = (mc.x, top - fr * (top - p.y), mc.z)

            else:

                hy = 11.0 if int(bone) == 1 else 7.5

                t = (p.x, p.y + hy, p.z)

    try:

        v = me.getViewPos()

        _PB_SIL['cam'] = (v.x, v.y, v.z)

    except Exception:

        _PB_SIL['cam'] = None

    _PB_SIL['t'] = t

    _PB_SIL['player'] = me
    _PB_SIL['entity'] = e
    _PB_SIL['session'] = int(c[49]) if target_mode and len(c) >= 50 else None
    try:
        _PB_SIL['weapon_key'] = _pb_aim_weapon_key(me)
    except Exception:
        _PB_SIL['weapon_key'] = None
    _PB_SIL['ts'] = getattr(time,'monotonic',time.time)()

    _PB_SIL['dist'] = edist

def _pb_nrs_install():
    import sys
    installed = []
    seen = set()
    for module in list(sys.modules.values()):
        try:
            candidates = [getattr(module,'MechanicalEvaluator',None)]
            name = getattr(module,'__name__','').lower()
            if 'weapon' in name or 'shoot' in name or 'evaluat' in name:
                candidates.extend(value for key,value in list(vars(module).items())
                                  if ('evaluat' in key.lower() or
                                      (isinstance(value,type) and callable(getattr(value,'getRayTrajectory',None)))))
            for cls in candidates:
                if cls is None or id(cls) in seen:
                    continue
                seen.add(id(cls))
                try:
                    ray = getattr(cls,'getRayTrajectory',None)
                    if not callable(ray):
                        continue
                    if getattr(ray, '_pb_silent_version', 0) != 2:
                        wrapped = _pb_wray(ray)
                        wrapped._pb_silent_wrapped = True
                        wrapped._pb_silent_version = 2
                        setattr(cls,'getRayTrajectory',wrapped)
                    installed.append(cls)
                except Exception:
                    continue
        except Exception:
            continue
    if installed:
        _PB_NRS['cls'] = installed[0]
    _PB_NRS['classes'] = installed


def _pb_nrs_tick(me):

    c = _pb_aimcfg()

    if not c or len(c) < 14:

        _PB_NRS['nr'] = False

        _PB_NRS['ns'] = False

        _PB_NRS['sil'] = False

        _PB_SIL['t'] = None

        _PB_SIL['tv'] = 0

        return

    _PB_NRS['nr'] = False

    _PB_NRS['ns'] = False

    _PB_NRS['sil'] = (False if _pb_healer_equipped(me) else
                      (_pb_target_mode(c) or (len(c) >= 14 and c[13] >= 0.5) or
                       (len(c) >= 15 and c[14] >= 0.5)))

    if _PB_NRS['sil']:
        import time
        try:
            install_key = _pb_aim_weapon_key(me)
        except Exception:
            install_key = (None,getattr(me,'dtsCurRailID',None))
        if _PB_NRS.get('install_key') != install_key:
            _PB_NRS['install_key'] = install_key
            _PB_NRS['next_install'] = 0.0
        now = getattr(time,'monotonic',time.time)()
        if now >= _PB_NRS.get('next_install',0.0):
            _PB_NRS['next_install'] = now+1.0
            _pb_nrs_install()
    else:
        _PB_NRS['install_key'] = None

_PB_VIS = {}

def _pb_cam_pos(me):

    try:

        import world

        ac = world.get_active_scene().active_camera

        if ac is not None:

            p = getattr(ac, 'position', None) or getattr(ac, 'world_position', None)

            if p is not None and hasattr(p, 'x'): return p

    except Exception: pass

    try:

        sp = _pb_space()

        if sp is not None:

            for cn in ('camera', '_camera', 'cam'):

                c = getattr(sp, cn, None)

                if c is None: continue

                for obj in (getattr(c, 'engine_camera', None), c):

                    if obj is None: continue

                    p = getattr(obj, 'position', None) or getattr(obj, 'world_position', None)

                    if p is not None and hasattr(p, 'x'): return p

    except Exception: pass

    try: return me.getViewPos()

    except Exception: return me.position

def _pb_vis(me, e, cam):

    import time, sys

    k = getattr(e, 'id', 0)

    now = time.time()

    c = _PB_VIS.get(k)

    if c is not None and now - c[0] < 0.2:

        return c[1]

    v = 0

    try:

        origins = []

        if cam is not None and hasattr(cam, 'x'): origins.append(cam)

        try:

            vp = me.getViewPos()

            if vp is not None and hasattr(vp, 'x') and vp not in origins: origins.append(vp)

        except Exception: pass

        if not origins: origins.append(me.position)

        h_aim = _pb_head_pos(e, 1.0)

        h_raw = _pb_head(e)

        if h_raw is None: h_raw = _pb_boneworld(e, 'head')

        if h_raw is None:

            try:

                mc = e.getModelCenter()

                h_raw = type(me.position)(mc.x, mc.y + 16.0, mc.z)

            except Exception: h_raw = None

        if h_raw is None:

            try:

                p_ent = getattr(e, 'position', None)

                if p_ent is not None:

                    h_raw = type(me.position)(p_ent.x, p_ent.y + 16.5, p_ent.z)

            except Exception: pass

        if h_raw is None and h_aim is None: raise Exception('no head pos')

        targets = []

        if h_aim is not None: targets.append(h_aim)

        try:

            import math3d

            base = h_aim if h_aim is not None else h_raw

            targets.append(math3d.vector(base.x, base.y + 0.6, base.z))

        except Exception: pass

        if h_raw is not None and h_raw not in targets: targets.append(h_raw)

        su = sys.modules.get('shoot_utils')

        if su is not None and hasattr(su, 'isCanBeShot'):

            for org in origins:

                for tgt in targets:

                    try:

                        if su.isCanBeShot(org, tgt): v = 1; break

                    except Exception: pass

                if v == 1: break

        sp = _pb_space()

        if v == 0 and sp is not None and hasattr(sp, 'RawRaycast'):

            target_id = getattr(e, 'id', None)

            for org in origins:

                for tgt in targets:

                    try:

                        rc = sp.RawRaycast(org, 150.0, 19, with_trigger=False, to_pos=tgt)

                        if rc is None: v = 1; break

                        flags = getattr(rc, 'Flags', 0)

                        body = getattr(rc, 'Body', None)

                        if flags == 7 and body is None: v = 1; break

                        if body is not None:

                            oid = getattr(body, 'ownerid', None) or getattr(body, 'entity_id', None)

                            if oid == target_id: v = 1; break

                    except Exception: pass

                if v == 1: break

        if v == 0:

            try:

                if me.canSee(e): v = 1

            except Exception: pass

        if v == 0:

            try:

                if e.canSee(me): v = 1

            except Exception: pass

    except Exception: pass

    if len(_PB_VIS) > 300: _PB_VIS.clear()

    _PB_VIS[k] = (now, v)

    return v

def _pb_team_id(entity):

    ids = set()

    for record in (getattr(entity, 'campType', None), entity):

        if record is None:

            continue

        for name in ('teamID', 'teamId', 'team_id'):

            try:

                value = record.get(name) if isinstance(record, dict) else getattr(record, name, None)

                if callable(value):

                    value = value()

                if value is not None and int(value) > 0:

                    ids.add(int(value))

            except Exception:

                pass

    return next(iter(ids)) if len(ids) == 1 else None



def _pb_wounded(entity):
    try:
        value = getattr(entity, 'isWounded', False)
        return bool(value() if callable(value) else value)
    except Exception:
        return False


def _pb_trackable(entity):
    # Downed players may report isAlive=False while still revivable.
    if _pb_wounded(entity):
        return True
    try:
        value = getattr(entity, 'isAlive', None)
        if value is not None:
            return bool(value() if callable(value) else value)
        if hasattr(entity, 'hp'):
            return _pb_health(entity)[0] != 0
    except Exception:
        pass
    return True


def _pb_squad_member(me, entity):
    try:
        entity_id = int(entity.id)
    except Exception:
        return False
    if entity_id <= 0:
        return False

    def matches(value):
        try:
            return not isinstance(value, bool) and int(value) == entity_id
        except Exception:
            return False

    for field in ('fixedBattleTeamMateIds', 'validBattleTeammates'):
        try:
            roster = getattr(me, field, ())
            if callable(roster):
                roster = roster()
            if isinstance(roster, dict):
                members = list(roster.keys()) + list(roster.values())
            else:
                members = list(roster)
            for member in members:
                if matches(member):
                    return True
                mid = member.get('id') if isinstance(member, dict) else getattr(member, 'id', None)
                if matches(mid):
                    return True
        except Exception:
            pass
    return False


def _pb_enemy(me, entity):

    if me is None or entity is None:

        return -1

    if entity is me:

        return 0

    try:

        if _pb_local_entity(me, entity):

            return 0

    except Exception:

        pass

    if _pb_squad_member(me, entity):

        return 0

    my_team, other_team = _pb_team_id(me), _pb_team_id(entity)

    if my_team is not None and other_team == my_team:

        return 0

    method_enemy = None

    for owner, other in ((me, entity), (entity, me)):

        try:

            method = getattr(owner, 'IsSameTeam', None)

            if callable(method):

                same = method(other)

                if same is True or same == 1:

                    return 0

                if same is False or same == 0:

                    method_enemy = 1

        except Exception:

            pass

    if my_team is not None and other_team is not None:

        return 1

    if method_enemy is None:
        for field in ('isEnemy', 'isHostile', 'isTrainingTarget'):
            if getattr(entity, field, None) is True:
                return 1

    return method_enemy if method_enemy is not None else -1



def _pb_weapon_kind(entity):

    kinds = (

        (6, ('grenade', 'molotov', 'throwable')),

        (5, ('pistol', 'glock', 'desert eagle')),

        (4, ('shotgun', 'm870', 'saiga', 'aa12')),

        (3, ('sniper', 'awm', 'barrett', 'svd', 'qbu')),

        (2, ('smg', 'mp5', 'mp7', 'vector', 'p90', 'pp19', 'uzi')),

        (1, ('rifle', 'ak47', 'akm', 'm4a1', 'm416', 'scar', 'an94', 'aug')))

    for obj in _pb_fire_objects(entity):

        for field in ('weaponName', 'gunName', 'itemName', 'name'):

            if field == 'name' and obj is entity:

                continue

            try:

                name = getattr(obj, field, None)

                if callable(name):

                    name = name()

                if not isinstance(name, (str, unicode)):

                    continue

                name = name.lower()

                for kind, fragments in kinds:

                    if any(fragment in name for fragment in fragments):

                        return kind

            except Exception:

                pass

    return 0



_PB_ORIG_FOV = {}

_PB_LAST_IPAD_STATE = {'on': None, 'fov': 0.0}

def _pb_apply_ipad_fov(c):

    if not c or len(c) < 29:

        return

    ipad_on = c[27] >= 0.5

    ipad_deg = float(c[28]) if c[28] >= 40.0 else 105.0

    global _PB_LAST_IPAD_STATE, _PB_ORIG_FOV



    state_changed = (_PB_LAST_IPAD_STATE['on'] != ipad_on or abs(_PB_LAST_IPAD_STATE['fov'] - ipad_deg) > 0.5)



    try:

        import world

        scene = world.get_active_scene() if hasattr(world, 'get_active_scene') else None

        ac = getattr(scene, 'active_camera', None) if scene else None

        if ac is not None:

            if 'active_cam' not in _PB_ORIG_FOV:

                curr = getattr(ac, 'fov', 55.0)

                _PB_ORIG_FOV['active_cam'] = curr if (curr >= 40.0 and curr <= 85.0) else 55.0



            if ipad_on:

                curr = getattr(ac, 'fov', 55.0)

                if state_changed or (curr >= 45.0 and abs(curr - ipad_deg) > 1.0):

                    ac.fov = ipad_deg

            else:

                if state_changed:

                    ac.fov = _PB_ORIG_FOV.get('active_cam', 55.0)

    except Exception:

        pass



    try:

        import BigWorld

        cam = BigWorld.camera() if hasattr(BigWorld, 'camera') else None

        if cam is not None and hasattr(cam, 'fov'):

            if 'bw_cam' not in _PB_ORIG_FOV:

                curr = getattr(cam, 'fov', 55.0)

                _PB_ORIG_FOV['bw_cam'] = curr

            if ipad_on:

                curr = getattr(cam, 'fov', 55.0)

                if curr < 3.5:

                    import math

                    rad = math.radians(ipad_deg)

                    if state_changed or abs(curr - rad) > 0.05:

                        cam.fov = rad

                else:

                    if state_changed or abs(curr - ipad_deg) > 1.0:

                        cam.fov = ipad_deg

            else:

                if state_changed:

                    cam.fov = _PB_ORIG_FOV.get('bw_cam', 55.0)

    except Exception:

        pass



    _PB_LAST_IPAD_STATE['on'] = ipad_on

    _PB_LAST_IPAD_STATE['fov'] = ipad_deg



_PB_MW_STATE = {'grass': None, 'fog': None, 'wall': None, 'cam': None, 'ug_base_y': None, 'speed_lx': None, 'speed_lz': None, 'wh_lx': None, 'wh_lz': None}



def _pb_movement_world(me, c):

    if not c or len(c) < 39 or me is None:

        return

    sp_on = c[29] >= 0.5

    sp_val = float(c[30]) if c[30] >= 1.0 else 2.0

    wh_on = c[31] >= 0.5

    nf_on = c[32] >= 0.5

    fly_on = c[33] >= 0.5

    ug_on = c[34] >= 0.5

    ng_on = c[35] >= 0.5

    cam_on = c[37] >= 0.5

    fog_on = c[38] >= 0.5



    if ng_on:

        try:

            import world

            sc = world.get_active_scene() if hasattr(world, 'get_active_scene') else None

            if sc is not None:

                if hasattr(sc, 'vegetation_enable'): sc.vegetation_enable = False

                if hasattr(sc, 'set_vegetation_visible_range'): sc.set_vegetation_visible_range(0.0)

                if hasattr(sc, 'set_EnableDetail'): sc.set_EnableDetail(False)

                for obj in (sc, getattr(sc, 'get_landscape', lambda: None)(), getattr(sc, 'landscape', None), getattr(sc, 'get_terrain', lambda: None)(), getattr(sc, 'terrain', None)):

                    if obj is not None:

                        if hasattr(obj, 'set_meadow_view_range'): obj.set_meadow_view_range(0.0, 0.0, 0.0, 0.0)

                        if hasattr(obj, 'set_vegetation_visible_range'): obj.set_vegetation_visible_range(0.0)

                        if hasattr(obj, 'vegetation_enable'): obj.vegetation_enable = False

                        if hasattr(obj, 'set_EnableDetail'): obj.set_EnableDetail(False)

        except Exception:

            pass

    elif _PB_MW_STATE.get('grass') is True:

        try:

            import world

            sc = world.get_active_scene() if hasattr(world, 'get_active_scene') else None

            if sc is not None:

                if hasattr(sc, 'vegetation_enable'): sc.vegetation_enable = True

                if hasattr(sc, 'set_vegetation_visible_range'): sc.set_vegetation_visible_range(150.0)

                if hasattr(sc, 'set_EnableDetail'): sc.set_EnableDetail(True)

                for obj in (sc, getattr(sc, 'get_landscape', lambda: None)(), getattr(sc, 'landscape', None), getattr(sc, 'get_terrain', lambda: None)(), getattr(sc, 'terrain', None)):

                    if obj is not None:

                        if hasattr(obj, 'set_meadow_view_range'): obj.set_meadow_view_range(300.0, 150.0, 50.0, 50.0)

                        if hasattr(obj, 'set_vegetation_visible_range'): obj.set_vegetation_visible_range(150.0)

                        if hasattr(obj, 'vegetation_enable'): obj.vegetation_enable = True

                        if hasattr(obj, 'set_EnableDetail'): obj.set_EnableDetail(True)

        except Exception:

            pass

    _PB_MW_STATE['grass'] = ng_on



    if _PB_MW_STATE['fog'] != fog_on:

        _PB_MW_STATE['fog'] = fog_on

        try:

            import world

            sc = world.get_active_scene() if hasattr(world, 'get_active_scene') else None

            if sc is not None:

                if hasattr(sc, 'enable_fog'):

                    sc.enable_fog = not fog_on

                if hasattr(sc, 'set_fog'):

                    if fog_on:

                        try: sc.set_fog(0, 0, 0, 50000.0, 60000.0, 0.0)

                        except Exception:

                            try: sc.set_fog(False)

                            except Exception: pass

            import BigWorld

            if hasattr(BigWorld, 'enableFog'):

                try: BigWorld.enableFog(not fog_on)

                except Exception: pass

        except Exception:

            pass



    if cam_on:

        try:

            import world

            sc = world.get_active_scene() if hasattr(world, 'get_active_scene') else None

            ac = getattr(sc, 'active_camera', None) if sc else None

            if ac is not None and hasattr(ac, 'fov'):

                if abs(getattr(ac, 'fov', 55.0) - 95.0) > 1.0:

                    ac.fov = 95.0

            import BigWorld

            cam = BigWorld.camera() if hasattr(BigWorld, 'camera') else None

            if cam is not None and hasattr(cam, 'fov'):

                if getattr(cam, 'fov', 55.0) > 3.5:

                    if abs(getattr(cam, 'fov', 55.0) - 95.0) > 1.0:

                        cam.fov = 95.0

        except Exception:

            pass



    def _pb_mk_vec(tmpl, vx, vy, vz):

        try:

            import Math

            return Math.Vector3(float(vx), float(vy), float(vz))

        except Exception:

            pass

        try:

            import math3d

            return math3d.vector(float(vx), float(vy), float(vz))

        except Exception:

            pass

        try:

            return type(tmpl)(float(vx), float(vy), float(vz))

        except Exception:

            return None



    def _pb_apply_pos(vx, vy, vz, tmpl):

        vec = _pb_mk_vec(tmpl, vx, vy, vz)

        if vec is None:

            return False

        try:

            me.position = vec

            np = getattr(me, 'position', None)

            if np is not None and (abs(np.x - vx) + abs(np.z - vz)) < 0.35:

                return True

        except Exception:

            pass

        for target in _pb_logic_objs(me):

            for mname in ('teleport', 'setPosition', 'SetPosition', 'setWorldPosition'):

                fn = getattr(target, mname, None)

                if callable(fn):

                    for args in ((vec,), (None, vec), (vx, vy, vz)):

                        try:

                            fn(*args)

                            return True

                        except Exception:

                            pass

            for aname in ('position', 'worldPosition'):

                if target is not me and hasattr(target, aname):

                    try:

                        setattr(target, aname, vec)

                        return True

                    except Exception:

                        pass

        return False



    def _pb_install_charctrl_hooks():

        # Hook CharacterController.setWalkDirection (verified in client @ 0x100db4294) & DTSSpeedManager

        for obj in _pb_logic_objs(me):

            cls = type(obj)

            if hasattr(obj, 'setWalkDirection') and not getattr(cls, '_rx_wd_hooked', False):

                orig_wd = getattr(cls, 'setWalkDirection', None)

                if callable(orig_wd):

                    def make_wd(fn):

                        def wrapped(self, d, *a, **kw):

                            m = _PB_MW_STATE.get('sp_mult', 1.0)

                            if _PB_MW_STATE.get('sp_on') and m > 1.05 and d is not None:

                                try:

                                    nv = _pb_mk_vec(d, d.x * m, d.y, d.z * m)

                                    if nv is not None:

                                        return fn(self, nv, *a, **kw)

                                except Exception:

                                    pass

                            return fn(self, d, *a, **kw)

                        return wrapped

                    try:

                        setattr(cls, 'setWalkDirection', make_wd(orig_wd))

                        cls._rx_wd_hooked = True

                    except Exception:

                        pass

            if hasattr(obj, 'moveByDir') and not getattr(cls, '_rx_mbd_hooked', False):

                orig_mbd = getattr(cls, 'moveByDir', None)

                if callable(orig_mbd):

                    def make_mbd(fn):

                        def wrapped(self, *a, **kw):

                            m = _PB_MW_STATE.get('sp_mult', 1.0)

                            if _PB_MW_STATE.get('sp_on') and m > 1.05:

                                for attr in ('maxSpeed', 'moveSpeed', 'speed', 'topSpeed', 'speedRatio', 'speedMultiplier', '_maxSpeed', '_speed'):

                                    if hasattr(self, attr):

                                        try:

                                            val = getattr(self, attr)

                                            if isinstance(val, (int, float)) and not isinstance(val, bool) and val > 0.1:

                                                k = ('sp', id(self), attr)

                                                if k not in _PB_MW_STATE:

                                                    _PB_MW_STATE[k] = (self, attr, val)

                                                setattr(self, attr, _PB_MW_STATE[k][2] * m)

                                        except Exception:

                                            pass

                            return fn(self, *a, **kw)

                        return wrapped

                    try:

                        setattr(cls, 'moveByDir', make_mbd(orig_mbd))

                        cls._rx_mbd_hooked = True

                    except Exception:

                        pass



    _PB_MW_STATE['sp_on'] = bool(sp_on and sp_val > 1.05)

    _PB_MW_STATE['sp_mult'] = float(sp_val) if (sp_on and sp_val > 1.05) else 1.0

    if _PB_MW_STATE['sp_on']:

        try: _pb_install_charctrl_hooks()

        except Exception: pass



    if (sp_on and sp_val > 1.05) or wh_on:

        try:

            import math

            mult = float(sp_val) if sp_on else 1.0

            base = 6.0

            for b_attr in ('moveSpeed', 'basicMaxSpeed', 'maxSpeed', 'move_speed'):

                bv = getattr(me, b_attr, None)

                if isinstance(bv, (int, float)) and not isinstance(bv, bool) and bv > 0.5:

                    base = float(bv)

                    break



            if sp_on and sp_val > 1.05:

                p_objs = _pb_logic_objs(me)

                for obj in p_objs:

                    for attr in ('moveSpeedMultiplier', 'move_speed_multiplier', 'speedMultiplier', 'speed_multiplier',

                                 'speedRatio', 'speed_ratio', 'speedExtFactor', 'topSpeedRatio', 'initSpeedFactor', 'maxSpeedLimitFactor'):

                        if hasattr(obj, attr):

                            try:

                                ov = getattr(obj, attr)

                                if isinstance(ov, (int, float)) and not isinstance(ov, bool):

                                    key = ('sp', id(obj), attr)

                                    if key not in _PB_MW_STATE:

                                        _PB_MW_STATE[key] = (obj, attr, ov)

                                    setattr(obj, attr, _PB_MW_STATE[key][2] * mult if abs(_PB_MW_STATE[key][2]) > 0.05 else mult)

                            except Exception:

                                pass

                    for attr in ('moveSpeed', 'move_speed', 'basicMaxSpeed', 'maxSpeed', 'runSpeed', 'run_speed',

                                 'sprintSpeed', 'sprint_speed', 'walkSpeed', 'curMoveSpeed', 'topSpeedClient',

                                 'stateSpeed', 'speed', 'boostSpeedBuff', 'speedScale', '_maxSpeed', '_speed', '_moveSpeed'):

                        if hasattr(obj, attr):

                            try:

                                ov = getattr(obj, attr)

                                if isinstance(ov, (int, float)) and not isinstance(ov, bool) and ov > 0.1:

                                    key = ('sp', id(obj), attr)

                                    if key not in _PB_MW_STATE:

                                        _PB_MW_STATE[key] = (obj, attr, ov)

                                    setattr(obj, attr, _PB_MW_STATE[key][2] * mult)

                            except Exception:

                                pass

                    for m_name in ('setSpeed', 'set_speed', 'setRunSpeed', 'set_run_speed', 'setMoveSpeed',

                                   'set_move_speed', 'setSpeedRatio', 'set_speed_ratio', 'setMaxSpeed'):

                        if hasattr(obj, m_name):

                            try:

                                getattr(obj, m_name)(base * mult)

                            except Exception:

                                try: getattr(obj, m_name)(mult)

                                except Exception: pass



                for v_obj in (getattr(me, 'vehicle', None), getattr(me, 'curr_vehicle', None), getattr(me, 'in_vehicle', None)):

                    if v_obj is not None:

                        for v_attr in ('speedMultiplier', 'maxSpeed', 'max_speed', 'enginePower', 'power'):

                            if hasattr(v_obj, v_attr):

                                try:

                                    cur_v = getattr(v_obj, v_attr)

                                    if isinstance(cur_v, (int, float)) and not isinstance(cur_v, bool):

                                        key = ('sp', id(v_obj), v_attr)

                                        if key not in _PB_MW_STATE:

                                            _PB_MW_STATE[key] = (v_obj, v_attr, cur_v)

                                        orig_v = _PB_MW_STATE[key][2]

                                        setattr(v_obj, v_attr, mult if 'multiplier' in v_attr.lower() else orig_v * mult)

                                except Exception:

                                    pass



            moving = False

            for m_attr in ('isMoving', 'is_moving', 'is_run', 'is_running', 'is_walking', 'is_walk', 'isRun', 'isWalk', 'is_sprinting'):

                if hasattr(me, m_attr):

                    val = getattr(me, m_attr)

                    if callable(val):

                        try: val = val()

                        except Exception: val = False

                    if bool(val):

                        moving = True

                        break



            if not moving:

                for st_attr in ('move_state', 'moveState', 'action_state', 'actionState'):

                    if hasattr(me, st_attr):

                        val = getattr(me, st_attr)

                        if isinstance(val, int) and val > 0:

                            moving = True

                            break



            vel = getattr(me, 'curSpeed', None) or getattr(me, 'velocity', None) or getattr(getattr(me, 'physics', None), 'velocity', None)

            vx = getattr(vel, 'x', 0.0) if vel is not None and hasattr(vel, 'x') else 0.0

            vz = getattr(vel, 'z', 0.0) if vel is not None and hasattr(vel, 'z') else 0.0

            v_len = math.hypot(vx, vz)

            if v_len > 0.05:

                moving = True



            curr_pos = getattr(me, 'position', None)

            delta_x = 0.0

            delta_z = 0.0

            delta_dist = 0.0

            if curr_pos is not None and hasattr(curr_pos, 'x') and hasattr(curr_pos, 'z'):

                if _PB_MW_STATE.get('speed_lx') is not None and _PB_MW_STATE.get('speed_lz') is not None:

                    delta_x = curr_pos.x - _PB_MW_STATE['speed_lx']

                    delta_z = curr_pos.z - _PB_MW_STATE['speed_lz']

                    delta_dist = math.hypot(delta_x, delta_z)

                    if 0.002 < delta_dist < 4.0:

                        moving = True



            if moving and curr_pos is not None and hasattr(curr_pos, 'x'):

                dir_x = 0.0

                dir_z = 0.0

                has_dir = False



                if delta_dist > 0.002:

                    dir_x = delta_x / delta_dist

                    dir_z = delta_z / delta_dist

                    has_dir = True

                elif v_len > 0.05:

                    dir_x = vx / v_len

                    dir_z = vz / v_len

                    has_dir = True

                elif hasattr(me, 'yaw'):

                    try:

                        yaw = float(me.yaw)

                        dir_x = math.sin(yaw)

                        dir_z = math.cos(yaw)

                        has_dir = True

                    except Exception:

                        pass



                if not has_dir and hasattr(me, 'getViewDirection'):

                    try:

                        vd = me.getViewDirection()

                        if vd is not None and hasattr(vd, 'x') and hasattr(vd, 'z'):

                            vd_len = math.hypot(vd.x, vd.z)

                            if vd_len > 0.001:

                                dir_x = vd.x / vd_len

                                dir_z = vd.z / vd_len

                                has_dir = True

                    except Exception:

                        pass



                if has_dir:

                    step = 0.0

                    if sp_on and sp_val > 1.05:

                        eff_mult = min(mult, 25.0)

                        if 0.002 < delta_dist < 1.2:

                            step = delta_dist * (eff_mult - 1.0)

                        elif delta_dist <= 0.002:

                            step = (eff_mult - 1.0) * (base * 0.020 * 0.75)

                        if wh_on and delta_dist <= 0.002:

                            step = max(step, 0.35)

                        step = min(step, 2.4)

                    elif wh_on:

                        if delta_dist <= 0.003:

                            step = 0.35



                    if step > 0.001:

                        _pb_apply_pos(curr_pos.x + dir_x * step, curr_pos.y, curr_pos.z + dir_z * step, curr_pos)



            if curr_pos is not None and hasattr(curr_pos, 'x'):

                _PB_MW_STATE['speed_lx'] = getattr(me.position, 'x', curr_pos.x)

                _PB_MW_STATE['speed_lz'] = getattr(me.position, 'z', curr_pos.z)

        except Exception:

            pass

    else:

        _PB_MW_STATE['speed_lx'] = None

        _PB_MW_STATE['speed_lz'] = None

        for key in list(_PB_MW_STATE.keys()):

            if isinstance(key, tuple) and len(key) == 3 and key[0] == 'sp':

                obj, attr, orig_val = _PB_MW_STATE.pop(key)

                try:

                    setattr(obj, attr, orig_val)

                except Exception:

                    pass

        for attr in ('moveSpeedMultiplier', 'move_speed_multiplier', 'speedMultiplier', 'speed_multiplier', 'speedRatio', 'speed_ratio', 'speedExtFactor', 'topSpeedRatio'):

            if hasattr(me, attr):

                try:

                    setattr(me, attr, 1.0)

                except Exception:

                    pass

    if _PB_MW_STATE['wall'] != wh_on:

        _PB_MW_STATE['wall'] = wh_on

        try:

            cc = getattr(me, 'camCtrlComp', None)

            if cc is not None and hasattr(cc, 'collisions_enabled'):

                cc.collisions_enabled = not wh_on

            ph = getattr(me, 'physics', None)

            if ph is not None:

                for attr in ('collideWithScene', 'collideWithWorld', 'userCollide', 'sceneCollide'):

                    if hasattr(ph, attr):

                        try: setattr(ph, attr, not wh_on)

                        except Exception: pass

            for c_name in ('colliderComp', 'collisionComp', 'sceneCollider'):

                comp = getattr(me, c_name, None)

                if comp is not None:

                    for attr in ('collideWithScene', 'collideWithWorld', 'collisions_enabled', 'enabled'):

                        if hasattr(comp, attr):

                            try: setattr(comp, attr, not wh_on)

                            except Exception: pass

        except Exception:

            pass

    if wh_on:

        try:

            import BigWorld

            ents = BigWorld.entities

            for e in list(ents.values()):

                if e is me or not _pb_combat_entity(e):

                    continue

                m = getattr(e, 'model', None)

                if m is not None:

                    if hasattr(m, 'enable_smooth_outline_depth_test'):

                        m.enable_smooth_outline_depth_test(False)

                    if hasattr(m, 'setDepthTest'):

                        m.setDepthTest(False)

        except Exception:

            pass



    if nf_on:

        try:

            for attr in ('fallDamage', 'fall_damage', 'isFalling', 'is_falling'):

                if hasattr(me, attr):

                    setattr(me, attr, 0 if 'damage' in attr.lower() else False)

            ph = getattr(me, 'physics', None)

            if ph is not None:

                for attr in ('fall_velocity', 'fall_speed', 'velocity_y'):

                    if hasattr(ph, attr): setattr(ph, attr, 0.0)

        except Exception:

            pass



    if fly_on:

        try:

            import math3d

            ph = getattr(me, 'physics', None)

            if ph is not None:

                for attr in ('fall_velocity', 'fall_speed', 'velocity_y', 'gravity', 'gravity_scale'):

                    if hasattr(ph, attr):

                        try: setattr(ph, attr, 0.0 if 'gravity' not in attr.lower() else 0.05)

                        except Exception: pass

            for act in (me, getattr(me, 'actor', None), getattr(me, 'character', None)):

                if act is not None:

                    for attr in ('jumpSpeed', 'jump_speed', 'jumpHeight', 'jump_height', 'jumpImpulse', 'jump_impulse'):

                        if hasattr(act, attr):

                            try: setattr(act, attr, 20.5)

                            except Exception: pass

                    for attr in ('fallDamage', 'fall_damage', 'isFalling', 'is_falling'):

                        if hasattr(act, attr):

                            try: setattr(act, attr, 0 if 'damage' in attr.lower() else False)

                            except Exception: pass



            fly_v = float(c[40]) if len(c) > 40 else 0.0

            ascend = 0.0

            if fly_v > 0.1:

                ascend = 0.42

            elif fly_v < -0.1:

                ascend = -0.42

            else:

                vd = me.getViewDirection() if hasattr(me, 'getViewDirection') else None

                if vd is not None and hasattr(vd, 'y'):

                    if vd.y > 0.15:

                        ascend = (vd.y - 0.10) * 0.45

                    elif vd.y < -0.20:

                        ascend = (vd.y + 0.10) * 0.40



            if abs(ascend) > 0.01:

                curr_p = me.position

                new_y = max(1.0, curr_p.y + ascend)

                try:

                    me.position = math3d.vector(curr_p.x, new_y, curr_p.z)

                except Exception:

                    try: me.position = type(curr_p)(curr_p.x, new_y, curr_p.z)

                    except Exception: pass

        except Exception:

            pass



    sj_on = len(c) > 41 and c[41] >= 0.5

    zg_on = len(c) > 42 and c[42] >= 0.5

    if _PB_MW_STATE.get('sj') != sj_on:

        _PB_MW_STATE['sj'] = sj_on

        try:

            for act in (me, getattr(me, 'actor', None), getattr(me, 'character', None)):

                if act is None:

                    continue

                for attr in ('jumpSpeed', 'jump_speed', 'jumpHeight', 'jump_height', 'jumpImpulse', 'jump_impulse'):

                    if hasattr(act, attr):

                        key = ('sj', id(act), attr)

                        if sj_on:

                            if key not in _PB_MW_STATE:

                                try: _PB_MW_STATE[key] = getattr(act, attr)

                                except Exception: pass

                            try: setattr(act, attr, 16.0)

                            except Exception: pass

                        elif key in _PB_MW_STATE:

                            try: setattr(act, attr, _PB_MW_STATE.pop(key))

                            except Exception: pass

        except Exception:

            pass

    if _PB_MW_STATE.get('zg') != zg_on:

        _PB_MW_STATE['zg'] = zg_on

        try:

            ph = getattr(me, 'physics', None)

            if ph is not None:

                for attr in ('gravity', 'gravity_scale', 'gravityScale'):

                    if hasattr(ph, attr):

                        key = ('zg', attr)

                        if zg_on:

                            if key not in _PB_MW_STATE:

                                try: _PB_MW_STATE[key] = getattr(ph, attr)

                                except Exception: pass

                            try: setattr(ph, attr, 0.15)

                            except Exception: pass

                        elif key in _PB_MW_STATE:

                            try: setattr(ph, attr, _PB_MW_STATE.pop(key))

                            except Exception: pass

        except Exception:

            pass



    if ug_on:

        try:

            import math3d

            if _PB_MW_STATE['ug_base_y'] is None:

                _PB_MW_STATE['ug_base_y'] = me.position.y

                me.position = math3d.vector(me.position.x, me.position.y - 3.2, me.position.z)

        except Exception:

            pass

    else:

        if _PB_MW_STATE['ug_base_y'] is not None:

            try:

                import math3d

                me.position = math3d.vector(me.position.x, me.position.y + 3.2, me.position.z)

            except Exception:

                pass

            _PB_MW_STATE['ug_base_y'] = None



_PB_AR_STATE = {'state': 'idle', 'key': None, 'reload_start': 0.0, 'switch_until': 0.0, 'ws_hooked': False,

                'ws_reloading': False, 'ws_entered': False, 'ar_on': False, 'unlim_on': False,

                'gate_open': False, 'triggering': False, 'valid_gun': False, 'diag_keys': set(),
                'reserve_highwater': {}}

_PB_AMMO_ATTRS = ('curBullet', 'curBullets', '_curBullet', '_cur_bullet', 'bulletCount', 'bulletNum',

                  '_bulletNum', '_bulletCount', 'bullets', 'curAmmo', 'ammo', 'ammoCount', 'curMagazineBullets',

                  'leftBullet', 'remainBullet', 'weaponBullets', '_bullet', '_ammo', '_curAmmo',

                  'leftBullets', 'remainBullets', 'curBulletsCnt', 'clipBullet', 'magBullet')

_PB_MAX_ATTRS = ('maxBullet', 'maxBullets', '_maxBullet', 'clipSize', 'maxClip', 'magazineSize', 'magSize',

                 'maxAmmo', 'capacity', 'bulletCapacity', 'maxBulletNum', 'clipCapacity', 'maxMagazineBullets',

                 'clip_capacity', 'mag_capacity', 'magCapacity', 'magazineCapacity', 'maxBulletsCnt')

_PB_GUN_SLOTS = (0, 1, 2, 6, 8, 9)



def _pb_is_mapping(obj):

    if isinstance(obj, dict):

        return True

    try:

        return hasattr(obj, 'keys') and hasattr(obj, '__getitem__')

    except Exception:

        return False



def _pb_ar_read(obj, name):

    try:

        if _pb_is_mapping(obj) and name in obj:

            v = obj[name]

            if isinstance(v, (int, float)) and not isinstance(v, bool):

                return int(v)

    except Exception:

        pass

    try:

        v = getattr(obj, name, None)

        if callable(v):

            v = v()

        if isinstance(v, (int, float)) and not isinstance(v, bool):

            return int(v)

    except Exception:

        pass

    return None



def _pb_ar_write(obj, name, val):

    iv = int(val)

    try:

        if hasattr(obj, name):

            cur = getattr(obj, name, None)

            if not callable(cur):

                setattr(obj, name, iv)

                return True

    except Exception:

        pass

    try:

        for sname in ('set_' + name, 'set' + name[0].upper() + name[1:]):

            sfn = getattr(obj, sname, None)

            if callable(sfn):

                sfn(iv)

                return True

    except Exception:

        pass

    return False



def _pb_ar_install_ws_hooks():
    import sys
    ws = sys.modules.get('weapon.WeaponStates')
    cls = getattr(ws, 'WeaponReload', None) if ws else None
    if cls is None:
        return
    # Keep native callbacks intact. Track each state instance separately so a
    # remote player's reload cannot complete the local weapon's reload.
    for name, entering in (('onEnter', True), ('onLeave', False)):
        original = getattr(cls, name, None)
        if not callable(original) or getattr(original, '_rx_reload_observer', False):
            continue
        def wrap(fn, enter):
            def observer(instance, *args, **kwargs):
                result = fn(instance, *args, **kwargs)
                events = _PB_AR_STATE.setdefault('reload_events', {})
                if enter:
                    events[id(instance)] = instance
                else:
                    events.pop(id(instance), None)
                return result
            observer._rx_reload_observer = True
            return observer
        try:
            setattr(cls, name, wrap(original, entering))
        except Exception:
            pass
    _PB_AR_STATE['ws_hooked'] = all(
        getattr(getattr(cls, n, None), '_rx_reload_observer', False)
        for n in ('onEnter', 'onLeave'))


def _pb_ar_active_slot(me):

    cur_w = getattr(me, 'dtsCurWeapon', None)

    if isinstance(cur_w, int) and not isinstance(cur_w, bool):

        if 0 <= cur_w <= 9:

            return cur_w

    for sattr in ('dtsCurSlot', 'curWeaponSlot', 'curSlot', 'weaponSlot'):

        sv = getattr(me, sattr, None)

        if isinstance(sv, int) and not isinstance(sv, bool) and 0 <= sv <= 9:

            return sv

    cur_rail_id = getattr(me, 'dtsCurRailID', None)

    s2r = getattr(me, 'slot2CurRailID', None)

    if cur_rail_id is not None and s2r is not None:

        try:

            if _pb_is_mapping(s2r):

                for sl in list(s2r.keys()):

                    if s2r[sl] == cur_rail_id and isinstance(sl, int) and 0 <= sl <= 9:

                        return sl

            elif isinstance(s2r, (list, tuple)):

                for sl, rid in enumerate(s2r):

                    if rid == cur_rail_id and 0 <= sl <= 9:

                        return sl

        except Exception:

            pass

    return None



def _pb_ar_slot_gun_id(me, slot):

    if slot not in _PB_GUN_SLOTS:

        return 0

    w = getattr(me, 'dtsWeapon%d' % slot, None)

    if w is None:

        return 0

    wid = _pb_ar_read(w, 'weaponID') or _pb_ar_read(w, 'weaponId') or _pb_ar_read(w, 'itemID') or 0

    return int(wid) if wid else 0



def _pb_ar_probe(me):

    slot = _pb_ar_active_slot(me)

    if slot not in _PB_GUN_SLOTS:

        return None, None, None, None, None, 0, None

    gun_id = _pb_ar_slot_gun_id(me, slot)

    slot_wep = getattr(me, 'dtsWeapon%d' % slot, None)

    objs = _pb_fire_objects(me, active_only=True)



    # _pb_fire_objects can contain both equipped and holstered weapons. Never
    # take its first rail or write every rail's ammo fields.
    candidates = []
    seen_rails = set()
    for obj in [slot_wep] + list(objs):
        if obj is None:
            continue
        rail = getattr(obj, '_curRail', None) or getattr(obj, 'curRail', None)
        if rail is None and (hasattr(obj, 'isMagazineEmpty') or hasattr(obj, 'isAmmoBoxEmpty')):
            rail = obj
        if rail is not None and id(rail) not in seen_rails:
            seen_rails.add(id(rail))
            candidates.append((obj, rail))

    wm = getattr(me, 'weapon_mgr', None)
    if wm is None:
        try: wm = me.GetComponent('WeaponManager')
        except Exception: pass
    holders = [slot_wep]
    if wm is not None:
        holders.extend((getattr(wm, '_weapon', None), getattr(wm, 'curWeapon', None)))
    holders.extend((getattr(me, 'curWeapon', None), getattr(me, 'activeWeapon', None)))

    chosen = None
    for holder in holders:
        if holder is None or isinstance(holder, (int, float, str)):
            continue
        rail = getattr(holder, '_curRail', None) or getattr(holder, 'curRail', None)
        if rail is not None:
            chosen = (holder, rail)
            break
    if chosen is None and len(candidates) == 1:
        chosen = candidates[0]
    if chosen is None and candidates:
        rail_id = getattr(me, 'dtsCurRailID', None)
        matching = [(owner, rail) for owner, rail in candidates
                    if (gun_id > 0 and any(_pb_ar_read(x, n) == gun_id
                        for x in (owner, rail) for n in ('weaponID', 'weaponId', 'itemID')))
                    or (rail_id is not None and any(_pb_ar_read(x, n) == rail_id
                        for x in (owner, rail) for n in ('railID', 'railId', 'weaponID')))]
        if len(matching) == 1:
            chosen = matching[0]
    if chosen is None:
        return None, None, None, None, None, 0, None

    owner, rail = chosen
    rails = [rail]
    rail_ids = {id(rail)}
    wep_objs = [owner] if owner is not rail else []
    cur_mag = None
    for mname in ('_magazine', 'magazine', 'curMagazine', '_curMagazine'):
        cur_mag = getattr(rail, mname, None)
        if callable(cur_mag):
            try: cur_mag = cur_mag()
            except Exception: cur_mag = None
        if cur_mag is not None:
            break



    if gun_id <= 0 and not rails and cur_mag is None:

        return None, None, None, None, None, 0, None



    targets = []

    cur_vals = []

    primary_vals = []

    max_vals = []

    seen_targets = set()



    def add_target(obj, attr, val, idx=None, is_primary=False):

        tk = (id(obj), attr, idx)

        if tk not in seen_targets:

            seen_targets.add(tk)

            targets.append((obj, attr, idx))

            cur_vals.append(val)

            if is_primary:

                primary_vals.append(val)



    if cur_mag is not None:

        bc = getattr(cur_mag, 'bullet_count', None)

        if isinstance(bc, (int, float)) and not isinstance(bc, bool) and 0 <= int(bc) <= 400:

            add_target(cur_mag, 'bullet_count', int(bc), is_primary=True)

        mcap = getattr(cur_mag, 'magazine_capacity', None)

        if isinstance(mcap, (int, float)) and not isinstance(mcap, bool) and 1 <= int(mcap) <= 400:

            max_vals.append(int(mcap))



    for obj in rails + wep_objs:

        is_rail = id(obj) in rail_ids

        for attr in _PB_AMMO_ATTRS:

            val = _pb_ar_read(obj, attr)

            if val is not None and 0 <= val <= 400:

                add_target(obj, attr, val, is_primary=is_rail)

        for attr in _PB_MAX_ATTRS:

            mv = _pb_ar_read(obj, attr)

            if mv is not None and 1 <= mv <= 400:

                max_vals.append(mv)

        if is_rail:

            try:

                for dk in dir(obj):

                    if dk.startswith('__') or dk.startswith('_rx_') or dk in _PB_AMMO_ATTRS or dk in _PB_MAX_ATTRS:

                        continue

                    kl = dk.lower()

                    if ('bullet' in kl or 'ammo' in kl) and not any(

                            bad in kl for bad in ('max', 'cap', 'total', 'bag', 'box', 'reserve', 'time', 'timer',

                                                  'stamp', 'id', 'type', 'cost', 'speed', 'ratio', 'empty', 'full',

                                                  'reload', 'auto', 'hit', 'dmg', 'damage', 'num_limit', 'bucket')):

                        v = getattr(obj, dk, None)

                        if isinstance(v, (int, float)) and not isinstance(v, bool) and 0 <= int(v) <= 400:

                            add_target(obj, dk, int(v), is_primary=True)

            except Exception:

                pass



    mags = getattr(me, 'dtsWeaponMagazineBullets', None)

    if mags is not None:

        try:

            if slot < len(mags):

                mv = mags[slot]

                if isinstance(mv, (int, float)) and not isinstance(mv, bool) and 0 <= int(mv) <= 400:

                    add_target(mags, None, int(mv), slot, is_primary=True)

        except Exception:

            pass

    wb = _pb_ar_read(me, 'weaponBullets')

    if wb is not None and 0 <= wb <= 400:

        add_target(me, 'weaponBullets', wb, is_primary=False)



    if not cur_vals:

        return None, None, None, None, None, 0, None



    use_vals = primary_vals if primary_vals else cur_vals

    cur_ammo = int(cur_mag.bullet_count) if cur_mag is not None and isinstance(getattr(cur_mag, 'bullet_count', None), (int, float)) else min(use_vals)

    attr_max = max(max_vals) if max_vals else 0

    rail_id = getattr(me, 'dtsCurRailID', None)

    wep_key = (slot, gun_id, rail_id, id(rail), id(cur_mag))

    reload_objs = wep_objs + rails

    return wep_key, cur_ammo, attr_max, targets, reload_objs, gun_id, cur_mag



def _pb_ar_is_reloading(me, objs):

    # Only consume observed native states tied to this weapon/player.
    identities = {id(x) for x in [me] + list(objs)}
    for event in list(_PB_AR_STATE.get('reload_events', {}).values()):
        for name in ('weapon', '_weapon', 'owner', '_owner', 'entity', '_entity'):
            try:
                if id(getattr(event, name, None)) in identities:
                    return True
            except Exception:
                pass

    try:

        tid = getattr(me, 'reloadTimerID', 0)

        if isinstance(tid, int) and tid > 0:

            return True

    except Exception:

        pass

    for obj in [me] + list(objs):

        if _pb_flag((obj,), ('isReloading', 'is_reloading', 'reloading', 'isFillBullets', 'inReload')):

            return True

    return False



def _pb_ar_trigger_reload(me, objs):

    _PB_AR_STATE['triggering'] = True

    try:

        # The shipped client names WeaponOperate.tryReload as its reload entry.

        for obj in list(objs):

            fn = getattr(obj, 'tryReload', None)

            if callable(fn):

                try:

                    if fn() is not False:
                        return True

                except Exception:

                    pass

        import sys

        cc_mod = sys.modules.get('ClientConsts') or sys.modules.get('common.ClientConsts')

        pwe = getattr(cc_mod, 'PWEventEnum', None) if cc_mod else None

        trig_ev = getattr(pwe, 'TRIGGER_RELOAD', None) if pwe else None

        if trig_ev is not None:

            for obj in list(objs):

                if obj is me:

                    continue

                for mname in ('onTrigger', 'trigger', 'sendTrigger', 'handleMsg', 'SendMessage'):

                    fn = getattr(obj, mname, None)

                    if callable(fn):

                        try:

                            if fn(trig_ev) is not False:
                                return True

                        except Exception:

                            pass

        names = ('reload', 'onReload', 'startReload', 'reqReload',

                 'beginReload', 'onWeaponReload')

        for obj in list(objs):

            if obj is me:

                continue

            for name in names:

                try:

                    fn = getattr(obj, name, None)

                    if fn is None or not callable(fn):

                        continue

                    for args in ((), (True,)):

                        try:

                            if fn(*args) is not False:
                                return True

                        except Exception:

                            pass

                except Exception:

                    pass

    finally:

        _PB_AR_STATE['triggering'] = False

    return False



def _pb_ammo_method_report(magazine, player=None):
    # Read implementation metadata only. Never invoke a refill method while
    # discovering it: it may consume inventory or bypass an animation.
    import binascii
    lines = []
    methods = [(magazine, name, name) for name in ('fillUpMagazineAndAmmoBox', 'fillUpMagazine',
                 'refreshPackageBulletCount', 'getCountOfBulletToReload',
                 'addBulletToMagazine', 'addCurrentBullet', 'syncBullet',
                 '_bulletInfinite', 'decBulletFromMagazine', 'recycleBullet',
                 'recycleOverFlowBullet', 'refreshCapacity')]
    if player is not None:
        methods.extend((player, name, 'PLAYER.' + name) for name in
                       ('getDtsItemCnt', 'getDtsItem', 'useProp', 'getGunBulletData', 'getDtsPackageLeftCapacity'))
        package = getattr(player, 'dtsItemPackage', None)
        if package is not None:
            methods.extend((package, name, 'PACKAGE.' + name) for name in
                           ('getItemCnt', '_getItemById', 'updateItemNumber', 'onAddItem', 'canAddItem'))
    bag = getattr(magazine, '_bag', None)
    if bag is not None:
        methods.extend((bag, name, 'BAG.' + name) for name in
                       ('getWeaponIdxByMagazine', 'notifyBulletChange', 'recycleBullet', '_notifyUIChange'))
    for owner, name, label in methods:
        try:
            method = getattr(owner, name, None)
            function = getattr(method, '__func__', None) or getattr(method, 'im_func', None) or method
            code = getattr(function, '__code__', None) or getattr(function, 'func_code', None)
            if code is None:
                lines.append('METHOD %s: native or unavailable' % label)
                continue
            lines.append('METHOD %s args=%r defaults=%r names=%r constants=%r code=%s' % (
                label, code.co_varnames[:code.co_argcount],
                getattr(function, '__defaults__', getattr(function, 'func_defaults', None)),
                code.co_names, code.co_consts,
                binascii.hexlify(code.co_code).decode('ascii')))
        except Exception as error:
            lines.append('METHOD %s: %s' % (label, type(error).__name__))
    return lines


def _pb_ar_restore_local_ammo():
    record = _PB_AR_STATE.get('local_ammo')
    if record is None:
        return True
    magazine = record['magazine']
    restored = True
    for name, hook in record['hooks'].items():
        try:
            if vars(magazine).get(name) is hook['applied']:
                if hook['present']:
                    setattr(magazine, name, hook['previous'])
                else:
                    delattr(magazine, name)
        except Exception:
            restored = False
    if restored:
        try:
            # Restore only our virtual reserve, never overwrite a later pickup.
            if magazine.ammo_box_bullet_count == record.get('virtual_reserve'):
                magazine.ammo_box_bullet_count = record['reserve']
        except Exception:
            restored = False
    if restored:
        _PB_AR_STATE.pop('local_ammo', None)
    return restored


def _pb_ar_local_ammo(me, key, magazine):
    record = _PB_AR_STATE.get('local_ammo')
    if record is not None:
        if (record['player'] is me and record['key'] == key[:3] and
                record['magazine'] is magazine and
                all(vars(magazine).get(n) is h['applied'] for n, h in record['hooks'].items())):
            return True
        if not _pb_ar_restore_local_ammo():
            return False
    names = ('decBulletFromMagazine', 'addBulletToMagazine',
             'getCountOfBulletToReload', 'isAmmoBoxEmpty')
    originals = {name: getattr(magazine, name, None) for name in names}
    if not all(callable(fn) for fn in originals.values()):
        return False
    reserve = getattr(magazine, 'ammo_box_bullet_count', None)
    capacity = getattr(magazine, 'magazine_capacity', None)
    if (isinstance(reserve, bool) or not isinstance(reserve, (int, float)) or reserve < 0 or
            isinstance(capacity, bool) or not isinstance(capacity, (int, float)) or not 1 <= capacity <= 400):
        return False
    record = dict(player=me, key=key[:3], magazine=magazine, hooks={}, reserve=reserve)

    def active(this):
        try:
            world = globals().get('BigWorld')
            if world is not None and world.player() is not me:
                return False
            if (_PB_AR_STATE.get('local_ammo') is not record or
                    not _PB_AR_STATE.get('unlim_on') or this is not magazine):
                return False
            probe = _pb_ar_probe(me)
            return (probe and probe[0] is not None and probe[0][:3] == record['key'] and
                    probe[6] is magazine and
                    all(vars(magazine).get(n) is h['applied'] for n, h in record['hooks'].items()))
        except Exception:
            return False

    def publish():
        # Keep the selected slot HUD consistent, without syncing invented
        # inventory to the server or touching unrelated rail bullet fields.
        try:
            me.dtsWeaponMagazineBullets[record['key'][0]] = magazine.bullet_count
        except Exception:
            pass
        try:
            magazine._bag._notifyUIChange()
        except Exception:
            pass

    def decrement(this, *args, **kwargs):
        if not active(this):
            return originals['decBulletFromMagazine'](*args, **kwargs)
        count = this.bullet_count
        if not isinstance(count, (int, float)) or isinstance(count, bool) or count < 0:
            return originals['decBulletFromMagazine'](*args, **kwargs)
        this.bullet_count = max(0, int(count) - 1)
        publish()
        # Same return contract as the working dylib's infinite branch; only
        # the local counter depletes, not real inventory.
        return 0

    def transfer_count(this, *args, **kwargs):
        if not active(this):
            return originals['getCountOfBulletToReload'](*args, **kwargs)
        return max(0, int(this.magazine_capacity) - int(this.bullet_count))

    def transfer(this, count=None):
        if not active(this):
            return originals['addBulletToMagazine'](count)
        missing = max(0, int(this.magazine_capacity) - int(this.bullet_count))
        amount = missing if count is None else min(missing, max(0, int(count)))
        # Called by the original reload animation/state, not by a polling
        # timeout. Honor native per-shell transfers and interrupted reloads.
        this.bullet_count += amount
        publish()
        return this.bullet_count

    def reserve_empty(this, *args, **kwargs):
        if not active(this):
            return originals['isAmmoBoxEmpty'](*args, **kwargs)
        return False

    _PB_AR_STATE['local_ammo'] = record
    try:
        for name, function in zip(names, (decrement, transfer, transfer_count, reserve_empty)):
            namespace = vars(magazine)
            applied = function.__get__(magazine, type(magazine))
            record['hooks'][name] = dict(present=name in namespace,
                                         previous=namespace.get(name), applied=applied)
            setattr(magazine, name, applied)
            if vars(magazine).get(name) is not applied:
                raise ValueError('Magazine method binding rejected')
        record['virtual_reserve'] = max(int(reserve), int(capacity) * 5)
        magazine.ammo_box_bullet_count = record['virtual_reserve']
        return True
    except Exception:
        _pb_ar_restore_local_ammo()
        return False


def _pb_auto_reload(me, c):
    import time
    ar_on = bool(c and len(c) > 43 and c[43] >= 0.5)
    unlim_on = bool(c and len(c) > 44 and c[44] >= 0.5)
    _PB_AR_STATE['ar_on'] = ar_on
    _PB_AR_STATE['unlim_on'] = unlim_on
    if not unlim_on and not _pb_ar_restore_local_ammo():
        _PB_AR_STATE['detail'] = 'Ammo hook restoration pending'
        return
    if not (ar_on or unlim_on):
        _PB_AR_STATE.update(valid_gun=False, state='idle', reload_seen=False,
                            key=None, requested=False, detail='Disabled')
        _PB_AR_STATE.pop('reload_events', None)
        return
    try:
        _pb_ar_install_ws_hooks()
    except Exception:
        pass
    result = _pb_ar_probe(me)
    if not result or result[0] is None:
        _PB_AR_STATE['valid_gun'] = False
        _PB_AR_STATE['detail'] = 'No selected magazine'
        return
    key, ammo, capacity, targets, objects, gun_id, magazine = result
    # Runtime wrappers can change identity each tick. Logical equipped-weapon
    # identity must not rearm an empty magazine's one-shot request latch.
    key = key[:3]
    if unlim_on and (magazine is None or not _pb_ar_local_ammo(me, key, magazine)):
        _PB_AR_STATE['detail'] = 'Native magazine hooks unavailable; unchanged'
        return
    _PB_AR_STATE['valid_gun'] = True
    reserve = getattr(magazine, 'ammo_box_bullet_count', None) if magazine is not None else None
    reloading = _pb_ar_is_reloading(me, objects)
    now = getattr(time, 'monotonic', time.time)()
    if _PB_AR_STATE.get('key') != key:
        _PB_AR_STATE.update(key=key, state='idle', requested=False,
                            reload_seen=False, switch_until=now + 0.5)
    _PB_AR_STATE['detail'] = 'Gun %s | mag %s/%s spare %s | native %d | %s' % (
        gun_id, ammo, capacity, reserve, int(reloading), _PB_AR_STATE['state'])
    if ammo is None:
        return
    if reloading:
        _PB_AR_STATE['reload_seen'] = True
        _PB_AR_STATE['state'] = 'reloading'
        # Do not rearm on a partial shell load while the native reload is active.
        return
    if ammo > 0:
        _PB_AR_STATE.update(state='idle', requested=False, reload_seen=False)
        return
    if _PB_AR_STATE.get('reload_seen'):
        _PB_AR_STATE['requested'] = True
        _PB_AR_STATE['state'] = 'failed'
    if _PB_AR_STATE.get('requested'):
        return
    if now < _PB_AR_STATE.get('switch_until', 0.0):
        return
    # A local reserve counter is not bag inventory. Never fabricate it: the
    # native auto-reload can repeatedly consume/retry against an empty bag.
    if isinstance(reserve, (int, float)) and not isinstance(reserve, bool) and reserve <= 0:
        _PB_AR_STATE['state'] = 'no_reserve'
        _PB_AR_STATE['detail'] += ' | No real reserve; refill unavailable'
        return
    # Latch before calling into game code, including synchronous callbacks.
    _PB_AR_STATE['requested'] = True
    _PB_AR_STATE['state'] = 'requesting'
    if _pb_ar_trigger_reload(me, objects):
        _PB_AR_STATE['state'] = 'reloading'
    else:
        _PB_AR_STATE['state'] = 'failed'


_PB_INC = {'enabled': False, 'owner': None, 'last_slot': None, 'pending': None,
           'since': 0.0, 'detail': 'OFF'}

def _pb_inc_trace_call(me, magazine, record, phase, callback):
    import sys
    try: package = getattr(me, 'dtsItemPackage', None)
    except Exception: package = None
    try: cell = getattr(me, 'cell', None)
    except Exception: cell = None
    record['cell_type'] = type(cell).__name__
    names = {'getDtsItemCnt', 'getItemCnt', '_getItemById', 'fillUpMagazine',
             'fillUpMagazineAndAmmoBox', 'refreshPackageBulletCount',
             'recycleOverFlowBullet', 'syncBullet', 'getWeaponIdxByMagazine',
             'requestRecycleBullet', 'syncDtsWeaponMagazineBullet'}
    events = record.setdefault('events', [])
    def profile(frame, event, argument):
        try:
            if event not in ('call', 'return', 'c_call', 'c_return', 'c_exception'):
                return
            if len(events) >= 32:
                record['event_limit_reached'] = True
                return
            owner = frame.f_locals.get('self')
            parent = frame.f_back
            direct = (event in ('call', 'return') and parent is not None and
                      parent.f_locals.get('self') is magazine and
                      parent.f_code.co_name in ('recycleOverFlowBullet', 'syncBullet'))
            owned = any(owner is item for item in (me, magazine, package, cell, getattr(magazine, '_bag', None)) if item is not None)
            if not owned and not direct:
                return
            caller = frame.f_code.co_name
            method = getattr(argument, '__name__', '') if event.startswith('c_') else caller
            if method not in names and not direct:
                return
            locals_read = {}
            values = list(frame.f_locals.items())[:20]
            if direct and method not in names:
                # Unknown mailbox wrappers expose their call arguments, not
                # internal return-frame state or connection/authentication data.
                argc = frame.f_code.co_argcount
                argnames = list(frame.f_code.co_varnames[:argc])
                if frame.f_code.co_flags & 4: argnames.append(frame.f_code.co_varnames[argc])
                values = [(key, frame.f_locals.get(key)) for key in argnames] if event == 'call' else []
            for key, value in values:
                if any(token in key.lower() for token in ('token', 'secret', 'password', 'authorization', 'cookie')):
                    continue
                if key != 'self' and (value is None or isinstance(value, (bool, int, float, str, unicode))):
                    locals_read[key] = value[:96] if isinstance(value, (str, unicode)) else value
                elif key != 'self' and isinstance(value, (tuple, list)) and len(value) <= 8 and all(
                        item is None or isinstance(item, (bool, int, float)) for item in value):
                    locals_read[key] = list(value)
            row = dict(phase=phase, event=event, method=method, caller=caller, locals=locals_read,
                       magazine=getattr(magazine, 'bullet_count', None), capacity=getattr(magazine, 'magazine_capacity', None))
            row['owner_type'] = type(owner).__name__
            if direct:
                row['called_from'] = parent.f_code.co_name
                row['source'] = frame.f_code.co_filename
            if event == 'return' and (argument is None or isinstance(argument, (bool, int, float, str, unicode))):
                row['result'] = argument[:96] if isinstance(argument, (str, unicode)) else argument
            events.append(row)
            if event == 'call' and caller in ('getDtsItemCnt', 'getItemCnt') and frame.f_code.co_argcount >= 2:
                item_id = frame.f_locals.get(frame.f_code.co_varnames[1])
                ids = record.setdefault('ammo_ids', [])
                if (item_id is None or isinstance(item_id, (int, str, unicode))) and item_id not in ids and len(ids) < 4:
                    ids.append(item_id)
        except Exception:
            pass
    if not callable(getattr(sys, 'getprofile', None)):
        record['trace_limit'] = 'Profiler ownership API unavailable'
        return callback()
    try:
        previous = sys.getprofile()
    except Exception:
        record['trace_limit'] = 'Profiler ownership could not be read'
        return callback()
    if previous is not None or not callable(getattr(sys, 'setprofile', None)):
        record['trace_limit'] = 'Existing profiler retained or profiling unavailable'
        return callback()
    try:
        sys.setprofile(profile)
    except Exception as error:
        record['trace_limit'] = 'Profiling unavailable: ' + type(error).__name__
        return callback()
    try:
        return callback()
    finally:
        if not hasattr(sys, 'getprofile') or sys.getprofile() is profile:
            sys.setprofile(previous)

def _pb_inc_inventory_snapshot(me, record):
    try:
        package = getattr(me, 'dtsItemPackage', None)
    except Exception as error:
        return {'package_type': '<unavailable>', 'items': {}, 'error': type(error).__name__}
    result = {'package_type': type(package).__name__, 'items': {}}
    try:
        magazines = getattr(me, 'dtsWeaponMagazineBullets', ())
        result['client_weapon_magazines'] = [magazines[i] for i in range(min(len(magazines), 10))]
    except Exception:
        result['client_weapon_magazines'] = '<unavailable>'
    def bounded(value, depth=0):
        if value is None or isinstance(value, (bool, int, float)):
            return value
        if isinstance(value, (str, unicode)):
            return value[:96]
        if depth >= 3:
            return '<%s>' % type(value).__name__
        if isinstance(value, (list, tuple)):
            return [bounded(item, depth+1) for item in value[:8]]
        if callable(getattr(value, 'keys', None)):
            return {str(key): bounded(value[key], depth+1) for key in list(value.keys())[:8]}
        return '<%s>' % type(value).__name__
    try:
        mapping = getattr(package, 'itemList', None)
    except Exception as error:
        result['error'] = type(error).__name__
        return result
    if mapping is not None and callable(getattr(mapping, 'get', None)):
        for item_id in record.get('ammo_ids', []):
            try:
                if item_id is not None:
                    result['items'][str(item_id)] = bounded(mapping.get(item_id))
            except Exception as error:
                result['items'][str(item_id)] = '<%s>' % type(error).__name__
    try:
        check = getattr(package, 'canAddItem', None)
        function = getattr(check, '__func__', getattr(check, 'im_func', check))
        code = getattr(function, '__code__', getattr(function, 'func_code', None))
        owner = getattr(check, '__self__', getattr(check, 'im_self', None))
        amount = record.get('requested_gain') or 2 * record.get('before', {}).get('capacity', 0)
        if owner is package and code is not None and code.co_argcount == 3 and amount > 0 and {'getItemCnt', 'getDtsPackageLeftCapacity'}.issubset(set(code.co_names)):
            result['can_add'] = {}
            for item_id in record.get('ammo_ids', []):
                if item_id is not None:
                    result['can_add'][str(item_id)] = bounded(check(item_id, amount))
    except Exception as error:
        result['capacity_check_error'] = type(error).__name__
    return result

def _pb_inc_trace_report():
    import json
    state = _PB_INC
    slots = state.get('slot_results', {})
    summaries = {key: {name: value for name, value in row.items() if name not in
                      ('events', 'inventory_before', 'inventory_after', 'readbacks')}
                 for key, row in slots.items()}
    report = dict(version=1, current_status=state.get('detail'), slot_results=summaries,
                  recent_attempts=state.get('history', []))
    note = ('INCREASE AMMO TRACE\nLocal Python/C function entry events and inventory readback only; '
            'no network packet or server acknowledgement capture.\n')
    text = note + json.dumps(report, sort_keys=True, ensure_ascii=True, indent=1,
                             default=lambda value: '<%s>' % type(value).__name__)
    return text if len(text) <= 48000 else text[:48000] + '\n[trace report truncated at 48000 characters]'

def _pb_mode_inventory_catalog(me):
    # Read loaded implementation metadata only. Discovering a command never
    # authorizes invoking it or inventing its arguments.
    import sys, time, json, binascii, re
    now = getattr(time, 'monotonic', time.time)()
    package = getattr(me, 'dtsItemPackage', None)
    key = (type(me), type(package), getattr(me, 'spaceID', None))
    cache = globals().get('_PB_MODE_CATALOG_CACHE', {})
    if cache.get('key') == key and now - cache.get('at', 0) < 30:
        return cache['text']
    terms = ('item', 'prop', 'ammo', 'bullet', 'package', 'bag', 'inventory', 'pickup', 'drop', 'grant', 'give', 'spawn', 'weapon')
    rows = []; seen = set(); seen_types = set()
    def collect(owner_type, label):
        if id(owner_type) in seen_types or len(seen_types)>=64:
            return
        seen_types.add(id(owner_type))
        for cls in getattr(owner_type, '__mro__', (owner_type,))[:16]:
            try: members = list(vars(cls).items())
            except Exception: continue
            for name, value in members[:2048]:
                function = getattr(value, '__func__', getattr(value, 'im_func', value))
                code = getattr(function, '__code__', getattr(function, 'func_code', None))
                if code is None or id(function) in seen:
                    continue
                seen.add(id(function))
                refs = tuple(code.co_names)
                lower = name.lower()
                if not any(term in lower or any(term in ref.lower() for ref in refs) for term in terms):
                    continue
                mode = any(word in (code.co_filename + str(getattr(function, '__module__', ''))).lower() for word in ('freeparadise', 'rostopia'))
                score = (50 if mode else 0) + sum(3 for term in terms if term in lower)
                score += sum(8 for term in ('add', 'give', 'grant', 'request', 'spawn') if term in lower)
                score += 6 if ('cell' in refs or 'base' in refs) else 0
                score -= 15 if lower.startswith('get') else 0
                rows.append((score, label+'.'+name, function, code))
    collect(type(me), 'PLAYER')
    if package is not None: collect(type(package), 'PACKAGE')
    for name, module in list(sys.modules.items()):
        if not any(word in name.lower() for word in ('freeparadise', 'rostopia')) or module is None:
            continue
        try: values = list(vars(module).items())
        except Exception: continue
        for member, value in values[:2048]:
            if isinstance(value, type): collect(value, name+'.'+member)
    rows.sort(key=lambda row: (-row[0], row[1]))
    methods = []
    for index, (score, label, function, code) in enumerate(rows[:32]):
        item = dict(method=label, source=code.co_filename, args=list(code.co_varnames[:code.co_argcount]),
                    refs=list(code.co_names[:72]), refs_truncated=len(code.co_names)>72, bytecode_size=len(code.co_code))
        if index < 6:
            item['code'] = binascii.hexlify(code.co_code[:1280]).decode('ascii')
            item['code_truncated'] = len(code.co_code)>1280
            constants = []
            for value in code.co_consts[:32]:
                if value is None or isinstance(value, (bool, int, float)):
                    constants.append(value)
                elif isinstance(value, (str, unicode)) and len(value)<=48 and not re.match(r'^[0-9a-fA-F]{24,}$',value) and not any(
                        token in value.lower() for token in ('bearer ', 'password', 'authorization', 'secret', 'token')):
                    constants.append(value)
                else: constants.append('<%s>' % type(value).__name__)
            item['constants'] = constants
        methods.append(item)
    bindings = {}
    try:
        cell = getattr(me, 'cell', None)
        for name in ('requestRecycleBullet', 'syncDtsWeaponMagazineBullet'):
            method = getattr(cell, name, None)
            function = getattr(method, '__func__', getattr(method, 'im_func', method))
            code = getattr(function, '__code__', getattr(function, 'func_code', None))
            if code is None:
                call = getattr(method, '__call__', None)
                function = getattr(call, '__func__', getattr(call, 'im_func', call))
                code = getattr(function, '__code__', getattr(function, 'func_code', None))
            bindings[name] = dict(cell_type=type(cell).__name__, callable_type=type(method).__name__,
                                  callable=callable(method), source=code.co_filename if code else None,
                                  args=list(code.co_varnames[:code.co_argcount]) if code else [],
                                  refs=list(code.co_names[:72]) if code else [],
                                  limitation=None if code else 'Opaque callable: no Python argument frame available')
    except Exception as error:
        bindings['error'] = type(error).__name__
    report = dict(player_class=type(me).__module__+'.'+type(me).__name__, package_class=type(package).__name__, mailbox_bindings=bindings,
                  classes_examined=len(seen_types), class_limit_reached=len(seen_types)>=64,
                  generated_at=now, discovered_methods=len(rows), selected_methods=methods,
                  limitation='Read-only implementation catalog. No discovered command was invoked; no server acceptance established.')
    report['omitted_methods'] = len(rows)-len(methods)
    text = 'MODE INVENTORY CATALOG\n' + json.dumps(report, ensure_ascii=True, sort_keys=True, indent=1)
    while len(text)>28000 and methods:
        methods.pop()
        report['omitted_methods'] = len(rows)-len(methods)
        report['size_limited'] = True
        text = 'MODE INVENTORY CATALOG\n' + json.dumps(report, ensure_ascii=True, sort_keys=True, indent=1)
    globals()['_PB_MODE_CATALOG_CACHE'] = dict(key=key, at=now, text=text)
    return text

def _pb_inc_status(me):
    slot = _pb_ar_active_slot(me)
    weapon = _pb_ar_slot_gun_id(me, slot) if slot is not None else 0
    row = _PB_INC.get('slot_results', {}).get(str(slot), {})
    detail = row.get('result') if row.get('weapon') == weapon else None
    return '%s\nSlot %s | Weapon %s' % (detail or _PB_INC.get('detail', 'OFF'), slot, weapon)

def _pb_increase_ammo(me, c):
    import time
    state = _PB_INC
    if not c or len(c) <= 52 or c[52] < 0.5:
        state.update(enabled=False, owner=None, last_slot=None, last_weapon=None, pending=None, observations=[], detail='OFF')
        return
    slot = _pb_ar_active_slot(me)
    if not state.get('enabled') or state.get('owner') is not me:
        initial = _pb_ar_probe(me) if slot in _PB_GUN_SLOTS else None
        initial_key = initial[0][:3] if initial and initial[0] is not None else None
        state.update(enabled=True, owner=me, last_slot=slot, last_weapon=initial_key, pending=None, observations=[], history=[], slot_results={}, sequence=0,
                     detail='Armed: swap guns or holster and re-equip')
        return
    # Unlimited Ammo owns its magazine transfer methods. Do not refresh or
    # overwrite its virtual reserve; the two toggles remain independent.
    if c[44] >= 0.5 or globals().get('_PB_AR_STATE', {}).get('local_ammo') is not None:
        current = _pb_ar_probe(me) if slot in _PB_GUN_SLOTS else None
        state.update(last_slot=slot, last_weapon=current[0][:3] if current and current[0] is not None else None,
                     pending=None, observations=[], detail='Native fill deferred while Unlimited Ammo is active')
        return
    now = getattr(time, 'monotonic', time.time)()
    remaining = []
    for observation in state.get('observations', []):
        if now < observation['next']:
            remaining.append(observation)
            continue
        try:
            observation['refresh']()
            reserve = getattr(observation['magazine'], 'ammo_box_bullet_count', None)
            record = observation.get('record')
            if record is not None:
                polls = record.setdefault('readbacks', [])
                if len(polls) < 16:
                    polls.append(dict(after_ms=int((now-record['started'])*1000), reserve=reserve,
                                      magazine=getattr(observation['magazine'], 'bullet_count', None)))
                record['inventory_after'] = _pb_inc_inventory_snapshot(me, record)
            if isinstance(reserve, bool) or not isinstance(reserve, (int, float)) or not 0 <= reserve <= 1000000:
                raise ValueError('Invalid refreshed reserve')
            if reserve > observation['before']:
                state['detail'] = 'Applied: bag reserve %d -> %d after native refill' % (observation['before'], reserve)
                if record is not None: record['result'] = state['detail']
                continue
            if now >= observation['until']:
                state['detail'] = 'Requested +%d via native overflow; bag reserve unchanged (%d)' % (observation['gain'], reserve)
                if record is not None: record['result'] = state['detail']
                continue
            observation['next'] = now + 0.1
            remaining.append(observation)
        except Exception:
            state['detail'] = 'Bag readback unavailable after weapon change'
    state['observations'] = remaining
    if slot not in _PB_GUN_SLOTS:
        # A real holster/fist selection must survive until the gun is selected
        # again. Unknown transient slots only cancel an unsettled attempt.
        if slot is not None:
            state.update(last_slot=slot, last_weapon=None)
        state['pending'] = None
        return
    probe = _pb_ar_probe(me)
    if not probe or probe[0] is None or probe[6] is None or probe[0][0] != slot:
        state['detail'] = 'Waiting for selected weapon magazine'
        return
    key, magazine = probe[0][:3], probe[6]
    if slot == state.get('last_slot') and key == state.get('last_weapon'):
        state['pending'] = None
        return
    if state.get('last_slot') is None:
        state.update(last_slot=slot, last_weapon=key, pending=None)
        return
    if state.get('pending') != key:
        state.update(pending=key, since=now, detail='Waiting for weapon swap to settle')
        return
    if now - state['since'] < 0.060:
        return
    # One attempt per actual slot change, including failures. Never refill on
    # every frame, on enable, while holstered, or repeatedly during reload.
    # Replacing a gun in the same slot is also a new selection.
    state.update(last_slot=slot, last_weapon=key, pending=None)
    state['sequence'] = state.get('sequence', 0) + 1
    record = dict(sequence=state['sequence'], slot=key[0], weapon=key[1], rail=key[2],
                  started=now, player_class=type(me).__name__, magazine_class=type(magazine).__name__, events=[])
    history = state.setdefault('history', [])
    history.append(record)
    del history[:-4]
    state.setdefault('slot_results', {})[str(slot)] = record
    try:
        if _pb_ar_is_reloading(me, probe[4]):
            state['detail'] = 'Swap skipped during reload; swap again when ready'
            return
        fill = getattr(magazine, 'fillUpMagazineAndAmmoBox', None)
        refresh = getattr(magazine, 'refreshPackageBulletCount', None)
        if not callable(fill) or not callable(refresh):
            state['detail'] = 'Native magazine/bag refill unavailable on this weapon'
            return
        for method in (fill, refresh):
            owner = getattr(method, '__self__', getattr(method, 'im_self', None))
            function = getattr(method, '__func__', getattr(method, 'im_func', method))
            code = getattr(function, '__code__', getattr(function, 'func_code', None))
            defaults = getattr(function, '__defaults__', getattr(function, 'func_defaults', None)) or ()
            if owner is not magazine or (code is not None and code.co_argcount - len(defaults) > 1):
                state['detail'] = 'Native refill method contract unavailable'
                return
        refresh_function = getattr(refresh, '__func__', getattr(refresh, 'im_func', refresh))
        refresh_code = getattr(refresh_function, '__code__', getattr(refresh_function, 'func_code', None))
        source_names = set(refresh_code.co_names) if refresh_code is not None else set()
        dts_source = {'BigWorld', 'player', 'getDtsItemCnt', 'ammo_box_bullet_count'}.issubset(source_names)
        if refresh_code is None or not (dts_source or '_bag' in source_names):
            state['detail'] = 'Bag-backed reserve refresh could not be verified'
            return
        sync = getattr(magazine, 'syncBullet', None)
        fill_increment = None
        if dts_source:
            sync_function = getattr(sync, '__func__', getattr(sync, 'im_func', sync))
            sync_code = getattr(sync_function, '__code__', getattr(sync_function, 'func_code', None))
            sync_owner = getattr(sync, '__self__', getattr(sync, 'im_self', None))
            if (not callable(sync) or sync_owner is not magazine or sync_code is None or
                    sync_code.co_argcount != 1 or not {'getWeaponIdxByMagazine', 'syncDtsWeaponMagazineBullet', 'bullet_count'}.issubset(set(sync_code.co_names))):
                state['detail'] = 'Native magazine sync contract unavailable'
                return
            fill_increment = getattr(magazine, 'fillUpMagazine', None)
            recycle_overflow = getattr(magazine, 'recycleOverFlowBullet', None)
            for method, argc, required_names in (
                    (fill_increment, 2, {'bullet_count', 'recycleOverFlowBullet', 'syncBullet'}),
                    (recycle_overflow, 1, {'bullet_count', 'magazine_capacity', 'BigWorld', 'player', 'cell', 'requestRecycleBullet', 'syncBullet'})):
                function = getattr(method, '__func__', getattr(method, 'im_func', method))
                code = getattr(function, '__code__', getattr(function, 'func_code', None))
                owner = getattr(method, '__self__', getattr(method, 'im_self', None))
                if not callable(method) or owner is not magazine or code is None or code.co_argcount != argc or not required_names.issubset(set(code.co_names)):
                    state['detail'] = 'Native overflow/recycle contract unavailable'
                    return
            if not getattr(magazine, 'enable_ammo', False):
                state['detail'] = 'Selected weapon does not consume reserve ammo'
                return
        def counts():
            values = [getattr(magazine, name, None) for name in
                      ('bullet_count', 'ammo_box_bullet_count', 'magazine_capacity')]
            if any(isinstance(v, bool) or not isinstance(v, (int, float)) or not 0 <= v <= 1000000 for v in values):
                raise ValueError('Invalid native ammo counters')
            if not 1 <= values[2] <= 400 or values[0] > values[2]:
                raise ValueError('Invalid native magazine capacity')
            return tuple(int(v) for v in values)
        _pb_inc_trace_call(me, magazine, record, 'before-read', refresh)
        before = counts()
        record['before'] = dict(magazine=before[0], reserve=before[1], capacity=before[2])
        record['raw_bullet_id'] = getattr(getattr(magazine, 'railData', None), 'BULLET_ID', None)
        record['native_item_id'] = getattr(magazine, '_dtsItemID', None)
        record['inventory_before'] = _pb_inc_inventory_snapshot(me, record)
        # Revalidate slot ownership immediately before calling the native method.
        current = _pb_ar_probe(me)
        if not current or current[0] is None or current[0][:3] != key or current[6] is not magazine:
            state['detail'] = 'Weapon changed before native refill'
            return
        if dts_source:
            # Native fillUpMagazine adds this amount, recycles the excess into
            # the bag using its own ammo-ID resolver, clamps to capacity, and
            # synchronizes. Two magazines per swap scales to every firearm.
            gain = before[2] * 2
            amount = max(0, before[2] - before[0]) + gain
            temporary_count = before[0] + amount
            record.update(requested_gain=gain, supplied_count=amount)
            try:
                accepted = _pb_inc_trace_call(me, magazine, record, 'native-overflow', lambda: fill_increment(amount))
                if getattr(magazine, 'bullet_count', None) == temporary_count:
                    raise ValueError('Native overflow did not clamp magazine')
            except Exception:
                # A native call can fail before clamping. Restore only the
                # exact temporary count created by this attempt on this owner.
                current = _pb_ar_probe(me)
                if (current and current[0] is not None and current[0][:3] == key and current[6] is magazine and
                        getattr(magazine, 'magazine_capacity', None) == before[2] and
                        getattr(magazine, 'bullet_count', None) == temporary_count):
                    magazine.bullet_count = before[0]
                raise
            if accepted is False:
                state['detail'] = 'Native overflow refill was not accepted'
                return
            state['requested_gain'] = gain
        elif _pb_inc_trace_call(me, magazine, record, 'native-fill', fill) is False:
            state['detail'] = 'Native ammo fill was not accepted'
            return
        _pb_inc_trace_call(me, magazine, record, 'after-read', refresh)
        after = counts()
        record['after'] = dict(magazine=after[0], reserve=after[1], capacity=after[2])
        record['inventory_after'] = _pb_inc_inventory_snapshot(me, record)
        if after[1] > before[1] and after[0] >= before[0]:
            state['detail'] = 'Applied native fill: mag %d/%d | bag reserve %d -> %d' % (after[0], after[2], before[1], after[1])
        elif after[0] > before[0]:
            state['detail'] = 'Magazine refill only; bag reserve did not increase (%d)' % after[1]
        else:
            state['detail'] = 'Native fill produced no ammo gain (capacity or game restriction)'
        if dts_source and after[1] <= before[1]:
            observations = [item for item in state.get('observations', []) if item['key'] != key]
            observations.append(dict(key=key, magazine=magazine, refresh=refresh, before=before[1], gain=state['requested_gain'], record=record, next=now+0.1, until=now+1.5))
            state['observations'] = observations[-3:]
            state['detail'] = 'Requested +%d reserve via native overflow; checking bag' % state['requested_gain']
    except Exception as error:
        state['detail'] = 'Native ammo fill failed: %s' % type(error).__name__
        record['error'] = type(error).__name__
    finally:
        record['result'] = state['detail']

def _pb_actions(me, cands, allc, tm_cands=None):

    import time

    global _PB_ACTION_TS

    # A weapon transition invalidates healer state even when this frame's
    # action work is throttled. Native ray iterators perform the same check.
    if _PB_SIL.get('healer') and (_PB_SIL.get('player') is not me or
            _PB_SIL.get('weapon_key') != _pb_aim_weapon_key(me) or
            not _pb_healer_active(me, _pb_aimcfg())):
        _PB_SIL.update(t=None, tv=0, entity=None, session=None, healer=False)
        _PB_HEAL.update(target=None, owner=None)
        _PB_AIM.update(target=None, owner=None, key=None, last=None)
        _PB_TRG.update(aim=0, selected=0, rotated=0, line=None)

    now = time.time()

    if now - _PB_ACTION_TS < 0.020:

        return

    _PB_ACTION_TS = now

    try:
        _pb_increase_ammo(me, _pb_aimcfg())
    except Exception as error:
        _PB_INC['detail'] = 'Increase Ammo waiting: %s' % type(error).__name__

    try:

        _pb_apply_ipad_fov(_pb_aimcfg())

    except Exception:

        pass

    try:

        cfg_now = _pb_aimcfg()

        _pb_movement_world(me, cfg_now)

        _pb_auto_reload(me, cfg_now)

    except Exception:

        pass

    try:

        _pb_nrs_tick(me)

        _pb_silent(me, cands, allc, tm_cands)

    except Exception:

        pass

    try:

        _pb_aim(me, cands, allc, tm_cands)

    except Exception:

        pass

    try:

        _pb_autofire(me, cands)

    except Exception:

        try:

            if _PB_AF['on']:

                _pb_fire_invoke(_pb_fire_objects(me), False)

        except Exception:

            pass

        _PB_AF['on'] = False; _PB_AF['owner'] = None



def _pb_loot_value(obj, names):
    for name in names:
        try:
            value = getattr(obj, name, None)
            if value is None:
                getter = getattr(obj, 'get', None)
                if callable(getter):
                    value = getter(name)
                elif hasattr(obj, 'keys') and hasattr(obj, '__getitem__'):
                    value = obj[name]
            if value is not None and not callable(value):
                return value
        except Exception:
            pass
    return None


def _pb_loot_kind(text):
    text = (text if isinstance(text, (str, unicode)) else str(text)).lower().replace('_', ' ')
    if any(word in text for word in ('component', 'attachment', 'scope', 'telescope', 'muzzle', 'silencer', 'suppressor', 'stock', 'grip', 'magazine', 'barrel', 'compensator', 'flash hider', 'red dot', 'holographic')):
        return 2
    if any(word in text for word in ('ammo', 'bullet', 'cartridge', 'shell', '5.56', '7.62', '9mm', '.300', '12 gauge', '.45 acp')):
        return 1
    if any(word in text for word in ('weapon', 'rifle', 'shotgun', 'sniper', 'pistol', 'smg', 'machinegun', 'akm', 'awm', 'm4a1', 'mp5', 'mp7', 'vector', 'healer', 'shenshang', 'hormone gun', 'crossbow', 'barrett', 'scar', 'm870')):
        return 0
    return None


def _pb_healer_gun(item_id, record=None):
    import sys
    # Confirmed on ROS Hariki v146 while the user held the healer: both the
    # equipped weaponID and native railID are 90050 (slot 2, one-round mag).
    if item_id == 90050:
        return True
    objects = [record]
    getter = getattr(sys.modules.get('legacyProperties'), 'getBattleGroundPropData', None)
    if callable(getter) and item_id:
        try: objects.insert(0, getter(item_id))
        except Exception: pass
    positive = False; seen = set()
    # NeoX records can keep the resource name on nested data/model objects.
    # Keep the ordinary-gun veto, and never infer a healer from a numeric ID.
    for depth in range(3):
        children = []
        for obj in objects[:24]:
            if obj is None or id(obj) in seen: continue
            seen.add(id(obj))
            values = [obj] if isinstance(obj, (str, unicode)) else []
            if not values:
                for key in ('NAME', 'name', 'weaponName', 'itemName', 'propName', 'displayName',
                            'MODEL', 'MODEL_PATH', 'modelPath', 'model_path', 'modelName', 'resourceID'):
                    values.append(_pb_loot_value(obj, (key,)))
                for key in ('itemData', 'propData', 'data', 'railData', 'model', 'appearance', '_curRail', 'curRail'):
                    value = _pb_loot_value(obj, (key,))
                    if value is not None: children.append(value)
            for value in values:
                if not isinstance(value, (str, unicode)): continue
                text = value.lower().replace('_', ' ')
                if any(word in text for word in ('mp7', 'mp5', 'smg', 'submachine', 'vector', 'thompson', 'p90')):
                    return False
                if any(word in text for word in ('healer', 'shenshang', 'hormone')) and _pb_loot_kind(text) != 1:
                    positive = True
        objects = children
    return positive


def _pb_loot_record(entity):
    import sys
    # World pickups only: never interpret a player's equipped gun as loot.
    typename = type(entity).__name__.lower()
    if not any(word in typename for word in ('item', 'drop', 'pickup', 'prop', 'weapon')) or any(
            word in typename for word in ('avatar', 'player', 'space', 'projectile', 'controller', 'controler')):
        return None
    if _pb_loot_value(entity, ('ownerID', 'ownerId', 'carrierID')) not in (None, 0, -1):
        return None
    position = getattr(entity, 'position', None)
    if position is None:
        return None
    objects = [entity]
    for field in ('itemData', 'propData', 'data'):
        child = _pb_loot_value(entity, (field,))
        if child is not None: objects.append(child)
    item_id = None
    for obj in objects:
        value = _pb_loot_value(obj, ('itemID', 'itemId', 'propID', 'propId', 'dtsItemID', '_dtsItemID'))
        if isinstance(value, int) and not isinstance(value, bool) and 0 < value <= 100000000:
            item_id = value
            break
    if item_id is None:
        return None
    # This getter is present in the supplied native magazine/inventory code.
    # Its record supplies the ground item's own name/type, not a guessed rail map.
    module = sys.modules.get('legacyProperties')
    getter = getattr(module, 'getBattleGroundPropData', None)
    if callable(getter):
        try:
            metadata = getter(item_id)
            if metadata is not None: objects.insert(0, metadata)
        except Exception:
            pass
    label = None; kind = None; numeric_types = []
    for obj in objects:
        if label is None:
            value = _pb_loot_value(obj, ('NAME', 'name', 'itemName', 'propName', 'displayName'))
            if isinstance(value, (str, unicode)) and value.strip(): label = value.strip()
        for field in ('category', 'itemCategory', 'propType', 'PROP_TYPE', 'TYPE', 'SUB_TYPE', 'MODEL', 'modelPath'):
            value = _pb_loot_value(obj, (field,))
            if isinstance(value, (str, unicode)):
                classified = _pb_loot_kind(value)
                if kind is None and classified is not None: kind = classified
            elif isinstance(value, int) and not isinstance(value, bool) and 'TYPE' in field.upper():
                numeric_types.append(value)
    if kind is None and numeric_types:
        # Resolve numeric enums by their loaded symbolic names. Never assume
        # that a particular numeric PROP_TYPE has the same meaning in all modes.
        for module_name in ('dts_const', 'const'):
            module = sys.modules.get(module_name)
            if module is None: continue
            for name, enum in list(vars(module).items())[:2048]:
                if not ('prop' in name.lower() or 'item' in name.lower()) or 'type' not in name.lower(): continue
                try: members = list(vars(enum).items())[:128]
                except Exception: continue
                for symbol, value in members:
                    if isinstance(value, int) and not isinstance(value, bool) and value in numeric_types:
                        classified = _pb_loot_kind(symbol)
                        if classified is not None: kind = classified; break
                if kind is not None: break
            if kind is not None: break
    if kind is None and label is not None: kind = _pb_loot_kind(label)
    # Only these mappings are established by the actual phone reports.
    verified = {90050: (0, 'Healer Gun'), 1102: (1, '7.62mm'), 1103: (1, '.300 Magnum')}
    if item_id in verified:
        kind = verified[item_id][0]
        if label is None or item_id == 90050: label = verified[item_id][1]
    if kind is None and _pb_healer_gun(item_id, entity):
        kind = 0
    if kind is None and item_id in globals().get('_PB_LOOT', {}).get('healer_ammo', set()):
        kind = 1
        if label is None: label = 'Healer Ammo'
    if kind is None:
        return None
    if label is None: label = ('Gun', 'Ammo', 'Component')[kind] + ' #%d' % item_id
    label = ''.join(ch for ch in label if ord(ch) >= 32 and ord(ch) != 127)[:64]
    if sys.version_info[0] < 3 and isinstance(label, unicode): label = label.encode('utf-8')
    count = _pb_loot_value(entity, ('number', 'count', 'itemCount', 'stackCount'))
    count = int(count) if isinstance(count, (int, float)) and not isinstance(count, bool) and 1 <= count <= 1000000 else 1
    return kind, item_id, label, count, position


def _pb_loot_healer_ammo(gun_ids):
    # This is the same read-only gun-to-ammo resolver used by the supplied
    # native Magazine code. Missing mappings remain unavailable, never guessed.
    import sys
    resolver = getattr(sys.modules.get('dts_utils'), 'getDtsGunBullet', None)
    result = set()
    if callable(resolver):
        for gun_id in sorted(set(gun_ids))[:512]:
            try:
                item_id = resolver(gun_id)
                if isinstance(item_id, int) and not isinstance(item_id, bool) and 0 < item_id < 99999902 and item_id not in gun_ids:
                    result.add(item_id)
            except Exception:
                pass
    return result


def _pb_loot_healer_mag_ammo(me):
    # Read the selected healer's native rail-to-bag mapping, exactly as native
    # Magazine.refreshPackageBulletCount does. No refill or mailbox is called.
    import sys
    probe = globals().get('_pb_ar_probe')
    if not callable(probe): return set()
    try:
        slot = _pb_ar_active_slot(me)
        weapon = getattr(me, 'dtsWeapon%d' % slot, None) if slot is not None else None
        gun_id = _pb_loot_value(weapon, ('weaponID', 'weaponId', 'itemID'))
        if not _pb_healer_gun(gun_id, weapon): return set()
        current = probe(me)
        if not current or current[0] is None or current[0][0] != slot or current[0][1] != gun_id or current[6] is None: return set()
        magazine = current[6]
        bullet = _pb_loot_value(getattr(magazine, 'railData', None), ('BULLET_ID',))
        getter = getattr(sys.modules.get('legacyProperties'), 'getGunBulletData', None)
        if callable(getter) and bullet is not None:
            item_id = _pb_loot_value(getter(bullet), ('BATTLE_GROUND_PROP_ID',))
            if isinstance(item_id, int) and not isinstance(item_id, bool) and 0<item_id<99999901:
                return set([item_id])
        native_id = _pb_loot_value(magazine, ('_dtsItemID',))
        return _pb_loot_healer_ammo(set([native_id])) if isinstance(native_id, int) and not isinstance(native_id, bool) else set()
    except Exception:
        return set()


def _pb_visual_gun(me, entities, w2s, config):
    import time, math
    now = getattr(time, 'monotonic', time.time)()
    key = (id(me), getattr(me, 'spaceID', None))
    state = globals().get('_PB_LOOT', {})
    if state.get('key') != key or state.get('version') != 2:
        state = dict(key=key, version=2, next=0.0, records=[], catalog={}, healer_guns=set(), healer_ammo=set())
        globals()['_PB_LOOT'] = state
    enabled = False; distance_limit = 200.0; selected = [set(), set(), set()]
    try:
        with open(_RYOMENX_DIR + '/visual_gun_cfg.txt', 'r') as stream:
            rows = stream.read(16000).splitlines()
        header = rows[0].split()
        enabled = header[0] == '1'
        distance_limit = max(10.0, min(1000.0, float(header[1])))
        for category in range(3):
            values = rows[category+1].split()
            if values[0] == '1': selected[category] = set(int(v) for v in values[1:385] if v.isdigit() and int(v)>0)
    except Exception:
        enabled = False
    if now >= state['next']:
        state['next'] = now + 0.5
        records = []
        deferred = []
        for entity_id in list(entities.keys())[:4096]:
            entity = entities[entity_id]
            if entity is me: continue
            try:
                record = _pb_loot_record(entity)
                if record is not None:
                    category, item_id, label, count, position = record
                    if category == 0:
                        if _pb_healer_gun(item_id, entity):
                            state['healer_guns'].add(item_id)
                        else:
                            state['healer_guns'].discard(item_id)
                    if len(state['catalog']) < 384 or (category, item_id) in state['catalog']:
                        state['catalog'][(category, item_id)] = label
                    records.append((entity, record))
                else:
                    deferred.append(entity)
            except Exception:
                continue
        for slot in (0, 1, 2, 6, 8, 9):
            weapon = getattr(me, 'dtsWeapon%d' % slot, None)
            gun_id = _pb_loot_value(weapon, ('weaponID', 'weaponId', 'itemID'))
            if gun_id and _pb_healer_gun(gun_id, weapon):
                state['healer_guns'].add(gun_id)
        state['healer_ammo'] = _pb_loot_healer_ammo(state['healer_guns'])
        state['healer_ammo'].update(_pb_loot_healer_mag_ammo(me))
        # A native ammo family shared with an ordinary gun cannot serve as a
        # healer-only filter. Keep it selectable under its actual ammo ID.
        ordinary = set(item_id for category, item_id in state['catalog']
                       if category == 0 and item_id != 99999901 and item_id not in state['healer_guns'])
        state['healer_ammo'].difference_update(_pb_loot_healer_ammo(ordinary))
        # Resolve unknown/localized ammo after the same scan has discovered its
        # actual healer gun; do not require another half-second or entity order.
        for entity in deferred:
            try:
                record = _pb_loot_record(entity)
                if record is not None:
                    records.append((entity, record))
                    category, item_id, label = record[:3]
                    if len(state['catalog']) < 384 or (category, item_id) in state['catalog']:
                        state['catalog'][(category, item_id)] = label
            except Exception:
                pass
        state['records'] = records[:512]
    # Pin the two family choices even when no matching pickup is currently
    # nearby. The ammo filter is logical and is never sent to an inventory API.
    state['catalog'][(0, 99999901)] = 'Healer Gun'
    state['catalog'][(1, 99999902)] = 'Healer Ammo'
    lines = ['C\t%d\t%d\t%s' % (category, item_id, label)
             for (category, item_id), label in sorted(state['catalog'].items())]
    if not enabled or not callable(w2s) or not config or len(config)<22:
        return lines
    W, H = config[8:10]
    if W <= 0 or H <= 0: return lines
    position = me.position
    for entity, record in state['records']:
        try:
            # A destroyed/despawned entity must not leave a ghost label.
            if entities.get(getattr(entity, 'id', None)) is not entity: continue
            category, item_id, label, count, ignored = record
            selected_id = item_id
            if category == 0 and item_id in state['healer_guns'] and 99999901 in selected[0]:
                selected_id, label = 99999901, 'Healer Gun'
            if category == 1 and item_id in state['healer_ammo'] and 99999902 in selected[1]:
                selected_id, label = 99999902, 'Healer Ammo'
            if selected_id not in selected[category]: continue
            p = entity.position
            distance = math.sqrt((p.x-position.x)**2+(p.y-position.y)**2+(p.z-position.z)**2)/10.0
            if math.isnan(distance) or math.isinf(distance): continue
            if distance > distance_limit: continue
            projected = w2s(p)
            if projected is None: continue
            x, y = _pb_aim_screen(projected, W, H, config[16:22])
            x, y = x/W, y/H
            if not (0 <= x <= 1 and 0 <= y <= 1): continue
            lines.append('L\t%d\t%d\t%.6f\t%.6f\t%.1f\t%d\t%s' % (category, selected_id, x, y, distance, count, label))
        except Exception:
            continue
    return lines


def _pb_esp(g):

    if g != _PB_GEN:

        return

    delay = 0.250

    mo = 0; ne = 0; na = 0

    me6 = [0.0] * 9

    try:

        me = BigWorld.player()

        tn0 = type(me).__name__ if me is not None else 'None'

        try:
            _pb_runtime_context(me)
        except Exception:
            pass
        if not _pb_gameplay_player(me):

            raise _PBNotBattle('not playable scene')

        delay = 0.020

        ents = BigWorld.entities

        ne = len(ents)

        mo = 1

        mp = me.position

        me6[0], me6[1], me6[2] = mp.x, mp.y, mp.z

        try:

            v = me.getViewPos()

            me6[3], me6[4], me6[5] = v.x, v.y, v.z

        except Exception:

            pass

        try:

            d = me.getViewDirection()

            me6[6], me6[7], me6[8] = d.x, d.y, d.z

        except Exception:

            pass

        lines = []

        cands = []

        allc = []

        tm_cands = []

        nb = 0

        rows = 0

        bcand = []

        live_bone_ids = set()

        mode, w2s = _pb_w2s_get()

        frame_cfg = _pb_aimcfg()

        hide_bots = bool(frame_cfg and len(frame_cfg) >= 26 and frame_cfg[25] >= 0.5)

        draw_skeleton = not frame_cfg or len(frame_cfg) < 27 or frame_cfg[26] >= 0.5

        try:

            cam = _pb_cam_pos(me)

        except Exception:

            cam = me.getViewPos() if hasattr(me, 'getViewPos') else mp

        for k in list(ents.keys()):

            e = ents[k]

            tn = type(e).__name__

            if _pb_local_entity(me, e) or not _pb_combat_entity(e):

                continue

            try:

                eid = int(getattr(e, 'id', k) or k)

                if not _pb_trackable(e):
                    _PB_BMAP.pop(eid, None)
                    continue

                live_bone_ids.add(eid)

                na += 1

                p = e.position

                vid = getattr(e, 'vehicleEntID', 0) or 0

                if vid:

                    try:

                        p = ents[vid].position

                    except Exception:

                        pass

                try:

                    vp = e.getViewPos()

                    vx, vy, vz = vp.x, vp.y, vp.z

                except Exception:

                    vx, vy, vz = p.x, p.y + 18.0, p.z

                enemy = _pb_enemy(me, e)

                if enemy == 0:
                    try:
                        if me is not None and e is not None and getattr(me, 'id', None) == getattr(e, 'id', None):
                            _PB_BMAP.pop(eid, None)
                            continue
                    except Exception:
                        pass

                vis = _pb_vis(me, e, cam)

                hp, mhp = _pb_health(e)

                dx = p.x - mp.x; dy = p.y - mp.y; dz = p.z - mp.z

                dist = (dx * dx + dy * dy + dz * dz) ** 0.5

                kn = int(_pb_wounded(e))

                bot = 0

                nick = getattr(e, 'nickname', '') or getattr(e, 'playerName', '') or ''

                if '[BOT]' in nick or 'bot' in nick.lower():

                    bot = 1

                else:

                    try:

                        if hasattr(me, 'robotInAoI') and me.robotInAoI and e.id in me.robotInAoI:

                            bot = 1

                    except Exception:

                        pass

                    try:

                        if getattr(e, 'isRobot', False):

                            bot = 1

                    except Exception:

                        pass

                try:

                    team = _pb_team_id(e) or 0

                except Exception:

                    team = 0

                sh = int(getattr(e, 'shieldHp', 0) or 0)

                msh = int(getattr(e, 'maxShieldHp', 0) or 0)

                fs = None; hs = None

                if mode >= 1:

                    hp_w = _pb_head_pos(e, 1.0)

                    if hp_w is None:

                        hp_w = _pb_head(e)

                        if hp_w is None:

                            hp_w = _pb_boneworld(e, 'head')

                    if hp_w is not None:

                        try:

                            import math

                            offset2 = (hp_w.x-p.x)**2 + (hp_w.y-p.y)**2 + (hp_w.z-p.z)**2

                            if math.isnan(offset2) or math.isinf(offset2) or offset2 > 1000000.0:

                                hp_w = None

                        except Exception:

                            hp_w = None

                    if hp_w is None:

                        try:

                            import math3d

                            hp_w = math3d.vector(p.x, p.y + 17.5, p.z)

                        except Exception:

                            try:

                                hp_w = type(p)(p.x, p.y + 17.5, p.z)

                            except Exception:

                                pass

                    if hp_w is not None:

                        try:

                            hs = w2s(hp_w)

                        except Exception:

                            hs = None

                    try:

                        fs = w2s(p)

                    except Exception:

                        fs = None

                    if fs is not None and hs is None:

                        try:

                            cs = w2s(e.getModelCenter())

                            hs = (cs[0], fs[1] - 2.0 * (fs[1] - cs[1]))

                        except Exception:

                            hs = (fs[0], fs[1] - 40.0)

                    elif hs is not None and fs is None:

                        fs = (hs[0], hs[1] + 40.0)

                bone_values = []

                skeleton_visible = mode >= 1 and draw_skeleton and fs is not None and hs is not None

                if skeleton_visible and frame_cfg and len(frame_cfg) >= 10:

                    feet_screen = _pb_aim_screen(fs, frame_cfg[8], frame_cfg[9], frame_cfg[16:22])

                    head_screen = _pb_aim_screen(hs, frame_cfg[8], frame_cfg[9], frame_cfg[16:22])

                    skeleton_visible = abs(feet_screen[1] - head_screen[1]) >= 4.0

                if skeleton_visible:

                    for bone_key in _PB_SKEL:

                        joint = _pb_joint_screen(e, bone_key, w2s)

                        if joint is None:

                            bone_values.append((0, 0.0, 0.0))

                        else:

                            bone_values.append((1, joint[0], joint[1]))

                else:

                    bone_values = []

                on = 1 if (fs is not None or hs is not None) else 0

                if fs is None and hs is None:

                    fs = (0.0, 0.0); hs = (0.0, 0.0)

                elif fs is None:

                    fs = (hs[0], hs[1] + 40.0)

                elif hs is None:

                    hs = (fs[0], fs[1] - 40.0)

                nm = nick.strip().replace(' ', '_').replace('\t', '_').replace('\r', '').replace('\n', '').replace('|', '_')[:24]

                if not nm:

                    nm = 'Bot' if bot else 'Player'

                bone_text = ';'.join(['%d %.5f %.5f' % v for v in bone_values])

                lines.append('%.4f %.4f %.4f %.4f %d %.2f %.2f %.2f %.2f %.2f %.2f %d %d %d %d %.3f %d %d %d %d %d %d %d %s|%s|%d' %

                    (fs[0], fs[1], hs[0], hs[1], on, p.x, p.y, p.z, vx, vy, vz,

                     hp, mhp, enemy, vis, dist, kn, bot, team, sh, msh, 1 if vid else 0, eid, nm, bone_text, _pb_weapon_kind(e)))

                aim_candidate = enemy != 0 and not (hide_bots and bot)

                if on and aim_candidate:

                    cands.append((e, fs, hs, kn, vis, p, dist))

                if aim_candidate:

                    allc.append((e, kn, vis, p, dist))

                if enemy == 0:

                    tm_cands.append((e, fs, hs, kn, vis, p, dist, hp, mhp))

                rows += 1

            except Exception:

                pass

        for cached_id in list(_PB_BMAP.keys()):

            if cached_id not in live_bone_ids:

                _PB_BMAP.pop(cached_id, None)

        globals()['_PB_FRAME_W2S'] = w2s
        _pb_actions(me, cands, allc, tm_cands)

        bs = _PB_BS['s'] if _PB_BS['s'] is not None else -2

        trig = 1 if ((_PB_SIL['t'] is not None and _PB_SIL.get('tv') and _PB_SIL.get('dist', 9999) / 10.0 <= 200.0) or _PB_TRG['aim']) else 0

        globals()['_PB_T'] = globals().get('_PB_T', 0) + 1

        aim_line = _pb_aim_line_frame(me, frame_cfg, mode, w2s, cands, allc, tm_cands)
        hdr = '%d %s %d %d %d %d %d %d %.6f %.6f %d %d' % (
            len(lines) - nb, ' '.join(['%.3f' % x for x in me6]), mode, bs, trig,
            _pb_target_session(me), aim_line[0], aim_line[1], aim_line[2], aim_line[3], aim_line[4], _PB_T)

        try:
            loot_lines = _pb_visual_gun(me, ents, w2s, frame_cfg)
        except Exception:
            loot_lines = []
        _pb_publish(_PB_PATH, hdr + '\n' + '\n'.join(lines + loot_lines))

        global _PB_EMPTY

        _PB_EMPTY = False

        import time

        global _PB_DIAG_TS

        if time.time() - _PB_DIAG_TS >= 1.0:

            _PB_DIAG_TS = time.time()

            if frame_cfg and len(frame_cfg) > 52 and frame_cfg[52] >= 0.5:
                _pb_publish(_RYOMENX_DIR + '/increase_ammo_status.txt', _pb_inc_status(me))
                _pb_publish(_RYOMENX_DIR + '/increase_ammo_trace.txt', _pb_inc_trace_report())
                try:
                    _pb_publish(_RYOMENX_DIR + '/mode_inventory_catalog.txt', _pb_mode_inventory_catalog(me))
                except Exception as error:
                    _pb_publish(_RYOMENX_DIR + '/mode_inventory_catalog.txt', 'Mode inventory catalog unavailable: '+type(error).__name__)

            if frame_cfg and len(frame_cfg) > 45 and frame_cfg[45] >= 0.5:
                slot = _pb_ar_active_slot(me)
                gun_id = _pb_ar_slot_gun_id(me, slot) if slot is not None else 0
                _pb_publish(_RYOMENX_DIR + '/healer_status.txt',
                            'Gun %s held %d | team %d selected %d\nAimlock 100%% | rotated %d | target %d' %
                            (gun_id, int(_pb_healer_active(me, frame_cfg)), len(tm_cands),
                             int(_PB_TRG.get('selected', 0)), int(_PB_TRG.get('rotated', 0)),
                             int(_PB_HEAL.get('target') or 0)))
            if frame_cfg and len(frame_cfg) > 44 and (frame_cfg[43] >= 0.5 or frame_cfg[44] >= 0.5):
                _pb_publish(_RYOMENX_DIR + '/ammo_status.txt',
                            _PB_AR_STATE.get('detail', 'Waiting for ammo data'))
            _pb_diag(me, ents)

    except _PBNotBattle:

        try:

            _pb_empty()

        except Exception:

            pass

    except Exception:

        pass

    try:

        if _PB_T % 50 == 1:

            _pb_publish(_PB_STAT, '%d %d %d %.2f %.2f %.2f' % (mo, ne, na, me6[0], me6[1], me6[2]))

    except Exception:

        pass

    try:

        BigWorld.callback(delay, lambda: _pb_esp(g))

    except Exception:

        pass

def _pb_v(o, n):

    try:

        v = getattr(o, n)

        if callable(v):

            v = v()

        return '%.1f %.1f %.1f' % (v.x, v.y, v.z)

    except Exception as ex:

        return '-'

def _pb_mv(o):

    try:

        v = o.model.position

        return '%.1f %.1f %.1f' % (v.x, v.y, v.z)

    except Exception:

        return '-'

def _pb_team_snapshot(value, depth=0):

    if value is None or isinstance(value, (bool, int, float, str, unicode)):

        return value

    if depth >= 3:

        return {'type': type(value).__name__}

    if isinstance(value, dict):

        return dict((str(k), _pb_team_snapshot(v, depth + 1))

                    for k, v in list(value.items())[:32])

    if isinstance(value, (list, tuple, set)):

        return [_pb_team_snapshot(v, depth + 1) for v in list(value)[:32]]

    result = {'type': type(value).__name__}

    for name in dir(value):

        if name.startswith('__'):

            continue

        if name not in ('id', 'nickname', 'playerName') and not any(

                token in name.lower() for token in ('team', 'squad', 'party', 'camp')):

            continue

        try:

            field = getattr(value, name)

            result[name] = '<callable>' if callable(field) else _pb_team_snapshot(field, depth + 1)

        except Exception:

            result[name] = '<unavailable>'

    return result



def _pb_team_diag(me, ents):

    import json

    import time

    now = time.time()

    if now - globals().get('_PB_TEAM_DIAG_TS', 0) < 5.0:

        return

    globals()['_PB_TEAM_DIAG_TS'] = now

    report = {'build': '3.6-squad-filter', 'local': _pb_team_snapshot(me), 'players': []}

    for entity in list(ents.values()):

        if entity is me or not _pb_combat_entity(entity):

            continue

        row = {'fields': _pb_team_snapshot(entity), 'classification': _pb_enemy(me, entity)}

        for label, owner, other in (('local_api', me, entity), ('remote_api', entity, me)):

            try:

                row[label] = _pb_team_snapshot(owner.IsSameTeam(other))

            except Exception as ex:

                row[label] = {'error': str(ex)[:160]}

        report['players'].append(row)

        if len(report['players']) >= 64:

            break

    data = json.dumps(report, ensure_ascii=True, indent=2)

    for path in (_RYOMENX_DIR + '/RyomenX-team-diagnostics.json',):

        try:

            with open(path, 'w') as output:

                output.write(data)

        except Exception:

            pass



def _pb_probe_consumables(me):
    # Implementation metadata and passive state only: never invoke a use,
    # completion, removal, healing, or mailbox method from this probe.
    import time, json, binascii, types, re
    package = getattr(me, 'dtsItemPackage', None)
    cell = getattr(me, 'cell', None)
    key = (id(me), getattr(me, 'spaceID', None))
    state = globals().get('_PB_CONSUMABLES', {})
    if state.get('key') != key:
        state = dict(key=key, history=[], previous=None, catalog=None)
        globals()['_PB_CONSUMABLES'] = state
    terms = ('use', 'item', 'drug', 'med', 'heal', 'consume', 'prop', 'sing', 'remove', 'decrement', 'cost')
    def members(obj):
        result = {}
        if obj is None: return result
        for cls in reversed(getattr(type(obj), '__mro__', (type(obj),))[:16]):
            try: result.update(vars(cls))
            except Exception: pass
        try: result.update(vars(obj))
        except Exception: pass
        return result
    def function(value):
        if isinstance(value, (staticmethod, classmethod)): value = getattr(value, '__func__', value)
        return getattr(value, '__func__', getattr(value, 'im_func', value))
    def codeof(value):
        value = function(value)
        return getattr(value, '__code__', getattr(value, 'func_code', None))
    if state['catalog'] is None:
        owners = [('PLAYER', members(me)), ('PACKAGE', members(package))]
        queue = []; seen = set(); methods = []; symbols = {}
        # Start at the confirmed path, ahead of broader name matches.
        for label, table in owners:
            priorities = ('useProp', 'doUseProp', 'startPropSing', 'cancelOtherSingProcess', 'useHormoneGun',
                          'updateItemNumber', 'onAddItem', 'getItemCnt', '_getItemById')
            names = list(priorities) + sorted(name for name in table if name not in priorities and any(term in name.lower() for term in terms))
            for name in names:
                if name in table and codeof(table[name]) is not None:
                    queue.append((label+'.'+name, table[name], table))
        while queue and len(methods)<28:
            label, value, table = queue.pop(0)
            value = function(value); code = codeof(value)
            if code is None or id(value) in seen: continue
            seen.add(id(value))
            def describe(code, depth=0):
                constants = []
                for constant in code.co_consts[:48]:
                    if constant is None or isinstance(constant, (bool, int, float)): constants.append(constant)
                    elif isinstance(constant, (str, unicode)) and len(constant)<=48 and not re.match(r'^[0-9a-fA-F]{24,}$',constant) and not any(
                            word in constant.lower() for word in ('password', 'secret', 'token', 'authorization', 'bearer ')):
                        constants.append(constant)
                    elif isinstance(constant, types.CodeType) and depth<1: constants.append(describe(constant, depth+1))
                    else: constants.append('<%s>' % type(constant).__name__)
                return dict(name=code.co_name, source=code.co_filename, args=list(code.co_varnames[:code.co_argcount]),
                            refs=list(code.co_names[:96]), refs_truncated=len(code.co_names)>96,
                            code=binascii.hexlify(code.co_code[:4096]).decode('ascii'),
                            code_truncated=len(code.co_code)>4096, constants=constants,
                            freevars=list(code.co_freevars), flags=code.co_flags)
            item = describe(code); item['method'] = label; methods.append(item)
            scope = getattr(value, '__globals__', getattr(value, 'func_globals', {}))
            for name in code.co_names:
                if name in table and codeof(table[name]) is not None and id(function(table[name])) not in seen:
                    queue.insert(0, (label.split('.')[0]+'.'+name, table[name], table))
                helper = scope.get(name)
                if name == 'DtsItemProxy' and isinstance(helper, (type, getattr(types, 'ClassType', type))):
                    # Inspect the exact class referenced by the original useProp,
                    # without constructing the proxy or calling checkUsable.
                    proxy_members = {}
                    for cls in reversed(getattr(helper, '__mro__', (helper,))[:16]): proxy_members.update(vars(cls))
                    for method in ('__init__', 'checkUsable', 'use', 'doUse', 'consume', 'remove'):
                        if method in proxy_members: queue.insert(0, ('DtsItemProxy.'+method, proxy_members[method], proxy_members))
                elif codeof(helper) is not None and id(function(helper)) not in seen:
                    queue.insert(0, ('HELPER.'+name, helper, {}))
                if name == 'const' and helper is not None:
                    try: constants = list(vars(helper).items())[:4096]
                    except Exception: constants = []
                    for symbol, number in constants:
                        if any(word in symbol.lower() for word in ('bandage', 'medkit', 'first_aid', 'firstaid', 'drink', 'coca', 'coke', 'hormone')) and isinstance(number, int) and not isinstance(number, bool):
                            if len(symbols)<64: symbols[symbol] = number
        try: cell_names = sorted(name for name in dir(cell) if any(term in name.lower() for term in terms))[:128]
        except Exception: cell_names = []
        state['catalog'] = dict(methods=methods, item_symbols=symbols, cell_class=type(cell).__name__, cell_names=cell_names,
                                pending_methods=len(queue), cell_limitation='Mailbox enumeration may be incomplete; no RPC invoked or acknowledged.')
    counts = {}
    inventory_error = None
    try:
        item_list = getattr(package, 'itemList', None)
        for item_id in list(item_list.keys())[:256]:
            if not isinstance(item_id, int) or isinstance(item_id, bool): continue
            rows = item_list[item_id]
            total = 0
            for uuid in list(rows.keys())[:128]:
                number = rows[uuid]['number']
                if isinstance(number, (int, float)) and not isinstance(number, bool) and 0<=number<=1000000: total+=number
            counts[str(item_id)] = total
    except Exception as error:
        inventory_error = type(error).__name__
    snapshot = dict(items=counts, inventory_error=inventory_error)
    for name in ('hp', 'maxHp', 'energy', 'curSingItemID'):
        try:
            value = getattr(me, name, None)
            if value is None or isinstance(value, (bool, int, float)): snapshot[name] = value
        except Exception: pass
    if snapshot != state['previous']:
        state['history'].append(dict(at=time.time(), state=snapshot))
        del state['history'][:-12]
        state['previous'] = snapshot
    report = dict(version=1, player_class=type(me).__module__+'.'+type(me).__name__, package_class=type(package).__name__,
                  generated_at=time.time(), catalog=state['catalog'], observations=state['history'],
                  limitation='Read-only metadata and sampled inventory/HP. Changes do not prove a causal relation or server acceptance. No gameplay method was called or replaced.')
    text = json.dumps(report, sort_keys=True, ensure_ascii=True, separators=(',', ':'))
    # Keep valid JSON instead of cutting the bytecode or a JSON string mid-way.
    report['catalog'] = dict(state['catalog'])
    report['catalog']['methods'] = list(state['catalog']['methods'])
    report['observations'] = list(state['history'])
    while len(text)>56000 and report['catalog']['methods']:
        report['catalog']['methods'].pop(); report['size_limited'] = True
        text = json.dumps(report, sort_keys=True, ensure_ascii=True, separators=(',', ':'))
    while len(text)>56000 and len(report['observations'])>1:
        report['observations'].pop(0); report['size_limited'] = True
        text = json.dumps(report, sort_keys=True, ensure_ascii=True, separators=(',', ':'))
    return 'CONSUMABLES PROBE\n' + text


def _pb_diag(me, ents):
    try:
        _pb_publish(_RYOMENX_DIR + '/consumables_diag.txt', _pb_probe_consumables(me))
    except Exception:
        pass

    try:

        _pb_team_diag(me, ents)

    except Exception:

        pass

    try:

        out = ['ESP DIAG (compare which position is real)']

        for tag, e in [('ME', me)] + [('E', ents[k]) for k in list(ents.keys()) if _pb_combat_entity(ents[k]) and ents[k] is not me][:6]:

            out.append('%s %s' % (tag, (getattr(e, 'nickname', '') or getattr(e, 'playerName', '') or '')[:16]))

            out.append('  position    ' + _pb_v(e, 'position'))

            out.append('  model.pos   ' + _pb_mv(e))

            out.append('  modelCenter ' + _pb_v(e, 'getModelCenter'))

            out.append('  viewPos     ' + _pb_v(e, 'getViewPos'))

        out.append('ME viewDir ' + _pb_v(me, 'getViewDirection'))

        open(_RYOMENX_DIR + '/ros_esp_diag.txt', 'w').write('\n'.join(out))

        try:

            f_out = ['FEATURE DIAG (RE target discovery)']

            f_out.append('dtsCurWeapon=%r dtsCurRailID=%r fallPhase=%r dropSpeed=%r' % (

                getattr(me, 'dtsCurWeapon', None), getattr(me, 'dtsCurRailID', None),

                getattr(me, 'fallPhase', None), getattr(me, 'dropSpeed', None)))

            f_out.append('mags=%r weaponBullets=%r' % (

                getattr(me, 'dtsWeaponMagazineBullets', None), getattr(me, 'weaponBullets', None)))

            f_out.append('speedAttrs move=%r basicMax=%r ratio=%r ext=%r' % (

                getattr(me, 'moveSpeed', None), getattr(me, 'basicMaxSpeed', None),

                getattr(me, 'speedRatio', None), getattr(me, 'speedExtFactor', None)))

            lobjs = _pb_logic_objs(me)

            f_out.append('logic_objs (%d): %s' % (len(lobjs), ', '.join([type(o).__name__ for o in lobjs[:16]])))

            for o in lobjs[:12]:

                if o is me: continue

                if hasattr(o, 'setWalkDirection') or hasattr(o, 'setFallSpeed') or hasattr(o, 'moveByDir') or hasattr(o, '_curRail'):

                    f_out.append('  OBJ %s: setWalk=%s setFall=%s moveByDir=%s curRail=%s' % (

                        type(o).__name__, hasattr(o, 'setWalkDirection'), hasattr(o, 'setFallSpeed'),

                        hasattr(o, 'moveByDir'), getattr(o, '_curRail', None)))

            res_ar = _pb_ar_probe(me)

            sl_d = _pb_ar_active_slot(me)

            f_out.append('AR_SLOT=%r' % (sl_d,))

            if sl_d is not None:

                sw_d = getattr(me, 'dtsWeapon%d' % sl_d, None)

                if sw_d is not None and _pb_is_mapping(sw_d):

                    try:

                        f_out.append('DTS_WEP[%d] keys=%r' % (sl_d, [(k, sw_d[k]) for k in list(sw_d.keys())[:20]]))

                    except Exception:

                        pass

            if res_ar and res_ar[0] is not None:

                f_out.append('AR_PROBE key=%r cur=%r max=%r targets=%s' % (

                    res_ar[0], res_ar[1], res_ar[2], [(type(t[0]).__name__, t[1], t[2]) for t in (res_ar[3] or [])[:10]]))

                mag = res_ar[6]
                if mag is not None:
                    f_out.append('MAG_TYPE=%s' % type(mag).__name__)
                    for name in dir(mag):
                        if not any(word in name.lower() for word in ('ammo', 'bullet', 'reload', 'fill', 'capacity')):
                            continue
                        try:
                            value = getattr(mag, name)
                            text = '<callable>' if callable(value) else repr(value)[:160]
                            f_out.append('MAG %s=%s' % (name, text))
                        except Exception:
                            pass
                for ro in (res_ar[4] or [])[:4]:

                    if hasattr(ro, 'isMagazineEmpty') or hasattr(ro, 'isAmmoBoxEmpty'):

                        try:

                            f_out.append('RAIL_DIR %s: %r' % (type(ro).__name__, [dn for dn in dir(ro) if not dn.startswith('__')][:30]))

                        except Exception:

                            pass

            open(_RYOMENX_DIR + '/ros_feature_diag.txt', 'w').write('\n'.join(f_out))
            ammo_lines = [line for line in f_out if line.startswith(('AR_', 'MAG_', 'MAG ', 'DTS_WEP', 'RAIL_DIR', 'mags='))]
            if res_ar and res_ar[0] is not None and res_ar[6] is not None:
                ammo_lines.extend(_pb_ammo_method_report(res_ar[6], me))
            header = 'Auto Reload / Unlimited: %s\nIncrease Ammo %s: %s\n' % (
                _PB_AR_STATE.get('detail', ''), 'ON' if _PB_INC.get('enabled') else 'OFF', _pb_inc_status(me))
            _pb_publish(_RYOMENX_DIR + '/ros_ammo_diag.txt', header + '\n'.join(ammo_lines))

        except Exception as fex:

            try: open(_RYOMENX_DIR + '/ros_feature_diag.txt', 'w').write('fdiag err ' + str(fex))

            except Exception: pass

    except Exception as ex:

        try:

            open(_RYOMENX_DIR + '/ros_esp_diag.txt', 'w').write('diag err ' + str(ex))

        except Exception:

            pass

_pb_empty()

BigWorld.callback(0.250, lambda g=_PB_GEN: _pb_esp(g))



def _pb_teleport_to(tx, ty, tz):

    try:

        import BigWorld

        me = BigWorld.player()

        if me is None:

            return False

        try:

            import math3d

            me.position = math3d.vector(float(tx), float(ty), float(tz))

        except Exception:

            cur = getattr(me, 'position', None)

            if cur is None:

                return False

            me.position = type(cur)(float(tx), float(ty), float(tz))

        return True

    except Exception:

        return False



def _pb_teleport_entity(target_eid):

    try:

        import BigWorld

        me = BigWorld.player()

        ents = BigWorld.entities

        if me is None or ents is None:

            return False

        ent = ents.get(int(target_eid))

        if ent is None:

            for e in list(ents.values()):

                if int(getattr(e, 'id', 0) or 0) == int(target_eid):

                    ent = e

                    break

        if ent is None:

            return False

        p = ent.position

        return _pb_teleport_to(p.x, p.y + 1.8, p.z)

    except Exception:

        return False



def _pb_jump_from_plane():

    try:

        import BigWorld

        me = BigWorld.player()

        if me is None:

            return False

        for m in ('leaveAirplane', 'leavePlane', 'jumpFromPlane', 'reqJumpFromPlane', 'tryJumpFromPlane', 'jumpFromAirplane', 'onJumpFromPlane', 'startParachute', 'openParachute', 'jump', 'onJump'):

            fn = getattr(me, m, None)

            if callable(fn):

                try:

                    fn()

                    return True

                except Exception:

                    pass

        return False

    except Exception:

        return False

