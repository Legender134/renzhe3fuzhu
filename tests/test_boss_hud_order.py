"""Cheap existing boss proof short-circuits without changing the truth set."""
from copy import deepcopy
from itertools import product
import importlib.util
from pathlib import Path
import pytest
from test_gameplay_visuals import native, frame, in_native_context, REPO

LEGACY_PARTS=['玩法_'+name for name in ('flip_icon','jump_white','boss_level','boss_timer','boss_health')]

def candidate():
    source=REPO/'.local/research/MR3A-e0c17b978aa350da823721f7cbdc8b0b65620d46'
    if not source.exists():pytest.skip('pinned upstream unavailable')
    spec=importlib.util.spec_from_file_location('boss_order_graph',REPO/'scripts/gameplay_graphs.py')
    module=importlib.util.module_from_spec(spec);spec.loader.exec_module(module)
    return module.gameplay_graphs(source)['扩展玩法']

def test_existing_health_proof_precedes_ocr_and_keeps_original_box():
    node=candidate()['玩法_boss_hud'];param=node['recognition']['param']
    assert param['all_of'][:3]==['玩法_flip_icon','玩法_jump_white','玩法_boss_health']
    assert set(param['all_of'])==set(LEGACY_PARTS) and len(param['all_of'])==len(LEGACY_PARTS)
    assert param['all_of'][param['box_index']]=='玩法_flip_icon'
    assert node['action']=={'type':'DoNothing'} and node['next']==node['on_error']==[]

@pytest.mark.parametrize('bits',list(product((False,True),repeat=len(LEGACY_PARTS))))
def test_permutation_keeps_every_original_missing_proof_negative(bits):
    param=candidate()['玩法_boss_hud']['recognition']['param'];values=dict(zip(LEGACY_PARTS,bits))
    assert all(values[name] for name in param['all_of'])==all(bits)

@pytest.mark.parametrize('file',[
    'prepare_live.png','expanded_fix16_after_loading.png','goal_forest_stale_diagnostic.png',
    'goal_forest_unknown_diagnostic.png','expanded_fix16_after_result.png','expanded_fix16_loading.png',
    'expanded_fix15_battle_now.png','expanded_arena_fix9_paused.png','shop_d_dialog.png',
    'expanded_fix15_settlement_now.png','goal_forest_stale_natural_result.png',
    'expanded_closed_duels_fix10_after.png',
    '../daily-core-device/skill-contract-1788692311/frame-048.png',
])
def test_recorded_hud_state_and_returned_box_unchanged(native,file):
    graph=candidate();new=graph['玩法_boss_hud'];old=deepcopy(new)
    old['recognition']['param']={'all_of':LEGACY_PARTS,'box_index':0}
    image=frame(file)
    def check(reco):
        before=reco('玩法_boss_hud',image,{'玩法_boss_hud':old})
        after=reco('玩法_boss_hud',image,{'玩法_boss_hud':new})
        assert before.hit==after.hit
        assert (list(before.box) if before.box else None)==(list(after.box) if after.box else None)
        assert after.hit==file.endswith('frame-048.png')
    in_native_context(native,image,check)
