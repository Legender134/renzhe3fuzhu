"""Actual arena frames and masks; fake host gestures are never Android evidence."""
import json
import time
from types import SimpleNamespace
import pytest
from test_narrow_result_visuals import native,base_native,graph
from test_gameplay_visuals import frame,in_native_context

ACTUAL=(('goal_capped_arena_first_observe.png','10695',True),
        ('goal_arena_first_failed.png','111496',False),
        ('goal_arena_first_current.png','260126',False),
        ('goal_arena_first_passive_later.png','942193',True),
        ('goal_arena_first_passive_end.png','2588207',False))
SURFACE=('arena_pause_left','arena_pause_right','arena_live_pause_left_edge',
         'arena_live_pause_right_edge','arena_live_pause_gap','arena_live_score')


def test_native_five_actual_arena_frames_keep_white_proofs_and_gain_complete_shape_hud(native):
    rows=[]
    def check(reco):
        for file,score,white in ACTUAL:
            image=frame(file)
            for name in (*SURFACE,'arena_surface','arena_live_hud','arena_white_full_hud','family_movement_icon','jump_white'):
                result=reco('玩法_'+name,image)
                expected=white if name in ('arena_white_full_hud','jump_white') else True
                if name=='family_movement_icon':expected=None if file==ACTUAL[4][0] else file!=ACTUAL[1][0]
                rows.append(dict(file=file,node=name,hit=result.hit,expected=expected,detail=result.raw_detail))
                if name=='arena_live_score':
                    assert [v.text for v in result.filtered_results]==[score],rows[-1]
        print('arena-actual-leaves',json.dumps(rows,ensure_ascii=False),flush=True)
        assert all(row['expected'] is None or row['hit']==row['expected'] for row in rows)
    in_native_context(native,frame(ACTUAL[0][0]),check)


@pytest.mark.parametrize('file',[ACTUAL[0][0],ACTUAL[3][0]])
def test_native_full_arena_hud_requires_every_score_pause_and_control_component(native,graph,file):
    image=frame(file)
    def check(reco):
        assert reco('玩法_arena_live_hud',image).hit
        for name in (*SURFACE,'flip_stem','jump_white'):
            x,y,w,h=graph['玩法_'+name]['recognition']['param']['roi']
            masked=image.copy();masked[y:y+h,x:x+w]=255 if name in SURFACE[:2] else 0
            assert not reco('玩法_arena_white_full_hud',masked).hit,(file,name)
            if name in SURFACE:assert not reco('玩法_arena_surface',masked).hit,(file,name)
    in_native_context(native,image,check)


def test_native_arena_surface_rejects_actual_pause_death_results_and_other_modes(native):
    files=('expanded_arena_fix9_paused.png','expanded_arena_fix8_progress.png',
           'expanded_fix10_arena_exit_dialog.png','goal_arena_first_settlement.png',
           'goal_arena_first_final_stable.png','goal_arena_first_score_page.png',
           'goal_narrow_results_observe_02.png','goal_family_result_live.png','shop_d_dialog.png')
    def check(reco):
        from pathlib import Path
        root=Path(__file__).resolve().parents[1]/'.local/expanded-gameplay-20260907'
        tested=[]
        for file in files:
            if not (root/file).exists():continue
            image=frame(file);assert not reco('玩法_arena_surface',image).hit,file;tested.append(file)
        assert len(tested)==len(files),tested
        print('arena-surface-actual-negatives',tested,flush=True)
    in_native_context(native,frame(files[0]),check)


@pytest.mark.parametrize('file,score,white',ACTUAL)
def test_native_real_guarded_scope_classifies_complete_shapes_without_relaxing_white(native,file,score,white):
    from ninja_daily.combat import BattleFlow
    from ninja_daily.duel_modes import GameplayFlow
    from ninja_daily.callbacks import GuardedContext
    image=frame(file)
    def check(reco):
        calls=[];timings=[]
        session=SimpleNamespace(deadline=time.monotonic()+20,ready=lambda *a:None,capture=lambda:image,
            click=lambda *a:calls.append(a) or True,swipe=lambda *a:calls.append(a) or True,
            block_gestures=lambda r:None)
        def measured(name,img):
            started=time.monotonic();result=reco(name,img)
            timings.append((name,round(time.monotonic()-started,4),result.hit));return result
        guarded=GuardedContext(SimpleNamespace(run_recognition=measured),session)
        flow=GameplayFlow(session,guarded.run_recognition,pause=lambda:None);battle=BattleFlow(flow)
        original=flow.recognize
        def attempt(*a):
            flow.capture();classify=lambda:battle.priority('arena')
            state=classify()
            assert state=='combat',(state,timings)
            age=time.monotonic()-flow.captured_at
            # Every frame has both complete shapes; retain the original gate.
            assert flow._act_battle_frame('jump',flow.frame_epoch,classify,deadline=session.deadline)
            print('arena-current-native',file,'frame_age',age,'calls',calls,'leaves',timings,flush=True)
        battle._run=attempt;battle.run('arena')
        assert len(calls)==1 and not flow.evidence
        assert flow.recognize==original and flow.cache==flow.details=={} and flow.frame_consumed
    in_native_context(native,image,check)
