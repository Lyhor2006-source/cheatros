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
_PB_LOOT_TP_ACTIVE = globals().setdefault('_PB_LOOT_TP_ACTIVE', {})
_PB_LOOT_TP_HOOKED = globals().setdefault('_PB_LOOT_TP_HOOKED', set())
_PB_LOOT_TP_PROP_HOOKED = globals().setdefault('_PB_LOOT_TP_PROP_HOOKED', set())
_PB_LOOT_TP_BLINKING = [False]
_PB_LOOT_TP_ENABLED = [False]
_PB_LOOT_TP_LAST = [0.0]
_PB_LOOT_TP_INTERVAL = 0.25
_PB_LOOT_TP_BATCH = 32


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
    # Move visual transform/model only when present so DtsProp.position keeps its true server coordinate.
    moved = False
    has_visual = False
    try:
        game_obj = getattr(entity, 'gameObject', None)
        transform = getattr(game_obj, 'transform', None) if game_obj is not None else None
        if transform is not None:
            has_visual = True
            transform.position = _pb_loot_make_vec(getattr(transform, 'position', None), tx, ty, tz)
            moved = True
    except Exception:
        pass
    try:
        model = getattr(entity, 'model', None)
        if model is not None and hasattr(model, 'position'):
            has_visual = True
            model.position = _pb_loot_make_vec(getattr(model, 'position', None), tx, ty, tz)
            moved = True
    except Exception:
        pass
    if not has_visual:
        try:
            entity.position = _pb_loot_make_vec(getattr(entity, 'position', None), tx, ty, tz)
            moved = True
        except Exception:
            pass
    return moved


def _pb_loot_read_visual_pos(entity):
    try:
        game_obj = getattr(entity, 'gameObject', None)
        transform = getattr(game_obj, 'transform', None) if game_obj is not None else None
        if transform is not None:
            pos = transform.position
            return float(pos.x), float(pos.y), float(pos.z)
    except Exception:
        pass
    pos = entity.position
    return float(pos.x), float(pos.y), float(pos.z)


def _pb_loot_refresh_pickup_ui(local):
    if local is None:
        return
    for name in ('refreshDtsPackage', 'refreshNearbyPopupItem'):
        fn = getattr(local, name, None)
        if callable(fn):
            try:
                fn()
                return
            except Exception:
                pass


def _pb_loot_hook_ground_props(local):
    if local is None:
        return
    target_cls = None
    for cls in type(local).__mro__:
        if 'getGroundProps' in cls.__dict__:
            target_cls = cls
            break
    if target_cls is None or target_cls in _PB_LOOT_TP_HOOKED:
        return
    original = getattr(target_cls, 'getGroundProps', None)
    if not callable(original) or getattr(original, '_poseidon_loot_tp', False):
        _PB_LOOT_TP_HOOKED.add(target_cls)
        return

    def wrapped(self, *args, **kwargs):
        result = original(self, *args, **kwargs)
        if not _PB_LOOT_TP_ENABLED[0] or not _PB_LOOT_TP_ACTIVE:
            return result
        items = list(result) if result else []
        seen = set(id(ent) for ent in items)
        live = set(id(ent) for ent in (
            BigWorld.entities.itervalues() if hasattr(BigWorld.entities, 'itervalues')
            else BigWorld.entities.values()))
        for key, ent in list(_PB_LOOT_TP_ACTIVE.items()):
            if key not in live or not _pb_loot_amount_ok(ent):
                _PB_LOOT_TP_ACTIVE.pop(key, None)
                continue
            if key not in seen:
                items.append(ent)
                seen.add(key)
        return items

    wrapped._poseidon_loot_tp = True
    try:
        setattr(target_cls, 'getGroundProps', wrapped)
        _PB_LOOT_TP_HOOKED.add(target_cls)
    except Exception as exc:
        _PB_LOOT_STATE['error'] = 'Hook getGroundProps: %s' % str(exc)[:80]


def _pb_loot_amount_ok(entity):
    # Python 2.7 treats None <= 0 as True; allow missing/None amount and reject explicit <= 0.
    amt = getattr(entity, 'amount', 1)
    return amt is None or amt > 0


