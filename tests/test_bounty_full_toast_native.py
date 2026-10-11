"""Mandatory physical full-team toast; no native device actions permitted."""
from pathlib import Path
import hashlib
import pytest
from test_gameplay_visuals import native,frame,in_native_context
ROOT=Path(__file__).resolve().parents[1]
FIXTURES={
 'r209_bounty_watch_0845_00.png':'ba6c3be632fd1466f316fcb333b945af9602b42e5f157fb27710bd3cd92729a5',
 'r209_bounty_watch_0845_03.png':'b48f1f6191e59e5126f662640404087a1c633998c3bcca91b8770f08f5db6192'}
def actual(file):
    p=ROOT/'.local/expanded-gameplay-20260907'/file
    assert p.exists(),'mandatory bounty failure fixture missing'
    assert hashlib.sha256(p.read_bytes()).hexdigest()==FIXTURES[file]
    return frame(file)

def test_real_full_toast_settles_either_pending_slot_only_on_complete_lobby(native):
    image=actual('r209_bounty_watch_0845_00.png')
    def check(reco):
        assert reco('玩法_bounty_lobby',image).hit
        assert not reco('玩法_pve_navigation_guard',image).hit
        for n in ('bounty_full_toast','bounty_join_failed_toast','bounty_expired','bounty_slot_1_expired'):
            assert reco('玩法_'+n,image).hit,n
        assert not reco('玩法_bounty_room',image).hit
        assert not reco('玩法_bounty_prepare',image).hit
    in_native_context(native,image,check)

def test_real_clear_lobby_does_not_expire_independent_live_second_slot(native):
    image=actual('r209_bounty_watch_0845_03.png')
    def check(reco):
        assert reco('玩法_bounty_lobby',image).hit
        assert not reco('玩法_bounty_full_toast',image).hit
        assert not reco('玩法_bounty_join_failed_toast',image).hit
        assert not reco('玩法_bounty_slot_1_expired',image).hit
        # This frame's original grade crop does not meet its .8 threshold.
        # Clearing a rejection must never substitute for full card authority.
        assert not reco('玩法_bounty_row_slot_1_bounty_A_鬼头陀',image).hit
    in_native_context(native,image,check)

@pytest.mark.parametrize('file',list(FIXTURES))
def test_toast_removed_cannot_settle_live_pending_second_slot(native,file):
    image=actual(file);image[225:290,450:830]=0
    in_native_context(native,image,lambda reco:check_clear(reco,image))

def check_clear(reco,image):
    assert not reco('玩法_bounty_full_toast',image).hit
    assert not reco('玩法_bounty_join_failed_toast',image).hit
    assert not reco('玩法_bounty_slot_1_expired',image).hit

@pytest.mark.parametrize('file',['summon_stable_live.png','expanded_arena_fix9_paused.png','expanded_fix10_arena_exit_dialog.png'])
def test_unrelated_pages_cannot_be_full_team_rejections(native,file):
    image=frame(file)
    in_native_context(native,image,lambda reco:check_clear(reco,image))
