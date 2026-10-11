"""Real narrow HUD samples, synchronous recognition, fake host gestures."""
import json
import time
from types import SimpleNamespace
import pytest
from test_narrow_result_visuals import native,base_native,graph
from test_gameplay_visuals import frame,in_native_context

RUNNER='goal_narrow_results_observe_02.png'
BOSS='goal_narrow_results_observe_03.png'


def test_native_narrow_hud_all_leaf_table(native):
    rows=[]
    def check(reco):
        for file,boss in [(RUNNER,False),(BOSS,True)]:
            image=frame(file)
            for name in ('narrow_left_bar','narrow_right_bar','narrow_left_score','narrow_right_score',
                         'flip_icon','jump_white','narrow_hud','narrow_jump','narrow_drop',
                         'narrow_boss_health','narrow_boss_level','boss_timer','narrow_boss_hud'):
                result=reco('玩法_'+name,image)
                if name=='narrow_right_score':
                    assert [v.text for v in result.filtered_results]==(['401192'] if boss else ['0'])
                expected=boss if name in ('narrow_boss_health','narrow_boss_level','boss_timer','narrow_boss_hud') else True
                rows.append(dict(file=file,node=name,hit=result.hit,expected=expected,raw=result.raw_detail))
        print('narrow-hud-leaves',json.dumps(rows,ensure_ascii=False))
        assert all(row['hit']==row['expected'] for row in rows)
    in_native_context(native,frame(RUNNER),check)


@pytest.mark.parametrize('file',[RUNNER,BOSS,'sep22-narrow-r18-2.png','sep22-narrow-r21b-2.png'])
def test_native_narrow_hud_needs_both_sides_scores_and_both_controls(native,graph,file):
    image=frame(file)
    def check(reco):
        assert reco('玩法_narrow_hud',image).hit
        for name in ('narrow_left_bar','narrow_right_bar','narrow_left_score','narrow_right_score','flip_stem','jump_white'):
            x,y,w,h=graph['玩法_'+('narrow_left_score_full' if name=='narrow_left_score' else name)]['recognition']['param']['roi']
            # Left identity already accepts a full MVP badge/text as well as
            # the red bar; remove every identity branch for this negative.
            if name=='narrow_left_bar':x,y,w,h=3,4,68,52
            masked=image.copy();masked[y:y+h,x:x+w]=0
            assert not reco('玩法_narrow_hud',masked).hit,name
            assert not reco('玩法_narrow_jump',masked).hit,name
        if file!=RUNNER:
            assert reco('玩法_narrow_boss_hud',image).hit
            for name in ('narrow_boss_health','narrow_boss_level','boss_timer'):
                x,y,w,h=graph['玩法_'+('narrow_left_score_full' if name=='narrow_left_score' else name)]['recognition']['param']['roi'];masked=image.copy();masked[y:y+h,x:x+w]=0
                assert not reco('玩法_narrow_boss_hud',masked).hit,name
    in_native_context(native,image,check)


@pytest.mark.parametrize('file',['goal_narrow_ready_current.png','goal_narrow_result_progress_stable.png',
    'goal_narrow_final_result_stable.png','goal_narrow_post_result_stable.png','expanded_arena_fix9_progress.png',
    'prepare_live.png','shop_d_dialog.png','expanded_arena_fix9_paused.png'])
def test_native_narrow_hud_rejects_results_other_modes_and_dialogs(native,file):
    image=frame(file)
    def check(reco):assert not reco('玩法_narrow_hud',image).hit
    in_native_context(native,image,check)


