"""A smaller green button still needs the complete read-only revival identity."""
import pytest
from test_arena_entry_layout import SOURCE,gameplay_graphs
from test_arena_weapon_readiness import pixel_result
from test_gameplay_visuals import frame

CURRENT='goal_arena_score_model_failure.png'
OLD=('goal_arena_loading_45_failure.png','goal_arena_right_classic_failure.png')
NEGATIVES=('goal_arena_countdown_failure.png','goal_arena_first_passive_later.png',
 'expanded_arena_fix9_running2.png','goal_black_frame_live2.png','goal_black_frame_live3.png',
 'shop_d_dialog.png','expanded_arena_fix9_paused.png','goal_arena_right_classic_observe_01.png',
 'goal_arena_first_score_page.png','goal_arena_hud_fixed_entry_failure.png')


@pytest.fixture(scope='module')
def graph():return gameplay_graphs(SOURCE)['扩展玩法']


@pytest.mark.parametrize('file',(CURRENT,*OLD))
def test_actual_small_and_original_button_colors_remain_admitted(graph,file):
    assert pixel_result(graph,frame(file),'玩法_arena_revive_green').hit


@pytest.mark.parametrize('file',NEGATIVES)
def test_recorded_wrong_pages_do_not_gain_a_green_button_proof(graph,file):
    assert not pixel_result(graph,frame(file),'玩法_arena_revive_green').hit


def test_green_tolerance_does_not_change_the_original_crop_or_color(graph):
    assert graph['玩法_arena_revive_green']['recognition']==dict(type='ColorMatch',param=dict(
        roi=[535,565,215,55],lower=[[120,175,0]],upper=[[255,255,180]],count=2500,connected=False))


def test_static_identity_stays_readonly_and_countdown_remains_diagnostic(graph):
    expected={
        'title':dict(roi=[475,20,335,65],expected=['^复活初始忍[者煮]$'],threshold=.8,only_rec=True),
        'countdown':dict(roi=[595,95,95,90],expected=['^[0-9]$'],threshold=.8,only_rec=True),
        'button':dict(roi=[540,565,98,55],expected=['^复活$'],threshold=.8),
        'skip':dict(roi=[580,680,120,40],expected=['^跳过$'],threshold=.8)}
    for name,param in expected.items():
        assert graph['玩法_arena_revive_'+name]['recognition']==dict(type='OCR',param=param)
    node=graph['玩法_arena_revive_wait']
    assert node['recognition']['param']==dict(all_of=['玩法_arena_revive_'+part for part in (
        'green','title','button','skip')],box_index=0)
    assert node['action']=={'type':'DoNothing'} and node['next']==node['on_error']==[]
