"""Actual October monster reward; replay only, never a device gesture."""
import pytest
from ninja_daily import arena_daily
from ninja_daily.visual_flow import GuardedVisualFlow, FlowStopped
from test_arena_daily_native import native, base_native, graph
from test_gameplay_visuals import frame, in_native_context


@pytest.mark.parametrize('masked', [None, 'reward_single_name', 'reward_single_quantity', 'reward_source', 'confirm'])
def test_actual_single_coin_reward_requires_every_field(native, graph, masked):
    image = frame('oct03_r147_claim_stopped.png').copy()
    if masked:
        name = 'arena_shop' if masked == 'reward_source' else masked
        x, y, w, h = graph['玩法_arena_daily_' + name]['recognition']['param']['roi']
        image[y:y+h, x:x+w] = 0

    def run(recognize):
        class Session:
            def ready(self, *args): pass
            def capture(self): return image
            def click(self, *args): pytest.fail('read-only reward recognition cannot click')
        flow = GuardedVisualFlow(Session(), recognize, now=lambda: 0.)
        flow.capture()
        if masked:
            with pytest.raises((FlowStopped, RuntimeError)):
                arena_daily._reward(flow)
        else:
            assert arena_daily._reward(flow) == [{'name': '忍币', 'quantity': 8500}]
    in_native_context(native, image, run)
