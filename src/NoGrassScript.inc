R"POSEIDON_NOGRASS(
# -*- coding: utf-8 -*-
# ROS Hariki iOS v155: No Grass using verified landscape detail, meadow, and vegetation APIs.
import BigWorld
import json
import os
import time

_PB_NOGRASS_STATE = globals().setdefault('_PB_NOGRASS_STATE', {
    'enabled': False, 'error': '', 'applied': [], 'scene_id': 0,
    'orig_detail': None, 'orig_retain': None, 'orig_detail_range': None,
    'orig_meadow_range': None, 'orig_meadow_sys_range': None,
    'orig_veg_enable': None, 'orig_veg_density': None, 'orig_veg_range': None,
    'last_diag': 0.0})


def _pb_nograss_config():
    try:
        with open(os.path.join(_POSEIDON_DIR, 'aim_cfg.txt')) as stream:
            values = stream.read().split()
        if len(values) < 78:
            return False
        age = time.time() - float(values[42])
        return 0.0 <= age <= 5.0 and float(values[77]) >= 0.5
    except Exception as exc:
        _PB_NOGRASS_STATE['error'] = 'Config: %s' % str(exc)[:100]
        return False


def _pb_nograss_get_scene():
    try:
        import world
        get_scene = getattr(world, 'get_active_scene', None)
        scene = get_scene() if callable(get_scene) else None
        if scene is not None:
            return scene
    except Exception:
        pass
    try:
        import libclaudia
        app = getattr(libclaudia, 'Application', None)
        get_scene = getattr(app, 'GetScene', None) if app is not None else None
        if callable(get_scene):
            return get_scene()
    except Exception:
        pass
    return None


def _pb_nograss_call_range(setter, value):
    if isinstance(value, (tuple, list)):
        try:
            setter(*value)
            return True
        except Exception:
            try:
                setter(value)
                return True
            except Exception:
                return False
    try:
        setter(value)
        return True
    except Exception:
        return False


def _pb_nograss_zero_range(setter, orig):
    if isinstance(orig, (tuple, list)) and len(orig) > 0:
        zeros = tuple(0.0 for _ in orig)
        if _pb_nograss_call_range(setter, zeros):
            return True
    for args in ((0.0, 0.0, 0.0), (0.0,)):
        try:
            setter(*args)
            return True
        except Exception:
            pass
    return False


def _pb_nograss_reset_orig():
    for key in ('orig_detail', 'orig_retain', 'orig_detail_range',
                'orig_meadow_range', 'orig_meadow_sys_range',
                'orig_veg_enable', 'orig_veg_density', 'orig_veg_range'):
        _PB_NOGRASS_STATE[key] = None


