R"POSEIDON_BLOOD(
# -*- coding: utf-8 -*-
# ROS Hariki iOS v155: Suppress red shouji_xuewu.sfx and emit exact 3D hit points for RGB blood.
import BigWorld
import math
import os
import sys
import time

_PB_BLOOD_STATE = globals().setdefault('_PB_BLOOD_STATE', {
    'enabled': False, 'hooked': False, 'suppressed': 0, 'seq': 0,
    'seen_sfx': {}, 'dead_state': {}, 'hits': [], 'error': ''})
_PB_BLOOD_STATE.setdefault('dead_state', {})

_PB_BLOOD_SFX_KEYS = ('shouji_xuewu', 'blood_01')
_PB_BLOOD_HITS_PATH = os.path.join(_POSEIDON_DIR, '.blood_hits.txt')


def _pb_blood_enabled():
    try:
        with open(os.path.join(_POSEIDON_DIR, 'aim_cfg.txt')) as stream:
            c = stream.read().split()
        if len(c) < 79 or not 0.0 <= time.time() - float(c[42]) <= 5.0:
            return False
        return float(c[78]) >= 0.5
    except Exception:
        return False


def _pb_blood_is_red_sfx(path):
    if not path:
        return False
    try:
        low = str(path).lower().replace('\\', '/')
    except Exception:
        return False
    for key in _PB_BLOOD_SFX_KEYS:
        if key in low:
            return True
    return False


def _pb_blood_emit_hit(sfx):
    now = time.time()
    sid = id(sfx)
    prev = _PB_BLOOD_STATE['seen_sfx'].get(sid, 0.0)
    if now - prev < 0.04:
        return
    _PB_BLOOD_STATE['seen_sfx'][sid] = now
    if len(_PB_BLOOD_STATE['seen_sfx']) > 256:
        _PB_BLOOD_STATE['seen_sfx'] = {k: v for k, v in _PB_BLOOD_STATE['seen_sfx'].items() if now - v < 2.0}
    try:
        pos = getattr(sfx, 'world_position', None) or getattr(sfx, 'position', None)
        if pos is None:
            return
        # Skip unpositioned SFX at origin (0,0,0) right after world.sfx() creation.
        if abs(float(pos.x)) < 1e-3 and abs(float(pos.y)) < 1e-3 and abs(float(pos.z)) < 1e-3:
            return
        w2s = globals().get('_pb_w2s_get')
        if not callable(w2s):
            return
        mode, project = w2s()
        if mode < 1 or not callable(project):
            return
        proj = project(pos)
        if not proj:
            return
        sx, sy = float(proj[0]), float(proj[1])
        if math.isnan(sx) or math.isnan(sy) or math.isinf(sx) or math.isinf(sy):
            return
        dist = 15.0
        local = BigWorld.player()
        if local is not None:
            lp = getattr(local, 'position', None)
            if lp is not None:
                dx = float(pos.x) - float(lp.x)
                dy = float(pos.y) - float(lp.y)
                dz = float(pos.z) - float(lp.z)
                dist = max(1.0, math.sqrt(dx * dx + dy * dy + dz * dz) * 0.1)
        _PB_BLOOD_STATE['seq'] += 1
        _PB_BLOOD_STATE['hits'].append((_PB_BLOOD_STATE['seq'], int(mode), sx, sy, dist, now))
        _PB_BLOOD_STATE['hits'] = [h for h in _PB_BLOOD_STATE['hits'][-24:] if now - h[5] <= 1.0]
        tmp = _PB_BLOOD_HITS_PATH + '.new'
        with open(tmp, 'w') as f:
            for h in _PB_BLOOD_STATE['hits']:
                f.write('%d %d %.4f %.4f %.2f\n' % (h[0], h[1], h[2], h[3], h[4]))
        try:
            os.rename(tmp, _PB_BLOOD_HITS_PATH)
        except OSError:
            try:
                os.remove(_PB_BLOOD_HITS_PATH)
            except OSError:
                pass
            os.rename(tmp, _PB_BLOOD_HITS_PATH)
    except Exception as exc:
        _PB_BLOOD_STATE['error'] = 'Emit: %s' % str(exc)[:80]


def _pb_blood_hide_sfx(sfx, emit=True):
    if sfx is None:
        return
    if emit:
        _pb_blood_emit_hit(sfx)
    try:
        sfx.visible = False
    except Exception:
        pass
    try:
        sfx.alpha_percent = 0.0
    except Exception:
        pass
    if emit:
        try:
            sfx.shutdown(True)
        except Exception:
            pass
    _PB_BLOOD_STATE['suppressed'] += 1


