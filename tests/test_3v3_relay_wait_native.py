"""Real Flame relay and data transition surfaces authorize waiting only."""
import pytest
from types import SimpleNamespace
from test_narrow_result_visuals import native,base_native,graph
from test_gameplay_visuals import frame,in_native_context
from ninja_daily.combat import BattleFlow
from ninja_daily.duel_modes import GameplayFlow


@pytest.mark.parametrize('file,state',[
    ('oct02_r129_trace_b_03.png','combat'),
    ('oct02_r129_trace_b_05.png','relay'),
    ('oct02_r129_trace_b_07.png','3v3_spectator_loading'),
    ('oct02_r129_trace_b_09.png','3v3_spectator'),
    ('e8bc0230b42f4084b4358cae6d69b868-bb33a9ee9ba346308d842f1120947b74.png','unknown'),
    ('oct02_r134_battle_c_11.png','3v3_spectator'),
])
def test_actual_frames_select_exact_scoped_priority(native,file,state):
    img=frame(file)
    def check(reco):
        f=GameplayFlow(SimpleNamespace(),reco);b=BattleFlow(f)
        def classify(*a):
            f.image=img;f.frame_consumed=False
            assert b.priority('3v3')==state
            if state=='relay':
                assert not f.hit('death') and not f.hit('revive') and not f.hit('card_shop')
        b._run=classify;b.run('3v3')
    in_native_context(native,img,check)


def test_data_loading_requires_exact_text_and_dark_overlay(native,graph):
    img=frame('oct02_r129_trace_b_07.png');name='玩法_3v3_spectator_loading'
    def check(reco):
        assert reco(name,img).hit
        for part in graph[name]['recognition']['param']['all_of']:
            x,y,w,h=graph[part]['recognition']['param']['roi'];masked=img.copy()
            masked[y:y+h,x:x+w]=255 if part.endswith('_dark') else 0
            assert not reco(name,masked).hit
    in_native_context(native,img,check)


@pytest.mark.parametrize('file',['oct02_r129_trace_b_01.png','shop_d_dialog.png',
    'oct02_manual_3v3_result_stable1.png','oct02_r128_trace_d_13.png'])
def test_unrelated_frames_never_authorize_data_wait(native,file):
    img=frame(file)
    assert not in_native_context(native,img,lambda r:r('玩法_3v3_spectator_loading',img).hit)