def _pb_nograss_apply(scene):
    if scene is None:
        return
    if _PB_NOGRASS_STATE['scene_id'] != id(scene):
        _PB_NOGRASS_STATE['scene_id'] = id(scene)
        _pb_nograss_reset_orig()
    applied = []
    landscape = getattr(scene, 'landscape', None)
    if landscape is not None:
        # v155 helpers/graphic_settings.py: landscape.set_EnableDetail(False) disables terrain grass.
        set_detail = getattr(landscape, 'set_EnableDetail', None)
        if callable(set_detail):
            if _PB_NOGRASS_STATE['orig_detail'] is None:
                is_detail = getattr(landscape, 'isEnableDetail', None)
                try:
                    _PB_NOGRASS_STATE['orig_detail'] = bool(is_detail()) if callable(is_detail) else True
                except Exception:
                    _PB_NOGRASS_STATE['orig_detail'] = True
            try:
                set_detail(False)
                applied.append('landscape.set_EnableDetail')
            except Exception:
                pass
        set_retain = getattr(landscape, 'set_EnableRetainDetail', None)
        if callable(set_retain):
            if _PB_NOGRASS_STATE['orig_retain'] is None:
                is_retain = getattr(landscape, 'isEnableRetainDetail', None)
                try:
                    _PB_NOGRASS_STATE['orig_retain'] = bool(is_retain()) if callable(is_retain) else True
                except Exception:
                    _PB_NOGRASS_STATE['orig_retain'] = True
            try:
                set_retain(False)
                applied.append('landscape.set_EnableRetainDetail')
            except Exception:
                pass
        set_detail_range = getattr(landscape, 'set_detail_view_range', None)
        if callable(set_detail_range):
            if _PB_NOGRASS_STATE['orig_detail_range'] is None:
                get_detail_range = getattr(landscape, 'get_detail_view_range', None)
                try:
                    _PB_NOGRASS_STATE['orig_detail_range'] = get_detail_range() if callable(get_detail_range) else 150.0
                except Exception:
                    _PB_NOGRASS_STATE['orig_detail_range'] = 150.0
            try:
                set_detail_range(0.0)
                applied.append('landscape.set_detail_view_range')
            except Exception:
                pass
        set_meadow_range = getattr(landscape, 'set_meadow_view_range', None)
        if callable(set_meadow_range):
            if _PB_NOGRASS_STATE['orig_meadow_range'] is None:
                get_meadow_range = getattr(landscape, 'get_meadow_view_range', None)
                try:
                    _PB_NOGRASS_STATE['orig_meadow_range'] = get_meadow_range() if callable(get_meadow_range) else (150.0, 150.0, 150.0)
                except Exception:
                    _PB_NOGRASS_STATE['orig_meadow_range'] = (150.0, 150.0, 150.0)
            if _pb_nograss_zero_range(set_meadow_range, _PB_NOGRASS_STATE['orig_meadow_range']):
                applied.append('landscape.set_meadow_view_range')
    meadow = getattr(scene, 'meadow', None)
    if meadow is not None:
        set_view_range = getattr(meadow, 'set_view_range', None)
        if callable(set_view_range):
            if _PB_NOGRASS_STATE['orig_meadow_sys_range'] is None:
                get_view_range = getattr(meadow, 'get_view_range', None)
                try:
                    _PB_NOGRASS_STATE['orig_meadow_sys_range'] = get_view_range() if callable(get_view_range) else (150.0, 150.0, 150.0)
                except Exception:
                    _PB_NOGRASS_STATE['orig_meadow_sys_range'] = (150.0, 150.0, 150.0)
            if _pb_nograss_zero_range(set_view_range, _PB_NOGRASS_STATE['orig_meadow_sys_range']):
                applied.append('meadow.set_view_range')
    if hasattr(scene, 'vegetation_enable'):
        try:
            if _PB_NOGRASS_STATE['orig_veg_enable'] is None:
                _PB_NOGRASS_STATE['orig_veg_enable'] = bool(scene.vegetation_enable)
            scene.vegetation_enable = False
            applied.append('scene.vegetation_enable')
        except Exception:
            pass
    if hasattr(scene, 'vegetation_density'):
        try:
            if _PB_NOGRASS_STATE['orig_veg_density'] is None:
                _PB_NOGRASS_STATE['orig_veg_density'] = float(scene.vegetation_density)
            scene.vegetation_density = 0.0
            applied.append('scene.vegetation_density')
        except Exception:
            pass
    set_veg_range = getattr(scene, 'set_vegetation_visible_range', None)
    if callable(set_veg_range):
        if _PB_NOGRASS_STATE['orig_veg_range'] is None:
            get_veg_range = getattr(scene, 'get_vegetation_visible_range', None)
            try:
                _PB_NOGRASS_STATE['orig_veg_range'] = get_veg_range() if callable(get_veg_range) else 150.0
            except Exception:
                _PB_NOGRASS_STATE['orig_veg_range'] = 150.0
        try:
            set_veg_range(0.0)
            applied.append('scene.set_vegetation_visible_range')
        except Exception:
            pass
    _PB_NOGRASS_STATE['applied'] = applied


