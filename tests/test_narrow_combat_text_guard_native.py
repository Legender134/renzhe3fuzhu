"""Mandatory current HUD replay retains stop text and fresh action boundaries."""
from pathlib import Path
from types import SimpleNamespace
import time
import cv2,numpy as np,pytest
from test_narrow_result_visuals import native,base_native,graph
from test_gameplay_visuals import in_native_context
from ninja_daily.combat import BattleFlow
from ninja_daily.visual_flow import GuardedVisualFlow

ROOT=Path(__file__).resolve().parents[1]
def current(name='oct04_narrow_mvp_boss.png'):
    path=ROOT/'.local/expanded-gameplay-20260907'/name
    assert path.exists(), 'mandatory current narrow HUD frame missing'
    return cv2.resize(cv2.imdecode(np.frombuffer(path.read_bytes(),np.uint8),1),(1280,720),interpolation=cv2.INTER_AREA)

def test_current_badge_missing_cannot_authorize_new_control(native):
    image=current('oct04_r172_narrow_live.png')
    image[5:57,17:71]=0
    in_native_context(native,image,lambda reco: assert_no_hud(reco,image))

def assert_no_hud(reco,image):
    assert not reco('玩法_narrow_hud',image).hit

def test_actual_narrow_hud_negative_scan_and_one_fresh_control(native):
    image=current();calls=[]
    def check(reco):
        assert reco('玩法_narrow_hud',image).hit
        assert not reco('玩法_arena_battle_text_guard',image).hit
        s=SimpleNamespace(capture=lambda:image,ready=lambda *a:None,
            click=lambda x,y:calls.append((x,y)) or True,block_gestures=lambda reason:pytest.fail(reason))
        f=GuardedVisualFlow(s,reco,pause=lambda:None);b=BattleFlow(f)
        def run(*a):
            f.capture();assert b.priority('narrow')=='combat'
            assert f._act_battle_frame('drop',f.frame_epoch,lambda:b.priority('narrow'))
        b._run=run;b.run('narrow')
        assert len(calls)==1
    in_native_context(native,image,check)

@pytest.mark.parametrize('phrase',['继续游戏','提示','角色死亡','是否复活','正在加载'])
def test_original_stop_words_over_current_hud_preempt_controls(native,phrase):
    from PIL import Image,ImageDraw,ImageFont
    font=Path('/mnt/c/Windows/Fonts/msyh.ttc');assert font.exists()
    canvas=Image.fromarray(current()[:,:,::-1])
    ImageDraw.Draw(canvas).text((400,350),phrase,font=ImageFont.truetype(str(font),28),
        fill=(255,255,255),stroke_width=2,stroke_fill=(0,0,0))
    image=np.asarray(canvas)[:,:,::-1].copy()
    def check(reco):
        assert reco('玩法_narrow_hud',image).hit
        assert reco('玩法_arena_battle_text_guard',image).hit
        f=GuardedVisualFlow(SimpleNamespace(capture=lambda:image,ready=lambda *a:None),reco,pause=lambda:None)
        b=BattleFlow(f)
        def run(*a):f.capture();assert b.priority('narrow')!='combat'
        b._run=run;b.run('narrow')
    in_native_context(native,image,check)
