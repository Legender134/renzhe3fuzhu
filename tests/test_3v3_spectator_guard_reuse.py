"""The spectator optimization cannot authorize controls or renew deadlines."""
from types import SimpleNamespace
import pytest
from ninja_daily.combat import BattleFlow
from ninja_daily.visual_flow import GuardedVisualFlow,FlowStopped


def exercise(operation,*,spectator=True,union=False):
    state=dict(frame=0,spectator=spectator,union=union);calls=[]
    def capture():state['frame']+=1;return object()
    def recognize(name,image):
        calls.append((state['frame'],name))
        hit=(state['spectator'] if name=='玩法_3v3_spectator' else
             state['union'] if name=='玩法_arena_battle_text_guard' else False)
        return SimpleNamespace(hit=hit,box=[592,649,99,36] if hit is True else None)
    f=GuardedVisualFlow(SimpleNamespace(capture=capture,ready=lambda *a:None),recognize)
    b=BattleFlow(f);original=f.recognize
    b._run=lambda *args:operation(f,b,state,calls)
    try:b.run('3v3')
    finally:assert f.recognize is original and not f.cache and not f.battle_active
    return calls


def test_complete_spectator_reuses_only_current_negative_and_still_cannot_jump():
    def operation(f,b,state,calls):
        f.capture();f.battle_active=True
        assert b.priority('3v3')=='3v3_spectator'
        with pytest.raises(FlowStopped,match='hud'):f.box('jump')
        assert calls.count((1,'玩法_arena_battle_text_guard'))==1
        state['union']=True;f.capture();f.hit('death')
        assert (2,'玩法_pve_fast_death') in calls
    exercise(operation)


@pytest.mark.parametrize('mode',['positive','partial','inactive','consumed','different_image'])
def test_without_full_current_negative_each_original_guard_remains(mode):
    def operation(f,b,state,calls):
        f.capture();f.battle_active=mode!='inactive';f.frame_consumed=mode=='consumed'
        if mode=='different_image':f.recognize('玩法_death',object())
        else:f.hit('death')
        assert calls[-1][1]=='玩法_pve_fast_death'
    exercise(operation,spectator=mode!='partial',union=mode=='positive')


@pytest.mark.parametrize('value',[None,0,1,'false'])
def test_invalid_union_cannot_replace_original_guard(value):
    def operation(f,b,state,calls):f.capture();f.battle_active=True;f.hit('pause_dialog')
    with pytest.raises(FlowStopped):exercise(operation,union=value)


def test_continuous_unknown_still_stops_at_three_seconds_after_battle():
    from test_3v3_relay_wait import setup
    s,f,j=setup();s.transitions[('run','jump')]='unknown'
    with pytest.raises(FlowStopped):BattleFlow(f).run('3v3',seconds=60)
    assert 3.4<=s.clock<3.8 and s.calls==[('run','jump')] and not j.receipts
