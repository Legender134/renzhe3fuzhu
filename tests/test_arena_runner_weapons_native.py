"""Current arena priority and scheduler on real frames, with fake host input."""
import time
from types import SimpleNamespace

import pytest
from test_narrow_result_visuals import native, base_native, graph
from test_gameplay_visuals import frame, in_native_context


@pytest.mark.parametrize('file', ['goal_capped_arena_first_observe.png',
                                  'goal_arena_first_passive_later.png','sep26_r72_last-9.png'])
def test_native_current_arena_scheduler_dispatches_one_proved_fresh_action(native, file):
    from ninja_daily.combat import BattleFlow
    from ninja_daily.duel_modes import GameplayFlow
    from ninja_daily.callbacks import GuardedContext

    class EndAfterAction(RuntimeError): pass

    image = frame(file)

    def check(reco):
        calls = []
        ages = []
        leaves = []

        def capture():
            if calls: raise EndAfterAction()
            return image

        def dispatch(*args):
            calls.append(args)
            ages.append(time.monotonic() - flow.captured_at)
            return True

        session = SimpleNamespace(deadline=time.monotonic() + 20, ready=lambda *a: None,
            capture=capture, click=dispatch, swipe=dispatch, block_gestures=lambda reason: None)

        def recognize(name, value):
            result = reco(name, value)
            leaves.append((name, result.hit))
            return result

        guarded = GuardedContext(SimpleNamespace(run_recognition=recognize), session)
        flow = GameplayFlow(session, guarded.run_recognition, pause=lambda: None)
        original = flow.recognize
        try:
            with pytest.raises(EndAfterAction): BattleFlow(flow).run('arena', seconds=15)
        finally:
            print('arena-native-current-scheduler', file, 'ages', ages, 'calls', calls,
                  'leaves', leaves, 'evidence', flow.evidence, flush=True)
        assert len(calls) == 1 and ages[0] <= 1.7
        counts = next(row for row in flow.evidence if row.get('kind') == 'basic_attempts')['attempts']
        assert sum(counts.values()) == 1
        target = next(iter(counts))
        if file == 'goal_arena_first_passive_later.png':
            assert target == 'ultimate'  # This full runner frame has a ready ninjutsu.
        else:
            assert target in ('weapon_left', 'weapon_right', 'jump')
        assert ('玩法_arena_' + target + '_ready', True) in leaves
        assert flow.recognize is original and flow.frame_consumed

    in_native_context(native, image, check)
