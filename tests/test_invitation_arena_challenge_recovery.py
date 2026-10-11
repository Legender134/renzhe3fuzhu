"""An interrupted challenge reward can finish before restoring invitations."""
import pytest
from ninja_daily import arena_daily, arena_rank
from ninja_daily.invite_settings import InvitationUI
from ninja_daily.visual_flow import FlowStopped
from test_arena_daily_single_reward import single_weapon
from test_invitation_arena_rank_recovery import settings_route


def pending_coin(tmp_path, monkeypatch):
    session, flow, journal = single_weapon(tmp_path, '8500')
    session.scenes['reward']['arena_daily_reward_single_name'] = '忍币'
    original = arena_daily._write
    def interrupted(flow, pending, status):
        original(flow, pending, status)
        if status == 'acknowledged':
            raise RuntimeError('interrupted')
    monkeypatch.setattr(arena_daily, '_write', interrupted)
    with pytest.raises(RuntimeError, match='interrupted'):
        arena_daily.claim(flow)
    monkeypatch.setattr(arena_daily, '_write', original)
    return session, flow, journal


def test_owned_single_coin_claim_finishes_before_invitation_navigation(tmp_path, monkeypatch):
    session, flow, journal = pending_coin(tmp_path, monkeypatch)
    calls = settings_route(flow, session)
    ui = InvitationUI(flow)
    ui.enter()
    assert session.calls == ['claim', 'confirm'] and len(journal.data['receipts']) == 1
    assert calls == ['home', 'settings'] and ui.opened
    assert not arena_daily.has_pending(flow)


@pytest.mark.parametrize('failure', ['two_pending', 'missing_quantity'])
def test_incomplete_or_conflicting_challenge_never_navigates(tmp_path, monkeypatch, failure):
    session, flow, journal = pending_coin(tmp_path, monkeypatch)
    calls = settings_route(flow, session)
    if failure == 'two_pending':
        monkeypatch.setattr(arena_rank, 'has_pending', lambda f: True)
    else:
        session.scenes['reward'].pop('arena_daily_reward_single_quantity')
    with pytest.raises(FlowStopped):
        InvitationUI(flow).enter()
    assert session.calls == ['claim'] and not calls and not journal.data['receipts']
