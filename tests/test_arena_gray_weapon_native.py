"""Native replay for gray-control arena weapon authorization; input is fake."""
import time
from types import SimpleNamespace

import pytest

from test_narrow_result_visuals import native, base_native, graph
from test_gameplay_visuals import frame, in_native_context
from test_arena_weapon_readiness import PARTS, part_roi


WHITE = 'goal_capped_arena_first_observe.png'
GRAY_LEFT = 'goal_arena_controlled_probe_r1_45_before.png'
SURFACE_PARTS = (
    'arena_pause_left', 'arena_pause_right', 'arena_live_pause_left_edge',
    'arena_live_pause_right_edge', 'arena_live_pause_gap', 'arena_live_score')


def test_native_gray_surface_and_left_ring_authorize_one_scoped_weapon(native, graph):
    from ninja_daily.callbacks import GuardedContext
    from ninja_daily.combat import BattleFlow
    from ninja_daily.visual_flow import GuardedVisualFlow

    white = frame(WHITE)
    gray = frame(GRAY_LEFT)
    # Keep the actual surface and ready left ring, while isolating this B
    # branch from the separately introduced complete gray-movement HUD.
    gray[550:675, 110:285] = 0

    def check(reco):
        surface = [reco('玩法_' + name, gray).hit for name in SURFACE_PARTS]
        ring = [reco('玩法_arena_weapon_left_ring_' + name, gray).hit for name in PARTS]
        left = reco('玩法_arena_weapon_left_surface_ready', gray)
        right = reco('玩法_arena_weapon_right_surface_ready', gray)
        assert all(surface) and all(ring)
        assert not reco('玩法_arena_live_hud', gray).hit
        assert left.hit and list(left.box) == [345, 592, 45, 45]
        assert not right.hit

        calls = []
        scene = ['white']
        images = dict(white=white, gray=gray)

        class Finished(RuntimeError):
            pass

        def capture():
            if scene[0] == 'done':
                raise Finished()
            return images[scene[0]]

        def click(x, y):
            calls.append((scene[0], x, y))
            if scene[0] == 'white' and (x, y) == (1095, 619):
                scene[0] = 'gray'
            elif scene[0] == 'gray' and (x, y) == (367, 614):
                scene[0] = 'done'
            else:
                raise AssertionError(('unexpected dispatch', scene[0], x, y))
            return True

        session = SimpleNamespace(deadline=time.monotonic() + 15, ready=lambda *a: None,
            capture=capture, click=click, swipe=lambda *a: pytest.fail('gray weapon cannot swipe'),
            block_gestures=lambda reason: None)
        guarded = GuardedContext(SimpleNamespace(run_recognition=reco), session)
        flow_reads = []

        def observed(name, value):
            flow_reads.append(name)
            return guarded.run_recognition(name, value)

        flow = GuardedVisualFlow(session, observed, pause=lambda: None)
        original = flow.recognize
        with pytest.raises(Finished):
            BattleFlow(flow).run('arena', seconds=15)
        assert calls == [('white', 1095, 619), ('gray', 367, 614)]
        assert flow_reads.count('玩法_arena_weapon_left_surface_ready') == 1
        attempts = next(row['attempts'] for row in flow.evidence
                        if row.get('kind') == 'basic_attempts')
        assert attempts == {'jump': 1, 'weapon_left': 1}
        assert flow.recognize is original and flow.frame_consumed and not flow.battle_active

        # Every image-dependent surface leaf and every selected-slot ring leaf
        # remains part of the final combined authorization.
        for name in SURFACE_PARTS:
            image = gray.copy()
            x, y, w, h = graph['玩法_' + name]['recognition']['param']['roi']
            image[y:y + h, x:x + w] = (255 if name in ('arena_pause_left', 'arena_pause_right') else 0)
            assert not reco('玩法_arena_weapon_left_surface_ready', image).hit, name
        for name in PARTS:
            image = gray.copy()
            x, y, w, h = part_roi(graph, 'left', name)
            image[y:y + h, x:x + w] = 255 if name.startswith(('inner', 'outside')) else 0
            assert not reco('玩法_arena_weapon_left_surface_ready', image).hit, name

        for file in ('expanded_arena_fix9_paused.png', 'goal_arena_first_settlement.png',
                     'goal_arena_first_final_stable.png', 'expanded_fix10_arena_exit_dialog.png'):
            assert not reco('玩法_arena_weapon_left_surface_ready', frame(file)).hit, file

        print('arena-gray-weapon-native', dict(surface=surface, ring=ring,
            left=left.hit, right=right.hit, calls=calls), flush=True)

    in_native_context(native, gray, check)
