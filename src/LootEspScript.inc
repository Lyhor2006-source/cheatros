R"POSEIDON_LOOT(
# -*- coding: utf-8 -*-
# ROS Hariki v155 DtsProp loot ESP. Work runs only when enabled.
import BigWorld
import math
import os
import time

_PB_LOOT_STATE = globals().setdefault('_PB_LOOT_STATE', {
    'error': '', 'scanned': 0, 'matched': 0, 'published': 0, 'teleported': 0,
    'scan_ms': 0.0, 'max_scan_ms': 0.0, 'last_diag': 0.0})
_PB_LOOT_TYPES = {
    'PropTypeGun': 1, 'PropTypeWildModeGun': 1,
    'PropTypeBullet': 2, 'PropTypeGunComponentAim': 3}
_PB_LOOT_PATH = os.path.join(_POSEIDON_DIR, '.loot_data.txt')
_PB_LOOT_CATALOG_PATH = os.path.join(_POSEIDON_DIR, '.loot_catalog.txt')
_PB_LOOT_CATALOG = globals().setdefault('_PB_LOOT_CATALOG', {})
_PB_LOOT_ORIG_POS = globals().setdefault('_PB_LOOT_ORIG_POS', {})
_PB_LOOT_TP_LAST = [0.0]
_PB_LOOT_TP_INTERVAL = 0.25
_PB_LOOT_TP_BATCH = 6


def _pb_loot_load_catalog():
    if _PB_LOOT_CATALOG:
        return
    try:
        with open(_PB_LOOT_CATALOG_PATH) as stream:
            for line in stream:
                if len(_PB_LOOT_CATALOG) >= 512:
                    break
                fields = line.strip().split('|', 1)
                if len(fields) != 2:
                    continue
                kind, prop_id = [int(value) for value in fields[0].split()]
                if kind in (1, 2, 3) and prop_id > 0:
                    _PB_LOOT_CATALOG[prop_id] = (kind, fields[1][:40])
    except (IOError, OSError):
        pass


def _pb_loot_name(prop_id, kind):
    fallback = ('Gun', 'Ammo', 'Scope')[kind - 1] + ' #' + str(prop_id)
    try:
        import dts_appearance_utils
        name = dts_appearance_utils.getDtsPropName(prop_id)
        if hasattr(name, 'encode'):
            name = name.encode('ascii', 'ignore')
        if not isinstance(name, str):
            name = name.decode('ascii', 'ignore')
        name = ''.join(ch for ch in name if 32 <= ord(ch) < 127 and ch != '|')[:40].strip()
        return name or fallback
    except Exception:
        return fallback


def _pb_loot_register(prop_id, kind):
    if prop_id in _PB_LOOT_CATALOG or len(_PB_LOOT_CATALOG) >= 512:
        return
    _PB_LOOT_CATALOG[prop_id] = (kind, _pb_loot_name(prop_id, kind))
    _PB_LOOT_STATE['catalog_dirty'] = True


def _pb_loot_write_catalog():
    path = _PB_LOOT_CATALOG_PATH + '.new'
    with open(path, 'w') as stream:
        for prop_id, (kind, name) in sorted(_PB_LOOT_CATALOG.items(),
                                            key=lambda row: (row[1][0], row[1][1], row[0])):
            stream.write('%d %d|%s\n' % (kind, prop_id, name))
    try:
        os.rename(path, _PB_LOOT_CATALOG_PATH)
    except OSError:
        os.remove(_PB_LOOT_CATALOG_PATH)
        os.rename(path, _PB_LOOT_CATALOG_PATH)
    _PB_LOOT_STATE['catalog_dirty'] = False


def _pb_loot_selection():
    try:
        with open(os.path.join(_POSEIDON_DIR, '.loot_select.txt')) as stream:
            return set(int(value) for value in stream.read().split()[:512]
                       if int(value) > 0)
    except Exception:
        return set()


