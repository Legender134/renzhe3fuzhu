"""Recorded x550/11000 tiers and explicit masked negatives; never device success."""
import pytest

from ninja_daily import arena_daily
from ninja_daily.visual_flow import FlowStopped
from test_arena_daily_native import base_native, graph, native
from test_arena_weapon_tier16_native import flow_for
from test_gameplay_visuals import frame, in_native_context


@pytest.mark.parametrize('name', ['sep26_r82d_last.png', 'sep26_dnd_arena.png'])
def test_actual_later_tiers_read_completely(native, tmp_path, name):
    from ninja_daily.journal import Journal
    image = frame(name)

    def operation(reco):
        journal = Journal(tmp_path / 'journal')
        journal.start_run({'tasks': ['arena']})
        flow = flow_for(reco, image, journal)
        result = arena_daily.read(flow)
        assert [(r['id'], r['current'], r['target'], r['state']) for r in result['objectives']] == [
            ('coins', 4500, 4500, 'terminal'), ('weapon', 10, 16, 'in_progress'),
            ('monsters', 923, 1500, 'in_progress')]
        assert not result['claimable_ids'] and not result['all_terminal']
        assert len(result['diagnostics']) == 2 and not journal.data['receipts']
        assert flow.details['arena_daily_weapon_active'].hit is False
        assert flow.details['arena_daily_monsters_active'].hit is False

    in_native_context(native, image, operation)


@pytest.mark.parametrize('node', [
    'weapon_tier16_icon', 'weapon_tier16_amount', 'weapon_tier16_bright',
    'monsters_tier1500_icon', 'monsters_tier1500_amount', 'monsters_tier1500_bright',
    'monsters_title', 'monsters_goal', 'monsters_value'])
def test_missing_later_tier_proof_rejects_read(native, graph, node):
    image = frame('sep26_r82d_last.png')
    x, y, w, h = graph['玩法_arena_daily_' + node]['recognition']['param']['roi']
    image[y:y+h, x:x+w] = 0  # Synthetic mask, never an actual game observation.

    def operation(reco):
        flow = flow_for(reco, image)
        flow.capture()
        with pytest.raises(FlowStopped):
            arena_daily._rows(flow)
        assert not flow.evidence

    in_native_context(native, image, operation)


@pytest.mark.parametrize('name', ['sep26_r76_last.png', 'goal_arena_r9_recover_diagnostic.png'])
def test_other_reward_tiers_never_match_monsters1500(native, name):
    image = frame(name)
    in_native_context(native, image,
        lambda reco: assert_false(reco('玩法_arena_daily_monsters_tier1500_active', image).hit))


def assert_false(value):
    assert value is False
