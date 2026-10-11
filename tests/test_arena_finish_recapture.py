"""Only a failed proof before dispatch may be recaptured; input is single-shot."""
from types import SimpleNamespace
import pytest
from test_arena_result_flow import make
from ninja_daily.combat import BattleFlow
from ninja_daily.visual_flow import MissingPreActionProof,FlowStopped

def test_missing_terminal_title_on_first_frame_then_complete_frame_dispatches_once():
    s,f,r=make('final');reco=f.recognize;misses=[]
    def transient(name,image):
        if name=='玩法_arena_dismiss' and not misses:
            misses.append(True);return SimpleNamespace(hit=False,box=None)
        return reco(name,image)
    f.recognize=transient
    BattleFlow(f).finish_arena_result()
    assert s.calls==[('final','arena_dismiss')] and not r and s.scene=='lobby'
    assert s.clock==.8 and s.deadline==100.

def test_three_missing_proofs_exhaust_without_reservation_or_dispatch():
    s,f,r=make('final');reco=f.recognize;reads=[]
    def missing(name,image):
        if name=='玩法_arena_dismiss':
            reads.append(True);return SimpleNamespace(hit=False,box=None)
        return reco(name,image)
    f.recognize=missing
    with pytest.raises(MissingPreActionProof):BattleFlow(f).finish_arena_result()
    assert len(reads)==3 and s.clock==.8 and not s.calls and not r

@pytest.mark.parametrize('danger',['pause_dialog','unknown_dialog','friend_overlay','death','revive','card_shop','relay_selector'])
def test_danger_on_replacement_frame_never_authorizes_confirmation(danger):
    s,f,r=make('final');reco=f.recognize;missed=[]
    def transient(name,image):
        if name=='玩法_arena_dismiss' and not missed:
            missed.append(True);return SimpleNamespace(hit=False,box=None)
        return reco(name,image)
    f.recognize=transient;pause=s.pause
    def unsafe():pause();s.scenes['final'].add(danger)
    f.pause=unsafe
    with pytest.raises(FlowStopped):BattleFlow(f).finish_arena_result()
    assert not s.calls and not r

@pytest.mark.parametrize('problem',['cancel','deadline'])
def test_cancel_or_original_deadline_while_replacing_proof_stops(problem):
    s,f,r=make('final');reco=f.recognize
    def missing(name,image):
        if name=='玩法_arena_dismiss':return SimpleNamespace(hit=False,box=None)
        return reco(name,image)
    f.recognize=missing;pause=s.pause
    def stopped():
        pause()
        if problem=='cancel':s.cancel=True
        else:s.clock=6
    f.pause=stopped
    with pytest.raises((RuntimeError,MissingPreActionProof)):BattleFlow(f).finish_arena_result()
    assert not s.calls and not r and s.deadline==100.

def test_even_missing_proof_exception_from_dispatch_cannot_repeat_input():
    s,f,r=make('final');attempts=[]
    def uncertain(*args):
        attempts.append(args);raise MissingPreActionProof('after dispatch')
    s.click=uncertain
    with pytest.raises(MissingPreActionProof):BattleFlow(f).finish_arena_result()
    assert len(attempts)==1 and not r and s.deadline==100.
