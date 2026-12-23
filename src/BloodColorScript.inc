R"POSEIDON_BLOOD(
# -*- coding: utf-8 -*-
# ROS Hariki iOS v155: Suppress hardcoded red shouji_xuewu.sfx (blendadd.nfx) when RGB Blood is ON.
import BigWorld
import os
import sys
import time

_PB_BLOOD_STATE = globals().setdefault('_PB_BLOOD_STATE', {
    'enabled': False, 'hooked': False, 'suppressed': 0, 'error': ''})

_PB_BLOOD_SFX_KEYS = ('shouji_xuewu', 'blood_01', 'blood_screen', 'blood_zhujue')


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


def _pb_blood_hide_sfx(sfx):
    if sfx is None:
        return
    try:
        sfx.visible = False
    except Exception:
        pass
    try:
        sfx.alpha_percent = 0.0
    except Exception:
        pass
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
        for sfx in all_sfx:
            if sfx is None:
                continue
            path = getattr(sfx, 'filename', None) or getattr(sfx, 'name', None) or ''
            if _pb_blood_is_red_sfx(path):
                _pb_blood_hide_sfx(sfx)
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
                _pb_blood_hide_sfx(sfx)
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
            delay = 0.033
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
