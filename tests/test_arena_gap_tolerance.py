"""Arena gap tolerance: exact pixels, without Maa or a device."""
from pathlib import Path
import pytest
from test_arena_weapon_readiness import pixel_result
from test_gameplay_visuals import frame
from test_arena_hud import SOURCE,arena,gameplay_graphs
from ninja_daily.combat import BattleFlow
from ninja_daily.visual_flow import FlowStopped

HERE=Path(__file__).resolve().parents[1]/'.local/goal-completion-20260908'
LEAVES=('arena_pause_left','arena_pause_right','arena_live_pause_left_edge',
        'arena_live_pause_right_edge','arena_live_pause_gap')
FILES=('goal_arena_delayed_probe_failure.png',str(HERE/'arena-external-capture-probe-delayed/frame-13.png'))
NEGATIVES=('goal_arena_loading_failure.png','expanded_arena_fix9_paused.png',
 'expanded_arena_fix8_progress.png','expanded_fix10_arena_exit_dialog.png',
 'arena_extras_bottom.png','goal_arena_first_settlement.png',
 'goal_arena_first_final_stable.png','goal_arena_first_score_page.png')

@pytest.fixture(scope='module')
def graph():return gameplay_graphs(SOURCE)['扩展玩法']

def colors(graph,image):
    return all(pixel_result(graph,image,'玩法_'+n).hit for n in LEAVES)

@pytest.mark.parametrize('file',FILES)
def test_latest_real_dim_pause_retains_complete_five_color_proofs(graph,file):
    assert colors(graph,frame(file))

def test_gap_keeps_fixed_geometry_and_all_score_pause_white_control_requirements(graph):
    node=graph['玩法_arena_live_pause_gap']
    assert node['recognition']==dict(type='ColorMatch',param=dict(
        roi=[1238,12,5,24],lower=[[45,45,45]],upper=[[255,255,255]],count=80,connected=False))
    assert node['action']=={'type':'DoNothing'} and node['next']==node['on_error']==[]
    assert graph['玩法_arena_surface']['recognition']['param']['all_of']==[
        '玩法_'+n for n in (*LEAVES,'arena_live_score')]
    assert graph['玩法_arena_white_full_hud']['recognition']['param']['all_of']==[
        '玩法_arena_surface','玩法_family_movement_icon','玩法_jump_white']
    assert graph['玩法_arena_live_score']['recognition']['param']==dict(
        roi=[1050,3,169,41],expected=[r'^\d{1,9}$'],threshold=.8,only_rec=True,model='pve_navigation')

@pytest.mark.parametrize('file',NEGATIVES)
def test_existing_black_pause_prep_revive_result_pages_still_fail_color_prefix(graph,file):
    assert not colors(graph,frame(file)),file

@pytest.mark.parametrize('file',FILES)
@pytest.mark.parametrize('leaf',LEAVES)
def test_each_independent_pause_color_proof_remains_required(graph,file,leaf):
    image=frame(file);x,y,w,h=graph['玩法_'+leaf]['recognition']['param']['roi']
    image[y:y+h,x:x+w]=255 if leaf in LEAVES[:2] else 0
    assert not colors(graph,image)

@pytest.mark.parametrize('file',FILES)
def test_real_dim_jump_still_cannot_satisfy_original_white_proof(graph,file):
    assert not pixel_result(graph,frame(file),'玩法_jump_white').hit

def test_complete_dim_surface_uses_unchanged_45_second_wait_without_actions(graph):
    # OCR is a fake known-score proof here, not a native claim about this PNG.
    assert colors(graph,frame(FILES[0]))
    session,flow,receipts,original=arena('dim',dim_until=99)
    with pytest.raises(FlowStopped,match='等待超时'):
        BattleFlow(flow).run('arena',seconds=70)
    assert 45<=session.clock<46 and not session.calls and not receipts
    assert flow.recognize is original
