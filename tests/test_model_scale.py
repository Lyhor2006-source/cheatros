import ast
from collections import namedtuple
from pathlib import Path
import sys
import types
import unittest
from unittest.mock import patch


class ModelScaleTests(unittest.TestCase):
    def test_verified_appearance_paths_and_scale_restoration(self):
        source = Path(__file__).resolve().parents[1] / 'python' / '0xposeidon_hariki.py'
        functions = [node for node in ast.parse(source.read_text(encoding='utf-8')).body
                     if isinstance(node, ast.FunctionDef) and
                     node.name in {'_pb_scale_components', '_pb_same_scale', '_pb_restore_model_scale',
                                   '_pb_clear_model_scales', '_pb_sync_model_scales'}]
        state = {'_PB_MODEL_SCALES': {}, '_PB_MODEL_SCALE_LAST_TICK': None,
                 '_pb_target_alive': lambda entity: True}
        exec(compile(ast.Module(body=functions, type_ignores=[]), str(source), 'exec'), state)

        Vector = namedtuple('Vector', 'x y z')

        class PlayerTPAppear:
            pass

        class PlayerFPAppear:
            pass

        def attach(entity, cls, baseline):
            appearance = cls()
            transform = types.SimpleNamespace(localScale=Vector(*baseline))
            appearance.gameObject = types.SimpleNamespace(entity=entity, transform=transform)
            return appearance, transform

        local, enemy = types.SimpleNamespace(), types.SimpleNamespace()
        local.appear, player_tp = attach(local, PlayerTPAppear, (1, 1, 1))
        enemy.appear, enemy_tp = attach(enemy, PlayerTPAppear, (1, 2, 1))
        first, player_fp = attach(local, PlayerFPAppear, (1, 1, 1))
        game = types.SimpleNamespace(player=types.SimpleNamespace(GetComponent=lambda name: first))
        modules = {'Globals': game,
                   'player.appearance.PlayerTPAppear': types.SimpleNamespace(PlayerTPAppear=PlayerTPAppear),
                   'player.appearance.PlayerFPAppear': types.SimpleNamespace(PlayerFPAppear=PlayerFPAppear)}
        config = [0.] * 100
        config[42], config[70], config[71] = 10., 1.5, .5
        sync = state['_pb_sync_model_scales']
        with patch.dict(sys.modules, modules):
            sync(config, local, {1: enemy}, 10.)
            self.assertEqual(enemy_tp.localScale, (1.5, 3., 1.5))
            self.assertEqual(player_tp.localScale, (.5, .5, .5))
            self.assertEqual(player_fp.localScale, (.5, .5, .5))
            sync(config, local, {1: enemy}, 10.5)
            self.assertEqual(enemy_tp.localScale, (1.5, 3., 1.5))

            # A replaced appearance releases the previous transform.
            enemy.appear, replacement = attach(enemy, PlayerTPAppear, (2, 2, 2))
            sync(config, local, {1: enemy}, 11.)
            self.assertEqual(enemy_tp.localScale, (1., 2., 1.))
            self.assertEqual(replacement.localScale, (3., 3., 3.))

            config[70] = 1.
            sync(config, local, {1: enemy}, 11.5)
            self.assertEqual(replacement.localScale, (2., 2., 2.))
            player_fp.localScale = Vector(4, 4, 4)
            sync(config, local, {1: enemy}, 16.)
            self.assertEqual(player_tp.localScale, (1., 1., 1.))
            self.assertEqual(player_fp.localScale, (4., 4., 4.))
            self.assertFalse(state['_PB_MODEL_SCALES'])