def _pb_nograss_restore(scene):
    if scene is not None and _PB_NOGRASS_STATE['scene_id'] == id(scene):
        landscape = getattr(scene, 'landscape', None)
        if landscape is not None:
            if _PB_NOGRASS_STATE['orig_detail'] is not None:
                try:
                    landscape.set_EnableDetail(_PB_NOGRASS_STATE['orig_detail'])
                except Exception:
                    pass
            if _PB_NOGRASS_STATE['orig_retain'] is not None:
                try:
                    landscape.set_EnableRetainDetail(_PB_NOGRASS_STATE['orig_retain'])
                except Exception:
                    pass
            if _PB_NOGRASS_STATE['orig_detail_range'] is not None:
                try:
                    landscape.set_detail_view_range(_PB_NOGRASS_STATE['orig_detail_range'])
                except Exception:
                    pass
            if _PB_NOGRASS_STATE['orig_meadow_range'] is not None:
                try:
                    _pb_nograss_call_range(landscape.set_meadow_view_range, _PB_NOGRASS_STATE['orig_meadow_range'])
                except Exception:
                    pass
        meadow = getattr(scene, 'meadow', None)
        if meadow is not None and _PB_NOGRASS_STATE['orig_meadow_sys_range'] is not None:
            try:
                _pb_nograss_call_range(meadow.set_view_range, _PB_NOGRASS_STATE['orig_meadow_sys_range'])
            except Exception:
                pass
        if _PB_NOGRASS_STATE['orig_veg_enable'] is not None:
            try:
                scene.vegetation_enable = _PB_NOGRASS_STATE['orig_veg_enable']
            except Exception:
                pass
        if _PB_NOGRASS_STATE['orig_veg_density'] is not None:
            try:
                scene.vegetation_density = _PB_NOGRASS_STATE['orig_veg_density']
            except Exception:
                pass
        if _PB_NOGRASS_STATE['orig_veg_range'] is not None:
            try:
                scene.set_vegetation_visible_range(_PB_NOGRASS_STATE['orig_veg_range'])
            except Exception:
                pass
    _pb_nograss_reset_orig()
    _PB_NOGRASS_STATE['scene_id'] = 0
    _PB_NOGRASS_STATE['applied'] = []


def _pb_nograss_diagnostics(now):
    if now - _PB_NOGRASS_STATE['last_diag'] < 2.0:
        return
    _PB_NOGRASS_STATE['last_diag'] = now
    try:
        path = os.path.join(_POSEIDON_DIR, 'no-grass-state.json')
        payload = {
            'enabled': _PB_NOGRASS_STATE['enabled'],
            'applied': list(_PB_NOGRASS_STATE['applied']),
            'error': _PB_NOGRASS_STATE['error'],
            'updated': now,
        }
        with open(path + '.new', 'w') as stream:
            json.dump(payload, stream)
        try:
            os.rename(path + '.new', path)
        except OSError:
            os.remove(path)
            os.rename(path + '.new', path)
    except Exception:
        pass


def _pb_nograss_tick():
    delay = 0.5
    try:
        now = time.time()
        enabled = _pb_nograss_config()
        was_enabled = _PB_NOGRASS_STATE['enabled']
        _PB_NOGRASS_STATE['enabled'] = enabled
        scene = _pb_nograss_get_scene()
        if enabled:
            _pb_nograss_apply(scene)
        elif was_enabled or _PB_NOGRASS_STATE['applied']:
            _pb_nograss_restore(scene)
        _pb_nograss_diagnostics(now)
    except Exception as exc:
        _PB_NOGRASS_STATE['error'] = 'Tick: %s' % str(exc)[:100]
    try:
        BigWorld.callback(delay, _pb_nograss_tick)
    except Exception as exc:
        _PB_NOGRASS_STATE['error'] = 'Schedule: %s' % str(exc)[:100]
        globals()['_PB_NOGRASS_LOOP'] = False


if not globals().get('_PB_NOGRASS_LOOP', False):
    globals()['_PB_NOGRASS_LOOP'] = True
    _pb_nograss_tick()
)POSEIDON_NOGRASS"
