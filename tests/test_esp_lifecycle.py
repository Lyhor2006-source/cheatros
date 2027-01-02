"""Check that entity lifetime changes cannot discard a complete ESP frame."""
import ast
from pathlib import Path
import sys
import types
import unittest
from unittest.mock import patch


SOURCE = Path(__file__).resolve().parents[1] / 'python' / '0xposeidon_hariki.py'


class EntityMap(dict):
    def keys(self):
        # Simulate an entity leaving after the IDs were enumerated.
        return [99] + list(super().keys())


class EspLifecycleTests(unittest.TestCase):
    def setUp(self):
        tree = ast.parse(SOURCE.read_text(encoding='utf-8'))
        functions = [node for node in tree.body if isinstance(node, ast.FunctionDef) or
                     (isinstance(node, ast.ClassDef) and node.name == '_PBNotBattle')]
        self.ns = {}
        exec(compile(ast.Module(body=functions, type_ignores=[]), str(SOURCE), 'exec'), self.ns)
        self._real_gameplay_player = self.ns['_pb_gameplay_player']
        point = types.SimpleNamespace(x=0., y=0., z=0.)
        self.me = types.SimpleNamespace(id=1, position=point)
        self.enemy = types.SimpleNamespace(id=2, position=point, nickname='Enemy')
        self.frames, self.scheduled = [], []
        self.ns.update(
            BigWorld=types.SimpleNamespace(player=lambda: self.me, entities={2: self.enemy}),
            _PB_GEN=1, _PB_TRG={'aim': 0}, _PB_BMAP={}, _PB_BS={'s': None},
            _PB_SIL={'t': None}, _PB_SKEL=(), _PB_PATH='unused',
            _pb_install_spectator_hook=lambda now: None,
            _pb_gameplay_player=lambda entity: True,
            _pb_combat_entity=lambda entity: True,
            _pb_health=lambda entity: (100, 100),
            _pb_target_alive=lambda entity: True,
            _pb_w2s_get=lambda: (0, None), _pb_aimcfg=lambda: [],
            _pb_cam_pos=lambda entity: point, _pb_enemy=lambda me, entity: 1,
            _pb_vis=lambda *args: 1, _pb_knocked=lambda *args: 0,
            _pb_is_bot=lambda *args: 0, _pb_team_id=lambda entity: 2,
            _pb_actions=lambda *args: None, _pb_sync_model_scales=lambda *args: None,
            _pb_grenades_tick=lambda *args: None,
            _pb_spectator_count=lambda entity: 0,
            _pb_publish=lambda path, text: self.frames.append(text),
            _pb_clear_model_scales=lambda: None,
            _pb_grenade_clear=lambda: None,
            _pb_clear_aim=lambda: None,
            _poseidon_schedule=lambda delay, generation: self.scheduled.append(generation))

    def assert_enemy_published(self):
        self.ns['_pb_esp'](1)
        self.assertEqual(len(self.frames), 1)
        self.assertEqual(self.frames[0].splitlines()[0].split()[0], '1')
        self.assertIn('Enemy|', self.frames[0])
        self.assertEqual(self.scheduled, [1])

    def test_despawned_entity_does_not_abort_frame(self):
        self.ns['BigWorld'].entities = EntityMap({2: self.enemy})
        self.assert_enemy_published()

    def test_broken_entity_classification_does_not_abort_frame(self):
        broken = object()
        self.ns['BigWorld'].entities = {99: broken, 2: self.enemy}

        def classify(entity):
            if entity is broken:
                raise RuntimeError('entity destroyed')
            return True

        self.ns['_pb_combat_entity'] = classify
        self.assert_enemy_published()

    def test_space_lookup_skips_despawned_entity(self):
        space = type('BattleSpace', (), {})()
        self.ns['BigWorld'].entities = EntityMap({3: space})
        self.assertIs(self.ns['_pb_space'](), space)

    def test_loading_screen_pauses_esp_until_all_loading_flags_clear(self):
        me_cls = type('PlayerBattleGroundAvatar', (), {})
        me = me_cls()
        me.id = 1
        me.position = types.SimpleNamespace(x=0., y=0., z=0.)
        me.clientMapLoading = False
        me.loadCompFinished = True

        ui_loading = types.SimpleNamespace(_lock=False, is_enter=False)
        globals_mod = types.ModuleType('Globals')
        globals_mod.inLoading = True
        globals_mod.inLoadingStage1 = False
        globals_mod.inLoadingStage2 = False
        globals_mod.uiMgr = types.SimpleNamespace(UILoading=ui_loading)

        map_loader_cls = type('MapLoader', (), {'_MapLoader__instance': types.SimpleNamespace(enteringWorld=False)})
        ml_mod = types.ModuleType('helpers.MapLoader')
        ml_mod.MapLoader = map_loader_cls

        called_w2s = []
        spec_calls = []
        self.ns['BigWorld'] = types.SimpleNamespace(player=lambda: me, entities={1: me, 2: self.enemy})
        self.ns['_pb_gameplay_player'] = self._real_gameplay_player
        self.ns['_pb_w2s_get'] = lambda: (called_w2s.append(1) or (0, None))
        self.ns['_pb_install_spectator_hook'] = lambda now: spec_calls.append(now)

        with patch.dict(sys.modules, {'Globals': globals_mod, 'helpers.MapLoader': ml_mod}):
            self.ns['_pb_esp'](1)
            self.assertEqual(called_w2s, [])
            self.assertEqual(spec_calls, [])

            globals_mod.inLoading = False
            me.clientMapLoading = True
            self.ns['_pb_esp'](1)
            self.assertEqual(called_w2s, [])

            me.clientMapLoading = False
            me.loadCompFinished = False
            self.ns['_pb_esp'](1)
            self.assertEqual(called_w2s, [])

            me.loadCompFinished = True
            ui_loading.is_enter = True
            self.ns['_pb_esp'](1)
            self.assertEqual(called_w2s, [])

            ui_loading.is_enter = False
            map_loader_cls._MapLoader__instance.enteringWorld = True
            self.ns['_pb_esp'](1)
            self.assertEqual(called_w2s, [])

            map_loader_cls._MapLoader__instance.enteringWorld = False
            self.ns['_pb_esp'](1)
            self.assertEqual(len(called_w2s), 1)
            self.assertEqual(len(spec_calls), 1)
            self.assertIn('Enemy|', self.frames[-1])


if __name__ == '__main__':
    unittest.main()
