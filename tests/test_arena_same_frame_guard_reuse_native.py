"""Mandatory actual full rows in the real menu capture scope; no input."""
from types import SimpleNamespace
import pytest
from ninja_daily import arena_daily
from ninja_daily.duel_modes import GameplayFlow
from ninja_daily.visual_flow import FlowStopped
from test_arena_coins4000_full_native import image,POSITIVE,native,base_native,graph
from test_gameplay_visuals import in_native_context


@pytest.mark.parametrize('name',POSITIVE)
def test_actual_two_fresh_menu_frames_keep_full_rows_and_one_invitation_proof(native,name):
    im=image(name)
    def run(reco):
        s=SimpleNamespace(ready=lambda *a:None,capture=lambda:im,
                          click=lambda *a:pytest.fail('read only'))
        calls=[]
        f=GameplayFlow(s,lambda n,p:measured(n,p),now=lambda:0.,pause=lambda:None)
        def measured(node,picture):
            calls.append((f.frame_epoch,node));return reco(node,picture)
        def scoped():
            for epoch in (1,2):
                f.capture();rows=arena_daily._rows(f);arena_daily._safe(f)
                assert [(r['id'],r['current'],r['target']) for r in rows]==[
                    ('coins',4000,4000),('score',15055675,20000000),('boss',5,6)]
                f.require('arena_daily_claim');f.fresh_ready(pre_action=True)
                assert sum(e==epoch and n=='玩法_pve_navigation_friend_overlay' for e,n in calls)==1
                assert all(sum(e==epoch and n=='玩法_'+guard for e,n in calls)==1 for guard in (
                    'arena_previous_badge','arena_trophy_title','arena_downgrade_title','arena_previous_coins_title'))
        f._arena_menu_call(scoped)
        assert not f.cache and not f.details and not f.evidence
    in_native_context(native,im,run)


@pytest.mark.parametrize('guard',arena_daily.GUARDS)
def test_actual_negative_cannot_authorize_next_frame_with_changed_guard(native,guard):
    im=image(POSITIVE[0])
    def run(reco):
        s=SimpleNamespace(ready=lambda *a:None,capture=lambda:im,
                          click=lambda *a:pytest.fail('no input'))
        f=GameplayFlow(s,lambda n,p:measured(n,p),now=lambda:0.,pause=lambda:None)
        def measured(node,picture):
            detail=reco(node,picture)
            if f.frame_epoch>=2 and node=='玩法_'+guard:
                return SimpleNamespace(hit=True,box=None) # Explicit injected danger after real first proof.
            return detail
        def scoped():
            f.capture();arena_daily._rows(f)
            with pytest.raises(FlowStopped):f.capture();arena_daily._safe(f)
        f._arena_menu_call(scoped)
        assert not f.cache and not f.details and not f.evidence
    in_native_context(native,im,run)
