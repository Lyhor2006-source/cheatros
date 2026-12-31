R"POSEIDON_GRENADE(
# -*- coding: utf-8 -*-
# ROS Hariki: Proximity grenade/explosive warning when within affect/damage radius.
import BigWorld
import json
import math
import os
import sys
import time

_PB_GRENADE_STATE = globals().setdefault('_PB_GRENADE_STATE', {
    'enabled': False, 'error': '', 'scanned': 0, 'active': 0,
    'published': False, 'last_diag': 0.0, 'seen': {},
})
for _k, _v in (('seen', {}), ('scanned', 0), ('active', 0), ('published', False), ('last_diag', 0.0)):
    _PB_GRENADE_STATE.setdefault(_k, _v)

_PB_GRENADE_PATH = os.path.join(_POSEIDON_DIR, '.grenade_data.txt')
_PB_GRENADE_CLASSES = frozenset((
    'DtsBombSummonEntity',
    'DtsBombCarrierSummonEntity',
    'DtsFlowerSummonEntity',
    'DtsFlowerCarrierSummonEntity',
    'DtsBulletSummonBombEntity',
    'DtsExplodeImmediatelyEntity',
    'DtsRangeGunSummonEntity',
    'SkillExplosiveSummonEntity',
    'SkillClientExplosiveSummonEntity',
    'SkillExplosiveServMovePolylineSummonEntity',
    'SkillWingmanExplosiveSummonEntity',
    'SkillMissileSummonEntity',
    'SkillMissileFixedDestinationSummonEntity',
))
_PB_GRENADE_RANGE_KEYS = (
    'EXPLOSION_RANGE', 'DAMAGE_RANGE', 'RANGE', 'EFFECT_RANGE',
    'RADIUS', 'EXPLODE_RADIUS', 'BOMB_RANGE',
)
_PB_GRENADE_DEFAULT_RADIUS = 120.0  # 12.0m fallback in BigWorld units (10 units = 1m)


def _pb_grenade_config():
    try:
        with open(os.path.join(_POSEIDON_DIR, 'aim_cfg.txt')) as stream:
            values = stream.read().split()
        if len(values) < 80:
            return False
        age = time.time() - float(values[42])
        return 0.0 <= age <= 5.0 and float(values[79]) >= 0.5
    except Exception as exc:
        _PB_GRENADE_STATE['error'] = 'Config: %s' % str(exc)[:100]
        return False


def _pb_grenade_read(obj, key, default=None):
    if obj is None:
        return default
    if isinstance(obj, dict):
        return obj.get(key, default)
    return getattr(obj, key, default)


def _pb_grenade_pos(entity, use_explode_pos=False):
    if use_explode_pos:
        ep = getattr(entity, 'explodePos', None)
        if ep is not None and hasattr(ep, 'x'):
            return ep
    go = getattr(entity, 'gameObject', None)
    if go is not None:
        tr = getattr(go, 'transform', None)
        if tr is not None:
            tp = getattr(tr, 'position', None)
            if tp is not None and hasattr(tp, 'x'):
                return tp
    pos = getattr(entity, 'position', None)
    if pos is not None and hasattr(pos, 'x'):
        return pos
    return getattr(entity, 'throwPos', None)


def _pb_grenade_class_name(entity):
    cls = type(entity)
    name = getattr(cls, '__name__', '')
    if name in _PB_GRENADE_CLASSES:
        return name
    for base in getattr(cls, '__mro__', ()):
        bname = getattr(base, '__name__', '')
        if bname == 'AutoRoyaleSmoke':
            return 'AutoRoyaleSmoke'
        if bname in _PB_GRENADE_CLASSES:
            return bname
    return name


def _pb_grenade_is_smoke_only(bomb_data, explode_data):
    for src in (bomb_data, explode_data):
        if src is None:
            continue
        for k in ('IS_SMOKE', 'SMOKE'):
            val = _pb_grenade_read(src, k, None)
            if val:
                return True
        for k in ('BOMB_TYPE', 'TYPE', 'NAME', 'BOMB_MODEL', 'BOMB_SFX'):
            val = _pb_grenade_read(src, k, '')
            if val and 'smoke' in str(val).lower():
                return True
    return False


def _pb_grenade_classify(class_name, bomb_data, explode_data):
    for src in (bomb_data, explode_data):
        if src is None:
            continue
        text = ' '.join(
            str(_pb_grenade_read(src, k, '') or '')
            for k in ('BOMB_TYPE', 'NAME', 'BOMB_MODEL', 'BOMB_SFX', 'EXPLODE_SFX')
        ).lower()
        if 'flash' in text or 'stun' in text or 'shanguang' in text:
            return 2, 'FLASH'
        if 'fire' in text or 'molotov' in text or 'burn' in text or 'ranshao' in text:
            return 3, 'MOLOTOV'
    if 'Flower' in class_name:
        return 3, 'HAZARD'
    if 'RangeGun' in class_name or 'Missile' in class_name:
        return 4, 'ROCKET'
    if 'Carrier' in class_name:
        return 1, 'BOMB'
    return 1, 'GRENADE'


