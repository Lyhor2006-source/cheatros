R"POSEIDON_LOOT(
# -*- coding: utf-8 -*-
# ROS Hariki v155 DtsProp loot ESP. Work runs only when enabled.
import BigWorld
import math
import os
import time

_PB_LOOT_STATE = globals().setdefault('_PB_LOOT_STATE', {
    'error': '', 'scanned': 0, 'matched': 0, 'published': 0,
    'scan_ms': 0.0, 'max_scan_ms': 0.0, 'last_diag': 0.0})
_PB_LOOT_TYPES = {
    'PropTypeGun': 1, 'PropTypeWildModeGun': 1,
    'PropTypeBullet': 2, 'PropTypeGunComponentAim': 3}
_PB_LOOT_PATH = os.path.join(_POSEIDON_DIR, '.loot_data.txt')


def _pb_loot_config():
    try:
        with open(os.path.join(_POSEIDON_DIR, 'aim_cfg.txt')) as stream:
            cfg = stream.read().split()
        if len(cfg) < 76 or not 0.0 <= time.time() - float(cfg[42]) <= 5.0:
            return False, 600.0
        distance = float(cfg[75])
        if math.isnan(distance) or math.isinf(distance):
            distance = 600.0
        return float(cfg[74]) >= 0.5, min(1200.0, max(50.0, distance))
    except Exception as exc:
        _PB_LOOT_STATE['error'] = 'Config: %s' % str(exc)[:100]
        return False, 600.0


def _pb_loot_publish(lines):
    path = _PB_LOOT_PATH + '.new'
    with open(path, 'w') as stream:
        stream.write('\n'.join(lines) + '\n')
    try:
        os.rename(path, _PB_LOOT_PATH)
    except OSError:
        # os.rename cannot replace an existing target on Windows host tests.
        os.remove(_PB_LOOT_PATH)
        os.rename(path, _PB_LOOT_PATH)
    _PB_LOOT_STATE['published'] = len(lines) - 1


def _pb_loot_kind(entity):
    # v155 DtsProp.propData comes from getBattleGroundPropData(propID).
    if not any(cls.__name__ in ('DtsProp', 'DtsPropDisplay')
               for cls in type(entity).__mro__):
        return 0
    data = entity.propData
    return _PB_LOOT_TYPES.get(data.PROP_TYPE.__class__.__name__, 0)


def _pb_loot_scan(max_distance):
    local = BigWorld.player()
    if local is None:
        return ['0']
    world_to_screen = globals().get('_pb_w2s_get')
    if not callable(world_to_screen):
        _PB_LOOT_STATE['error'] = 'World-to-screen resolver unavailable'
        return ['0']
    mode, project = world_to_screen()
    if mode < 1 or not callable(project):
        return ['0']
    origin = local.position
    limit_sq = (max_distance * 10.0) ** 2
    candidates = []
    scanned = 0
    matched = 0
    entities = BigWorld.entities
    iterator = entities.itervalues() if hasattr(entities, 'itervalues') else iter(entities.values())
    for entity in iterator:
        if scanned >= 512:
            break
        scanned += 1
        try:
            kind = _pb_loot_kind(entity)
            if not kind:
                continue
            position = entity.position
            dx = position.x - origin.x
            dy = position.y - origin.y
            dz = position.z - origin.z
            distance_sq = dx * dx + dy * dy + dz * dz
            if not 0.0 <= distance_sq <= limit_sq:
                continue
            matched += 1
            candidates.append((distance_sq, kind, entity))
        except Exception:
            continue
    _PB_LOOT_STATE['scanned'] = scanned
    _PB_LOOT_STATE['matched'] = matched
    candidates.sort(key=lambda row: row[0])
    rows = []
    for distance_sq, kind, entity in candidates[:80]:
        if len(rows) >= 48:
            break
        try:
            position = entity.position
            point = project(position)
            if point is None:
                continue
            x, y = float(point[0]), float(point[1])
            if not all(not math.isnan(v) and not math.isinf(v) and abs(v) < 100000.0
                       for v in (x, y)):
                continue
            prop_id = int(entity.propID)
            distance = distance_sq ** 0.5 * 0.1
            rows.append('%d %.4f %.4f %.2f %d' %
                        (kind, x, y, distance, prop_id))
        except Exception:
            continue
    return [str(int(mode))] + rows


def _pb_loot_diagnostics(now):
    if now - _PB_LOOT_STATE['last_diag'] < 2.0:
        return
    _PB_LOOT_STATE['last_diag'] = now
    try:
        import json
        path = os.path.join(_POSEIDON_DIR, 'loot-esp-state.json')
        with open(path + '.new', 'w') as stream:
            json.dump(dict(_PB_LOOT_STATE, updated=now), stream)
        os.rename(path + '.new', path)
    except Exception:
        pass


def _pb_loot_tick():
    delay = 1.0
    try:
        enabled, max_distance = _pb_loot_config()
        if enabled:
            started = time.time()
            rows = _pb_loot_scan(max_distance)
            elapsed_ms = (time.time() - started) * 1000.0
            _PB_LOOT_STATE['scan_ms'] = round(elapsed_ms, 3)
            _PB_LOOT_STATE['max_scan_ms'] = max(_PB_LOOT_STATE['max_scan_ms'], elapsed_ms)
            delay = 0.7 if elapsed_ms > 8.0 else 0.35
            _pb_loot_publish(rows)
        else:
            _PB_LOOT_STATE['scanned'] = 0
            _PB_LOOT_STATE['matched'] = 0
            _PB_LOOT_STATE['scan_ms'] = 0.0
            if _PB_LOOT_STATE['published']:
                _pb_loot_publish(['0'])
        _pb_loot_diagnostics(time.time())
    except Exception as exc:
        _PB_LOOT_STATE['error'] = 'Tick: %s' % str(exc)[:100]
    try:
        BigWorld.callback(delay, _pb_loot_tick)
    except Exception as exc:
        _PB_LOOT_STATE['error'] = 'Schedule: %s' % str(exc)[:100]
        globals()['_PB_LOOT_LOOP'] = False


if not globals().get('_PB_LOOT_LOOP', False):
    globals()['_PB_LOOT_LOOP'] = True
    _pb_loot_tick()
)POSEIDON_LOOT"
