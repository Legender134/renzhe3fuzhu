"""Recorded preparation pixels; fresh native proof and fake host dispatch only."""
import time
from types import SimpleNamespace

import pytest
from test_narrow_result_visuals import native, base_native, graph
from test_gameplay_visuals import frame, in_native_context
from test_arena_prep_dedup import PREP, RICE, TOP, BOTTOM

TOP_FILE = 'goal_arena_whole_r2_diagnostic-5.png'
BOTTOM_FILE = 'goal_arena_component_prep_bottom.png'
PLAN_FILE = 'goal_arena_component_entry_manual.png'
SELECTED_FILE = 'arena_plan_cancelled.png'


@pytest.mark.parametrize('target,filename,authorizers,swipe,box_leaf', [
    ('plan_cancel', PLAN_FILE, (), False, 'plan_cancel_text'),
    ('extra_clear', SELECTED_FILE, ('ordinary_rice',), False, 'extra_tick_top_1'),
    ('arena_scroll', TOP_FILE, (), (0, -240, 400), 'arena_scroll_box'),
    ('arena_scroll', 'sep26_r58_last-5.png', (), (0, -240, 400), 'arena_scroll_box'),
    ('arena_scroll', BOTTOM_FILE, (), (0, -240, 400), 'arena_scroll_box'),
    ('arena_scroll_up', BOTTOM_FILE, (), (0, 240, 400), 'arena_scroll_up_box'),
    ('arena_start', BOTTOM_FILE, (), False, 'arena_start_text'),
])
def test_native_whole_prep_hot_actions_keep_original_boxes_and_fresh_reserve(
        native, tmp_path, target, filename, authorizers, swipe, box_leaf):
    from ninja_daily.callbacks import GuardedContext
    from ninja_daily.duel_modes import GameplayFlow
    from ninja_daily.budget import BudgetLedger
    from ninja_daily.journal import Journal
    image = frame(filename)
    def check(reco):
        expected = list(reco('玩法_' + box_leaf, image).box)
        detail = reco('玩法_' + target, image)
        assert detail.hit and list(detail.box) == expected
        journal = Journal(tmp_path / 'journal')
        active = journal.start_run({'tasks': ['arena'], 'budgets': {'rice': 1}, 'daily_budgets': {'rice': 1}})
        events, ages, captured = [], [], []
        def reserve(task, resource, amount):
            journal.reserve(active['run_id'], task, resource, amount, {'rice': 1}); events.append('reserve')
        ledger = BudgetLedger({'rice': 1}, reserve_callback=reserve)
        def capture(): captured.append(1); return image
        session = SimpleNamespace(capture=capture, ready=lambda *a: None,
                                  deadline=time.monotonic() + 15, block_gestures=lambda reason: None)
        def dispatch(*args):
            events.append(tuple(args)); ages.append(time.monotonic() - flow.captured_at); return True
        session.click = session.swipe = dispatch
        context = GuardedContext(SimpleNamespace(run_recognition=reco), session)
        flow = GameplayFlow(session, context.run_recognition, ledger=ledger, journal=journal, pause=lambda: None)
        original, deadline = flow.recognize, session.deadline
        callback = (lambda: ledger.reserve('arena', 'rice', 1)) if target == 'arena_start' else None
        assert flow._arena_menu_call(lambda: flow._arena_action(target, authorizers, swipe=swipe, reserve=callback))
        x, y, w, h = expected; x += w // 2; y += h // 2
        coords = (x, y, x + swipe[0], y + swipe[1], swipe[2]) if swipe else (x, y)
        assert events == (['reserve', coords] if callback else [coords])
        assert len(captured) == 1 and max(ages) <= 1.7
        assert len(ledger.snapshot()['actions']) == (1 if callback else 0)
        assert len(journal.daily_snapshot(active['day'])['reserved']) == 4
        assert journal.daily_snapshot(active['day'])['reserved']['rice'] == (1 if callback else 0)
        assert not journal.data['receipts'] and flow.starts == flow.completed == 0
        assert flow.recognize is original and not flow.cache and not flow.details and session.deadline == deadline
        print('actual-prep-fake-dispatch', target, filename, dict(events=events, ages=ages), flush=True)
    in_native_context(native, image, check)


@pytest.mark.parametrize('filename,target,leaves', [
    (TOP_FILE, 'arena_scroll', (*PREP, *TOP)),
    (BOTTOM_FILE, 'arena_scroll', (*PREP, *BOTTOM)),
    (BOTTOM_FILE, 'arena_start', (*PREP, *RICE, *BOTTOM)),
    (PLAN_FILE, 'plan_cancel', ('plan_title', 'plan_question', 'plan_cancel_text')),
])
def test_native_every_required_source_and_row_field_is_still_necessary(native, graph, filename, target, leaves):
    image = frame(filename)
    def check(reco):
        assert reco('玩法_' + target, image).hit
        for leaf in leaves:
            masked = image.copy()
            x, y, w, h = graph['玩法_' + leaf]['recognition']['param']['roi']
            # Color proofs must be contradicted even where zero is an allowed nori pixel.
            masked[y:y+h, x:x+w] = 255 if leaf == 'rice_nori' else 0
            assert not reco('玩法_' + leaf, masked).hit, leaf
            assert not reco('玩法_' + target, masked).hit, (filename, target, leaf)
        print('prep-missing-leaf-rejections', target, filename, len(leaves), flush=True)
    in_native_context(native, image, check)


@pytest.mark.parametrize('filename', [TOP_FILE, SELECTED_FILE, 'arena_rice_picker.png', 'duel_hall.png'])
def test_native_incomplete_bottom_or_foreign_page_never_authorizes_start(native, filename):
    image = frame(filename)
    def check(reco): assert not reco('玩法_arena_start', image).hit
    in_native_context(native, image, check)


@pytest.mark.parametrize('filename,guard', [
    ('expanded_arena_fix9_paused.png', 'pause_dialog'),
    ('expanded_fix10_arena_exit_dialog.png', 'unknown_dialog'),
])
def test_native_actual_guard_stops_prep_before_reserve_or_swipe(native, filename, guard):
    # Invitation tabs are collapsed by the current menu flow; that bounded
    # single-action path is covered in test_arena_invitation_native.py.
    from ninja_daily.duel_modes import GameplayFlow
    from ninja_daily.visual_flow import FlowStopped
    image = frame(filename)
    def check(reco):
        assert reco('玩法_pve_navigation_' + guard, image).hit
        events = []
        session = SimpleNamespace(capture=lambda: image, ready=lambda *a: None,
                                  click=lambda *a: events.append(a), swipe=lambda *a: events.append(a))
        flow = GameplayFlow(session, reco, pause=lambda: None)
        with pytest.raises(FlowStopped):
            flow._arena_menu_call(lambda: flow._arena_action('arena_scroll', reserve=lambda: events.append('reserve')))
        assert events == []
    in_native_context(native, image, check)
