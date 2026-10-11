"""Recorded arena gap replay; no Android capture or gesture is used."""
import json,time
from types import SimpleNamespace
import pytest
from test_arena_gap_tolerance import FILES,LEAVES,NEGATIVES,graph
from test_narrow_result_visuals import native,base_native
from test_gameplay_visuals import frame,in_native_context
from ninja_daily.callbacks import GuardedContext
from ninja_daily.combat import BattleFlow
from ninja_daily.visual_flow import GuardedVisualFlow

def test_native_actual_scores_and_full_shape_hud_but_no_white_hud(native):
    def check(reco):
        for file,score in zip(FILES,('187836','196316')):
            image=frame(file)
            for name in (*LEAVES,'arena_live_score','arena_surface','jump_white','arena_white_full_hud','arena_live_hud'):
                result=reco('玩法_'+name,image)
                print('arena-gap-actual',file,name,result.hit,json.dumps(result.raw_detail,ensure_ascii=False),flush=True)
                assert result.hit is (name not in ('jump_white','arena_white_full_hud'))
                if name=='arena_live_score':assert [r.text for r in result.filtered_results]==[score]
    in_native_context(native,frame(FILES[0]),check)

def test_native_every_component_and_actual_stop_pages_still_reject(native,graph):
    def check(reco):
        for file in FILES:
            for name in (*LEAVES,'arena_live_score'):
                image=frame(file);x,y,w,h=graph['玩法_'+name]['recognition']['param']['roi']
                image[y:y+h,x:x+w]=255 if name in LEAVES[:2] else 0
                result=reco('玩法_arena_surface',image)
                print('arena-gap-mask',file,name,result.hit,flush=True)
                assert not result.hit
        for file in NEGATIVES:
            result=reco('玩法_arena_surface',frame(file))
            print('arena-gap-negative',file,result.hit,flush=True)
            assert not result.hit
    in_native_context(native,frame(FILES[0]),check)

@pytest.mark.parametrize('file',FILES)
def test_native_real_guarded_priority_complete_gray_glyphs_authorize_fresh_jump(native,file):
    image=frame(file)
    def check(reco):
        calls=[]
        s=SimpleNamespace(deadline=time.monotonic()+15,ready=lambda *a:None,capture=lambda:image,
            click=lambda *a:calls.append(a) or True,swipe=lambda *a:calls.append(a) or True,
            block_gestures=lambda reason:None)
        ctx=GuardedContext(SimpleNamespace(run_recognition=reco),s)
        f=GuardedVisualFlow(s,ctx.run_recognition,pause=lambda:None)
        b=BattleFlow(f)
        def one_frame(task,*args,**kwargs):
            f.capture();state=b.priority(task)
            assert state=='combat',state
            assert f._act_battle_frame('jump',f.frame_epoch,lambda:b.priority(task),deadline=s.deadline)
            print('arena-gap-real-guarded',file,'state',state,'frame_age',time.monotonic()-f.captured_at,'calls',calls,flush=True)
        b._run=one_frame;b.run('arena',seconds=15)
        assert calls==[(1095,619)] and f.evidence==[]
    in_native_context(native,image,check)
