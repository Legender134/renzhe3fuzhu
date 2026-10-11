"""Mandatory SHA-checked real frames, native proof masks and fake gestures only."""
import hashlib
import time
from pathlib import Path
from types import SimpleNamespace
import pytest
from test_arena_neutral_pair_recovery import FILES
from test_narrow_result_visuals import native,base_native,graph
from test_gameplay_visuals import frame,in_native_context
from ninja_daily.callbacks import GuardedContext
from ninja_daily.combat import BattleFlow
from ninja_daily.visual_flow import GuardedVisualFlow,FlowStopped

ROOT=Path(__file__).resolve().parents[1]
HUD,CHEST=tuple(FILES)
NEGATIVES=('expanded_arena_fix9_paused.png','expanded_fix10_arena_exit_dialog.png')

def actual(name):
    path=ROOT/'.local/expanded-gameplay-20260907'/name
    assert path.exists(), 'mandatory recorded r195 frame missing: '+name
    if name in FILES:assert hashlib.sha256(path.read_bytes()).hexdigest()==FILES[name]
    return frame(name)

def test_native_recorded_gray_surface_and_chest_are_mutually_exclusive(native):
    def check(reco):
        for file in (HUD,CHEST,*NEGATIVES):
            image=actual(file)
            for name,expected in [('arena_neutral_surface',file==HUD),('arena_neutral_hud',file==HUD),
                                  ('arena_result_best_pair_chest',file==CHEST)]:
                result=reco('玩法_'+name,image)
                print('r196-actual',file,name,result.hit,flush=True)
                assert result.hit is expected
        assert reco('玩法_arena_surface',actual(HUD)).hit is False
        assert reco('玩法_arena_live_hud',actual(HUD)).hit is False
        assert reco('玩法_arena_result_best_chest',actual(CHEST)).hit is False
    in_native_context(native,actual(HUD),check)

@pytest.mark.parametrize('target,file', [('arena_neutral_surface',HUD),('arena_result_best_pair_chest',CHEST)])
def test_native_masking_every_required_field_rejects_the_new_branch(native,graph,target,file):
    def check(reco):
        image=actual(file);name='玩法_'+target
        assert reco(name,image).hit is True
        for leaf in graph[name]['recognition']['param']['all_of']:
            x,y,w,h=graph[leaf]['recognition']['param']['roi'];masked=image.copy()
            masked[y:y+h,x:x+w]=255 if leaf.endswith(('pause_left','pause_right')) else 0
            assert reco(name,masked).hit is False,leaf
    in_native_context(native,actual(file),check)

@pytest.mark.parametrize('leaf',['arena_gray_jump_shape','arena_gray_movement_shape'])
def test_native_gray_hud_needs_both_entire_unchanged_control_glyphs(native,graph,leaf):
    def check(reco):
        image=actual(HUD)
        leaves=('arena_gray_drop_shape','arena_gray_slide_shape') if leaf=='arena_gray_movement_shape' else (leaf,)
        for name in leaves:
            x,y,w,h=graph['玩法_'+name]['recognition']['param']['roi'];image[y:y+h,x:x+w]=0
        assert reco('玩法_arena_neutral_hud',image).hit is False
    in_native_context(native,actual(HUD),check)

def test_native_new_hud_only_authorizes_a_fresh_guarded_fake_jump_in_arena_scope(native):
    image=actual(HUD)
    def check(reco):
        calls=[]
        s=SimpleNamespace(deadline=time.monotonic()+20,ready=lambda *a:None,capture=lambda:image,
            click=lambda *a:calls.append(a) or True,swipe=lambda *a:calls.append(a) or True,
            block_gestures=lambda reason:None)
        ctx=GuardedContext(SimpleNamespace(run_recognition=reco),s)
        f=GuardedVisualFlow(s,ctx.run_recognition,pause=lambda:None);b=BattleFlow(f)
        original=f.recognize
        def run(task,*a,**kw):
            f.capture();state=b.priority(task);assert state=='combat',state
            assert f._act_battle_frame('jump',f.frame_epoch,lambda:b.priority(task),deadline=s.deadline)
            assert time.monotonic()-f.captured_at<1.7
        b._run=run;b.run('arena',seconds=20)
        assert len(calls)==1 and not f.evidence and f.recognize is original and f.frame_consumed
    in_native_context(native,image,check)

def test_native_complete_pair_fake_confirm_keeps_original_result_guards_and_age(native):
    image=actual(CHEST)
    def check(reco):
        calls=[];s=SimpleNamespace(deadline=time.monotonic()+20,ready=lambda *a:None,capture=lambda:image,
            click=lambda *a:calls.append(a) or True,block_gestures=lambda reason:None)
        f=GuardedVisualFlow(s,reco,pause=lambda:None);b=BattleFlow(f)
        def operation():
            def safe():b.arena_result_safe();return 'safe'
            assert f.act('arena_result_chest_confirm',authorizers=('arena_result_best_pair_chest',),priority_guard=(safe,'safe'))
            assert time.monotonic()-f.captured_at<1.7
        b.arena_result_call(operation)
        assert len(calls)==1 and not f.evidence
    in_native_context(native,image,check)
