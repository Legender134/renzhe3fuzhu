"""Actual half-filled progress replay; masks are synthetic, never game receipts."""
import json
import pytest

from test_arena_daily_native import native, base_native, graph
from test_gameplay_visuals import frame, in_native_context


ACTUALS = (
    ('goal_arena_component_daily_before.png', 1000, 1000, 'tier_claimable', 2, 2, 2, 'tier_claimable'),
    ('goal_arena_component_daily_after.png', 4000, 4000, 'terminal', 2, 6, 6, 'terminal'),
    ('goal_arena_whole_r1_home_diagnostic-2.png', 4000, 4000, 'terminal', 3, 6, 6, 'terminal'),
    ('goal_arena_whole_r5_diagnostic.png', 4000, 4000, 'terminal', 4, 6, 6, 'terminal'),
    ('goal_arena_r5_bounded_manual_lobby_settled.png', 4000, 4000, 'terminal', 6, 6, 6, 'terminal'),
)


@pytest.mark.parametrize('case', ACTUALS, ids=['actual-before-2', 'actual-after-2', 'actual-3', 'actual-4', 'actual-6'])
def test_native_actual_progress_remains_complete_three_row_readonly(native, tmp_path, case):
    from ninja_daily import arena_daily
    from ninja_daily.journal import Journal
    from ninja_daily.visual_flow import GuardedVisualFlow
    file, cc, ct, cs, weapon, bc, bt, bs = case
    image = frame(file)
    def operation(reco):
        journal = Journal(tmp_path / 'journal')
        journal.start_run({'tasks': ['arena']})
        class Session:
            def ready(self, *args): pass
            def capture(self): return image
            def click(self, *args): pytest.fail('progress observation cannot click')
        flow = GuardedVisualFlow(Session(), reco, journal=journal, pause=lambda: None)
        result = arena_daily.read(flow)
        assert [(r['current'], r['target'], r['state']) for r in result['objectives']] == [
            (cc, ct, cs), (weapon, 8, 'in_progress'), (bc, bt, bs)]
        assert len(result['diagnostics']) == 2 and not journal.data['receipts']
        print(json.dumps(dict(origin='actual', file=file, snapshot=result), ensure_ascii=False), flush=True)
    in_native_context(native, image, operation)


@pytest.mark.parametrize('name,roi', [
    ('numerator', [1000, 329, 15, 25]), ('slash', [1013, 329, 9, 25]),
    ('denominator', [1021, 329, 14, 25]), ('whole_fraction', [962, 329, 123, 25]),
])
def test_native_missing_fraction_glyph_cannot_complete_rows(native, name, roi):
    from ninja_daily import arena_daily
    from ninja_daily.visual_flow import FlowStopped, GuardedVisualFlow
    image = frame('goal_arena_whole_r5_diagnostic.png')
    x, y, w, h = roi
    image[y:y+h, x:x+w] = 0  # Explicit synthetic mask, not a second device frame.
    def operation(reco):
        class Session:
            def ready(self, *args): pass
            def capture(self): return image
            def click(self, *args): pytest.fail('missing fraction cannot click')
        flow = GuardedVisualFlow(Session(), reco, pause=lambda: None)
        flow.capture()
        with pytest.raises(FlowStopped):
            arena_daily._rows(flow)
        print('synthetic-missing-progress', name, flush=True)
    in_native_context(native, image, operation)


@pytest.mark.parametrize('value,terminal,want', [
    ('8/8', False, 'tier_claimable'), ('8/8', True, 'terminal'),
    ('4/9', False, None), ('9/8', False, None),
])
def test_native_synthetic_fraction_obeys_goal_and_explicit_terminal_stamp(native, value, terminal, want):
    """Rendered text and a copied stamp are calibration, not achieved progress."""
    from PIL import Image, ImageDraw, ImageFont
    import numpy as np
    from ninja_daily import arena_daily
    from ninja_daily.visual_flow import FlowStopped, GuardedVisualFlow
    image = frame('goal_arena_whole_r5_diagnostic.png')
    canvas = Image.fromarray(image[:, :, ::-1])
    draw = ImageDraw.Draw(canvas)
    draw.rectangle((962, 329, 1084, 353), fill=(0, 0, 0))
    font = ImageFont.truetype('C:/Windows/Fonts/arialbd.ttf', 18)
    draw.text((1002, 329), value, font=font, fill=(255, 255, 255))
    image = np.asarray(canvas)[:, :, ::-1].copy()
    if terminal:
        image[272:308, 1103:1141] = 0
        image[295:354, 1133:1250] = image[203:262, 1133:1250].copy()
    def operation(reco):
        class Session:
            def ready(self, *args): pass
            def capture(self): return image
            def click(self, *args): pytest.fail('synthetic progress cannot click')
        flow = GuardedVisualFlow(Session(), reco, pause=lambda: None)
        flow.capture()
        observed = reco('玩法_arena_daily_weapon_value', image)
        print(json.dumps(dict(origin='synthetic-calibration', fraction=value, terminal=terminal,
            raw=observed.raw_detail), ensure_ascii=False), flush=True)
        # Wrong denominators must reach the semantic check, not pass this
        # negative merely because the synthetic glyph was unreadable.
        assert arena_daily._text(flow, 'weapon_value') == value
        if want is None:
            with pytest.raises(FlowStopped):
                arena_daily._rows(flow)
        else:
            rows = arena_daily._rows(flow)
            assert rows[1]['current'] == rows[1]['target'] == 8 and rows[1]['state'] == want
            assert rows[0]['state'] == rows[2]['state'] == 'terminal'
    in_native_context(native, image, operation)


def test_native_synthetic_purchase_overlay_stops_before_fraction_fallback(native):
    from PIL import Image, ImageDraw, ImageFont
    import numpy as np
    from ninja_daily import arena_daily
    from ninja_daily.visual_flow import FlowStopped, GuardedVisualFlow
    canvas = Image.fromarray(frame('goal_arena_whole_r5_diagnostic.png')[:, :, ::-1])
    draw = ImageDraw.Draw(canvas)
    draw.rectangle((420, 320, 660, 390), fill=(230, 225, 200))
    draw.text((450, 332), '确认购买', font=ImageFont.truetype('C:/Windows/Fonts/msyh.ttc', 28),
              fill=(20, 20, 20))  # Explicit synthetic stop-label overlay.
    image = np.asarray(canvas)[:, :, ::-1].copy()
    def operation(reco):
        guard = reco('玩法_pve_navigation_unknown_dialog', image)
        assert guard.hit is True
        assert reco('玩法_arena_daily_weapon_value_whole', image).hit is True
        seen = []
        def recognize(name, pixels):
            seen.append(name)
            return reco(name, pixels)
        class Session:
            def ready(self, *args): pass
            def capture(self): return image
            def click(self, *args): pytest.fail('purchase overlay cannot click')
        flow = GuardedVisualFlow(Session(), recognize, pause=lambda: None)
        flow.capture()
        with pytest.raises(FlowStopped):
            arena_daily._rows(flow)
        assert not any('weapon_value' in name for name in seen)
        print(json.dumps(dict(origin='synthetic-purchase-overlay', guard=guard.raw_detail,
                              flow_nodes=seen), ensure_ascii=False), flush=True)
    in_native_context(native, image, operation)
