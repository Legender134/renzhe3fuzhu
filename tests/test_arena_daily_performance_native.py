"""Actual Arena field replay; masked fields are explicit synthetic negatives."""
import json
import time

import pytest

from test_arena_daily_native import base_native, graph, native
from test_gameplay_visuals import frame, in_native_context


SINGLE_LINE_FIELDS = ('arena_shop', 'coins_title', 'weapon_title', 'coins_goal',
                      'weapon_goal', 'boss_goal', 'weapon_value')
ACTUAL_FILES = ('goal_arena_component_daily_before.png',
                'goal_arena_component_daily_after.png',
                'goal_arena_whole_r1_home_diagnostic.png',
                'goal_arena_whole_r1_home_diagnostic-2.png')


def test_native_single_line_fields_preserve_all_actual_observations(native):
    images = [frame(name) for name in ACTUAL_FILES]

    def operation(reco):
        failures = []
        for name, image in zip(ACTUAL_FILES, images):
            for node in SINGLE_LINE_FIELDS:
                started = time.monotonic()
                result = reco('玩法_arena_daily_' + node, image)
                print(json.dumps({'origin': 'actual', 'frame': name, 'node': node,
                    'hit': result.hit, 'milliseconds': (time.monotonic() - started) * 1000,
                    'raw': result.raw_detail}, ensure_ascii=False))
                if result.hit is not True:
                    failures.append((name, node))
        assert not failures, failures

    in_native_context(native, images[0], operation)


@pytest.mark.parametrize('node', SINGLE_LINE_FIELDS)
def test_native_masked_single_line_field_never_becomes_complete_rows(native, graph, node):
    from ninja_daily import arena_daily
    from ninja_daily.visual_flow import FlowStopped, GuardedVisualFlow
    from types import SimpleNamespace
    image = frame('goal_arena_component_daily_before.png').copy()
    x, y, w, h = graph['玩法_arena_daily_' + node]['recognition']['param']['roi']
    image[y:y+h, x:x+w] = 0  # Explicitly synthetic missing-field negative.

    def operation(reco):
        class Session:
            def ready(self, *args): pass
            def capture(self): return image
            def click(self, *args): pytest.fail('missing field cannot click')
        session = Session()
        flow = GuardedVisualFlow(session, reco, pause=lambda: None)
        flow.capture()
        with pytest.raises(FlowStopped):
            arena_daily._rows(flow)

    in_native_context(native, image, operation)


def test_native_run85_actual_second_frame_remains_a_complete_readonly_snapshot(native, tmp_path):
    from ninja_daily import arena_daily
    from ninja_daily.journal import Journal
    from ninja_daily.visual_flow import GuardedVisualFlow
    image = frame('goal_arena_whole_r1_home_diagnostic-2.png')

    def operation(reco):
        journal = Journal(tmp_path / 'journal')
        journal.start_run({'tasks': ['arena']})
        class Session:
            def ready(self, *args): pass
            def capture(self): return image
            def click(self, *args): pytest.fail('snapshot is read-only')
        flow = GuardedVisualFlow(Session(), reco, journal=journal, pause=lambda: None)
        result = arena_daily.read(flow)
        assert [(row['current'], row['target'], row['state']) for row in result['objectives']] == [
            (4000, 4000, 'terminal'), (3, 8, 'in_progress'), (6, 6, 'terminal')]
        assert len(result['diagnostics']) == 2 and not journal.data['receipts']
        print('actual-run85-second-frame-readonly', json.dumps(result, ensure_ascii=False))

    in_native_context(native, image, operation)
