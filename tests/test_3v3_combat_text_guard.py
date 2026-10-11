"""The same negative text scan is confined to a proved current 3v3 HUD."""
import pytest
from test_arena_combat_text_guard import exercise
from ninja_daily.visual_flow import FlowStopped


def test_negative_is_reused_only_in_one_current_frame():
    def run(f,state,calls):
        f.capture();f.battle_active=True
        for name in ('pause_dialog','unknown_dialog','death','revive','loading'):assert not f.hit(name)
        state['union']=True;f.capture();f.hit('death')
    calls=exercise(run,task='3v3')
    assert [(i,n) for i,n in calls if n=='玩法_arena_battle_text_guard']==[(1,'玩法_arena_battle_text_guard'),(2,'玩法_arena_battle_text_guard')]
    assert (1,'玩法_arena_loading_without_center_text') in calls
    assert (1,'玩法_pve_fast_death') not in calls and (2,'玩法_pve_fast_death') in calls


@pytest.mark.parametrize('mode',['positive','no_surface','result','consumed'])
def test_original_guards_remain_without_current_negative_proof(mode):
    def run(f,state,calls):
        f.capture();f.battle_active=mode!='result';f.frame_consumed=mode=='consumed';f.hit('death')
    calls=exercise(run,task='3v3',union=mode=='positive',surface=mode!='no_surface')
    assert calls[-1][1]=='玩法_pve_fast_death'


@pytest.mark.parametrize('bad',[None,0,1,'false'])
def test_invalid_negative_scan_cannot_authorize_controls(bad):
    def run(f,state,calls):f.capture();f.battle_active=True;f.hit('pause_dialog')
    with pytest.raises(FlowStopped):exercise(run,task='3v3',union=bad)