def _pb_loot_config():
    try:
        with open(os.path.join(_POSEIDON_DIR, 'aim_cfg.txt')) as stream:
            cfg = stream.read().split()
        if len(cfg) < 76 or not 0.0 <= time.time() - float(cfg[42]) <= 5.0:
            return False, 600.0, False
        distance = float(cfg[75])
        if math.isnan(distance) or math.isinf(distance):
            distance = 600.0
        teleport = len(cfg) >= 77 and float(cfg[76]) >= 0.5
        return float(cfg[74]) >= 0.5, min(1200.0, max(50.0, distance)), teleport
    except Exception as exc:
        _PB_LOOT_STATE['error'] = 'Config: %s' % str(exc)[:100]
        return False, 600.0, False


def _pb_loot_make_vec(template, x, y, z):
    if template is not None:
        try:
            return type(template)(x, y, z)
        except Exception:
            pass
    try:
        from libclaudia import Vector3
        return Vector3(x, y, z)
    except Exception:
        return (x, y, z)


def _pb_loot_set_pos(entity, tx, ty, tz):
    moved = False
    try:
        entity.position = _pb_loot_make_vec(getattr(entity, 'position', None), tx, ty, tz)
        moved = True
    except Exception:
        pass
    try:
        game_obj = getattr(entity, 'gameObject', None)
        transform = getattr(game_obj, 'transform', None) if game_obj is not None else None
        if transform is not None:
            transform.position = _pb_loot_make_vec(getattr(transform, 'position', None), tx, ty, tz)
            moved = True
    except Exception:
        pass
    try:
        model = getattr(entity, 'model', None)
        if model is not None and hasattr(model, 'position'):
            model.position = _pb_loot_make_vec(getattr(model, 'position', None), tx, ty, tz)
            moved = True
    except Exception:
        pass
    return moved


def _pb_loot_restore_all():
    if not _PB_LOOT_ORIG_POS:
        return
    for entity, (ox, oy, oz) in list(_PB_LOOT_ORIG_POS.values()):
        try:
            _pb_loot_set_pos(entity, ox, oy, oz)
        except Exception:
            pass
    _PB_LOOT_ORIG_POS.clear()
    _PB_LOOT_STATE['teleported'] = 0


def _pb_loot_teleport_entity(entity, origin):
    key = id(entity)
    if key not in _PB_LOOT_ORIG_POS:
        pos = entity.position
        _PB_LOOT_ORIG_POS[key] = (entity, (float(pos.x), float(pos.y), float(pos.z)))
    # Spread items slightly around player feet instead of stacking at one exact coordinate.
    angle = (key % 360) * (math.pi / 180.0)
    radius = 3.5 + (key % 5) * 0.8  # 0.35m..0.67m in BigWorld units (10 units = 1m)
    tx = float(origin.x) + math.cos(angle) * radius
    ty = float(origin.y)
    tz = float(origin.z) + math.sin(angle) * radius
    return _pb_loot_set_pos(entity, tx, ty, tz)


def _pb_loot_teleport_scan(max_distance, selected):
    local = BigWorld.player()
    if local is None:
        _PB_LOOT_STATE['teleported'] = 0
        return 0
    origin = local.position
    limit_sq = (max_distance * 10.0) ** 2
    near_sq = 12.0 ** 2  # Skip items already within 1.2m of player
    scanned = 0
    candidates = []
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
            prop_id = int(entity.propID)
            if prop_id <= 0:
                continue
            _pb_loot_register(prop_id, kind)
            if selected and prop_id not in selected:
                continue
            position = entity.position
            dx = position.x - origin.x
            dy = position.y - origin.y
            dz = position.z - origin.z
            distance_sq = dx * dx + dy * dy + dz * dz
            if distance_sq <= near_sq or distance_sq > limit_sq:
                continue
            candidates.append((distance_sq, entity))
        except Exception:
            continue
    candidates.sort(key=lambda row: row[0])
    teleported = 0
    for _, entity in candidates[:_PB_LOOT_TP_BATCH]:
        try:
            if _pb_loot_teleport_entity(entity, origin):
                teleported += 1
        except Exception:
            continue
    _PB_LOOT_STATE['teleported'] = teleported
    return teleported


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


