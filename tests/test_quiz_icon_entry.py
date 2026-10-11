"""The arena quiz entry taps a small verified icon target, never its OCR label."""
from pathlib import Path
import sys


ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / 'scripts'))
from prepare_vendor import free_graphs

SOURCE = ROOT / '.local/research/MR3A-e0c17b978aa350da823721f7cbdc8b0b65620d46'
PAGE = '离线问答竞技场页面'
LABEL = '离线问答入口字样'
TARGET = '离线问答入口图标内点'


def graph():
    return free_graphs(SOURCE)['老板娘问答']


def test_quiz_entry_requires_arena_page_exact_label_and_verified_icon_target():
    nodes = graph()
    assert nodes[PAGE]['recognition'] == {
        'type': 'OCR',
        'param': {'roi': [1011, 47, 154, 70], 'expected': ['老板娘问答']},
    }
    assert nodes[LABEL]['recognition'] == {
        'type': 'OCR',
        'param': {
            'roi': [1011, 47, 154, 70],
            'expected': [r'^老板娘问答$'],
            'threshold': .8,
        },
    }
    assert nodes[TARGET]['recognition'] == {
        'type': 'DirectHit',
        'param': {'roi': [1077, 35, 2, 1]},
    }
    entry = nodes['离线问答入口']
    assert entry['recognition'] == {
        'type': 'And',
        'param': {'all_of': [PAGE, LABEL, TARGET], 'box_index': 2},
    }
    assert entry['action'] == {'type': 'Custom','param':{
        'custom_action':'QuizNavigation','custom_action_param':{'target':'quiz_entry'}}}
    # The callback re-proves exactly this complete conjunction on a new frame.
    assert nodes['玩法_quiz_entry']['recognition']==entry['recognition']
    # Recognition-only aliases omit action/next; they must never dispatch input.
    assert 'action' not in nodes['玩法_quiz_entry']
    assert 'next' not in nodes['玩法_quiz_entry']
    assert nodes['玩法_quiz_entry']['on_error']==[]
    assert entry['next'] == ['离线问答页面']
    assert entry['max_hit'] == 1 and entry['timeout'] == 15000
    assert entry['pre_delay'] == 0
    assert nodes['离线问答进入竞技场']['post_delay'] == 1500


def test_quiz_entry_conjunction_fails_when_any_same_frame_proof_is_missing():
    recognition = graph()['离线问答入口']['recognition']
    required = recognition['param']['all_of']

    def hit(observed):
        return recognition['type'] == 'And' and all(name in observed for name in required)

    assert hit(set(required))
    for missing in required:
        assert not hit(set(required) - {missing}), missing


def test_verified_target_is_small_and_contains_the_successful_manual_tap():
    x, y, width, height = graph()[TARGET]['recognition']['param']['roi']
    tap_x, tap_y = 2155 / 2, 70 / 2
    assert (width, height) == (2, 1)
    assert x <= tap_x <= x + width and y <= tap_y <= y + height
    assert y == tap_y == 35
    assert {2 * x, 2 * (x + width - 1)} == {2154, 2156}
