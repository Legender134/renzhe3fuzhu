"""Private real-frame replay for complete neutral arena glyphs, with fake input."""
import json,time
from types import SimpleNamespace
import pytest
from test_narrow_result_visuals import native,base_native,graph
from test_gameplay_visuals import frame,in_native_context
from test_arena_gray_shapes import SURFACE,SHAPES

POSITIVES=(('goal_arena_controlled_probe_r1_29_before.png','drop'),
           ('goal_arena_grade_pending_observe_series_01.png','slide'))
NEGATIVES=('goal_arena_component_final.png','goal_arena_component_daily_before.png',
           'goal_arena_component_daily_reward.png','goal_arena_component_gray_weapon_before.png',
           'expanded_arena_fix9_paused.png','goal_arena_first_settlement.png')

@pytest.mark.parametrize('file,movement',POSITIVES)
def test_native_complete_gray_controls_and_each_missing_component(native,graph,file,movement):
    img=frame(file)
    def check(reco):
        results={name:reco('玩法_'+name,img).hit for name in (*SURFACE,*SHAPES,'arena_gray_full_hud','arena_live_hud')}
        print('gray-shape-positive',file,json.dumps(results),flush=True)
        assert results['arena_gray_full_hud'] and results['arena_live_hud']
        assert results['arena_gray_'+movement+'_shape']
        for name in (*SURFACE,'arena_gray_jump_shape','arena_gray_'+movement+'_shape'):
            masked=img.copy();x,y,w,h=graph['玩法_'+name]['recognition']['param']['roi']
            masked[y:y+h,x:x+w]=255 if name in SURFACE[:2] else 0
            assert not reco('玩法_arena_live_hud',masked).hit,(file,name)
    in_native_context(native,img,check)

def test_native_occluded_jump_and_wrong_pages_remain_rejected(native):
    def check(reco):
        for file in ('goal_arena_grade_pending_observe_series_08.png','goal_arena_grade_pending_observe_series_09.png'):
            img=frame(file)
            assert not reco('玩法_arena_gray_jump_shape',img).hit,file
            assert not reco('玩法_arena_live_hud',img).hit,file
        for file in NEGATIVES:
            img=frame(file)
            assert not reco('玩法_arena_live_hud',img).hit,file
        print('gray-shape-negative',NEGATIVES,flush=True)
    in_native_context(native,frame(NEGATIVES[0]),check)

@pytest.mark.parametrize('file,movement',POSITIVES)
def test_native_fresh_gray_hud_dispatches_each_proved_movement_once(native,file,movement):
    from ninja_daily.callbacks import GuardedContext
    from ninja_daily.combat import BattleFlow
    from ninja_daily.visual_flow import GuardedVisualFlow,FlowStopped,StalePreAction
    img=frame(file)
    def check(reco):
        calls=[]
        s=SimpleNamespace(deadline=time.monotonic()+15,ready=lambda *a:None,capture=lambda:img,
            click=lambda *a:calls.append(('click',*a)) or True,
            swipe=lambda *a:calls.append(('swipe',*a)) or True,block_gestures=lambda reason:None)
        guarded=GuardedContext(SimpleNamespace(run_recognition=reco),s)
        flow=GuardedVisualFlow(s,guarded.run_recognition,pause=lambda:None)
        original=flow.recognize;battle=BattleFlow(flow);ages=[]
        def attempt(*a):
            for action in ('jump',movement):
                flow.capture();assert battle.priority('arena')=='combat'
                box=flow.box(action);assert box is not None
                assert flow._act_battle_frame(action,flow.frame_epoch,lambda:battle.priority('arena'),
                    swipe=action=='slide',deadline=s.deadline)
                ages.append(time.monotonic()-flow.captured_at)
                with pytest.raises(FlowStopped):
                    flow._act_battle_frame(action,flow.frame_epoch,lambda:battle.priority('arena'),deadline=s.deadline)
            # An otherwise complete frame still expires at the original gate.
            flow.capture();assert battle.priority('arena')=='combat';flow.captured_at-=1.7
            with pytest.raises(StalePreAction):
                flow._act_battle_frame('jump',flow.frame_epoch,lambda:battle.priority('arena'),deadline=s.deadline)
        battle._run=attempt;battle.run('arena')
        assert calls[0]==('click',1095,619)
        if movement=='drop':assert calls[1]==('click',206,615)
        else:assert calls[1][0]=='swipe' and calls[1][-1]==80
        assert len(calls)==2 and not flow.evidence and flow.recognize is original and flow.frame_consumed
        assert all(age<1.7 for age in ages)
        print('gray-shape-guarded',file,'calls',calls,'ages',ages,flush=True)
    in_native_context(native,img,check)
