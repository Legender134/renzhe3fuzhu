"""Recorded arena final dismissal; fake captures/input, never device success."""
import time
from types import SimpleNamespace
import pytest
from test_narrow_result_visuals import native, base_native, graph
from test_gameplay_visuals import frame, in_native_context


@pytest.mark.parametrize('problem', [None, 'stale', 'changed_page'])
@pytest.mark.parametrize('filename',['goal_arena_first_settlement-01.png',
    'c5dcdc80041f4a5ebf3e7d6adbdcd95c-53ff8af7d4c64c9b81edc248a16ad7ff.png'])
def test_native_current_final_finish_keeps_fresh_guarded_dispatch_and_existing_receipt(native, tmp_path, problem,filename):
    from ninja_daily.combat import BattleFlow
    from ninja_daily.duel_modes import GameplayFlow
    from ninja_daily.callbacks import GuardedContext
    from ninja_daily.journal import Journal
    from ninja_daily.budget import BudgetLedger
    from ninja_daily.visual_flow import StalePreAction, MissingPreActionProof
    images = [frame(filename), frame('arena_stable.png')]
    wrong = frame('goal_unknown_only_failure.png')

    class Session:
        def __init__(self):
            self.index = 0; self.calls = []; self.captures = []
            self.deadline = time.monotonic() + 12
        def ready(self, *args):
            if time.monotonic() >= self.deadline: raise RuntimeError('deadline')
        def capture(self):
            self.captures.append(self.index)
            return wrong if problem == 'changed_page' else images[self.index]
        def click(self, x, y):
            self.calls.append((self.index, x, y)); self.index += 1
            return True
        def block_gestures(self, reason): raise RuntimeError(reason)

    def check(reco):
        s = Session(); original_deadline = s.deadline
        journal = Journal(tmp_path / 'journal'); journal.start_run({'tasks': ['arena']})
        # Seed the already-saved settlement precondition. This call is fixture
        # setup, not a claim that finish records or completes another battle.
        journal.record_receipt('arena', images[0], 'settlement')
        before_receipts = list(journal.data['receipts'])
        ledger = BudgetLedger({'rice': 1}); ledger.reserve('arena', 'rice', 1)
        before_budget = ledger.snapshot()
        context = GuardedContext(SimpleNamespace(run_recognition=reco), s)
        seen = []; ages = []
        def recognize(name, image):
            seen.append(name)
            result = context.run_recognition(name, image)
            if problem == 'stale' and name == '玩法_arena_dismiss':
                time.sleep(1.71)
            return result
        f = GameplayFlow(s, recognize, journal=journal, ledger=ledger, pause=lambda: None)
        fresh = f.fresh_ready
        def timed(*args, **kwargs):
            result = fresh(*args, **kwargs)
            ages.append(f.now() - f.captured_at)
            return result
        f.fresh_ready = timed
        if problem:
            expected = StalePreAction if problem == 'stale' else MissingPreActionProof
            with pytest.raises(expected): BattleFlow(f).finish_arena_result()
            assert s.calls == []
        else:
            BattleFlow(f).finish_arena_result()
            assert s.index == 1 and len(s.calls) == 1
            # The existing bounded pre-dispatch recapture can replace a cold
            # stale score frame; after the sole click only the lobby is read.
            assert 2 <= len(s.captures) <= 4
            assert s.captures[:-1] == [0] * (len(s.captures) - 1)
            assert s.captures[-1] == 1
            assert len(ages) == 2 and max(ages) <= 1.7
            assert 990 <= s.calls[0][1] <= 1100 and 625 <= s.calls[0][2] <= 690
        assert seen[:5] == ['玩法_' + n for n in (
            'arena_battle_text_guard','pve_navigation_friend_overlay',
            'pve_fast_card_shop', 'narrow_fast_relay_selector','arena_dismiss')]
        assert f.recognize is recognize and f.cache == f.details == {} and f.frame_consumed
        assert not f.battle_active and s.deadline == original_deadline
        assert journal.data['receipts'] == before_receipts and ledger.snapshot() == before_budget
        print('arena-finish-native', dict(problem=problem, calls=s.calls, captures=s.captures,
              ages=ages, receipt_unchanged=True, budget_unchanged=True), flush=True)
    in_native_context(native, images[0], check)


@pytest.mark.parametrize('phrase',['继续游戏','提示','角色死亡','是否复活'])
def test_synthetic_danger_on_actual_score_still_blocks_confirmation(native,phrase):
    from pathlib import Path
    from PIL import Image,ImageDraw,ImageFont
    import numpy as np
    from ninja_daily.combat import BattleFlow
    from ninja_daily.duel_modes import GameplayFlow
    from ninja_daily.visual_flow import FlowStopped
    font=next((p for p in (Path('/mnt/c/Windows/Fonts/msyh.ttc'),Path('C:/Windows/Fonts/msyh.ttc')) if p.exists()),None)
    if font is None:pytest.skip('test font unavailable')
    canvas=Image.fromarray(frame('c5dcdc80041f4a5ebf3e7d6adbdcd95c-53ff8af7d4c64c9b81edc248a16ad7ff.png')[:,:,::-1])
    draw=ImageDraw.Draw(canvas);draw.rectangle((385,540,740,600),fill=(220,210,180))
    draw.text((400,550),phrase,font=ImageFont.truetype(str(font),28),fill=(20,20,20))
    image=np.asarray(canvas)[:,:,::-1].copy()
    def run(reco):
        assert reco('玩法_arena_battle_text_guard',image).hit
        session=SimpleNamespace(ready=lambda *a:None,capture=lambda:image,
            click=lambda *a:pytest.fail('danger cannot authorize final confirmation'))
        with pytest.raises(FlowStopped):BattleFlow(GameplayFlow(session,reco,pause=lambda:None)).finish_arena_result()
    in_native_context(native,image,run)
