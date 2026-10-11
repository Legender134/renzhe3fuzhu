"""Narrow negative scan is bound to a complete, active, unconsumed frame."""
from types import SimpleNamespace
import pytest
from ninja_daily.combat import BattleFlow
from ninja_daily.visual_flow import GuardedVisualFlow,FlowStopped

def exercise(operation,union=False,surface=True):
    calls=[];state={'union':union,'surface':surface,'frame':0}
    def capture():state['frame']+=1;return object()
    def reco(name,image):
        calls.append((state['frame'],name))
        hit=state['surface'] if name=='玩法_narrow_hud' else state['union'] if name=='玩法_arena_battle_text_guard' else False
        return SimpleNamespace(hit=hit,box=[1,1,10,10] if hit is True else None)
    f=GuardedVisualFlow(SimpleNamespace(capture=capture,ready=lambda *a:None),reco,pause=lambda:None)
    b=BattleFlow(f);original=f.recognize;b._run=lambda *a:operation(f,state,calls)
    try:b.run('narrow')
    finally:assert f.recognize is original and not f.battle_active and not f.cache
    return calls

def test_negative_reused_only_once_in_current_frame_with_loading_fallback():
    def run(f,state,calls):
        f.capture();f.battle_active=True
        for name in ('pause_dialog','unknown_dialog','death','revive','loading'):assert not f.hit(name)
        state['union']=True;f.capture();f.hit('death')
    calls=exercise(run)
    assert [(i,n) for i,n in calls if n=='玩法_arena_battle_text_guard']==[(1,'玩法_arena_battle_text_guard'),(2,'玩法_arena_battle_text_guard')]
    assert (1,'玩法_arena_loading_without_center_text') in calls
    assert (1,'玩法_pve_fast_death') not in calls and (2,'玩法_pve_fast_death') in calls

@pytest.mark.parametrize('mode',['positive','no_hud','result','consumed'])
def test_original_guard_retained_without_current_negative_proof(mode):
    def run(f,state,calls):
        f.capture();f.battle_active=mode!='result';f.frame_consumed=mode=='consumed';f.hit('death')
    calls=exercise(run,union=mode=='positive',surface=mode!='no_hud')
    assert calls[-1][1]=='玩法_pve_fast_death'
    if mode!='positive':assert not any(n=='玩法_arena_battle_text_guard' for _,n in calls)

@pytest.mark.parametrize('bad',[None,0,1,'false'])
def test_nonboolean_negative_scan_cannot_authorize(bad):
    def run(f,state,calls):f.capture();f.battle_active=True;f.hit('pause_dialog')
    with pytest.raises(FlowStopped):exercise(run,union=bad)