def _pb_grenade_dicts(entity):
    ed = getattr(entity, 'explodeData', None)
    bd = getattr(entity, 'bombData', None)
    sd = getattr(entity, 'data', None)
    lp = None
    if ed is None or bd is None:
        lp = sys.modules.get('legacyProperties')
        if lp is None:
            try:
                lp = __import__('legacyProperties')
            except Exception:
                lp = None
    if bd is None and lp is not None:
        bomb_id = getattr(entity, 'bombID', None)
        if bomb_id:
            fn = getattr(lp, 'getDtsBombData', None)
            if callable(fn):
                try:
                    bd = fn(bomb_id)
                except Exception:
                    pass
    if ed is None and lp is not None:
        explode_id = getattr(entity, 'explodeID', None) or _pb_grenade_read(bd, 'EXPLODE_ID', None)
        if explode_id:
            fn = getattr(lp, 'getDtsExplodeData', None)
            if callable(fn):
                try:
                    ed = fn(explode_id)
                except Exception:
                    pass
    return ed, bd, sd


def _pb_grenade_affect_radius(entity, ed, bd, sd):
    max_range = 0.0
    has_explicit_list = False
    ranges = _pb_grenade_read(ed, 'EXPLODE_RANGE_STATE_LIST', None)
    if ranges is not None:
        has_explicit_list = True
        try:
            for item in ranges:
                r = _pb_grenade_read(item, 'RANGE', 0.0)
                if r:
                    val = float(r)
                    if not math.isnan(val) and not math.isinf(val) and val > max_range:
                        max_range = val
        except Exception:
            pass
    for src in (ed, bd, sd, entity):
        if src is None:
            continue
        for key in _PB_GRENADE_RANGE_KEYS:
            val = _pb_grenade_read(src, key, None)
            if val is None:
                continue
            try:
                fval = float(val)
                if not math.isnan(fval) and not math.isinf(fval) and fval > max_range:
                    max_range = fval
            except Exception:
                pass
    if max_range > 0.0:
        return max_range
    if _pb_grenade_is_smoke_only(bd, ed):
        return 0.0
    if has_explicit_list:
        return 0.0
    return _PB_GRENADE_DEFAULT_RADIUS


def _pb_grenade_active(entity):
    if getattr(entity, 'deadInGame', False) or getattr(entity, 'isDestroyed', False):
        return False
    if getattr(entity, 'hasExploded', False):
        timer = getattr(entity, 'damageFlowControlTimer', None)
        left = getattr(entity, 'flowLeftTime', 0.0) or 0.0
        try:
            return timer is not None and float(left) > 0.0
        except Exception:
            return False
    return True


def _pb_grenade_publish(text):
    tmp = _PB_GRENADE_PATH + '.new'
    with open(tmp, 'w') as out:
        out.write(text)
    try:
        os.rename(tmp, _PB_GRENADE_PATH)
    except OSError:
        try:
            os.remove(_PB_GRENADE_PATH)
        except OSError:
            pass
        os.rename(tmp, _PB_GRENADE_PATH)


