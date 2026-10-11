"""Only the observed season information notice may be acknowledged once."""
from types import SimpleNamespace
import pytest
from ninja_daily.daily_objectives import dismiss_3v3_season_notice
from ninja_daily.visual_flow import FlowStopped
from test_duel_daily_objectives import make_daily, read


def setup(sticky=False):
    s,f,j=make_daily();s.deadline=100
    s.scene='notice';s.scenes['notice']={'3v3_daily_season_notice','3v3_lobby'}
    s.transitions[('notice','3v3_daily_season_notice')]='notice' if sticky else 'lobby'
    original=s.ready
    def ready(*args):
        original(*args)
        if s.clock>=s.deadline:raise RuntimeError('deadline')
    s.ready=ready
    return s,f,j


def test_notice_is_confirmed_once_before_daily_read_and_has_no_receipt():
    s,f,j=setup();result=read(f)
    assert len(result['objectives'])==4 and s.scene=='lobby'
    assert s.calls[0]==('notice','3v3_daily_season_notice')
    assert len(s.calls)==4 and not j.receipts and f.starts==f.completed==0
    assert s.deadline==100


def test_persistent_notice_does_not_replay_confirmation_or_open_daily_panel():
    s,f,j=setup(sticky=True)
    with pytest.raises((RuntimeError,FlowStopped)):read(f)
    assert s.calls==[('notice','3v3_daily_season_notice')] and s.clock<=8.5
    assert not j.receipts and not f.evidence and s.deadline==100
    with pytest.raises(FlowStopped):dismiss_3v3_season_notice(f)
    assert len(s.calls)==1


@pytest.mark.parametrize('problem',['guard','stale','cancel','deadline','proof','ack'])
def test_fresh_failure_before_notice_action_never_opens_panel(problem):
    s,f,j=setup();original=f.recognize;capture=s.capture;frames=0
    def shot():
        nonlocal frames
        frames+=1;return capture()
    def reco(name,image):
        if frames>=2:
            if problem=='guard' and name=='玩法_pve_navigation_guard':return SimpleNamespace(hit=True,box=None)
            if name=='玩法_3v3_daily_season_notice':
                if problem=='stale':s.clock+=1.8
                if problem=='cancel':s.cancel=True
                if problem=='deadline':s.clock=101
                if problem=='proof':return SimpleNamespace(hit=False,box=None)
        return original(name,image)
    s.capture=shot;f.recognize=reco
    if problem=='ack':s.click=lambda *args:False
    with pytest.raises((FlowStopped,RuntimeError)):read(f)
    assert not s.calls and not j.receipts and not f.evidence and s.deadline==100


def test_other_notice_without_exact_proof_is_not_dismissed():
    s,f,j=setup();s.scenes['notice']={'3v3_lobby'}
    with pytest.raises(FlowStopped):read(f)
    assert not s.calls and not j.receipts
