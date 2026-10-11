"""#90's stopped battle can still reach its real result with controls suspended.

All captures and acknowledgments are local replay/fakes.  This does not claim a
device completion; it binds the read-only recovery to the recorded r4 pages.
"""
import time
from types import SimpleNamespace

from test_gameplay_visuals import frame, in_native_context
from test_narrow_result_visuals import native, base_native, graph


def test_native_r4_stale_frame_reaches_real_chest_and_final_without_more_controls(native, tmp_path):
    from ninja_daily.callbacks import GuardedContext
    from ninja_daily.combat import BattleFlow
    from ninja_daily.duel_modes import GameplayFlow
    from ninja_daily.journal import Journal
    from ninja_daily.visual_flow import StalePreAction

    images = {
        'battle': frame('goal_arena_whole_r4_diagnostic-5.png'),
        'chest': frame('goal_arena_r4_afterstop1.png'),
        'final': frame('goal_arena_r4_manual_chest_confirm.png'),
    }

    def check(reco):
        class Session:
            def __init__(self):
                self.state = 'battle'; self.calls = []
                self.deadline = time.monotonic() + 18

            def ready(self, *args):
                if time.monotonic() >= self.deadline:
                    raise RuntimeError('deadline')

            def capture(self):
                return images[self.state]

            def click(self, x, y):
                self.calls.append((self.state, x, y))
                assert self.state == 'chest'
                self.state = 'final'
                return True

            def block_gestures(self, reason):
                raise RuntimeError(reason)

        session = Session()
        journal = Journal(tmp_path / 'journal')
        journal.start_run({'tasks': ['arena']})
        context = GuardedContext(SimpleNamespace(run_recognition=reco), session)
        flow = GameplayFlow(session, context.run_recognition, journal=journal,
                            pause=lambda: setattr(session, 'state', 'chest')
                            if session.state == 'battle' else None)
        battle = BattleFlow(flow)

        def readonly(*args, **kwargs):
            return battle._readonly_settlement('arena', time.monotonic() + 18,
                lambda: battle.priority('arena'), {'jump': 22, 'weapon_left': 1},
                1, StalePreAction('玩法截图已过期'), battle_seen=True)

        battle._run = readonly
        battle.run('arena', seconds=18)

        assert [row['label'] for row in journal.data['receipts']] == ['reward', 'settlement']
        assert len(session.calls) == 1 and session.calls[0][0] == 'chest'
        suspended = next(row for row in flow.evidence if row.get('kind') == 'controls_suspended')
        assert suspended['trigger'] == 'stale_replan_window_expired'
        assert suspended['acknowledged_actions_before'] == {'jump': 22, 'weapon_left': 1}
        assert suspended['actions_after_suspend'] == 0 and suspended['settlement_confirmed']
        print('arena-r4-stale-readonly-native', dict(calls=session.calls,
              receipt_labels=[row['label'] for row in journal.data['receipts']]), flush=True)

    in_native_context(native, images['battle'], check)