def _pb_grenade_scan():
    me = BigWorld.player()
    if me is None:
        return '0', 0, 0
    if getattr(me, 'deadInGame', False):
        return '0', 0, 0
    ppos = _pb_grenade_pos(me, use_explode_pos=False)
    if ppos is None:
        return '0', 0, 0

    w2s_fn = globals().get('_pb_w2s_get')
    mode = 0
    project = None
    if callable(w2s_fn):
        try:
            mode, project = w2s_fn()
        except Exception:
            mode, project = 0, None

    cam = ppos
    try:
        vp = me.getViewPos()
        if vp is not None and hasattr(vp, 'x'):
            cam = vp
    except Exception:
        pass
    dir_vec = (0.0, 0.0, 1.0)
    try:
        vd = me.getViewDirection()
        if vd is not None and hasattr(vd, 'x'):
            dir_vec = (float(vd.x), float(vd.y), float(vd.z))
    except Exception:
        pass

    now = time.time()
    seen = _PB_GRENADE_STATE['seen']
    live_ids = set()
    rows = []
    scanned = 0

    entities = BigWorld.entities
    keys = list(entities.keys())
    for key in keys:
        try:
            entity = entities.get(key)
        except Exception:
            continue
        if entity is None or entity is me:
            continue
        scanned += 1
        cname = _pb_grenade_class_name(entity)
        if cname == 'AutoRoyaleSmoke':
            continue
        is_known = cname in _PB_GRENADE_CLASSES
        if not is_known:
            if not (hasattr(entity, 'explodeData') or hasattr(entity, 'explodeID') or hasattr(entity, 'bombID')):
                continue
            if not hasattr(entity, 'doExploedAndNotifyServer'):
                continue
        if not _pb_grenade_active(entity):
            continue

        ed, bd, sd = _pb_grenade_dicts(entity)
        radius_units = _pb_grenade_affect_radius(entity, ed, bd, sd)
        if radius_units <= 0.0:
            continue

        exploded = bool(getattr(entity, 'hasExploded', False))
        bpos = _pb_grenade_pos(entity, use_explode_pos=exploded)
        if bpos is None:
            continue

        dx = float(bpos.x) - float(ppos.x)
        dy = float(bpos.y) - float(ppos.y)
        dz = float(bpos.z) - float(ppos.z)
        dist_units = math.sqrt(dx * dx + dy * dy + dz * dz)
        if math.isnan(dist_units) or math.isinf(dist_units):
            continue

        # Core condition: disappear as soon as player moves outside affect/damage radius.
        if dist_units > radius_units:
            continue

        try:
            ent_id = int(getattr(entity, 'id', key) or key)
        except Exception:
            ent_id = 0
        live_ids.add(ent_id)
        if ent_id not in seen:
            seen[ent_id] = now

        rem_s = -1.0
        try:
            lifespan = getattr(entity, 'lifespan', None)
            if lifespan is not None and float(lifespan) > 0.0:
                rem_s = max(0.0, float(lifespan) - (now - seen[ent_id]))
        except Exception:
            rem_s = -1.0

        sx, sy, on = 0.0, 0.0, 0
        if mode >= 1 and callable(project):
            try:
                pt = project(bpos)
                if pt is not None:
                    px, py = float(pt[0]), float(pt[1])
                    if (not math.isnan(px) and not math.isinf(px) and abs(px) < 100000.0 and
                            not math.isnan(py) and not math.isinf(py) and abs(py) < 100000.0):
                        sx, sy, on = px, py, 1
            except Exception:
                pass

        kind, label = _pb_grenade_classify(cname, bd, ed)
        dist_m = dist_units * 0.1
        radius_m = radius_units * 0.1
        ratio = dist_units / radius_units if radius_units > 0.0 else 1.0
        rows.append((ratio, dist_m, kind, sx, sy, on, radius_m, rem_s,
                     float(bpos.x), float(bpos.y), float(bpos.z), ent_id, label))

    for stale in list(seen.keys()):
        if stale not in live_ids:
            seen.pop(stale, None)

    rows.sort(key=lambda r: (r[0], r[1]))
    hdr = '%d %.3f %.3f %.3f %.5f %.5f %.5f' % (
        int(mode), float(cam.x), float(cam.y), float(cam.z),
        dir_vec[0], dir_vec[1], dir_vec[2],
    )
    out = [hdr]
    for _, dist_m, kind, sx, sy, on, radius_m, rem_s, bx, by, bz, ent_id, label in rows[:16]:
        out.append('%d %.4f %.4f %d %.2f %.2f %.2f %.2f %.2f %.2f %d|%s' % (
            kind, sx, sy, on, dist_m, radius_m, rem_s, bx, by, bz, ent_id, label
        ))
    return '\n'.join(out), scanned, len(rows)


def _pb_grenade_loading():
    try:
        player_fn = getattr(BigWorld, 'player', None)
        player = player_fn() if callable(player_fn) else None
        if player is not None and bool(getattr(player, 'clientMapLoading', False)):
            return True
    except Exception:
        pass
    try:
        game = sys.modules.get('Globals')
        if game is not None:
            for flag in ('inLoading', 'inLoadingStage1', 'inLoadingStage2'):
                if bool(getattr(game, flag, False)):
                    return True
    except Exception:
        pass
    return False


def _pb_grenade_tick():
    delay = 0.25
    try:
        enabled = _pb_grenade_config()
        _PB_GRENADE_STATE['enabled'] = enabled
        if enabled and not _pb_grenade_loading():
            text, scanned, active = _pb_grenade_scan()
            _PB_GRENADE_STATE['scanned'] = scanned
            _PB_GRENADE_STATE['active'] = active
            _pb_grenade_publish(text)
            _PB_GRENADE_STATE['published'] = True
            delay = 0.016
        else:
            _PB_GRENADE_STATE['seen'].clear()
            _PB_GRENADE_STATE['scanned'] = 0
            _PB_GRENADE_STATE['active'] = 0
            if _PB_GRENADE_STATE['published']:
                _pb_grenade_publish('0')
                _PB_GRENADE_STATE['published'] = False
            delay = 0.25
    except Exception as exc:
        _PB_GRENADE_STATE['error'] = 'Tick: %s' % str(exc)[:100]
    try:
        BigWorld.callback(delay, _pb_grenade_tick)
    except Exception as exc:
        _PB_GRENADE_STATE['error'] = 'Schedule: %s' % str(exc)[:100]
        globals()['_PB_GRENADE_LOOP'] = False


if not globals().get('_PB_GRENADE_LOOP', False):
    globals()['_PB_GRENADE_LOOP'] = True
    _pb_grenade_tick()
)POSEIDON_GRENADE"