"""Verify LoadingGuardScript.inc wraps server-streamed callbacks cleanly."""

from pathlib import Path
import sys
import types
import unittest
from unittest.mock import patch


SCRIPT = Path(__file__).resolve().parents[1] / 'src' / 'LoadingGuardScript.inc'


class LoadingGuardTests(unittest.TestCase):
    def test_wraps_unguarded_callbacks_and_restores_execution_after_loading(self):
        source = SCRIPT.read_text(encoding='utf-8')
        source = source.split('R"POSEIDON_LOADGUARD(\n', 1)[1].rsplit('\n)POSEIDON_LOADGUARD"', 1)[0]

        calls = []
        player = types.SimpleNamespace(clientMapLoading=False)
        bigworld = types.ModuleType('BigWorld')
        bigworld.player = lambda: player
        globals_mod = types.ModuleType('Globals')
        globals_mod.inLoading = False
        globals_mod.inLoadingStage1 = False
        globals_mod.inLoadingStage2 = False

        ns = {
            '_pb_gameplay_player': lambda entity=None: calls.append(('gameplay', entity)) or True,
            '_pb_install_spectator_hook': lambda now=0: calls.append(('spec', now)),
            '_pb_ac_install': lambda: calls.append(('ac',)),
            '_pb_nograss_apply': lambda scene=None: calls.append(('nograss',)),
            '_pb_blood_scan_pooled': lambda mode=0: calls.append(('blood',)),
            '_pb_gun_sync': lambda: calls.append(('gun',)),
            '_pb_loot_scan': lambda d=0, s=(): calls.append(('loot',)) or ['1', 'row'],
        }

        with patch.dict(sys.modules, {'BigWorld': bigworld, 'Globals': globals_mod}):
            exec(compile(source, str(SCRIPT), 'exec'), ns)
            # Execute a second time to verify idempotency.
            exec(compile(source, str(SCRIPT), 'exec'), ns)

            globals_mod.inLoading = True
            self.assertFalse(ns['_pb_gameplay_player'](player))
            ns['_pb_install_spectator_hook'](1.0)
            ns['_pb_ac_install']()
            ns['_pb_nograss_apply'](None)
            ns['_pb_blood_scan_pooled'](1)
            ns['_pb_gun_sync']()
            self.assertEqual(ns['_pb_loot_scan'](100.0, ()), ['0'])
            self.assertEqual(calls, [])

            globals_mod.inLoading = False
            player.clientMapLoading = True
            self.assertFalse(ns['_pb_gameplay_player'](player))
            ns['_pb_ac_install']()
            self.assertEqual(calls, [])

            player.clientMapLoading = False
            self.assertTrue(ns['_pb_gameplay_player'](player))
            ns['_pb_install_spectator_hook'](2.0)
            ns['_pb_ac_install']()
            ns['_pb_nograss_apply'](None)
            ns['_pb_blood_scan_pooled'](1)
            ns['_pb_gun_sync']()
            self.assertEqual(ns['_pb_loot_scan'](100.0, ()), ['1', 'row'])
            self.assertEqual(
                calls,
                [('gameplay', player), ('spec', 2.0), ('ac',), ('nograss',), ('blood',), ('gun',), ('loot',)],
            )


if __name__ == '__main__':
    unittest.main()
