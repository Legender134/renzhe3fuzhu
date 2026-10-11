"""Mandatory actual coins4000 pixels and real stop latch; fake clock, zero input."""
from types import SimpleNamespace
import pytest
from ninja_daily import arena_daily
from ninja_daily.bridge_controller import BridgeSession
from ninja_daily.callbacks import GuardedContext
from ninja_daily.journal import Journal
from ninja_daily.visual_flow import GuardedVisualFlow, FlowStopped
from test_arena_coins4000_full_native import image, POSITIVE, native, base_native, graph
from test_gameplay_visuals import in_native_context


@pytest.mark.parametrize('name', POSITIVE)
@pytest.mark.parametrize('total_expired', [False, True])
def test_actual_complete_rows_local_timeout_never_becomes_total_stop(native, tmp_path, name, total_expired):
    im = image(name)
    def operation(reco):
        journal = Journal(tmp_path/'journal')
        journal.start_run({'tasks':['arena']})
        state = SimpleNamespace(clock=0., captures=0, calls=[])
        bridge = SimpleNamespace(isStopped=lambda:False, isReady=lambda:True,
                                 isGameForeground=lambda:True)
        session = BridgeSession(bridge, deadline=5. if total_expired else 100.,
                                clock=lambda:state.clock)
        session.viewport = object()
        original_ready = session.ready
        def capture():
            session.ready()
            state.captures += 1
            session.frame_at = state.clock
            return im
        def measured(node, picture):
            result = reco(node, picture)
            if state.captures == 3 and node == '玩法_arena_daily_boss_tier6_active':
                assert result.hit is True
                state.clock = 6.001  # Delay after all exact current rows were observed.
            return result
        session.capture = capture
        session.click = lambda *a:pytest.fail('no dispatch authorized')
        context = GuardedContext(SimpleNamespace(run_recognition=measured), session)
        flow = GuardedVisualFlow(session, context.run_recognition, journal=journal,
                                now=session.clock, pause=lambda:None)
        error = RuntimeError if total_expired else FlowStopped
        message = '运行时间预算已到' if total_expired else '领取前重新取帧达到时限'
        with pytest.raises(error, match=message): arena_daily.claim(flow)
        assert state.captures == 3 and not journal.data['receipts']
        assert not (journal.root/arena_daily.PENDING_FILE).exists()
        assert session.ready == original_ready
        assert session.deadline == (5. if total_expired else 100.)
        assert session._gesture_blocked.is_set() is total_expired
        if not total_expired: session.ready()
    in_native_context(native, im, operation)
