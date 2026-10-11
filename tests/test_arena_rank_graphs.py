from pathlib import Path
import sys

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'scripts'))


def graph():
    from arena_rank_graphs import arena_rank_graphs
    return arena_rank_graphs()['竞技场排名奖励']


def test_graph_is_closed_recognition_only_and_actions_use_complete_nodes():
    nodes = graph()
    for name, node in nodes.items():
        assert name.startswith('玩法_arena_rank_')
        assert node['action'] == {'type': 'DoNothing'}
        assert node['next'] == node['on_error'] == []
        for key in ('all_of', 'any_of'):
            for dependency in node['recognition']['param'].get(key, []):
                assert dependency in nodes
    assert nodes['玩法_arena_rank_claimable']['recognition']['param']['box_index'] == 2
    assert nodes['玩法_arena_rank_modal']['recognition']['param']['box_index'] == 6
    assert nodes['玩法_arena_rank_reward']['recognition']['param']['box_index'] == 4


def test_dynamic_amounts_and_exact_single_row_identity_are_not_hardcoded():
    nodes = graph()
    for name in ('cooldown_amount', 'modal_row_amount', 'modal_total_amount', 'reward_amount'):
        expected = nodes['玩法_arena_rank_' + name]['recognition']['param']['expected'][0]
        assert '1515' not in expected and '1510' not in expected
    assert nodes['玩法_arena_rank_modal_rank']['recognition']['param']['expected'] == [
        r'^第[1-9]\d{0,5}名排名奖励[!！]$']
    assert nodes['玩法_arena_rank_modal_weekday']['recognition']['param']['expected'] == [
        r'^(?:今天|周[一二三四五六日天])$']
    assert set(nodes['玩法_arena_rank_modal']['recognition']['param']['all_of']) == {
        '玩法_arena_rank_' + part for part in ('modal_source', 'modal_title', 'modal_rank',
            'modal_weekday', 'modal_row_amount', 'modal_total_text', 'modal_total_amount')}


def test_claimable_and_cooldown_are_disjoint_complete_states():
    nodes = graph()
    claimable = set(nodes['玩法_arena_rank_claimable']['recognition']['param']['all_of'])
    cooldown = set(nodes['玩法_arena_rank_cooldown']['recognition']['param']['all_of'])
    assert claimable == {'玩法_arena_rank_page', '玩法_arena_rank_label', '玩法_arena_rank_claim_text'}
    assert cooldown == {'玩法_arena_rank_page', '玩法_arena_rank_label',
                        '玩法_arena_rank_cooldown_amount', '玩法_arena_rank_cooldown_timer'}
