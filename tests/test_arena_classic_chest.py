"""A recorded classic chest remains a reward, never a final settlement."""
import re
from test_arena_entry_layout import SOURCE,gameplay_graphs


def test_classic_chest_has_a_separate_complete_identity_and_original_confirm_box():
    graph=gameplay_graphs(SOURCE)['扩展玩法'];p='玩法_arena_result_'
    assert graph[p+'chest']['recognition']==dict(type='Or',param=dict(any_of=[p+'best_chest',p+'classic_chest',p+'best_pair_chest']))
    assert graph[p+'best_chest']['recognition']['param']==dict(all_of=[p+n for n in (
        'chest_yellow','chest_best_title','chest_title','chest_item','chest_button','chest_frame_top','chest_frame_bottom')],box_index=4)
    assert graph[p+'classic_chest']['recognition']['param']==dict(all_of=[p+n for n in (
        'chest_yellow','classic_chest_mode','chest_title','classic_chest_item','chest_button','chest_frame_top','chest_frame_bottom')],box_index=4)
    assert graph[p+'chest_confirm']['recognition']['param']==dict(all_of=[p+'chest'],box_index=0)
    for name in ('best_chest','classic_chest','classic_chest_item','classic_chest_mode'):
        assert graph[p+name]['action']=={'type':'DoNothing'}
        assert graph[p+name]['next']==graph[p+name]['on_error']==[]
    for name in ('玩法_arena_settlement','玩法_arena_dismiss'):
        assert not {p+'chest',p+'classic_chest'} & set(graph[name]['recognition']['param']['any_of'])


def test_classic_chest_item_has_known_identity_and_dynamic_quantity_not_purchase_text():
    node=gameplay_graphs(SOURCE)['扩展玩法']['玩法_arena_result_classic_chest_item']
    pattern=node['recognition']['param']['expected'][0]
    assert re.fullmatch(pattern,'铁锤×5') and re.fullmatch(pattern,'铁锤 x 5')
    assert re.fullmatch(pattern,'忍币×1000') and re.fullmatch(pattern,'忍币 x 1000')
    for text in ('铁锤×50','铁锤×15','勾玉×5','忍币×10000','忍币×100'):
        assert re.fullmatch(pattern,text),text
    for text in ('铁锤×0','铁锤×-5','购买铁锤×5','铁锤'):
        assert not re.fullmatch(pattern,text),text
    for text in ('购买忍币×1000','忍币×-1000','忍币×1000勾玉'):
        assert not re.fullmatch(pattern,text),text


def test_classic_chest_mode_uses_only_the_observed_static_banner_crop():
    node=gameplay_graphs(SOURCE)['扩展玩法']['玩法_arena_result_classic_chest_mode']
    assert node['recognition']==dict(type='TemplateMatch',param=dict(
        roi=[75,60,315,95],template=['local-arena-classic-chest-mode.png'],green_mask=False,threshold=.9))
