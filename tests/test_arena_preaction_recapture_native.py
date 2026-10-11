"""Actual #88 nori glint followed by a separately recorded complete frame.

The ordering and ACKs are host test inputs, not a claimed device chronology.
"""
import time
from types import SimpleNamespace

import pytest
from test_narrow_result_visuals import native, base_native, graph
from test_gameplay_visuals import frame, in_native_context
from test_arena_preaction_recapture import GUARDS

GLINT = 'goal_arena_whole_r3_diagnostic-5.png'
GOOD = 'arena_uncheck_dash.png'


@pytest.mark.parametrize('glint_file,leaf,count', [
    (GLINT, 'rice_nori', 370),
    ('goal_arena_whole_r3_retry_diagnostic-5.png', 'start_green', 794),
])
@pytest.mark.parametrize('outcome', ['recover', 'persistent', 'new_guard'])
def test_native_actual_glint_recaptures_without_lowering_rice_threshold(native, graph, outcome, glint_file, leaf, count):
    from ninja_daily.callbacks import GuardedContext
    from ninja_daily.duel_modes import GameplayFlow
    from ninja_daily.budget import BudgetLedger
    from ninja_daily.visual_flow import FlowStopped, MissingPreActionProof
    assert graph['玩法_rice_nori']['recognition']['param']['count'] == 380
    assert graph['玩法_start_green']['recognition']['param']['count'] == 900
    glint, good = frame(glint_file), frame(GOOD)
    pictures = [glint, good] if outcome == 'recover' else [glint]*3 if outcome == 'persistent' else [glint, frame('expanded_arena_fix9_paused.png')]

    def check(reco):
        missed = reco('玩法_' + leaf, glint)
        assert missed.hit is False and missed.raw_detail['all'][0]['count'] == count
        assert not reco('玩法_ordinary_rice', glint).hit
        assert reco('玩法_ordinary_rice', good).hit
        calls, captures, names, ages = [], [], [], []
        session = SimpleNamespace(deadline=time.monotonic()+15, block_gestures=lambda reason: None)
        def ready(*args):
            if time.monotonic() >= session.deadline: raise RuntimeError('deadline')
        session.ready = ready
        def capture():
            assert not calls, 'successful ACK must return without another capture'
            index = min(len(captures), len(pictures)-1); captures.append(index); return pictures[index]
        session.capture = capture
        def click(x, y): calls.append((x, y)); ages.append(time.monotonic()-flow.captured_at); return True
        session.click = click
        context = GuardedContext(SimpleNamespace(run_recognition=reco), session)
        def recognize(name, image):
            names.append((len(captures), name)); return context.run_recognition(name, image)
        ledger = BudgetLedger({'rice': 1})
        flow = GameplayFlow(session, recognize, ledger=ledger, pause=lambda: None)
        original, deadline = flow.recognize, session.deadline
        operation = lambda: flow._arena_menu_call(lambda: flow._arena_action('extra_clear', ('ordinary_rice',)))
        if outcome == 'recover':
            assert operation()
            box = reco('玩法_extra_tick_top_2', good).box
            assert calls == [(box[0]+box[2]//2, box[1]+box[3]//2)]
            assert captures == [0, 1] and max(ages) <= 1.7
        else:
            with pytest.raises(MissingPreActionProof if outcome == 'persistent' else FlowStopped): operation()
            assert not calls and len(captures) == (3 if outcome == 'persistent' else 2)
        for index in range(1, len(captures)+1):
            if outcome == 'new_guard' and index == 2: continue
            assert all((index, name) in names for name in GUARDS)
        assert not ledger.snapshot()['actions'] and flow.starts == flow.completed == 0
        assert flow.recognize is original and not flow.cache and not flow.details and session.deadline == deadline
        print('actual-glint-host-sequence', glint_file, outcome, dict(missed_leaf=leaf, count=count, captures=captures, calls=calls, ages=ages), flush=True)
    in_native_context(native, glint, check)
