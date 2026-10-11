"""Mandatory Oct7 native proofs; host gestures are fakes, never live success."""
from pathlib import Path
from types import SimpleNamespace
import time
import cv2,numpy as np,pytest
from test_narrow_result_visuals import native,base_native,graph
from test_gameplay_visuals import frame,in_native_context
from ninja_daily.combat import BattleFlow
from ninja_daily.visual_flow import GuardedVisualFlow

ROOT=Path(__file__).resolve().parents[1]
EFFECT='b513fb52b9774a3d84d07bc1755450b8-ed80aaaa734243a1ae2cf574b0973015.png'
LIVE='r187_oct07_narrow_watch_1256_05.png'

def actual(name):
    p=ROOT/'.local/expanded-gameplay-20260907'/name
    assert p.exists(),'mandatory Oct7 frame missing: '+name
    return cv2.resize(cv2.imdecode(np.frombuffer(p.read_bytes(),np.uint8),1),(1280,720),interpolation=cv2.INTER_AREA)


@pytest.mark.parametrize('name',[EFFECT,LIVE])
def test_actual_depleted_identity_requires_each_fixed_strip_component(native,name):
    image=actual(name)
    def check(reco):
        assert not reco('玩法_narrow_right_bar',image).hit
        assert reco('玩法_narrow_right_depleted',image).hit
        assert reco('玩法_narrow_scoreboard',image).hit
        for y,x in [(7,1270),(25,1270),(53,1270)]:
            masked=image.copy();masked[y,x]=255
            assert not reco('玩法_narrow_right_identity',masked).hit
            assert not reco('玩法_narrow_hud',masked).hit
        blank=np.zeros_like(image);blank[5:54,1266:1276]=image[5:54,1266:1276]
        assert reco('玩法_narrow_right_depleted',blank).hit
        assert not reco('玩法_narrow_hud',blank).hit
    in_native_context(native,image,check)


def test_actual_hidden_controls_only_wait_without_a_gesture(native,graph):
    image=actual(EFFECT);calls=[]
    def check(reco):
        assert not reco('玩法_narrow_hud',image).hit
        assert reco('玩法_narrow_boss_effect_wait',image).hit
        for leaf in graph['玩法_narrow_boss_effect_wait']['recognition']['param']['all_of']:
            if leaf.endswith('scoreboard'):
                roi=[1090,25,115,40]
            else:roi=graph[leaf]['recognition']['param']['roi']
            x,y,w,h=roi;masked=image.copy();masked[y:y+h,x:x+w]=0
            assert not reco('玩法_narrow_boss_effect_wait',masked).hit,leaf
        s=SimpleNamespace(capture=lambda:image,ready=lambda *a:None,
            click=lambda *a:calls.append(a),block_gestures=lambda reason:pytest.fail(reason))
        f=GuardedVisualFlow(s,reco,pause=lambda:None);b=BattleFlow(f)
        def attempt(*a):
            f.capture();assert b.priority('narrow')=='transient'
            assert not f._act_battle_frame('jump',f.frame_epoch,lambda:b.priority('narrow'))
        b._run=attempt;b.run('narrow');assert not calls
    in_native_context(native,image,check)


def test_actual_recovered_full_controls_authorize_one_new_fresh_action(native,graph):
    image=actual(LIVE);calls=[]
    def check(reco):
        assert reco('玩法_narrow_boss_hud',image).hit
        for leaf in ('narrow_mvp_badge','narrow_mvp_text','narrow_left_score_full','narrow_right_score','flip_stem','jump_white'):
            x,y,w,h=graph['玩法_'+leaf]['recognition']['param']['roi']
            masked=image.copy();masked[y:y+h,x:x+w]=0
            assert not reco('玩法_narrow_hud',masked).hit,leaf
        s=SimpleNamespace(capture=lambda:image,ready=lambda *a:None,
            click=lambda *a:calls.append(a) or True,block_gestures=lambda reason:pytest.fail(reason))
        f=GuardedVisualFlow(s,reco,pause=lambda:None);b=BattleFlow(f)
        def attempt(*a):
            f.capture();assert b.priority('narrow')=='combat'
            assert f._act_battle_frame('drop',f.frame_epoch,lambda:b.priority('narrow'))
        b._run=attempt;b.run('narrow');assert len(calls)==1
    in_native_context(native,image,check)


@pytest.mark.parametrize('name',['r187_oct07_narrow_passive_1258_00.png',
    'r187_oct07_narrow_manual_progress_1300.png','r187_oct07_narrow_manual_final_1301.png',
    'r187_oct07_narrow_manual_lobby_1302_00.png','25226c57ec8d468c876f04367360b5b3-ccee7d134b3e422085188bcbe9f69c4a.png'])
def test_actual_results_lobby_and_three_v_three_cannot_authorize(native,name):
    image=actual(name)
    def check(reco):
        for node in ('narrow_right_depleted','narrow_hud','narrow_boss_effect_wait'):
            assert not reco('玩法_'+node,image).hit,(name,node)
    in_native_context(native,image,check)


@pytest.mark.parametrize('name',['expanded_arena_fix9_paused.png','prepare_live.png','shop_d_dialog.png'])
def test_original_other_mode_and_dialog_negatives_still_reject(native,name):
    image=frame(name)
    def check(reco):
        for node in ('narrow_hud','narrow_boss_effect_wait'):
            assert not reco('玩法_'+node,image).hit,(name,node)
    in_native_context(native,image,check)
