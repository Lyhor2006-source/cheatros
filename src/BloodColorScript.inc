R"POSEIDON_BLOOD(
# -*- coding: utf-8 -*-
# ROS Hariki iOS v155: RGB Blood via verified world.get_all_sfx() + sfx_general_new.nfx uniforms.
import BigWorld
import os
import sys
import time

_PB_BLOOD_STATE = globals().setdefault('_PB_BLOOD_STATE', {
    'enabled': False, 'rainbow': False, 'rgb': (0.0, 1.0, 0.4),
    'hooked': False, 'tinted': 0, 'last_paths': [], 'error': ''})

_PB_BLOOD_INCLUDE = ('blood', 'xue', 'beiji', 'hit', 'flesh', 'headshot',
                     'wound', 'hurt', 'shouji', 'jizhong', 'bleed', 'splat')
_PB_BLOOD_EXCLUDE = ('muzzle', 'fire', 'smoke', 'water', 'ground', 'dirt', 'stone',
                     'metal', 'wood', 'glass', 'car', 'vehicle', 'bomb', 'grenade',
                     'explode', 'scope', 'ui_', 'lobby', 'foot', 'step', 'spark',
                     'grass', 'sand', 'snow', 'wall', 'concrete', 'tree', 'leaf',
                     'bullet_fly', 'trail', 'shell', 'reload')


def _pb_blood_config():
    try:
        with open(os.path.join(_POSEIDON_DIR, 'aim_cfg.txt')) as stream:
            c = stream.read().split()
        if len(c) < 83 or not 0.0 <= time.time() - float(c[42]) <= 5.0:
            return False, False, (0.0, 1.0, 0.4)
        en = float(c[78]) >= 0.5
        rb = float(c[79]) >= 0.5
        r = max(0.0, min(1.0, float(c[80])))
        g = max(0.0, min(1.0, float(c[81])))
        b = max(0.0, min(1.0, float(c[82])))
        return en, rb, (r, g, b)
    except Exception:
        return False, False, (0.0, 1.0, 0.4)


def _pb_blood_hsv_to_rgb(h):
    h = h % 1.0
    i = int(h * 6.0)
    f = h * 6.0 - i
    q = 1.0 - f
    i = i % 6
    if i == 0: return (1.0, f, 0.0)
    if i == 1: return (q, 1.0, 0.0)
    if i == 2: return (0.0, 1.0, f)
    if i == 3: return (0.0, q, 1.0)
    if i == 4: return (f, 0.0, 1.0)
    return (1.0, 0.0, q)


def _pb_blood_current_rgb():
    if _PB_BLOOD_STATE['rainbow']:
        return _pb_blood_hsv_to_rgb(time.time() * 0.65)
    return _PB_BLOOD_STATE['rgb']


def _pb_blood_is_hit_sfx(path):
    if not path:
        return False
    try:
        low = str(path).lower().replace('\\', '/')
    except Exception:
        return False
    for bad in _PB_BLOOD_EXCLUDE:
        if bad in low:
            return False
    for good in _PB_BLOOD_INCLUDE:
        if good in low:
            return True
    return False


def _pb_blood_make_vec4(r, g, b, a=1.0):
    try:
        import math3d
        v4 = getattr(math3d, 'vector4', None)
        if callable(v4):
            return v4(float(r), float(g), float(b), float(a))
    except Exception:
        pass
    return (float(r), float(g), float(b), float(a))


def _pb_blood_tint_sfx(sfx):
    if sfx is None or not _PB_BLOOD_STATE['enabled']:
        return
    r, g, b = _pb_blood_current_rgb()
    vec4_val = _pb_blood_make_vec4(r, g, b, 1.0)
    tup_val = (float(r), float(g), float(b), 1.0)
    try:
        get_count = getattr(sfx, 'get_subfx_count', None)
        get_mat = getattr(sfx, 'get_material', None)
        if not callable(get_count) or not callable(get_mat):
            return
        count = int(get_count())
        tinted_any = False
        for idx in range(min(count, 32)):
            try:
                mat = get_mat(idx)
            except Exception:
                continue
            if mat is None:
                continue
            set_var = getattr(mat, 'set_var', None)
            if not callable(set_var):
                continue
            # sfx_general_new.nfx verified uniforms: color (vec4), fx_color (vec4), diffuse_add (float)
            try:
                set_var('diffuse_add', 0.85)
            except Exception:
                pass
            for vname in ('color', 'fx_color', 'u_effectColor'):
                ok = False
                try:
                    set_var(vname, vec4_val)
                    ok = True
                except Exception:
                    try:
                        set_var(vname, tup_val)
                        ok = True
                    except Exception:
                        pass
                if ok:
                    tinted_any = True
        if tinted_any:
            _PB_BLOOD_STATE['tinted'] += 1
    except Exception as exc:
        _PB_BLOOD_STATE['error'] = 'Tint: %s' % str(exc)[:80]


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
        for sfx in all_sfx:
            if sfx is None:
                continue
            path = getattr(sfx, 'filename', None) or getattr(sfx, 'name', None) or ''
            if _pb_blood_is_hit_sfx(path):
                _pb_blood_tint_sfx(sfx)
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
            if _PB_BLOOD_STATE['enabled'] and _pb_blood_is_hit_sfx(path):
                _pb_blood_tint_sfx(sfx)
            return sfx
        wrapped._poseidon_blood = True
        return wrapped

    def _wrap_async(orig):
        def wrapped(path, cb=None, *args, **kwargs):
            if _PB_BLOOD_STATE['enabled'] and callable(cb) and _pb_blood_is_hit_sfx(path):
                def _cb(sfx, *cargs, **ckwargs):
                    _pb_blood_tint_sfx(sfx)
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
        en, rb, rgb = _pb_blood_config()
        _PB_BLOOD_STATE['enabled'] = en
        _PB_BLOOD_STATE['rainbow'] = rb
        _PB_BLOOD_STATE['rgb'] = rgb
        if en:
            _pb_blood_scan_active_sfx()
            delay = 0.05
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
