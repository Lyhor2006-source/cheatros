R"POSEIDON_LOADGUARD(
# -*- coding: utf-8 -*-
# Runtime loading-screen guards applied inside 0xposeidon.dylib after server payload bootstrap.
import BigWorld
import sys


def _pb_dylib_is_loading(entity=None):
    try:
        target = entity if entity is not None else BigWorld.player()
        if target is not None and bool(getattr(target, 'clientMapLoading', False)):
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


def _pb_guard_loading(name, on_loading_value=None):
    fn = globals().get(name)
    if not callable(fn) or getattr(fn, '_pb_loading_guarded', False):
        return
    if name == '_pb_gameplay_player':
        def wrapped(entity=None, *args, **kwargs):
            if _pb_dylib_is_loading(entity):
                return on_loading_value
            return fn(entity, *args, **kwargs)
    else:
        def wrapped(*args, **kwargs):
            if _pb_dylib_is_loading():
                return on_loading_value
            return fn(*args, **kwargs)
    wrapped._pb_loading_guarded = True
    globals()[name] = wrapped


for _fn_name in ('_pb_map_loading', '_pb_nograss_loading', '_pb_blood_loading',
                 '_pb_gun_loading', '_pb_loot_loading', '_pb_grenade_loading'):
    globals()[_fn_name] = _pb_dylib_is_loading

_pb_guard_loading('_pb_gameplay_player', False)
_pb_guard_loading('_pb_install_spectator_hook', None)
_pb_guard_loading('_pb_ac_install', None)
_pb_guard_loading('_pb_xray_sync', None)
_pb_guard_loading('_pb_sync_model_scales', None)
_pb_guard_loading('_pb_actions', None)
_pb_guard_loading('_pb_nograss_hook_anticheat', None)
_pb_guard_loading('_pb_nograss_apply', None)
_pb_guard_loading('_pb_blood_scan_pooled', None)
_pb_guard_loading('_pb_gun_sync', None)
_pb_guard_loading('_pb_loot_scan', ['0'])
_pb_guard_loading('_pb_loot_reproject', ['0'])
)POSEIDON_LOADGUARD"
