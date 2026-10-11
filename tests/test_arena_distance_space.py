"""Native-style ASCII whitespace must explicitly include the recorded U+3000."""
import re
import pytest
from test_arena_score_animation import graph


@pytest.mark.parametrize('value,expected', [
    ('距离\u30002524米', True),  # #93 native OCR .882037, filtered empty.
    ('距离2524\u3000米', True),
    ('距离\u30002524\u3000米', True),
    ('距离2524米', True), ('距离 2524 米', True),
    ('距离•2524米', True), ('距离 • 2524 米', True),
    ('距离0米', True), ('距离12345678米', True),
    ('距离\u00a02524米', False), ('距离\u200b2524米', False),
    ('距离\u3000米', False), ('距离\u30002524', False),
    ('距离\u30002524忍币', False), ('距离\u3000-2524米', False),
    ('距离\u30002524.5米', False), ('距离\u3000２５２４米', False),
    ('距离\u3000123456789米', False), ('距离2\u3000524米', False),
    ('购买距离\u30002524米', False), ('距离\u30002524米购买', False),
    ('距离\u30002•524米', False), ('距离••2524米', False),
])
def test_distance_full_line_native_whitespace_semantics(graph, value, expected):
    pattern = graph['玩法_arena_result_distance']['recognition']['param']['expected'][0]
    # Python's default Unicode \s already accepts U+3000 and would conceal the
    # observed native filtering failure. ASCII mode tests the explicit branch.
    assert bool(re.fullmatch(pattern, value, flags=re.ASCII)) is expected


def test_distance_keeps_original_roi_confidence_and_whole_line_recognition(graph):
    node = graph['玩法_arena_result_distance']
    assert node['recognition']['type'] == 'OCR'
    param = dict(node['recognition']['param'])
    param.pop('expected')
    assert param == {'roi': [200, 350, 235, 50], 'threshold': .8, 'only_rec': True}
    assert node['action'] == {'type': 'DoNothing'}
