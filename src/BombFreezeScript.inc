R"POSEIDON_BOMB(
# -*- coding: utf-8 -*-
# ROS Hariki iOS v155: local visual freeze for DtsBombSummonEntity instances.
import BigWorld
import json
import os
import sys
import time

_PB_BOMB_STATE = globals().setdefault('_PB_BOMB_STATE', {
    'enabled': False, 'error': '', 'intercepts': {}, 'last_diag': 0.0,
    'last_import': 0.0,
    'hooked': {}, 'classes': [], 'stopped': set(), 'visible': 0})


def _pb_bomb_config():
    try:
        with open(os.path.join(_POSEIDON_DIR, 'aim_cfg.txt')) as stream:
            values = stream.read().split()
        if len(values) < 73:
            return False
        age = time.time() - float(values[42])
        return 0.0 <= age <= 5.0 and float(values[72]) >= 0.5
    except Exception as exc:
        _PB_BOMB_STATE['error'] = 'Config: %s' % str(exc)[:100]
        return False


def _pb_bomb_position(entity):
    try:
        source = entity.throwPos
        transform = entity.gameObject.transform
        try:
            from libclaudia import Vector3
            transform.position = Vector3(source.x, source.y, source.z)
        except ImportError:
            transform.position = type(transform.position)(source.x, source.y, source.z)
        return True
    except Exception as exc:
        _PB_BOMB_STATE['error'] = 'Position: %s' % str(exc)[:100]
        return False


def _pb_bomb_wrapper(original, method):
    def wrapped(self, *args, **kwargs):
        if not _PB_BOMB_STATE['enabled']:
            return original(self, *args, **kwargs)
        counts = _PB_BOMB_STATE['intercepts']
        counts[method] = counts.get(method, 0) + 1
        if method == 'initMotor':
            _pb_bomb_position(self)
        # Skip motor setup, impact/fuse callbacks, explosion RPC, and local SFX.
        return None
    wrapped._poseidon_bomb_freeze = True
    return wrapped


def _pb_bomb_patch_class(cls, class_name):
    if cls is None or cls in _PB_BOMB_STATE['classes']:
        return
    methods = (
        'initMotor', 'onMotorHit', 'onMotorTimeOut', 'onMotorTouchGround',
        'onMotorTouchBreakElement', '_delayExplode',
        'doExploedAndNotifyServer', 'doExplode', 'onExploded',
        'damageFlowControl', 'damageCheck',
        'loadSfx', 'loadFlashSfx', 'bindBombEffect')
    installed = 0
    for method in methods:
        original = getattr(cls, method, None)
        if not callable(original):
            continue
        if getattr(original, '_poseidon_bomb_freeze', False):
            continue
        try:
            setattr(cls, method, _pb_bomb_wrapper(original, method))
            _PB_BOMB_STATE['hooked'][(class_name, method)] = original
            installed += 1
        except Exception as exc:
            _PB_BOMB_STATE['error'] = 'Hook %s.%s: %s' % (
                class_name, method, str(exc)[:80])
    if installed:
        _PB_BOMB_STATE['classes'].append(cls)


def _pb_bomb_install():
    if len(_PB_BOMB_STATE['classes']) >= 2:
        return
    target_names = ('DtsBombSummonEntity', 'DtsBombCarrierSummonEntity')
    now = time.time()
    if (_PB_BOMB_STATE['enabled'] and
            now - _PB_BOMB_STATE['last_import'] >= 1.0):
        _PB_BOMB_STATE['last_import'] = now
        for class_name in target_names:
            if any(name.rsplit('.', 1)[-1] == class_name for name in sys.modules):
                continue
            for module_name in ('entities.' + class_name, class_name):
                try:
                    __import__(module_name, fromlist=[class_name])
                    break
                except ImportError:
                    pass
    for module_name, module in list(sys.modules.items()):
        if module_name.rsplit('.', 1)[-1] not in target_names:
            continue
        class_name = module_name.rsplit('.', 1)[-1]
        cls = getattr(module, class_name, None)
        _pb_bomb_patch_class(cls, class_name)
    # BigWorld can expose an entity before its NPK module appears in sys.modules.
    for entity in list(BigWorld.entities.values()):
        for cls in type(entity).__mro__:
            class_name = getattr(cls, '__name__', '')
            if class_name in target_names:
                _pb_bomb_patch_class(cls, class_name)


def _pb_bomb_stop_existing():
    seen = set()
    visible = 0
    classes = tuple(_PB_BOMB_STATE['classes'])
    if not classes:
        _PB_BOMB_STATE['visible'] = 0
        return
    for entity in list(BigWorld.entities.values()):
        if not isinstance(entity, classes):
            continue
        visible += 1
        key = id(entity)
        seen.add(key)
        if key in _PB_BOMB_STATE['stopped']:
            continue
        motor = getattr(entity, '_motor', None)
        if motor is None:
            continue
        try:
            motor.Stop()
            _PB_BOMB_STATE['stopped'].add(key)
        except Exception as exc:
            _PB_BOMB_STATE['error'] = 'Motor.Stop: %s' % str(exc)[:100]
    _PB_BOMB_STATE['stopped'].intersection_update(seen)
    _PB_BOMB_STATE['visible'] = visible


def _pb_bomb_diagnostics(now):
    if now - _PB_BOMB_STATE['last_diag'] < 1.0:
        return
    _PB_BOMB_STATE['last_diag'] = now
    data = {
        'updated': now, 'enabled': bool(_PB_BOMB_STATE['enabled']),
        'hooked_methods': len(_PB_BOMB_STATE['hooked']),
        'hooked_classes': [cls.__name__ for cls in _PB_BOMB_STATE['classes']],
        'visible_bombs': _PB_BOMB_STATE['visible'],
        'intercepts': dict(_PB_BOMB_STATE['intercepts']),
        'error': _PB_BOMB_STATE['error']}
    path = os.path.join(_POSEIDON_DIR, 'bomb-freeze-state.json')
    try:
        with open(path + '.new', 'w') as stream:
            json.dump(data, stream, allow_nan=False)
        os.rename(path + '.new', path)
    except Exception:
        pass


def _pb_bomb_tick():
    try:
        _PB_BOMB_STATE['enabled'] = _pb_bomb_config()
        if _PB_BOMB_STATE['enabled']:
            _pb_bomb_install()
            _pb_bomb_stop_existing()
        else:
            _PB_BOMB_STATE['stopped'].clear()
            _PB_BOMB_STATE['visible'] = 0
        _pb_bomb_diagnostics(time.time())
    except Exception as exc:
        _PB_BOMB_STATE['error'] = 'Tick: %s' % str(exc)[:100]
    try:
        BigWorld.callback(0.3 if _PB_BOMB_STATE['enabled'] else 0.5, _pb_bomb_tick)
    except Exception as exc:
        _PB_BOMB_STATE['error'] = 'Schedule: %s' % str(exc)[:100]
        globals()['_PB_BOMB_LOOP'] = False


if not globals().get('_PB_BOMB_LOOP', False):
    globals()['_PB_BOMB_LOOP'] = True
    _pb_bomb_tick()
)POSEIDON_BOMB"
