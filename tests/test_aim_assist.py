"""Run with: python -m unittest discover -s tests -p test_aim_assist.py -v.

Verify humanized 30% Aim Assist kinematics and late-loaded AC module patching.
"""
import ast
from collections import deque, namedtuple
import math
from pathlib import Path
import sys
import types
import unittest
from unittest.mock import patch


Vec = namedtuple('Vec', 'x y z')
SOURCE = Path(__file__).resolve().parents[1] / 'python' / '0xposeidon_hariki.py'


class AimAssistStealthTests(unittest.TestCase):
    def setUp(self):
        tree = ast.parse(SOURCE.read_text(encoding='utf-8'))
        functions = [node for node in tree.body if isinstance(node, ast.FunctionDef)]
        self.ns = {
            '_PB_TRG': {'aim': 0, 'selected': 0, 'rotated': 0, 'message': ''},
            '_PB_AC_PATCHED_MODS': set(),
            '_PB_GEN': 1,
        }
        exec(compile(ast.Module(body=functions, type_ignores=[]), str(SOURCE), 'exec'), self.ns)
        self.cfg = [0.0] * 100
        self.cfg[0] = 1.0      # aimMaster
        self.cfg[1] = 0.0      # Trigger: Always
        self.cfg[2] = 120.0    # FOV px
        self.cfg[3] = 1.0      # smooth (Aim Assist mode)
        self.cfg[4] = 0.30     # 30% Aim Assist
        self.cfg[5] = 0.0      # vischk off
        self.cfg[6] = 1.0      # ignkn
        self.cfg[7] = 0.0      # Head
        self.cfg[8] = 200.0    # W
        self.cfg[9] = 200.0    # H
        self.cfg[10] = 350.0   # maxd
        self.rotations = []

        class CamCtrl:
            _rotate_factor_x = 0.2
            _rotate_factor_y = 0.2
            def onRotateCameraFromUser(_self, vec):
                self.rotations.append((float(vec[0]), float(vec[1])))
                return True

        self.cc = CamCtrl()
        self.me = types.SimpleNamespace(
            id=1,
            position=Vec(0.0, 0.0, 0.0),
            camCtrlComp=self.cc,
            spaceID=1,
            hp=100,
            deadInGame=False,
            isAlive=True,
            getViewPos=lambda: Vec(0.0, 17.0, 0.0),
            getViewDirection=lambda: Vec(0.0, 0.0, 1.0),
        )
        # Enemy at z=250 (25m), offset ~5 deg right
        self.enemy = types.SimpleNamespace(
            id=2,
            position=Vec(22.0, 0.0, 250.0),
            spaceID=1,
            hp=100,
            deadInGame=False,
            isAlive=True,
            getViewPos=lambda: Vec(22.0, 17.0, 250.0),
        )
        self.world = types.SimpleNamespace(
            entities={1: self.me, 2: self.enemy},
            player=lambda: self.me,
        )
        self.ns.update(
            BigWorld=self.world,
            _pb_aimcfg=lambda: self.cfg,
            _pb_is_healer_gun=lambda me: False,
            _pb_silent_target_valid=lambda me, e: e is self.enemy,
            _pb_cam_pos=lambda me: Vec(0.0, 17.0, 0.0),
            _pb_aim_screen=lambda pt, w, h, m: pt,
            _pb_vis=lambda me, e, cam: 1,
            _pb_boneworld=lambda e, key: Vec(e.position.x, 17.0, e.position.z),
        )
        self.cands = [(self.enemy, (125.0, 120.0), (125.0, 100.0), 0, 1, self.enemy.position, 250.0)]

    def test_30pct_assist_has_reaction_delay_smooth_ramp_and_speed_cap(self):
        t = [1000.0]
        with patch('time.time', side_effect=lambda: t[0]):
            # Frame 0..8 (~144ms): must wait for human reaction delay without snapping
            for _ in range(7):
                self.ns['_pb_aim'](self.me, self.cands)
                t[0] += 0.018
            self.assertEqual(len(self.rotations), 0)

            # Advance past max 250ms reaction delay and sample several ticks
            t[0] = 1000.30
            for _ in range(10):
                self.ns['_pb_aim'](self.me, self.cands)
                t[0] += 0.018

        self.assertGreater(len(self.rotations), 0)
        # First rotation after reaction must ramp smoothly from zero, never 30% instant snap
        first_deg = math.hypot(self.rotations[0][0] * 0.2, self.rotations[0][1] * 0.2)
        self.assertLess(first_deg, 0.25)
        # Every tick at 30% assist respects the ~30 deg/s cap (<= 0.60 deg per 18ms)
        for ux, uy in self.rotations:
            step_deg = math.hypot(ux * 0.2, uy * 0.2)
            self.assertLessEqual(step_deg, 0.65)

    def test_30pct_assist_respects_hitbox_deadzone(self):
        # Enemy directly on crosshair (within ~0.3 deg) -> no robotic micro-tracking
        self.enemy.position = Vec(0.8, 0.0, 250.0)
        self.cands = [(self.enemy, (101.0, 120.0), (101.0, 100.0), 0, 1, self.enemy.position, 250.0)]
        t = [2000.0]
        with patch('time.time', side_effect=lambda: t[0]):
            self.ns['_pb_aim'](self.me, self.cands)
            t[0] = 2000.35
            for _ in range(10):
                self.ns['_pb_aim'](self.me, self.cands)
                t[0] += 0.018
        # May align or remain idle, but never micro-glues if wandering stays inside deadzone
        for ux, uy in self.rotations:
            self.assertLess(math.hypot(ux * 0.2, uy * 0.2), 0.35)

    def test_late_loaded_ac_and_touch_recorder_are_neutralized(self):
        class RecordMgr:
            def __init__(self):
                self.is_suspicious = True
                self.report_count = 3
                self.hurt_info_buffer = 'dirty'
                self.hurt_stamps = deque([1.0])
                self.record_pool = {0: deque([(1.0, 2.0)])}
                self.record_store = deque(['x'])
            def setSuspicious(self, *a): return 'real'
            def pushBack(self, *a): return 'real'
            def pushBackCameraRotate(self, *a): return 'real'
            def pushBackShootAssist(self, *a): return 'real'
            def pushBackVehicleShootAssist(self, *a): return 'real'
            def pushBackHeight(self, *a): return 'real'
            def triggerHurt(self, *a): return 'real'
            def recordPacker(self, *a): return 'real'
            def uploadBuffer(self, *a): return 'real'

        class TouchRecorder:
            instance = None
            def __init__(self):
                self.touchRecords = [(10, 20, True)]
            def _pushNewRecord(self, *a): return 'real'
            def onTimerPushNewRecord(self, *a): return 'real'
            def onWidgetTouched(self, *a): return 'real'
            def uploadMissTouch(self, *a): return 'real'
            def uploadHitTouch(self, *a): return 'real'

        class iAntiCheating:
            def exuteCor(self, *a): return 'real'
            def heartBeatCheck(self, *a): return 'real'
            def checkConstantValue(self, *a): return 'real'
            def checkFireSpeed(self, *a): return 'real'

        rec_inst = RecordMgr()
        tr_inst = TouchRecorder()
        TouchRecorder.instance = tr_inst

        fake_mods = {
            'anticheat_record.record_mgr': types.SimpleNamespace(RecordMgr=RecordMgr),
            'helpers.TouchRecorder': types.SimpleNamespace(TouchRecorder=TouchRecorder),
            'entities.iAntiCheating': types.SimpleNamespace(iAntiCheating=iAntiCheating),
            'Globals': types.SimpleNamespace(anticheat_record=rec_inst),
        }
        with patch.dict(sys.modules, fake_mods):
            self.ns['_pb_ac_install']()

        self.assertIsNone(rec_inst.pushBackCameraRotate((1, 2)))
        self.assertIsNone(rec_inst.triggerHurt(0))
        packer_gen = rec_inst.recordPacker()
        self.assertIsInstance(packer_gen, types.GeneratorType)
        self.assertEqual(list(packer_gen), [])
        self.assertFalse(rec_inst.is_suspicious)
        self.assertEqual(rec_inst.report_count, 0)
        self.assertEqual(rec_inst.hurt_info_buffer, '')
        self.assertEqual(len(rec_inst.hurt_stamps), 0)
        self.assertEqual(len(rec_inst.record_pool[0]), 0)
        self.assertEqual(len(rec_inst.record_store), 0)
        self.assertIsNone(tr_inst.onWidgetTouched(1, 2, True, None))
        self.assertIsNone(tr_inst.uploadHitTouch(1, 2, True, 'p'))
        self.assertIsNone(tr_inst.uploadMissTouch(1, 2, True))
        self.assertEqual(len(tr_inst.touchRecords), 0)
        ac = iAntiCheating()
        for gen in (ac.exuteCor('t', 's'), ac.heartBeatCheck(), ac.checkConstantValue()):
            self.assertIsInstance(gen, types.GeneratorType)
            self.assertEqual(list(gen), [])
        self.assertIsNone(ac.checkFireSpeed())

    def test_ac_install_cancels_bound_timers_and_patches_player_mro(self):
        deleted_timers = []

        class BaseAC:
            def checkImportantValue(self): return 'real'
            def checkWeaponImportantValue(self): return 'real'

        class PlayerSub(BaseAC):
            def __init__(self):
                self._iAntiCheating__timerCheckCheckValue = 101
                self._iAntiCheating__timerCheckCheckWeaponValue = 102
                self._iAntiCheating__timerCheckCheckRC2Value = 103
                self._iAntiCheating__timerCheckCheckRC4Value = 104

        pl = PlayerSub()
        fake_mods = {
            'BigWorld': types.SimpleNamespace(player=lambda: pl),
            'Timer': types.SimpleNamespace(delTimer=lambda tid: deleted_timers.append(tid)),
            'entities.iAntiCheating': types.SimpleNamespace(iAntiCheating=BaseAC),
        }
        # Re-use specs from _pb_ac_install where BaseAC doesn't have 'AntiCheat' in name; test MRO class name match too
        class iAntiCheatingMixin:
            def checkImportantValue(self): return 'real'
        class AvatarSub(iAntiCheatingMixin):
            def __init__(self):
                self._iAntiCheating__timerCheckCheckValue = 201
                self._iAntiCheating__timerCheckCheckWeaponValue = 202
                self._iAntiCheating__timerCheckCheckRC2Value = 203
                self._iAntiCheating__timerCheckCheckRC4Value = 204
        av = AvatarSub()
        fake_mods['BigWorld'] = types.SimpleNamespace(player=lambda: av)
        with patch.dict(sys.modules, fake_mods):
            self.ns['_pb_ac_install']()

        self.assertEqual(deleted_timers, [201, 202, 203, 204])
        self.assertIsNone(av._iAntiCheating__timerCheckCheckValue)
        self.assertIsNone(av.checkImportantValue())

    def test_tap_fire_reacquire_uses_short_grace_delay(self):
        t = [3000.0]
        with patch('time.time', side_effect=lambda: t[0]):
            self.ns['_pb_aim'](self.me, self.cands)
            t[0] = 3000.30
            self.ns['_pb_aim'](self.me, self.cands)
            self.assertEqual(len(self.rotations), 1)

            # Briefly release fire/trigger and re-acquire within 0.2s
            t[0] = 3000.35
            self.ns['_pb_clear_aim']()
            t[0] = 3000.50
            self.ns['_pb_aim'](self.me, self.cands)
            # Grace delay <= 60ms instead of full 140-230ms
            t[0] = 3000.58
            self.ns['_pb_aim'](self.me, self.cands)
            self.assertEqual(len(self.rotations), 2)


if __name__ == '__main__':
    unittest.main()
