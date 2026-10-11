"""Current challenge ownership precedes retained, unresolved battle loot."""
from pathlib import Path
import pytest
from ninja_daily import arena_daily, arena_result_recovery
from ninja_daily.invite_settings import InvitationUI
from ninja_daily.visual_flow import FlowStopped
from test_invitation_arena_challenge_recovery import pending_coin
from test_invitation_arena_rank_recovery import settings_route


def retained_loot(monkeypatch, flow):
    # Routing oracle only; the existing loot reader/source tests own its format.
    path=Path(flow.journal.root)/arena_result_recovery.RATION_FILE
    raw=b'explicit-unresolved-routing-oracle';path.write_bytes(raw)
    calls=[]
    monkeypatch.setattr(arena_result_recovery,'has_pending',lambda f,*a:True)
    def recover(*a,**kw):
        calls.append('old_loot')
        raise FlowStopped('old loot cannot own the visible challenge modal')
    monkeypatch.setattr(arena_result_recovery,'recover',recover)
    return path,raw,calls


def test_acknowledged_challenge_finishes_without_intercepting_old_loot(tmp_path,monkeypatch):
    s,f,j=pending_coin(tmp_path,monkeypatch)
    path,raw,old=retained_loot(monkeypatch,f)
    route=settings_route(f,s)
    InvitationUI(f).enter()
    assert s.calls==['claim','confirm'] and len(j.data['receipts'])==1
    assert route==['home','settings'] and not old
    assert path.read_bytes()==raw and not arena_daily.has_pending(f)


@pytest.mark.parametrize('fault',['quantity','friend','rank_pending','stale','cancel','context'])
def test_challenge_failure_cannot_fall_through_to_old_loot(tmp_path,monkeypatch,fault):
    from ninja_daily import arena_rank
    s,f,j=pending_coin(tmp_path,monkeypatch)
    path,raw,old=retained_loot(monkeypatch,f);route=settings_route(f,s)
    if fault=='quantity':s.scenes['reward'].pop('arena_daily_reward_single_quantity')
    elif fault=='friend':s.scenes['reward']['pve_navigation_friend_overlay']=True
    elif fault=='rank_pending':monkeypatch.setattr(arena_rank,'has_pending',lambda f:True)
    elif fault=='stale':
        original=f.recognize
        def slow(*args):s.clock+=2.;return original(*args)
        f.recognize=slow
    elif fault=='cancel':s.cancelled=True
    else:j.current_day=lambda:'2026-09-10'
    with pytest.raises((FlowStopped,RuntimeError)):InvitationUI(f).enter()
    assert s.calls==['claim'] and not j.data['receipts'] and not route and not old
    assert path.read_bytes()==raw


@pytest.mark.parametrize('fault',['no_pending','no_arena','no_visible_challenge'])
def test_unowned_or_unseen_modal_keeps_original_loot_route(tmp_path,monkeypatch,fault):
    s,f,j=pending_coin(tmp_path,monkeypatch)
    path,raw,old=retained_loot(monkeypatch,f);route=settings_route(f,s)
    if fault=='no_pending':monkeypatch.setattr(arena_daily,'has_pending',lambda f:False)
    elif fault=='no_arena':
        j.data['active_run']['request']['tasks']=['rice']
        def unowned_home(*args):raise FlowStopped('unowned reward blocks HOME')
        f.home=unowned_home
    else:s.scenes['reward'].pop('arena_daily_reward_title')
    with pytest.raises(FlowStopped):InvitationUI(f).enter()
    assert s.calls==['claim'] and not j.data['receipts'] and not route
    assert old==([] if fault=='no_arena' else ['old_loot'])
    assert path.read_bytes()==raw