def _pb_loot_scan(max_distance, selected):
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
            prop_id = int(entity.propID)
            if prop_id <= 0:
                continue
            _pb_loot_register(prop_id, kind)
            if prop_id not in selected:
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
    del _PB_LOOT_CACHE[:]
    for _, kind, entity in candidates[:80]:
        _PB_LOOT_CACHE.append((kind, entity))
    return _pb_loot_project_candidates(candidates, mode, project)


_PB_LOOT_CACHE = []
_PB_LOOT_CACHE_META = [0.0, None, None]  # [last_scan_ts, max_distance, selected_len]


def _pb_loot_project_candidates(candidates, mode, project):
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
            name = _PB_LOOT_CATALOG[prop_id][1]
            rows.append('%d %.4f %.4f %.2f %d|%s' %
                        (kind, x, y, distance, prop_id, name))
        except Exception:
            continue
    return [str(int(mode))] + rows


def _pb_loot_reproject(max_distance):
    local = BigWorld.player()
    if local is None or not _PB_LOOT_CACHE:
        return ['0']
    world_to_screen = globals().get('_pb_w2s_get')
    if not callable(world_to_screen):
        return ['0']
    mode, project = world_to_screen()
    if mode < 1 or not callable(project):
        return ['0']
    origin = local.position
    limit_sq = (max_distance * 10.0) ** 2
    fresh = []
    for kind, entity in _PB_LOOT_CACHE:
        try:
            position = entity.position
            dx = position.x - origin.x
            dy = position.y - origin.y
            dz = position.z - origin.z
            distance_sq = dx * dx + dy * dy + dz * dz
            if 0.0 <= distance_sq <= limit_sq:
                fresh.append((distance_sq, kind, entity))
        except Exception:
            continue
    return _pb_loot_project_candidates(fresh, mode, project)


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
        enabled, max_distance, teleport = _pb_loot_config()
        started = time.time()
        selected = _pb_loot_selection() if (enabled or teleport) else set()
        if teleport:
            if started - _PB_LOOT_TP_LAST[0] >= _PB_LOOT_TP_INTERVAL:
                _PB_LOOT_TP_LAST[0] = started
                _pb_loot_teleport_scan(max_distance, selected)
                if _PB_LOOT_STATE.get('catalog_dirty'):
                    _pb_loot_write_catalog()
        else:
            _PB_LOOT_TP_LAST[0] = 0.0
            _pb_loot_restore_all()
        if enabled:
            need_rescan = (
                started - _PB_LOOT_CACHE_META[0] >= 0.40 or
                _PB_LOOT_CACHE_META[1] != max_distance or
                _PB_LOOT_CACHE_META[2] != len(selected) or
                not _PB_LOOT_CACHE
            )
            if need_rescan:
                rows = _pb_loot_scan(max_distance, selected)
                _PB_LOOT_CACHE_META[0] = started
                _PB_LOOT_CACHE_META[1] = max_distance
                _PB_LOOT_CACHE_META[2] = len(selected)
                if _PB_LOOT_STATE.get('catalog_dirty'):
                    _pb_loot_write_catalog()
                _PB_LOOT_STATE['catalog_count'] = len(_PB_LOOT_CATALOG)
                _PB_LOOT_STATE['selected_count'] = len(selected)
            else:
                rows = _pb_loot_reproject(max_distance)
            elapsed_ms = (time.time() - started) * 1000.0
            _PB_LOOT_STATE['scan_ms'] = round(elapsed_ms, 3)
            _PB_LOOT_STATE['max_scan_ms'] = max(_PB_LOOT_STATE['max_scan_ms'], elapsed_ms)
            delay = 0.033 if elapsed_ms > 6.0 else 0.016
            _pb_loot_publish(rows)
        else:
            del _PB_LOOT_CACHE[:]
            _PB_LOOT_CACHE_META[0] = 0.0
            _PB_LOOT_STATE['scanned'] = 0
            _PB_LOOT_STATE['matched'] = 0
            _PB_LOOT_STATE['scan_ms'] = 0.0
            delay = 0.15 if teleport else 0.5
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
    _pb_loot_load_catalog()
    globals()['_PB_LOOT_LOOP'] = True
    _pb_loot_tick()
)POSEIDON_LOOT"
