"""Native replay: actual hazards, synthetic text and current battle timing."""
from pathlib import Path
import pytest
from test_narrow_result_visuals import native,base_native,graph
from test_gameplay_visuals import frame,in_native_context

SOURCES=('pause_dialog','unknown_dialog','death','revive','loading_text')

def test_combined_scan_keeps_each_expression_model_threshold_and_entire_crop(graph):
    p=graph['玩法_arena_battle_text_guard']['recognition']['param']
    assert p['threshold']==.8 and p['model']=='pve_navigation'
    x,y,w,h=p['roi'];expressions=[]
    for name in SOURCES:
        old=graph['玩法_'+name]['recognition']['param'];a,b,c,d=old['roi']
        assert x<=a and y<=b and x+w>=a+c and y+h>=b+d
        expressions+=old['expected']
    assert p['expected']==expressions

@pytest.mark.parametrize('file',[
    'expanded_arena_fix9_paused.png','expanded_fix10_arena_exit_dialog.png',
    'goal_3v3_team_leave_confirmation_research.png','goal_arena_loading_45_failure.png',
    'goal_arena_right_classic_failure.png','sep26_r72_progress2.png',
    'expanded_fix16_loading.png','sep26_r72_progress1.png'])
def test_actual_hazard_never_uses_negative_preflight(native,file):
    image=frame(file)
    def run(reco):
        # Some result/loading screens do not expose the required live surface.
        assert not reco('玩法_arena_surface',image).hit or reco('玩法_arena_battle_text_guard',image).hit
    in_native_context(native,image,run)

@pytest.mark.parametrize('phrase',[
    '继续游戏','回到游戏','重新开始','退出游戏','暂停','提示','温馨提示','网络异常',
    '连接中断','购买','确认购买','角色死亡','挑战结束','继续接力','复活倒计时3秒',
    '是否复活','跳过','选择忍者接力','加载中','正在加载','准备出发','战斗开始'])
def test_explicit_synthetic_original_stop_words(native,phrase):
    from PIL import Image,ImageDraw,ImageFont
    import numpy as np
    font=next((p for p in (Path('/mnt/c/Windows/Fonts/msyh.ttc'),Path('C:/Windows/Fonts/msyh.ttc')) if p.exists()),None)
    if font is None:pytest.skip('test font unavailable')
    canvas=Image.new('RGB',(1280,720),(220,210,180))
    ImageDraw.Draw(canvas).text((400,555),phrase,font=ImageFont.truetype(str(font),28),fill=(20,20,20))
    image=np.asarray(canvas)[:,:,::-1].copy()
    def run(reco):assert reco('玩法_arena_battle_text_guard',image).hit
    in_native_context(native,image,run)

@pytest.mark.parametrize('file',['sep26_r72_last-9.png','goal_capped_arena_first_observe.png'])
def test_actual_live_frame_has_negative_preflight(native,file):
    image=frame(file)
    def run(reco):
        assert reco('玩法_arena_surface',image).hit
        assert reco('玩法_arena_battle_text_guard',image).hit is False
    in_native_context(native,image,run)

@pytest.mark.parametrize('leaf,phrase',[
    ('pause_dialog','继续游戏'),('unknown_dialog','提示'),
    ('death','角色死亡'),('revive','是否复活'),('loading_text','正在加载')])
def test_original_positive_on_live_background_still_preempts_combat(native,leaf,phrase):
    from PIL import Image,ImageDraw,ImageFont
    import numpy as np
    from types import SimpleNamespace
    from ninja_daily.combat import BattleFlow
    from ninja_daily.visual_flow import GuardedVisualFlow
    font=next((p for p in (Path('/mnt/c/Windows/Fonts/msyh.ttc'),Path('C:/Windows/Fonts/msyh.ttc')) if p.exists()),None)
    if font is None:pytest.skip('test font unavailable')
    canvas=Image.fromarray(frame('sep26_r72_last-9.png')[:,:,::-1])
    ImageDraw.Draw(canvas).text((400,350),phrase,font=ImageFont.truetype(str(font),28),fill=(255,255,255),stroke_width=2,stroke_fill=(0,0,0))
    image=np.asarray(canvas)[:,:,::-1].copy()
    def run(reco):
        assert reco('玩法_arena_surface',image).hit
        original={'pause_dialog':'pve_navigation_pause_dialog',
                  'unknown_dialog':'pve_navigation_unknown_dialog',
                  'death':'pve_fast_death','revive':'narrow_fast_revive',
                  'loading_text':'narrow_fast_loading_text'}[leaf]
        assert reco('玩法_'+original,image).hit
        assert reco('玩法_arena_battle_text_guard',image).hit
        session=SimpleNamespace(capture=lambda:image,ready=lambda *a:None)
        flow=GuardedVisualFlow(session,reco,pause=lambda:None)
        battle=BattleFlow(flow)
        def classify(*args):
            flow.capture();flow.battle_active=True
            assert battle.priority('arena',())!='combat'
        battle._run=classify
        battle.run('arena')
    in_native_context(native,image,run)
