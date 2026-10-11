"""The current-run free chest owns loot provenance, not a per-item whitelist."""
import re
import pytest
from test_arena_score_animation import graph

P = '玩法_arena_result_'
OPENING = 'goal_arena_r9_bounded_diagnostic.png'
READY = 'goal_arena_r9_bounded_progress3.png'
FINAL = 'goal_arena_r9_manual_fire_chest_confirm.png'


@pytest.mark.parametrize('node', ['chest_item', 'classic_chest_item'])
@pytest.mark.parametrize('label', ['火锤×1', '破损战旗×1', '铁锤×3', '忍币×1000', '勾玉×20',
    '神秘奖品×7', '金币×999999', '未知物品 x 5'])
def test_received_single_bounded_loot_is_not_limited_to_three_item_names(graph, node, label):
    param = graph[P + node]['recognition']['param']
    assert re.fullmatch(param['expected'][0], label, flags=re.ASCII)
    assert param['only_rec'] is True and param['roi'] == [520, 485, 245, 55] and param['threshold'] == .8


@pytest.mark.parametrize('label', ['×1', '  ×1', '\u3000×1', '1×1', '火锤', '火锤×', '火锤×0',
    '火锤×01', '火锤×-1', '火锤×1.5', '火锤×1000000', '火锤×一', '火锤×１',
    '购买火锤×1', '火锤购买×1', '消耗勾玉×20', '支付忍币×1000', '售价火锤×1',
    '价格火锤×1', '花费火锤×1', '兑换火锤×1', '充值火锤×1', '火锤×1购买',
    '火锤×1铁锤×3', '火锤×1\n忍币×1000', '火锤 忍币×1', '火锤\u3000忍币×1',
    '火锤xx1', '奖' * 49 + '×1'])
def test_purchase_missing_quantity_and_multiple_item_lines_are_rejected(graph, label):
    for name in ('chest_item', 'classic_chest_item'):
        assert not re.fullmatch(graph[P + name]['recognition']['param']['expected'][0], label, flags=re.ASCII)


@pytest.mark.parametrize('name,expected', [('奖'*16, True), ('奖'*17, False),
    ('A'*48, True), ('A'*49, False)])
def test_finite_name_boundary_in_utf8_byte_regex_semantics(graph, name, expected):
    # Native std::regex may count UTF-8 bytes. Never describe {1,48} as an
    # allowance for 48 Han characters; exercise its stricter byte boundary.
    pattern = graph[P+'chest_item']['recognition']['param']['expected'][0].encode('utf8')
    assert bool(re.fullmatch(pattern, (name+'×1').encode('utf8'), flags=re.ASCII)) is expected


def test_opening_requires_complete_arena_source_title_and_both_frame_edges(graph):
    assert graph[P + 'chest_pending']['recognition'] == {'type': 'Or', 'param': {
        'any_of': [P + 'best_chest_pending', P + 'classic_chest_pending']}}
    for prefix, source in (('best', 'chest_best_title'), ('classic', 'classic_chest_mode')):
        pending = graph[P + prefix + '_chest_pending']
        assert pending['recognition']['param'] == {
            'all_of': [P+n for n in ('chest_frame_top', 'chest_frame_bottom', 'chest_title', source)], 'box_index': 0}
        assert pending['action'] == {'type': 'DoNothing'} and pending['next'] == pending['on_error'] == []
    for node in ('chest_confirm', 'best_chest', 'classic_chest', 'score', 'classic_score'):
        assert 'chest_pending' not in str(graph[P + node])


@pytest.mark.parametrize('prefix,item,source', [('best', 'chest_item', 'chest_best_title'),
    ('classic', 'classic_chest_item', 'classic_chest_mode')])
def test_confirm_still_requires_item_both_frame_edges_and_original_active_button(graph, prefix, item, source):
    assert graph[P + prefix + '_chest']['recognition']['param'] == {
        'all_of': [P+n for n in ('chest_yellow', source, 'chest_title', item, 'chest_button',
                                'chest_frame_top', 'chest_frame_bottom')], 'box_index': 4}


def test_chest_title_excludes_foreground_frame_line_without_changing_final_title(graph):
    original = graph[P+'best_title']['recognition']['param']
    assert graph[P+'chest_best_title']['recognition']['param'] == dict(original, roi=[65,55,365,94], only_rec=True)
    assert original == {'roi': [80,60,355,110], 'expected': ['^本轮最佳[!！]*$'], 'threshold': .8}
