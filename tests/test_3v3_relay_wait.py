"""Observed relay expiry cannot resume inputs or create an early receipt."""
import pytest
from ninja_daily.combat import BattleFlow
from ninja_daily.visual_flow import FlowStopped, StalePreAction
from test_duel_modes import make


def setup():
    s,f,p,j,l=make('3v3');s.scene='run'
    s.transitions[('run','jump')]='relay'
    s.scenes.update(relay={'relay_selector','hud','jump'}, data={'3v3_spectator_loading'},
        spectate={'3v3_spectator'}, unknown=set(), unsafe={'hud','jump'})
    return s,f,j


def run(s,f,suspended,seconds=60,battle_seen=True):
    b=BattleFlow(f)
    if not suspended:return b.run('3v3',seconds=seconds)
    s.scene='relay'
    original=b._run
    b._run=lambda *a: b._readonly_settlement('3v3',seconds,lambda:b.priority('3v3'),
        {'jump':2},3,StalePreAction('stale'),battle_seen=battle_seen)
    try:return b.run('3v3',seconds=seconds)
    finally:b._run=original


@pytest.mark.parametrize('suspended',[False,True])
def test_relay_data_then_spectator_waits_for_a_real_settlement(suspended):
    s,f,j=setup();old=f.pause
    def pause():
        assert not j.receipts
        old()
        if s.clock>=20:s.scene='score'
        elif s.clock>=15:s.scene='spectate'
        elif s.clock>=10:s.scene='data'
    f.pause=pause;run(s,f,suspended)
    assert len(j.receipts)==1 and s.calls==([] if suspended else [('run','jump')])
    assert any(e['name']=='玩法_3v3_relay' for e in f.evidence)
    assert any(e['name']=='玩法_3v3_spectator' for e in f.evidence)


@pytest.mark.parametrize('suspended',[False,True])
@pytest.mark.parametrize('state',['relay','data','unknown','unsafe','pause_dialog','card_shop','revive'])
def test_relay_failure_does_not_click_or_save_a_receipt(suspended,state):
    s,f,j=setup();old=f.pause
    if state not in s.scenes:s.scenes[state]={state}
    def pause():
        old()
        if s.clock>=2:s.scene=state
    f.pause=pause
    with pytest.raises(FlowStopped):run(s,f,suspended)
    assert not j.receipts and s.calls==([] if suspended else [('run','jump')])
    assert s.clock<31


@pytest.mark.parametrize('suspended',[False,True])
def test_original_battle_deadline_still_bounds_relay(suspended):
    s,f,j=setup()
    with pytest.raises(FlowStopped):run(s,f,suspended,seconds=4)
    assert 4<=s.clock<4.5 and not j.receipts


@pytest.mark.parametrize('state',['relay','data','spectate'])
def test_cold_start_never_accepts_postdeath_pages(state):
    s,f,j=setup();s.scene=state
    with pytest.raises(FlowStopped,match='缺少本局战斗'):run(s,f,False)
    assert not s.calls and not j.receipts


def test_relay_cannot_reappear_after_observed_spectator():
    s,f,j=setup();old=f.pause
    def pause():
        old()
        s.scene='relay' if any(e['name']=='玩法_3v3_spectator' for e in f.evidence) else 'spectate'
    f.pause=pause
    with pytest.raises(FlowStopped):run(s,f,False)
    assert s.calls==[('run','jump')] and not j.receipts and s.clock<2


@pytest.mark.parametrize('suspended',[False,True])
def test_first_spectator_slide_can_take_five_seconds_without_any_input(suspended):
    s,f,j=setup();old=f.pause
    def pause():
        old()
        if s.clock>=10:s.scene='score'
        elif s.clock>=7:s.scene='spectate'
        elif s.clock>=2:s.scene='unknown'
    f.pause=pause;run(s,f,suspended)
    assert len(j.receipts)==1 and s.calls==([] if suspended else [('run','jump')])


@pytest.mark.parametrize('suspended',[False,True])
def test_unknown_page_after_complete_spectator_keeps_short_bound(suspended):
    s,f,j=setup();old=f.pause
    def pause():
        old();s.scene='unknown' if s.clock>=2 else 'spectate'
    f.pause=pause
    with pytest.raises(FlowStopped):run(s,f,suspended)
    assert 5<=s.clock<6 and not j.receipts
    assert s.calls==([] if suspended else [('run','jump')])
