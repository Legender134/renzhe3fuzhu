"""Shared negative scan retains all stop words on real 3v3 backgrounds."""
import pytest
from pathlib import Path
from types import SimpleNamespace
from test_narrow_result_visuals import native,base_native,graph
from test_gameplay_visuals import frame,in_native_context
from ninja_daily.combat import BattleFlow
from ninja_daily.visual_flow import GuardedVisualFlow


@pytest.mark.parametrize('file',['oct02_r128_trace_d_13.png','oct02_r129_trace_b_03.png'])
def test_live_3v3_hud_has_a_negative_scan(native,file):
    img=frame(file)
    def check(reco):
        assert reco('玩法_3v3_hud',img).hit
        assert reco('玩法_arena_battle_text_guard',img).hit is False
    in_native_context(native,img,check)


@pytest.mark.parametrize('phrase',['继续游戏','提示','角色死亡','是否复活','正在加载'])
def test_original_stop_words_over_live_3v3_never_authorize_combat(native,phrase):
    from PIL import Image,ImageDraw,ImageFont
    import numpy as np
    font=Path('/mnt/c/Windows/Fonts/msyh.ttc')
    if not font.exists():pytest.skip('test font unavailable')
    canvas=Image.fromarray(frame('oct02_r129_trace_b_03.png')[:,:,::-1])
    ImageDraw.Draw(canvas).text((400,350),phrase,font=ImageFont.truetype(str(font),28),fill=(255,255,255),stroke_width=2,stroke_fill=(0,0,0))
    img=np.asarray(canvas)[:,:,::-1].copy()
    def check(reco):
        assert reco('玩法_3v3_hud',img).hit and reco('玩法_arena_battle_text_guard',img).hit
        f=GuardedVisualFlow(SimpleNamespace(capture=lambda:img,ready=lambda *a:None),reco,pause=lambda:None)
        b=BattleFlow(f)
        def classify(*a):
            f.capture();assert b.priority('3v3')!='combat'
        b._run=classify;b.run('3v3')
    in_native_context(native,img,check)
