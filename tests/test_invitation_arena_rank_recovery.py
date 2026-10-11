"""Restore invitations only after the uniquely owned rank claim recovers."""
import pytest

from ninja_daily import arena_daily, arena_rank
from ninja_daily.invite_settings import InvitationUI
from ninja_daily.visual_flow import FlowStopped
from test_arena_rank import make, claim
from test_arena_rank_today import today


def settings_route(flow,session):
    calls=[]
    def home(task):
        assert task=='arena' and session.scene=='after'
        session.scenes['home']={'home':True};session.scene='home'
        calls.append('home')
    flow.home=home
    flow._arena_menu_call=lambda operation:operation()
    flow._preproof=lambda action:calls.append('settings')
    flow.wait=lambda *a,**kw:None
    return calls


@pytest.mark.parametrize('status',['open_acknowledged','modal_observed','claim_acknowledged','reward_saved','completed'])
def test_invitation_entry_finishes_owned_today_claim_before_home(tmp_path,monkeypatch,status):
    session,flow,journal=make(tmp_path);today(session)
    original=arena_rank._write
    def crash(f,pending,next_status):
        if next_status==status:raise OSError('marker interrupted')
        return original(f,pending,next_status)
    monkeypatch.setattr(arena_rank,'_write',crash)
    with pytest.raises(OSError):claim(flow)
    monkeypatch.setattr(arena_rank,'_write',original)
    calls=settings_route(flow,session)
    ui=InvitationUI(flow);ui.enter()
    assert session.calls==['open','claim','confirm'] and len(journal.data['receipts'])==1
    assert calls==['home','settings'] and ui.opened
    assert not arena_rank.has_pending(flow)


@pytest.mark.parametrize('failure',['no_pending','two_pending','no_arena','unknown_day'])
def test_ambiguous_or_unowned_rank_modal_does_not_dismiss_or_claim(tmp_path,monkeypatch,failure):
    session,flow,journal=make(tmp_path);today(session);session.scene='modal'
    calls=settings_route(flow,session)
    if failure!='no_pending':
        arena_rank._write(flow,dict(version=1,source='arena_rank',day=journal.current_day(),
            source_run='a'*32),'open_acknowledged')
    if failure=='two_pending':monkeypatch.setattr(arena_daily,'has_pending',lambda f:True)
    if failure=='no_arena':journal.data['active_run']['request']['tasks']=['rice']
    if failure=='unknown_day':session.scenes['modal']['arena_rank_modal_weekday']='明天'
    with pytest.raises(FlowStopped):InvitationUI(flow).enter()
    assert not session.calls and not calls and not journal.data['receipts']
