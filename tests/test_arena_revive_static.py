"""Only the complete static revival identity can authorize bounded waiting."""
import pytest
from test_arena_revive_countdown import graph
from test_arena_low_result import setup
from ninja_daily.combat import BattleFlow
from ninja_daily.visual_flow import FlowStopped

PARTS = ('green', 'title', 'button', 'skip')
CURRENT = 'goal_arena_whole_r7_diagnostic-5.png'


def test_readonly_revive_identity_requires_four_static_fields_not_an_unused_digit(graph):
    node = graph['玩法_arena_revive_wait']
    assert node['recognition'] == {'type': 'And', 'param': {
        'all_of': ['玩法_arena_revive_' + part for part in PARTS], 'box_index': 0}}
    assert node['action'] == {'type': 'DoNothing'} and node['next'] == node['on_error'] == []
    assert graph['玩法_arena_revive_countdown']['recognition']['param'] == {
        'roi': [595, 95, 95, 90], 'expected': ['^[0-9]$'], 'threshold': .8, 'only_rec': True}


@pytest.mark.parametrize('guard', ['death', 'revive'])
def test_readonly_static_identity_never_waives_default_action_guard(guard):
    session, flow, receipts = setup()
    session.scenes['revive_wait'] = {'arena_revive_wait', guard}
    flow.capture()
    with pytest.raises(FlowStopped, match='死亡或接力'):
        BattleFlow(flow).arena_result_safe()
    assert not session.calls and not receipts