def _pb_loot_move_player(local, x, y, z):
    # v155 Avatar.onTeleport moves local player via local.moveUnit.setCharacterPosNoTeleport(vec).
    vec = _pb_loot_make_vec(getattr(local, 'position', None), x, y, z)
    moved = False
    try:
        mu = getattr(local, 'moveUnit', None)
        if mu is not None:
            setter = getattr(mu, 'setCharacterPosNoTeleport', None)
            if callable(setter):
                setter(vec)
                moved = True
            else:
                ch = getattr(mu, 'character', None)
                if ch is not None:
                    offset = float(getattr(mu, '_offsetHeight', 0.0) or 0.0)
                    ch.position = _pb_loot_make_vec(getattr(ch, 'position', None), x, y + offset, z)
                    moved = True
    except Exception:
        pass
    try:
        go = getattr(local, 'gameObject', None)
        transform = getattr(go, 'transform', None) if go is not None else None
        if transform is not None:
            transform.position = _pb_loot_make_vec(getattr(transform, 'position', None), x, y, z)
            moved = True
    except Exception:
        pass
    try:
        local.position = vec
        moved = True
    except Exception:
        pass
    return moved


def _pb_loot_hook_try_pickup(entity):
    target_cls = None
    for cls in type(entity).__mro__:
        if 'tryPickUp' in cls.__dict__:
            target_cls = cls
            break
    if target_cls is None or target_cls in _PB_LOOT_TP_PROP_HOOKED:
        return
    original = getattr(target_cls, 'tryPickUp', None)
    if not callable(original) or getattr(original, '_poseidon_loot_tp_pick', False):
        _PB_LOOT_TP_PROP_HOOKED.add(target_cls)
        return

    def wrapped(self, *args, **kwargs):
        key = id(self)
        local = BigWorld.player()
        if (not _PB_LOOT_TP_ENABLED[0] or key not in _PB_LOOT_TP_ACTIVE or
                local is None or _PB_LOOT_TP_BLINKING[0]):
            return original(self, *args, **kwargs)
        try:
            ppos = local.position
            orig_entry = _PB_LOOT_ORIG_POS.get(key)
            if orig_entry is not None:
                tx, ty, tz = orig_entry[1]
            else:
                epos = self.position
                tx, ty, tz = float(epos.x), float(epos.y), float(epos.z)
            dx = tx - float(ppos.x)
            dy = ty - float(ppos.y)
            dz = tz - float(ppos.z)
            # If server-side prop is already within ~3.5m, pick up directly.
            if dx * dx + dy * dy + dz * dz <= 35.0 ** 2:
                return original(self, *args, **kwargs)
            saved = (float(ppos.x), float(ppos.y), float(ppos.z))
            target = (tx, ty, tz)
        except Exception:
            return original(self, *args, **kwargs)

        _PB_LOOT_TP_BLINKING[0] = True
        _pb_loot_move_player(local, target[0], target[1], target[2])

        def do_return():
            try:
                cur = BigWorld.player()
                if cur is not None:
                    _pb_loot_move_player(cur, saved[0], saved[1], saved[2])
            finally:
                _PB_LOOT_TP_BLINKING[0] = False

        def do_pickup():
            try:
                original(self, *args, **kwargs)
            except Exception as exc:
                _PB_LOOT_STATE['error'] = 'Pick: %s' % str(exc)[:80]
            try:
                BigWorld.callback(0.12, do_return)
            except Exception:
                do_return()

        try:
            # 150ms lets BigWorld's 10Hz volatile position sync land on server before cell.tryPickUp.
            BigWorld.callback(0.15, do_pickup)
            return True
        except Exception:
            _PB_LOOT_TP_BLINKING[0] = False
            return original(self, *args, **kwargs)

    wrapped._poseidon_loot_tp_pick = True
    try:
        setattr(target_cls, 'tryPickUp', wrapped)
        _PB_LOOT_TP_PROP_HOOKED.add(target_cls)
    except Exception as exc:
        _PB_LOOT_STATE['error'] = 'Hook tryPickUp: %s' % str(exc)[:80]


