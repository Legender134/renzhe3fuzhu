"""Closed recognition graph for Arena daily source, rows and aggregate reward."""
from pathlib import Path
import sys

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'scripts'))


def graph():
    from arena_daily_graphs import arena_daily_graphs
    return arena_daily_graphs()['竞技场挑战目标']


def test_daily_graph_has_no_action_or_navigation_and_every_dependency_is_local():
    nodes = graph()
    for name, node in nodes.items():
        assert name.startswith('玩法_arena_daily_')
        assert node['action'] == {'type': 'DoNothing'}
        assert node['next'] == node['on_error'] == []
        recognition = node['recognition']
        assert recognition['type'] != 'Custom'
        for part in recognition['param'].get('all_of', []):
            assert part in nodes
        for part in recognition['param'].get('any_of', []):
            assert part in nodes


def test_three_rows_have_independent_complete_identity_value_and_terminal_proofs():
    nodes = graph()
    for ident in ('coins', 'weapon', 'boss'):
        for part in ('title', 'goal', 'value', 'active', 'terminal'):
            assert '玩法_arena_daily_' + ident + '_' + part in nodes
        expected = nodes['玩法_arena_daily_' + ident + '_value']['recognition']['param']['expected']
        assert expected == [r'^\d{1,6}\s*/\s*\d{1,6}$']
        assert nodes['玩法_arena_daily_' + ident + '_terminal']['recognition']['type'] == 'And'


def test_aggregate_reward_binds_exact_names_dynamic_quantities_source_and_confirm():
    nodes = graph()
    required = nodes['玩法_arena_daily_reward_double']['recognition']['param']['all_of']
    assert set(required) == {'玩法_arena_daily_' + name for name in (
        'reward_source', 'reward_title', 'reward_coins_name', 'reward_coins_quantity',
        'reward_hammer_name', 'reward_hammer_quantity', 'confirm')}
    for currency in ('coins', 'hammer'):
        param = nodes['玩法_arena_daily_reward_' + currency + '_quantity']['recognition']['param']
        assert param['threshold'] == .8
        assert '30000' not in str(param['expected']) and '88' not in str(param['expected'])
    assert not any('ranking' in name for name in nodes)
    assert nodes['玩法_arena_daily_reward']['recognition']['param']['any_of'] == [
        '玩法_arena_daily_reward_double', '玩法_arena_daily_reward_single','玩法_arena_daily_reward_triple','玩法_arena_daily_reward_reverse','玩法_arena_daily_reward_hammer_star','玩法_arena_daily_reward_coins_star']
    assert set(nodes['玩法_arena_daily_reward_triple']['recognition']['param']['all_of']) == {
        '玩法_arena_daily_'+part for part in ('reward_source','reward_title','confirm',
        'reward_triple_hammer_name','reward_triple_hammer_quantity','reward_triple_coins_name',
        'reward_triple_coins_quantity','reward_triple_star_name','reward_triple_star_quantity')}
    assert set(nodes['玩法_arena_daily_reward_single']['recognition']['param']['all_of']) == {
        '玩法_arena_daily_' + part for part in ('reward_source', 'reward_title',
            'reward_single_name', 'reward_single_quantity', 'confirm')}


def test_neutral_source_templates_keep_strict_threshold_and_both_actual_title_states():
    nodes = graph()
    title = nodes['玩法_arena_daily_title']['recognition']
    assert title['type'] == 'TemplateMatch' and title['param']['threshold'] == .94
    assert title['param']['template'] == ['local-arena-challenge-title.png',
                                         'local-arena-challenge-title-reward.png',
                                         'local-arena-challenge-title-reverse-reward.png',
                                         'local-arena-challenge-title-hammer-star.png']
    assert nodes['玩法_arena_daily_arena_quiz']['recognition']['param']['threshold'] == .94
    assert nodes['玩法_arena_daily_arena_shop']['recognition']['param']['expected'] == ['^竞技商店$']
    assert nodes['玩法_arena_daily_reward_source']['recognition']['param']['all_of'] == ['玩法_arena_daily_page']
    assert nodes['玩法_arena_daily_page']['recognition']['param']['all_of'] == [
        '玩法_arena_daily_arena_quiz', '玩法_arena_daily_arena_shop', '玩法_arena_daily_title']
