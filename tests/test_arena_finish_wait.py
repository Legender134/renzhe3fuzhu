"""An acknowledged final score is a bounded read-only transition."""
import pytest
from ninja_daily.combat import BattleFlow
from ninja_daily.visual_flow import FlowStopped
from test_arena_result_flow import make


def delayed():
    s,f,receipts=make('final');click=s.click
    def dispatch(*args):
        result=click(*args);s.scene='final';return result
    s.click=dispatch
    return s,f,receipts


def test_old_score_then_loading_then_lobby_never_replays_confirmation():
    s,f,r=delayed()
    def pause():
        s.clock+=.4
        s.scene='final' if s.clock<6 else 'loading' if s.clock<8 else 'lobby'
    f.pause=pause
    BattleFlow(f).finish_arena_result()
    assert 8<=s.clock<8.5 and s.calls==[('final','arena_dismiss')] and not r
    assert f.evidence[-1]['success'] and f.evidence[-1]['score_wait_frames']>1
    assert f.evidence[-1]['loading_frames']>0 and s.deadline==100.


@pytest.mark.parametrize('deadline',[2.,100.])
def test_permanent_old_score_never_extends_total_or_session_deadline(deadline):
    s,f,r=delayed();s.deadline=deadline
    with pytest.raises((FlowStopped,RuntimeError)):BattleFlow(f).finish_arena_result()
    assert min(deadline,15)<=s.clock<min(deadline,15)+.5
    assert s.calls==[('final','arena_dismiss')] and not r
    assert not f.evidence[-1]['success'] and s.deadline==deadline


@pytest.mark.parametrize('danger',['pause_dialog','unknown_dialog','friend_overlay','death','revive','card_shop','relay_selector'])
def test_danger_after_acknowledgement_stops_even_with_complete_score(danger):
    s,f,r=delayed();click=s.click
    def dispatch(*args):
        result=click(*args);s.scenes['final'].add(danger);return result
    s.click=dispatch
    with pytest.raises(FlowStopped):BattleFlow(f).finish_arena_result()
    assert s.clock==.4 and s.calls==[('final','arena_dismiss')] and not r
    assert not f.evidence[-1]['success']


def test_unknown_after_old_score_still_has_its_own_three_second_bound():
    s,f,r=delayed()
    def pause():s.clock+=.4;s.scene='final' if s.clock<4 else 'unknown'
    f.pause=pause
    with pytest.raises(FlowStopped,match='未知页面'):BattleFlow(f).finish_arena_result()
    assert 7<=s.clock<8 and len(s.calls)==1 and not r


def test_cancel_while_waiting_never_replays_input():
    s,f,r=delayed()
    def pause():s.clock+=.4;s.cancel=True
    f.pause=pause
    with pytest.raises(RuntimeError,match='cancelled'):BattleFlow(f).finish_arena_result()
    assert len(s.calls)==1 and not r and not f.evidence[-1]['success']