def _pb_loot_restore_all():
    had_items = bool(_PB_LOOT_ORIG_POS or _PB_LOOT_TP_ACTIVE)
    _PB_LOOT_TP_ACTIVE.clear()
    for entity, (ox, oy, oz) in list(_PB_LOOT_ORIG_POS.values()):
        try:
            _pb_loot_set_pos(entity, ox, oy, oz)
        except Exception:
            pass
    _PB_LOOT_ORIG_POS.clear()
    _PB_LOOT_STATE['teleported'] = 0
    if had_items:
        _pb_loot_refresh_pickup_ui(BigWorld.player())


def _pb_loot_teleport_entity(entity, origin):
    _pb_loot_hook_try_pickup(entity)
    key = id(entity)
    if key not in _PB_LOOT_ORIG_POS:
        # Always snapshot the true server-side entity.position before moving visual transform/model.
        try:
            pos = entity.position
            orig = (float(pos.x), float(pos.y), float(pos.z))
        except Exception:
            orig = _pb_loot_read_visual_pos(entity)
        _PB_LOOT_ORIG_POS[key] = (entity, orig)
    # Spread items slightly around player feet instead of stacking at one exact coordinate.
    angle = (key % 360) * (math.pi / 180.0)
    radius = 3.5 + (key % 5) * 0.8  # 0.35m..0.67m in BigWorld units (10 units = 1m)
    tx = float(origin.x) + math.cos(angle) * radius
    ty = float(origin.y)
    tz = float(origin.z) + math.sin(angle) * radius
    moved = _pb_loot_set_pos(entity, tx, ty, tz)
    _PB_LOOT_TP_ACTIVE[key] = entity
    return moved


def _pb_loot_teleport_scan(max_distance, selected):
    local = BigWorld.player()
    if local is None:
        _PB_LOOT_TP_ACTIVE.clear()
        _PB_LOOT_STATE['teleported'] = 0
        return 0
    _pb_loot_hook_ground_props(local)
    origin = local.position
    limit_sq = (max_distance * 10.0) ** 2
    stay_sq = 30.0 ** 2  # Keep already-pulled props steady while within 3m of player
    scanned = 0
    candidates = []
    live_keys = set()
    entities = BigWorld.entities
    iterator = entities.itervalues() if hasattr(entities, 'itervalues') else iter(entities.values())
    for entity in iterator:
        if scanned >= 2048:
            break
        scanned += 1
        try:
            kind = _pb_loot_kind(entity)
            if not kind:
                continue
            prop_id = int(entity.propID)
            if prop_id <= 0 or not _pb_loot_amount_ok(entity):
                continue
            _pb_loot_register(prop_id, kind)
            if selected and prop_id not in selected:
                continue
            key = id(entity)
            position = entity.position
            dx = position.x - origin.x
            dy = position.y - origin.y
            dz = position.z - origin.z
            distance_sq = dx * dx + dy * dy + dz * dz
            if distance_sq > limit_sq:
                continue
            live_keys.add(key)
            if key in _PB_LOOT_TP_ACTIVE:
                vx, vy, vz = _pb_loot_read_visual_pos(entity)
                vdx = vx - origin.x
                vdy = vy - origin.y
                vdz = vz - origin.z
                if vdx * vdx + vdy * vdy + vdz * vdz <= stay_sq:
                    continue
            candidates.append((distance_sq, entity))
        except Exception:
            continue
    prev_keys = set(_PB_LOOT_TP_ACTIVE.keys())
    for stale in prev_keys - live_keys:
        _PB_LOOT_TP_ACTIVE.pop(stale, None)
    candidates.sort(key=lambda row: row[0])
    for _, entity in candidates[:_PB_LOOT_TP_BATCH]:
        try:
            _pb_loot_teleport_entity(entity, origin)
        except Exception:
            continue
    _PB_LOOT_STATE['teleported'] = len(_PB_LOOT_TP_ACTIVE)
    if set(_PB_LOOT_TP_ACTIVE.keys()) != prev_keys:
        _pb_loot_refresh_pickup_ui(local)
    return len(_PB_LOOT_TP_ACTIVE)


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
    if not any(cls.__name__ in ('DtsProp', 'DtsPropDisplay', 'DtsPropRegeneration', 'AutoRoyaleProp')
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
        was_tp = _PB_LOOT_TP_ENABLED[0]
        _PB_LOOT_TP_ENABLED[0] = teleport
        if teleport:
            if not was_tp or started - _PB_LOOT_TP_LAST[0] >= _PB_LOOT_TP_INTERVAL:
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
