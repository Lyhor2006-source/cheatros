R"POSEIDON_NOGRASS(
# -*- coding: utf-8 -*-
# ROS Hariki iOS v155: No Grass (disable NeoX grass/foliage rendering & models).
import BigWorld
import json
import os
import time

_PB_NOGRASS_STATE = globals().setdefault('_PB_NOGRASS_STATE', {
    'enabled': False, 'error': '', 'flags_set': 0, 'models_hidden': 0,
    'orig_flags': {}, 'hidden_models': {}, 'last_scan': 0.0, 'last_diag': 0.0})

_PB_NOGRASS_KEYWORDS = ('grass', 'foliage', 'weed', 'herb', 'caodi', 'cao_')
_PB_NOGRASS_METHODS = (
    'enable_render_grass', 'set_grass_visible', 'enable_grass',
    'set_foliage_visible', 'enable_foliage', 'set_render_grass')
_PB_NOGRASS_ATTRS = (
    'enable_grass', 'grass_visible', 'render_grass',
    'enable_foliage', 'foliage_visible', 'show_grass')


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


def _pb_nograss_targets():
    targets = []
    try:
        import world
        targets.append(('world', world))
        get_scene = getattr(world, 'get_active_scene', None)
        scene = get_scene() if callable(get_scene) else None
        if scene is not None:
            targets.append(('scene', scene))
            terrain = getattr(scene, 'terrain', None)
            if terrain is not None:
                targets.append(('terrain', terrain))
    except Exception:
        pass
    try:
        import render
        targets.append(('render', render))
    except Exception:
        pass
    return targets


def _pb_nograss_apply_flags(enable_off):
    orig_flags = _PB_NOGRASS_STATE['orig_flags']
    count = 0
    if enable_off:
        for tag, obj in _pb_nograss_targets():
            for method_name in _PB_NOGRASS_METHODS:
                fn = getattr(obj, method_name, None)
                if callable(fn):
                    key = (tag, 'm:' + method_name)
                    try:
                        fn(False)
                        orig_flags[key] = (obj, 'm', method_name, True)
                        count += 1
                    except Exception:
                        pass
            for attr_name in _PB_NOGRASS_ATTRS:
                if hasattr(obj, attr_name):
                    key = (tag, 'a:' + attr_name)
                    try:
                        cur = getattr(obj, attr_name)
                        if isinstance(cur, bool):
                            if key not in orig_flags:
                                orig_flags[key] = (obj, 'a', attr_name, cur)
                            setattr(obj, attr_name, False)
                            count += 1
                    except Exception:
                        pass
        _PB_NOGRASS_STATE['flags_set'] = count
    else:
        for obj, kind, name, orig_val in list(orig_flags.values()):
            try:
                if kind == 'm':
                    getattr(obj, name)(orig_val)
                else:
                    setattr(obj, name, orig_val)
            except Exception:
                pass
        orig_flags.clear()
        _PB_NOGRASS_STATE['flags_set'] = 0


def _pb_nograss_is_grass_model(model):
    for attr in ('name', 'filename', 'file_path'):
        val = getattr(model, attr, None)
        if not val:
            continue
        try:
            text = str(val).lower()
            if any(kw in text for kw in _PB_NOGRASS_KEYWORDS):
                return True
        except Exception:
            pass
    return False


def _pb_nograss_scan_models():
    hidden = _PB_NOGRASS_STATE['hidden_models']
    try:
        import world
        get_scene = getattr(world, 'get_active_scene', None)
        scene = get_scene() if callable(get_scene) else None
        if scene is None:
            return
        get_models = getattr(scene, 'get_models', None)
        models = get_models() if callable(get_models) else ()
        scanned = 0
        for model in models:
            if scanned >= 2048:
                break
            scanned += 1
            key = id(model)
            if key in hidden:
                try:
                    if getattr(model, 'visible', True):
                        model.visible = False
                except Exception:
                    pass
                continue
            if not _pb_nograss_is_grass_model(model):
                continue
            try:
                orig_vis = bool(getattr(model, 'visible', True))
                model.visible = False
                hidden[key] = (model, orig_vis)
            except Exception:
                pass
        _PB_NOGRASS_STATE['models_hidden'] = len(hidden)
    except Exception as exc:
        _PB_NOGRASS_STATE['error'] = 'Models: %s' % str(exc)[:100]


def _pb_nograss_restore_models():
    hidden = _PB_NOGRASS_STATE['hidden_models']
    if not hidden:
        return
    for model, orig_vis in list(hidden.values()):
        try:
            model.visible = orig_vis
        except Exception:
            pass
    hidden.clear()
    _PB_NOGRASS_STATE['models_hidden'] = 0


def _pb_nograss_diagnostics(now):
    if now - _PB_NOGRASS_STATE['last_diag'] < 2.0:
        return
    _PB_NOGRASS_STATE['last_diag'] = now
    try:
        path = os.path.join(_POSEIDON_DIR, 'no-grass-state.json')
        payload = {
            'enabled': _PB_NOGRASS_STATE['enabled'],
            'flags_set': _PB_NOGRASS_STATE['flags_set'],
            'models_hidden': _PB_NOGRASS_STATE['models_hidden'],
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
        if enabled:
            if not was_enabled or now - _PB_NOGRASS_STATE['last_scan'] >= 1.0:
                _PB_NOGRASS_STATE['last_scan'] = now
                _pb_nograss_apply_flags(True)
                _pb_nograss_scan_models()
            delay = 0.5
        elif was_enabled or _PB_NOGRASS_STATE['orig_flags'] or _PB_NOGRASS_STATE['hidden_models']:
            _pb_nograss_apply_flags(False)
            _pb_nograss_restore_models()
            _PB_NOGRASS_STATE['last_scan'] = 0.0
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
