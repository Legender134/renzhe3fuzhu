"""Classic chest quantities describe received rewards, never spending limits."""
import re

import pytest
from test_arena_entry_layout import SOURCE, gameplay_graphs


def item():
    return gameplay_graphs(SOURCE)['扩展玩法']['玩法_arena_result_classic_chest_item']['recognition']['param']


@pytest.mark.parametrize('name', ['铁锤', '忍币', '勾玉'])
@pytest.mark.parametrize('quantity', [1, 2, 3, 5, 20, 100, 200, 1000, 10000, 999999])
def test_known_received_item_accepts_bounded_positive_dynamic_quantity(name, quantity):
    assert re.fullmatch(item()['expected'][0], f'{name}×{quantity}')


def test_entire_item_line_is_read_as_one_field_without_relaxing_roi_or_confidence():
    p = item()
    assert p['roi'] == [520, 485, 245, 55] and p['threshold'] == .8
    assert p.get('only_rec') is True


@pytest.mark.parametrize('text', [
    '铁锤', '铁锤×', '铁锤×0', '铁锤×03', '铁锤×-3', '铁锤×+3', '铁锤×3.0',
    '铁锤×1000000', '铁锤×9999999', '铁锤×三', '铁锤×３', '购买铁锤×3',
    '消耗勾玉×20', '忍币×1000元', '铁锤×3勾玉×20', '铁锤×3\n忍币×1000',
    '勾玉×20\n购买', '×3', '铁锤×3忍币×1', '购买×3',
])
def test_ambiguous_purchase_missing_or_unbounded_item_line_is_rejected(text):
    assert not re.fullmatch(item()['expected'][0], text)


def test_dynamic_quantity_stays_inside_full_classic_chest_and_never_final():
    g = gameplay_graphs(SOURCE)['扩展玩法']; p = '玩法_arena_result_'
    assert g[p+'classic_chest']['recognition']['param'] == {
        'all_of': [p+n for n in ('chest_yellow', 'classic_chest_mode', 'chest_title',
                                'classic_chest_item', 'chest_button', 'chest_frame_top', 'chest_frame_bottom')], 'box_index': 4}
    assert g[p+'chest_confirm']['recognition']['param'] == {'all_of': [p+'chest'], 'box_index': 0}
    assert p+'classic_chest' not in g['玩法_arena_settlement']['recognition']['param']['any_of']
