"""All three recorded selection positions retain slot-bound family identities."""
import pytest
import sys
from pathlib import Path
from test_gameplay_visuals import native, frame, in_native_context
sys.path.insert(0, str(Path('scripts').resolve()))
from pve_graphs import pve_graphs

def graph():
    return pve_graphs(Path('.local/research/MR3A-e0c17b978aa350da823721f7cbdc8b0b65620d46'))['公共周常']

LEVELS = ('拯救神木', '逃离森林', '消灭蝙蝠')


@pytest.mark.parametrize('filename', [
    'prepare_levels.png', 'prepare_second_level.png', 'prepare_third_level.png',
    'goal_forest_slots_diagnostic.png',
])
def test_each_recorded_selected_card_keeps_all_three_slot_identities(native, filename):
    img = frame(filename)
    def check(reco):
        for slot, expected in enumerate(LEVELS):
            for name in LEVELS:
                result = reco(f'玩法_prepare_slot_{slot}_{name}', img, graph())
                assert result.hit == (name == expected), (filename, slot, name)
    in_native_context(native, img, check)


def test_family_slot_rejects_title_outside_its_card_and_removed_text(native):
    img = frame('goal_forest_slots_diagnostic.png')
    def check(reco):
        for slot, expected in enumerate(LEVELS):
            x = (236, 604, 976)[slot]
            changed = img.copy()
            title = changed[536:636, x:x+192].copy()
            changed[536:636, x:x+192] = 0
            # The same title elsewhere on the page cannot stand in for its slot.
            changed[175:275, 780:972] = title
            assert not reco(f'玩法_prepare_slot_{slot}_{expected}', changed, graph()).hit
    in_native_context(native, img, check)