def _pb_blood_scan_active_sfx():
    world_mod = sys.modules.get('world')
    if world_mod is None:
        return
    get_all = getattr(world_mod, 'get_all_sfx', None)
    if not callable(get_all):
        return
    try:
        all_sfx = get_all()
        if not all_sfx:
            return
        dead_state = _PB_BLOOD_STATE['dead_state']
        alive_ids = set()
        for sfx in all_sfx:
            if sfx is None:
                continue
            path = getattr(sfx, 'filename', None) or getattr(sfx, 'name', None) or ''
            if not _pb_blood_is_red_sfx(path):
                continue
            sid = id(sfx)
            alive_ids.add(sid)
            pos = getattr(sfx, 'world_position', None) or getattr(sfx, 'position', None)
            if pos is None:
                continue
            px, py, pz = float(pos.x), float(pos.y), float(pos.z)
            if abs(px) < 1e-3 and abs(py) < 1e-3 and abs(pz) < 1e-3:
                continue
            get_st = getattr(sfx, 'get_state', None)
            cur_st = int(get_st()) if callable(get_st) else None
            prev_dead = dead_state.get(sid)
            # Trigger if never shut down yet, OR if the game restarted this pooled SFX (state changed from dead_state)
            if prev_dead is None or (cur_st is not None and cur_st != prev_dead):
                _pb_blood_hide_sfx(sfx, emit=True)
                try:
                    dead_state[sid] = int(get_st()) if callable(get_st) else -999
                except Exception:
                    dead_state[sid] = -999
        if len(dead_state) > 128:
            for k in list(dead_state.keys()):
                if k not in alive_ids:
                    del dead_state[k]
    except Exception as exc:
        _PB_BLOOD_STATE['error'] = 'Scan: %s' % str(exc)[:80]


def _pb_blood_install_hooks():
    if _PB_BLOOD_STATE['hooked']:
        return
    world_mod = sys.modules.get('world')
    if world_mod is None:
        try:
            import world as world_mod
        except Exception:
            return

    def _wrap_sync(orig):
        def wrapped(path, *args, **kwargs):
            sfx = orig(path, *args, **kwargs)
            if _PB_BLOOD_STATE['enabled'] and _pb_blood_is_red_sfx(path):
                # Hide immediately, let _pb_blood_scan_active_sfx emit once positioned.
                _pb_blood_hide_sfx(sfx, emit=False)
            return sfx
        wrapped._poseidon_blood = True
        return wrapped

    def _wrap_async(orig):
        def wrapped(path, cb=None, *args, **kwargs):
            if _PB_BLOOD_STATE['enabled'] and _pb_blood_is_red_sfx(path):
                if callable(cb):
                    def _cb(sfx, *cargs, **ckwargs):
                        _pb_blood_hide_sfx(sfx)
                        return cb(sfx, *cargs, **ckwargs)
                    return orig(path, _cb, *args, **kwargs)
            return orig(path, cb, *args, **kwargs)
        wrapped._poseidon_blood = True
        return wrapped

    hooked_any = False
    for name in ('sfx', 'create_sfx'):
        orig = getattr(world_mod, name, None)
        if callable(orig) and not getattr(orig, '_poseidon_blood', False):
            try:
                setattr(world_mod, name, _wrap_sync(orig))
                hooked_any = True
            except Exception:
                pass
    orig_async = getattr(world_mod, 'create_sfx_async', None)
    if callable(orig_async) and not getattr(orig_async, '_poseidon_blood', False):
        try:
            setattr(world_mod, 'create_sfx_async', _wrap_async(orig_async))
            hooked_any = True
        except Exception:
            pass
    if hooked_any:
        _PB_BLOOD_STATE['hooked'] = True


def _pb_blood_tick():
    delay = 0.25
    try:
        _pb_blood_install_hooks()
        en = _pb_blood_enabled()
        _PB_BLOOD_STATE['enabled'] = en
        if en:
            _pb_blood_scan_active_sfx()
            delay = 0.016
    except Exception as exc:
        _PB_BLOOD_STATE['error'] = 'Tick: %s' % str(exc)[:80]
    try:
        BigWorld.callback(delay, _pb_blood_tick)
    except Exception:
        globals()['_PB_BLOOD_LOOP'] = False


if not globals().get('_PB_BLOOD_LOOP', False):
    globals()['_PB_BLOOD_LOOP'] = True
    _pb_blood_tick()
)POSEIDON_BLOOD"
