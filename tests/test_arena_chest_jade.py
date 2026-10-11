"""Classic chest jade retains identity while received quantities can vary."""
import re
import pytest
from test_arena_entry_layout import SOURCE,gameplay_graphs

@pytest.mark.parametrize('text',['勾玉×20','勾玉 x 20','勾玉 X 20','勾玉×2','勾玉×200','铁锤×20','忍币×20'])
def test_classic_chest_known_items_and_positive_quantities_are_allowed(text):
    p=gameplay_graphs(SOURCE)['扩展玩法']['玩法_arena_result_classic_chest_item']['recognition']['param']
    assert p['roi']==[520,485,245,55] and p['threshold']==.8
    assert re.fullmatch(p['expected'][0],text)

@pytest.mark.parametrize('text',['勾玉×020','勾玉×-20','购买勾玉×20',
    '消耗勾玉×20','勾玉×20元','勾玉'])
def test_ambiguous_jade_quantity_or_purchase_remains_rejected(text):
    p=gameplay_graphs(SOURCE)['扩展玩法']['玩法_arena_result_classic_chest_item']['recognition']['param']
    assert not re.fullmatch(p['expected'][0],text)