@pytest.mark.parametrize('file',[RUNNER,BOSS,'sep22-narrow-r18-2.png','sep22-narrow-r21b-2.png'])
def test_native_actual_narrow_hud_enters_battle_scope_and_fresh_control_then_real_result(native,tmp_path,file):
    from ninja_daily.combat import BattleFlow
    from ninja_daily.duel_modes import GameplayFlow
    from ninja_daily.callbacks import GuardedContext
    from ninja_daily.journal import Journal
    images=[frame(p) for p in (file,'goal_narrow_ready_current.png','goal_narrow_result_progress_stable.png',
                              'goal_narrow_final_result_stable.png','goal_narrow_post_result_stable.png')]
    class Session:
        def __init__(self):self.index=0;self.calls=[];self.deadline=time.monotonic()+35;self.first_capture=None
        def ready(self,*a):
            if time.monotonic()>=self.deadline:raise RuntimeError('deadline')
        def capture(self):
            if self.index==0 and self.first_capture is None:self.first_capture=time.monotonic()
            return images[self.index]
        def click(self,x,y):
            self.calls.append((self.index,x,y,time.monotonic()-(self.first_capture or time.monotonic())))
            self.index+=1;return True
        def swipe(self,*a):return self.click(*a[:2])
        def block_gestures(self,r):raise AssertionError(r)
    def check(reco):
        assert reco('玩法_narrow_hud',images[0]).hit
        s=Session();journal=Journal(tmp_path/'journal');journal.start_run({'tasks':['narrow']})
        guarded=GuardedContext(SimpleNamespace(run_recognition=reco),s)
        flow=GameplayFlow(s,guarded.run_recognition,journal=journal,pause=lambda:None)
        original=flow.recognize;battle=BattleFlow(flow)
        battle.run('narrow',seconds=30)
        assert s.index==3 and len(journal.data['receipts'])==1
        assert flow.recognize==original and not flow.cache and not flow.details
        assert s.calls[0][3]<=1.7,s.calls
        battle.dismiss_narrow_result()
        assert s.index==4 and reco('玩法_narrow_lobby',images[4]).hit
        print('actual-narrow-hud-fresh',file,s.calls[0])
    in_native_context(native,images[0],check)


@pytest.mark.parametrize('field',['narrow_left_bar','narrow_right_bar','narrow_left_score',
    'narrow_right_score','flip_stem','jump_white','narrow_boss_health','narrow_boss_level','boss_timer'])
def test_native_scope_ready_control_cannot_bypass_masked_full_hud(native,graph,field):
    from ninja_daily.combat import BattleFlow
    from ninja_daily.duel_modes import GameplayFlow
    from ninja_daily.callbacks import GuardedContext
    from ninja_daily.visual_flow import MissingPreActionProof
    image=frame(BOSS)
    x,y,w,h=graph['玩法_'+field]['recognition']['param']['roi'];image[y:y+h,x:x+w]=0
    boss_only=field in ('narrow_boss_health','narrow_boss_level','boss_timer')
    def check(reco):
        calls=[]
        session=SimpleNamespace(deadline=time.monotonic()+15,ready=lambda *a:None,capture=lambda:image,
            click=lambda *a:calls.append(a),swipe=lambda *a:calls.append(a),block_gestures=lambda r:None)
        guarded=GuardedContext(SimpleNamespace(run_recognition=reco),session)
        flow=GameplayFlow(session,guarded.run_recognition,pause=lambda:None)
        original=flow.recognize;battle=BattleFlow(flow)
        def attempt(*a):
            flow.capture();classify=lambda:battle.priority('narrow')
            if boss_only:
                # Common runner evidence remains valid, but cannot authorize a
                # boss-only skill after the phase evidence has disappeared.
                assert classify()=='combat'
                with pytest.raises(MissingPreActionProof):
                    flow._act_battle_frame('ultimate',flow.frame_epoch,classify,deadline=session.deadline)
            else:
                assert classify()=='unknown'
                assert flow._act_battle_frame('jump',flow.frame_epoch,classify,deadline=session.deadline) is False
        battle._run=attempt;battle.run('narrow')
        assert not calls and not flow.evidence
        assert flow.recognize==original and flow.cache==flow.details=={} and flow.frame_consumed
    in_native_context(native,image,check)


@pytest.mark.parametrize('file,target',[
    ('goal_narrow_results_observe_04.png','narrow_defeat_notice'),
    ('goal_narrow_second_progress_research.png','narrow_progress_result'),
    ('goal_narrow_second_final_research.png','narrow_defeat_settlement')])
def test_native_second_recorded_loss_chain_uses_exact_existing_components(native,graph,file,target):
    image=frame(file)
    def check(reco):
        assert reco('玩法_'+target,image).hit
        for name in graph['玩法_'+target]['recognition']['param']['all_of']:
            x,y,w,h=graph[name]['recognition']['param']['roi']
            masked=image.copy();masked[y:y+h,x:x+w]=255 if name.endswith('_black') else 0
            assert not reco('玩法_'+target,masked).hit,name
    in_native_context(native,image,check)
