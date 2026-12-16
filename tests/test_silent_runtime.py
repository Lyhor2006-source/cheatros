"""Run with: python -m unittest discover -s tests -p test_silent_runtime.py -v.

Load function definitions without bootstrapping the iOS entity/timer loop.
These are host regressions, not a substitute for a v155 device check.
"""
import ast
from collections import namedtuple
from pathlib import Path
import sys
import time
import types
import unittest
from unittest.mock import patch


Vec = namedtuple('Vec', 'x y z')
SOURCE = Path(__file__).resolve().parents[1] / 'python' / '0xposeidon_hariki.py'


class SilentRuntimeTests(unittest.TestCase):
    def setUp(self):
        tree = ast.parse(SOURCE.read_text(encoding='utf-8'))
        functions = [node for node in tree.body if isinstance(node, ast.FunctionDef)]
        self.ns = {}
        exec(compile(ast.Module(body=functions, type_ignores=[]), str(SOURCE), 'exec'), self.ns)
        self.cfg = [0.] * 100
        self.cfg[2], self.cfg[8], self.cfg[9], self.cfg[11] = 50., 200., 200., 100.
        self.cfg[13], self.cfg[14], self.cfg[47] = 1., 1., 1.
        self.me = self.entity(1, Vec(0., 0., 0.))
        self.a = self.entity(2, Vec(0., 0., -100.))
        self.b = self.entity(3, Vec(0., 0., -200.))
        self.world = types.SimpleNamespace(
            entities={e.id: e for e in (self.me, self.a, self.b)}, player=lambda: self.me)
        self.ns.update(BigWorld=self.world,
                       _PB_NRS={'sil': True, 'config': self.cfg},
                       _PB_SIL={'n': 0}, _PB_SIL_FRAME={},
                       _pb_aimcfg=lambda: self.cfg,
                       _pb_target_alive=lambda e: e.alive,
                       _pb_enemy=lambda me, e: int(e is not me),
                       _pb_vis=lambda me, e, cam: e.visible,
                       _pb_knocked=lambda e, cfg: e.knocked,
                       _pb_silent_point=lambda e, pos, bone: tuple(pos),
                       _pb_w2s_get=lambda: (1, lambda p: (100. + p.x, 100. + p.y)),
                       _pb_aim_screen=lambda p, w, h, metrics: p)
        self.math3d = types.SimpleNamespace(vector=Vec)
        self.module_patch = patch.dict(sys.modules, {'math3d': self.math3d})
        self.module_patch.start()
        self.addCleanup(self.module_patch.stop)

    @staticmethod
    def entity(eid, position):
        e = types.SimpleNamespace(id=eid, position=position, alive=True,
                                  visible=True, knocked=False, spaceID=1)
        e.getViewPos = lambda: e.position
        return e

    def select(self):
        allc = [(e, e.knocked, e.visible, e.position, abs(e.position.z)) for e in (self.a, self.b)]
        cands = [(e, (100., 100.), (100., 90.), kn, vis, p, d) for e, kn, vis, p, d in allc]
        self.ns['_pb_silent'](self.me, cands, allc)

    def retarget(self):
        return self.ns['_pb_retarget_silent']()

    def test_360_selects_behind_camera_without_projection(self):
        self.ns['_pb_w2s_get'] = lambda: self.fail('360 must not require projection')
        self.select()
        self.assertIs(self.ns['_PB_SIL']['entity'], self.a)

    def test_regular_mode_enforces_fov(self):
        self.cfg[14] = 0.
        self.a.position = Vec(51., 0., -100.)
        self.b.position = Vec(50., 0., -200.)
        self.select()
        self.assertIs(self.ns['_PB_SIL']['entity'], self.b)
        self.b.position = Vec(51., 0., -200.)
        self.assertFalse(self.retarget())

    def test_selected_player_change_applies_at_next_ray(self):
        self.select()
        self.cfg[48] = self.b.id
        self.assertTrue(self.retarget())
        self.assertIs(self.ns['_PB_SIL']['entity'], self.b)

    def test_distance_change_invalidates_cached_target(self):
        self.select()
        self.cfg[11] = 5.
        self.assertFalse(self.retarget())
        self.assertIsNone(self.ns['_PB_SIL']['t'])

    def test_visibility_and_knocked_changes_reselect(self):
        self.cfg[5] = self.cfg[6] = 1.
        self.select()
        self.a.visible = False
        self.assertTrue(self.retarget())
        self.assertIs(self.ns['_PB_SIL']['entity'], self.b)
        self.b.knocked = True
        self.assertFalse(self.retarget())

    def test_camera_origin_refreshes(self):
        self.select()
        self.me.position = Vec(10., 20., 30.)
        self.assertTrue(self.retarget())
        self.assertEqual(self.ns['_PB_SIL']['cam'], tuple(self.me.position))

    def test_disabling_settings_before_nrs_tick_stops_redirection(self):
        self.select()
        self.cfg[13] = self.cfg[14] = self.cfg[47] = 0.
        self.assertFalse(self.retarget())

    def test_expired_frame_and_replaced_local_are_rejected(self):
        self.select()
        self.ns['_PB_SIL_FRAME']['ts'] = time.time() - 1.
        self.assertFalse(self.retarget())
        self.select()
        old_me = self.me
        self.me = self.entity(1, old_me.position)
        self.assertFalse(self.retarget())

    def test_dead_or_removed_target_reselects(self):
        self.select()
        self.a.alive = False
        self.assertTrue(self.retarget())
        self.assertIs(self.ns['_PB_SIL']['entity'], self.b)
        del self.world.entities[self.b.id]
        self.assertFalse(self.retarget())

    def test_evaluator_in_neutral_module_is_hooked_once(self):
        module = types.ModuleType('poseidon_test_neutral_module')
        class PathSource:
            def getRayTrajectory(self):
                return (Vec(0., 0., 0.), Vec(1., 0., 0.))
        module.PathSource = PathSource
        with patch.dict(sys.modules, {module.__name__: module}):
            self.ns['_pb_nrs_install']()
            wrapped = PathSource.getRayTrajectory
            self.assertEqual(getattr(wrapped, '_pb_silent_version', None), 3)
            self.ns['_pb_nrs_install']()
            self.assertIs(PathSource.getRayTrajectory, wrapped)
            self.select()
            origin, direction = PathSource().getRayTrajectory()
            self.assertEqual(origin, Vec(0., 0., 0.))
            self.assertEqual(direction, Vec(0., 0., -1.))
            self.assertEqual(self.ns['_PB_NRS']['ray_calls'], 1)

    def test_generator_keeps_origin_and_redirects_direction(self):
        self.select()
        ray = iter((Vec(0., 0., 0.), Vec(1., 0., 0.)))
        result = list(self.ns['_pb_silgen'](ray, None, None, None, None, 0.))
        self.assertEqual(result, [Vec(0., 0., 0.), Vec(0., 0., -1.)])

    def test_disabled_wrapper_preserves_result(self):
        original = (Vec(0., 0., 0.), Vec(1., 0., 0.))
        self.ns['_PB_NRS']['sil'] = False
        wrapped = self.ns['_pb_wray'](lambda owner: original)
        self.assertIs(wrapped(None), original)


if __name__ == '__main__':
    unittest.main()
