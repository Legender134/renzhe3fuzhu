"""Negative OCR reuse is confined to one active, unconsumed Arena frame."""
from types import SimpleNamespace
import pytest
from ninja_daily.combat import BattleFlow
from ninja_daily.visual_flow import GuardedVisualFlow,FlowStopped

def exercise(operation,union=False,surface=True,task='arena'):
    calls=[];state={'union':union,'surface':surface,'frame':0}
    def capture():state['frame']+=1;return object()
    def reco(name,image):
        calls.append((state['frame'],name))
        hit=state['surface'] if name in ('玩法_arena_surface','玩法_3v3_hud') else state['union'] if name=='玩法_arena_battle_text_guard' else False
        return SimpleNamespace(hit=hit,box=[1,1,10,10] if hit is True else None)
    s=SimpleNamespace(capture=capture,ready=lambda *a:None)
    f=GuardedVisualFlow(s,reco,pause=lambda:None)
    b=BattleFlow(f);original=f.recognize
    b._run=lambda *a:operation(f,state,calls)
    try:b.run(task)
    finally:assert f.recognize is original and not f.battle_active and not f.cache
    return calls

def test_negative_scan_reused_once_but_loading_keeps_nontext_proofs():
    def run(f,state,calls):
        f.capture();f.battle_active=True
        for name in ('pause_dialog','unknown_dialog','death','revive','opponent_wait','loading'):
            assert not f.hit(name)
    calls=exercise(run)
    names=[n for _,n in calls]
    assert names.count('玩法_arena_battle_text_guard')==1
    assert '玩法_arena_loading_without_center_text' in names
    assert '玩法_pve_fast_loading' not in names
    assert '玩法_pve_fast_opponent_wait' in names
    assert not any(n in names for n in ('玩法_pve_fast_death','玩法_narrow_fast_revive'))

@pytest.mark.parametrize('mode',['positive','no_surface','result','consumed'])
def test_original_predicate_used_when_shared_negative_not_authorized(mode):
    def run(f,state,calls):
        f.capture();f.battle_active=mode!='result';f.frame_consumed=mode=='consumed'
        f.hit('death')
    calls=exercise(run,union=mode=='positive',surface=mode!='no_surface')
    assert calls[-1][1]=='玩法_pve_fast_death'
    if mode!='positive':assert not any(n=='玩法_arena_battle_text_guard' for _,n in calls)

def test_new_frame_cannot_reuse_negative_guard():
    def run(f,state,calls):
        f.capture();f.battle_active=True;f.hit('death')
        state['union']=True;f.capture();f.hit('death')
    calls=exercise(run)
    assert [(i,n) for i,n in calls if n=='玩法_arena_battle_text_guard']==[(1,'玩法_arena_battle_text_guard'),(2,'玩法_arena_battle_text_guard')]
    assert (2,'玩法_pve_fast_death') in calls

@pytest.mark.parametrize('bad',[None,0,1,'false'])
def test_nonboolean_union_cannot_authorize_negative(bad):
    def run(f,state,calls):
        f.capture();f.battle_active=True;f.hit('pause_dialog')
    with pytest.raises(FlowStopped):exercise(run,union=bad)
