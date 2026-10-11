"""Mandatory actual preparation HUD and original stop-word overlays."""
from pathlib import Path
from types import SimpleNamespace
import cv2,numpy as np,pytest
from test_gameplay_visuals import native,in_native_context,REPO
from ninja_daily.combat import BattleFlow
from ninja_daily.pve_modes import PveFlow


def actual():
    p=REPO/'.local/expanded-gameplay-20260907/prepare_live.png'
    assert p.is_file(),'mandatory recorded preparation HUD missing'
    im=cv2.imdecode(np.frombuffer(p.read_bytes(),np.uint8),1)
    assert im is not None
    return cv2.resize(im,(1280,720),interpolation=cv2.INTER_AREA)


def test_recorded_hud_negative_scan_and_fresh_control(native):
    image=actual();calls=[]
    def check(reco):
        assert reco('玩法_hud',image).hit
        assert reco('玩法_arena_battle_text_guard',image).hit is False
        s=SimpleNamespace(capture=lambda:image,ready=lambda *a:None,click=lambda *a:calls.append(a) or True)
        f=PveFlow(s,reco,pause=lambda:None);b=BattleFlow(f)
        def run(*a):
            from ninja_daily.visual_flow import StalePreAction
            f.capture();assert b.priority('weekly_prepare')=='combat'
            try:
                assert f._act_battle_frame('jump',f.frame_epoch,lambda:b.priority('weekly_prepare'))
            except StalePreAction:
                # Cold settlement OCR may consume the original 1.7-second
                # budget. It must emit no gesture; a real new capture and
                # every original priority guard are required before retry.
                assert calls==[] and f.now()-f.captured_at>1.7
                f.capture();assert b.priority('weekly_prepare')=='combat'
                assert f._act_battle_frame('jump',f.frame_epoch,lambda:b.priority('weekly_prepare'))
            assert f.now()-f.captured_at<=1.7
        b._run=run;b.run('weekly_prepare');assert len(calls)==1
    in_native_context(native,image,check)


@pytest.mark.parametrize('phrase',['继续游戏','提示','角色死亡','是否复活','正在加载','免费接力'])
def test_original_stop_words_over_actual_hud_preempt_control(native,phrase):
    from PIL import Image,ImageDraw,ImageFont
    font=Path('/mnt/c/Windows/Fonts/msyh.ttc');assert font.is_file()
    canvas=Image.fromarray(actual()[:,:,::-1])
    ImageDraw.Draw(canvas).text((400,350),phrase,font=ImageFont.truetype(str(font),28),
        fill=(255,255,255),stroke_width=2,stroke_fill=(0,0,0))
    image=np.asarray(canvas)[:,:,::-1].copy()
    def check(reco):
        assert reco('玩法_hud',image).hit
        assert reco('玩法_arena_battle_text_guard',image).hit
        f=PveFlow(SimpleNamespace(capture=lambda:image,ready=lambda *a:None),reco,pause=lambda:None)
        b=BattleFlow(f)
        def run(*a):f.capture();assert b.priority('weekly_prepare')!='combat'
        b._run=run;b.run('weekly_prepare')
    in_native_context(native,image,check)
