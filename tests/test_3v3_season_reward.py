"""A single observed free season offer is not daily or combat completion."""
from types import SimpleNamespace
import pytest
from ninja_daily.daily_objectives import claim_3v3_season_reward
from ninja_daily.visual_flow import FlowStopped
from test_duel_daily_objectives import make_daily, read


def setup(sticky=False):
    s,f,j=make_daily();s.deadline=100
    s.scene='offer';s.scenes['offer']={'3v3_daily_season_reward','3v3_lobby'}
    s.transitions[('offer','3v3_daily_season_reward')]='offer' if sticky else 'lobby'
    original=s.ready
    def ready(*args):
        original(*args)
        if s.clock>=s.deadline:raise RuntimeError('deadline')
    s.ready=ready
    return s,f,j


def test_claim_once_then_read_daily_without_battle_or_completion_receipt():
    s,f,j=setup();result=read(f)
    assert len(result['objectives'])==4
    assert s.calls[0]==('offer','3v3_daily_season_reward') and len(s.calls)==4
    assert f.evidence[0]['acknowledged'] and f.evidence[0]['lobby_confirmed']
    assert not j.receipts and f.starts==f.completed==0 and s.deadline==100


def test_persistent_offer_never_replays_click():
    s,f,j=setup(sticky=True)
    with pytest.raises((FlowStopped,RuntimeError)):claim_3v3_season_reward(f)
    assert s.calls==[('offer','3v3_daily_season_reward')] and s.clock<=8.5
    assert not f.evidence[0]['lobby_confirmed'] and not j.receipts
    with pytest.raises(FlowStopped):claim_3v3_season_reward(f)
    assert len(s.calls)==1 and s.deadline==100


@pytest.mark.parametrize('problem',['guard','missing_guard','proof','stale','cancel','deadline','ack'])
def test_new_frame_failure_does_not_claim_or_open_daily(problem):
    s,f,j=setup();original=f.recognize;capture=s.capture;frames=0
    def shot():
        nonlocal frames
        frames+=1;return capture()
    def reco(name,image):
        if frames>=2:
            if name=='玩法_pve_navigation_guard':
                if problem=='guard':return SimpleNamespace(hit=True,box=None)
                if problem=='missing_guard':return SimpleNamespace(hit=None,box=None)
            if name=='玩法_3v3_daily_season_reward':
                if problem=='proof':return SimpleNamespace(hit=False,box=None)
                if problem=='stale':s.clock+=1.8
                if problem=='cancel':s.cancel=True
                if problem=='deadline':s.clock=101
        return original(name,image)
    s.capture=shot;f.recognize=reco
    if problem=='ack':s.click=lambda *args:False
    with pytest.raises((FlowStopped,RuntimeError)):read(f)
    assert not s.calls and not j.receipts and s.deadline==100
    assert not f.evidence[0]['acknowledged']


def test_unknown_offer_is_never_claimed():
    s,f,j=setup();s.scenes['offer']={'3v3_lobby'}
    claim_3v3_season_reward(f)
    assert not s.calls and not f.evidence and not j.receipts


@pytest.mark.parametrize('overlay',['surface','received'])
def test_partial_reward_over_visible_lobby_stops_entire_daily_flow(overlay):
    s,f,j=setup()
    s.scenes['offer']={'3v3_lobby','3v3_daily_lobby','3v3_daily_open',
                       '3v3_daily_season_reward_'+overlay}
    with pytest.raises(FlowStopped):read(f)
    assert not s.calls and not f.evidence and not j.receipts


def test_unproved_reward_after_ack_does_not_count_as_lobby_arrival():
    s,f,j=setup()
    s.scenes['lobby'].add('3v3_daily_season_reward_surface')
    with pytest.raises((FlowStopped,RuntimeError)):read(f)
    assert s.calls==[('offer','3v3_daily_season_reward')]
    assert f.evidence[0]['acknowledged'] and not f.evidence[0]['lobby_confirmed']
    assert not j.receipts and s.deadline==100


@pytest.mark.parametrize('step',['notice','daily'])
def test_new_reward_overlay_at_fresh_action_stops_before_click(step):
    from ninja_daily.daily_objectives import dismiss_3v3_season_notice
    s,f,j=make_daily();capture=s.capture;frames=0
    if step=='notice':s.scenes['lobby'].add('3v3_daily_season_notice')
    def shot():
        nonlocal frames
        frames+=1
        if frames>=(2 if step=='notice' else 4):
            s.scenes['lobby'].add('3v3_daily_season_reward_surface')
        return capture()
    s.capture=shot
    with pytest.raises(FlowStopped):
        (dismiss_3v3_season_notice if step=='notice' else read)(f)
    assert not s.calls and not j.receipts
