"""Reward ACK and modal recovery do not manufacture a daily/battle finish."""
import pytest
from types import SimpleNamespace
from ninja_daily.duel_modes import GameplayFlow
from ninja_daily.visual_flow import FlowStopped
from ninja_daily.three_v_three_daily_rewards import confirm_participation_reward


def make(*,danger=None,changed=False,remains=False):
    state={'scene':'reward','captures':0};calls=[];receipts=[];diagnostics=[]
    def capture():
        state['captures']+=1
        if changed and state['captures']>=2:return 'unknown'
        return state['scene']
    def click(*a):
        calls.append(a)
        if not remains:state['scene']='panel'
        return True
    def reco(name,img):
        hit=(name==danger or img=='reward' and name in ('玩法_3v3_daily_participation_reward','玩法_3v3_daily_participation_reward_confirm','玩法_3v3_daily_participation_reward_title')
             or img=='panel' and name=='玩法_3v3_daily_panel')
        return SimpleNamespace(hit=hit,box=[20,20,30,30] if hit else None)
    journal=SimpleNamespace(record_receipt=lambda *a:receipts.append(a) or {'path':'reward.png'},
                            record_diagnostic=lambda *a:diagnostics.append(a) or {'path':'diagnostic.png'})
    s=SimpleNamespace(capture=capture,click=click,ready=lambda *a:None,deadline=None)
    f=GameplayFlow(s,reco,journal=journal,pause=lambda:None)
    return f,calls,receipts,diagnostics


@pytest.mark.parametrize('recovering',[False,True])
def test_exact_reward_confirmation_records_only_appropriate_evidence(recovering):
    f,calls,receipts,diagnostics=make()
    e=confirm_participation_reward(f,recovering=recovering)
    assert len(calls)==1 and e['confirmed'] and e['amount']==70
    assert len(receipts)==(0 if recovering else 1) and len(diagnostics)==(1 if recovering else 0)
    assert f.starts==f.completed==0 and f.session.deadline is None


@pytest.mark.parametrize('danger',['玩法_arena_menu_dialog_guard','玩法_pve_navigation_friend_overlay','玩法_narrow_fast_relay_selector'])
def test_other_dialog_never_authorizes_reward_confirmation(danger):
    f,calls,receipts,diagnostics=make(danger=danger)
    with pytest.raises(FlowStopped):confirm_participation_reward(f)
    assert not calls and not receipts and f.session.deadline is None


@pytest.mark.parametrize('case',['changed','remains'])
def test_changed_or_still_present_modal_never_repeats_confirmation(case):
    f,calls,receipts,diagnostics=make(**{case:True})
    with pytest.raises(FlowStopped):confirm_participation_reward(f)
    assert len(calls)==(0 if case=='changed' else 1) and f.session.deadline is None
