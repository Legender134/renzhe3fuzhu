"""Preparation shares a negative scan only inside the current full HUD."""
from types import SimpleNamespace
import pytest
from ninja_daily.combat import BattleFlow
from ninja_daily.pve_modes import PveFlow
from ninja_daily.visual_flow import FlowStopped,StalePreAction


def exercise(operation,union=False,hud=True):
    calls=[];state={'union':union,'hud':hud,'frame':0}
    def capture():state['frame']+=1;return object()
    def recognize(name,image):
        calls.append((state['frame'],name))
        hit=state['hud'] if name=='玩法_hud' else state['union'] if name=='玩法_arena_battle_text_guard' else False
        return SimpleNamespace(hit=hit,box=[1,1,10,10] if hit is True else None)
    f=PveFlow(SimpleNamespace(capture=capture,ready=lambda *a:None),recognize,pause=lambda:None)
    b=BattleFlow(f);b._run=lambda *a:operation(f,state,calls)
    try:b.run('weekly_prepare')
    finally:assert f.recognize is recognize and not f.battle_active and f.cache==f.details=={}
    return calls


def test_same_epoch_negative_reuse_and_new_epoch_positive_fallback():
    def run(f,state,calls):
        f.capture();f.battle_active=True
        for name in ('pause_dialog','unknown_dialog','death','revive','loading','relay_selector','friend_overlay'):
            assert not f.hit(name)
        state['union']=True;f.capture();f.hit('revive')
    calls=exercise(run)
    assert [(i,n) for i,n in calls if n=='玩法_arena_battle_text_guard']==[(1,'玩法_arena_battle_text_guard'),(2,'玩法_arena_battle_text_guard')]
    assert (1,'玩法_pve_navigation_pve_revive') not in calls and (2,'玩法_pve_navigation_pve_revive') in calls
    for name in ('pve_fast_loading','relay_selector','pve_navigation_friend_overlay'):
        assert (1,'玩法_'+name) in calls


@pytest.mark.parametrize('mode',['positive','no_hud','inactive','consumed','foreign_image'])
def test_original_guard_retained_without_current_negative_proof(mode):
    def run(f,state,calls):
        f.capture();f.battle_active=mode!='inactive';f.frame_consumed=mode=='consumed'
        f.recognize('玩法_pve_navigation_pve_revive',object() if mode=='foreign_image' else f.image)
    calls=exercise(run,union=mode=='positive',hud=mode!='no_hud')
    assert calls[-1][1]=='玩法_pve_navigation_pve_revive'
    if mode!='positive':assert not any(n=='玩法_arena_battle_text_guard' for _,n in calls)


@pytest.mark.parametrize('bad',[None,0,1,'false'])
def test_nonboolean_scan_stops(bad):
    def run(f,state,calls):f.capture();f.battle_active=True;f.hit('pause_dialog')
    with pytest.raises(FlowStopped):exercise(run,union=bad)


def test_stale_proven_frame_still_cannot_dispatch():
    clicks=[];clock=[0.0]
    def recognize(name,image):
        hit=name in ('玩法_hud','玩法_jump')
        return SimpleNamespace(hit=hit,box=[10,10,10,10] if hit else None)
    s=SimpleNamespace(capture=lambda:object(),ready=lambda *a:None,click=lambda *a:clicks.append(a))
    f=PveFlow(s,recognize,pause=lambda:None,now=lambda:clock[0]);b=BattleFlow(f)
    def run(*a):
        f.capture();assert b.priority('weekly_prepare')=='combat';clock[0]=1.701
        with pytest.raises(StalePreAction):
            f._act_battle_frame('jump',f.frame_epoch,lambda:b.priority('weekly_prepare'))
    b._run=run;b.run('weekly_prepare');assert clicks==[]
