"""3v3 entry and post-death waiting have explicit bounded state transitions."""
import pytest
from ninja_daily.combat import BattleFlow
from ninja_daily.visual_flow import FlowStopped
from test_duel_modes import make


def test_known_3v3_loading_and_intro_can_take_fifty_seconds_without_actions():
    s,f,p,j,l=make('3v3');s.scene='loading';s.scenes['loading']={'loading'}
    old=f.pause
    def pause():
        old()
        if s.scene=='loading' and s.clock>=50:s.scene='run'
    f.pause=pause
    BattleFlow(f).run('3v3',seconds=90)
    assert s.calls==[('run','jump')] and len(j.receipts)==1 and s.clock>=50


@pytest.mark.parametrize('seconds,bound',[(90,75),(30,30)])
def test_3v3_known_entry_never_renews_its_bound(seconds,bound):
    s,f,p,j,l=make('3v3');s.scene='loading';s.scenes['loading']={'loading'}
    with pytest.raises(FlowStopped):BattleFlow(f).run('3v3',seconds=seconds)
    assert bound<=s.clock<bound+.5 and not s.calls and not j.receipts


def test_late_unknown_slide_cannot_extend_the_3v3_entry_deadline():
    s,f,p,j,l=make('3v3');s.scene='loading';s.scenes['loading']={'loading'};s.scenes['unknown']=set()
    old=f.pause
    def pause():
        old()
        if s.clock>=74:s.scene='unknown'
    f.pause=pause
    with pytest.raises(FlowStopped):BattleFlow(f).run('3v3',seconds=90)
    assert 75<=s.clock<75.5 and not s.calls and not j.receipts


def spectator_flow():
    s,f,p,j,l=make('3v3');s.scene='run'
    s.scenes['spectate']={'3v3_spectator','hud','jump'}
    s.transitions[('run','jump')]='spectate'
    return s,f,j


def test_spectator_wait_never_uses_visible_controls_or_records_early_receipt():
    s,f,j=spectator_flow();old=f.pause
    def pause():
        assert not j.receipts
        old()
        if s.clock>=2:s.scene='score'
    f.pause=pause
    BattleFlow(f).run('3v3',seconds=60)
    assert s.calls==[('run','jump')] and len(j.receipts)==1
    assert any(e['name']=='玩法_3v3_spectator' for e in f.evidence)


def test_spectator_cold_entry_cannot_be_completed_as_a_battle():
    s,f,j=spectator_flow();s.scene='spectate'
    with pytest.raises(FlowStopped,match='缺少本局战斗'):BattleFlow(f).run('3v3',seconds=60)
    assert not s.calls and not j.receipts


@pytest.mark.parametrize('state',['unknown','combat','pause_dialog','revive','relay_selector','card_shop'])
def test_spectator_change_cannot_resume_controls(state):
    s,f,j=spectator_flow();old=f.pause
    s.scenes['changed']={'hud','jump'} if state=='combat' else set() if state=='unknown' else {state}
    def pause():
        old()
        if any(e['name']=='玩法_3v3_spectator' for e in f.evidence):s.scene='changed'
    f.pause=pause
    with pytest.raises(FlowStopped):BattleFlow(f).run('3v3',seconds=60)
    assert s.calls==[('run','jump')] and not j.receipts
    assert s.clock<4


def test_spectator_wait_is_bounded_by_original_battle_duration():
    s,f,j=spectator_flow()
    with pytest.raises(FlowStopped):BattleFlow(f).run('3v3',seconds=7)
    assert 7<=s.clock<7.5 and s.calls==[('run','jump')] and not j.receipts


def test_3v3_scope_is_restored_even_when_waiting_fails():
    s,f,j=spectator_flow();original=f.recognize
    with pytest.raises(FlowStopped):BattleFlow(f).run('3v3',seconds=1)
    assert f.recognize==original and f.cache==f.details=={}
