"""Actual no-arrow tier16 UI; masks and rendered progress are explicit synthetic data."""
import json

import pytest

from ninja_daily import arena_daily
from ninja_daily.visual_flow import FlowStopped, GuardedVisualFlow
from test_arena_daily_native import base_native, graph, native
from test_gameplay_visuals import frame, in_native_context


def flow_for(reco, image, journal=None):
    class Session:
        def ready(self, *args): pass
        def capture(self): return image
        def click(self, *args): pytest.fail('tier identity replay is read-only')
    return GuardedVisualFlow(Session(), reco, journal=journal, pause=lambda: None)


@pytest.mark.parametrize('name', ['goal_arena_r9_recover_diagnostic.png', 'goal_arena_r9_recover_progress1.png'])
def test_native_actual_tier16_has_two_complete_observations_without_arrow(native, tmp_path, name):
    from ninja_daily.journal import Journal
    image = frame(name)

    def operation(reco):
        journal = Journal(tmp_path / 'journal')
        journal.start_run({'tasks': ['arena']})
        flow = flow_for(reco, image, journal)
        result = arena_daily.read(flow)
        assert [(row['current'], row['target'], row['state']) for row in result['objectives']] == [
            (4000, 4000, 'terminal'), (8, 16, 'in_progress'), (6, 6, 'terminal')]
        assert flow.details['arena_daily_weapon_active'].hit is False
        assert flow.details['arena_daily_weapon_tier16_active'].hit is True
        assert not result['claimable_ids'] and not result['all_terminal']
        assert len(result['diagnostics']) == 2 and not journal.data['receipts']
        print('actual-tier16', json.dumps(dict(name=name, result=result), ensure_ascii=False))

    in_native_context(native, image, operation)


@pytest.mark.parametrize('node', ['weapon_tier16_icon', 'weapon_tier16_amount', 'weapon_tier16_bright',
                                 'weapon_title', 'weapon_goal', 'weapon_value'])
def test_native_missing_positive_identity_or_row_field_cannot_prove_active(native, graph, node):
    image = frame('goal_arena_r9_recover_diagnostic.png')
    x, y, w, h = graph['玩法_arena_daily_' + node]['recognition']['param']['roi']
    image[y:y+h, x:x+w] = 0  # Explicit synthetic mask, not an observed device state.

    def operation(reco):
        flow = flow_for(reco, image)
        flow.capture()
        with pytest.raises(FlowStopped): arena_daily._rows(flow)
        assert not flow.evidence

    in_native_context(native, image, operation)


@pytest.mark.parametrize('name', ['goal_arena_r7_claim_diagnostic-3.png', 'goal_arena_r8_claim_current.png'])
def test_native_old375_row_or_dark_reward_cannot_use_new_active_identity(native, name):
    image = frame(name)

    def operation(reco):
        assert reco('玩法_arena_daily_weapon_tier16_active', image).hit is False
        if name == 'goal_arena_r8_claim_current.png':
            assert reco('玩法_arena_daily_weapon_tier16_bright', image).hit is False

    in_native_context(native, image, operation)


@pytest.mark.parametrize('target,value,terminal,want', [(16, '16/16', False, 'tier_claimable'),
    (16, '16/16', True, 'terminal'), (32, '8/32', False, None)])
def test_native_synthetic_counts_keep_exact_target_and_terminal_contract(native, target, value, terminal, want):
    from PIL import Image, ImageDraw, ImageFont
    import numpy as np
    image = frame('goal_arena_r9_recover_diagnostic.png')
    canvas = Image.fromarray(image[:, :, ::-1])
    draw = ImageDraw.Draw(canvas)
    draw.rectangle((962, 329, 1084, 353), fill=(0, 0, 0))
    draw.text((993, 329), value, font=ImageFont.truetype('C:/Windows/Fonts/arialbd.ttf', 18), fill=(255, 255, 255))
    if target == 32:
        draw.rectangle((902, 304, 1091, 329), fill=(187, 215, 235))
        draw.text((903, 302), '释放32次武器技能', font=ImageFont.truetype('C:/Windows/Fonts/msyh.ttc', 19), fill=(30, 40, 45))
    image = np.asarray(canvas)[:, :, ::-1].copy()
    if terminal:
        image[295:354, 1133:1250] = image[203:262, 1133:1250].copy()  # Synthetic existing completed stamp.

    def operation(reco):
        flow = flow_for(reco, image)
        flow.capture()
        assert arena_daily._text(flow, 'weapon_value') == value
        assert arena_daily._text(flow, 'weapon_goal') == '释放%d次武器技能' % target
        if want is None:
            with pytest.raises(FlowStopped): arena_daily._rows(flow)
        else:
            assert arena_daily._rows(flow)[1]['state'] == want
        print('synthetic-tier16-contract', json.dumps(dict(target=target, value=value, terminal=terminal, want=want)))

    in_native_context(native, image, operation)
