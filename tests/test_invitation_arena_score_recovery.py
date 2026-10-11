"""An existing complete score is only a navigation recovery, not a new win."""
import pytest
from ninja_daily.invite_settings import InvitationUI
from ninja_daily.visual_flow import FlowStopped
from test_arena_result_flow import make


@pytest.mark.parametrize('page',['arena_result_score','arena_result_classic_score'])
def test_saved_score_returns_home_without_new_receipt_or_battle(page):
    s,f,receipts=make('final')
    s.scenes['final'].discard('arena_result_score');s.scenes['final'].add(page)
    calls=[]
    def home(task):
        assert task=='arena' and s.scene=='lobby'
        s.scenes['home']={'home'};s.scene='home';calls.append('home')
    f.home=home;f._preproof=lambda operation:calls.append('settings')
    f._arena_menu_call=lambda operation:operation();f.wait=lambda *a,**kw:None
    ui=InvitationUI(f);ui.enter()
    assert s.calls==[('final','arena_dismiss')] and calls==['home','settings']
    assert not receipts and ui.opened
    assert f.evidence[-1]['new_battle'] is False


def test_score_with_new_danger_does_not_restore_invitation():
    s,f,receipts=make('final');s.scenes['final'].add('revive')
    with pytest.raises(FlowStopped):InvitationUI(f).enter()
    assert not s.calls and not receipts
