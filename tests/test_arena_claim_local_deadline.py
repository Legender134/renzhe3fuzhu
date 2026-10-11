"""Real BridgeSession stop latch with synthetic claim clocks; no device input."""
from types import SimpleNamespace
import pytest
from ninja_daily import arena_daily
from ninja_daily.bridge_controller import BridgeSession
from ninja_daily.visual_flow import FlowStopped


def setup():
    clock = [0.]
    bridge = SimpleNamespace(isStopped=lambda: False, isReady=lambda: True,
                             isGameForeground=lambda: True)
    session = BridgeSession(bridge, deadline=100., clock=lambda: clock[0])
    session.viewport = object()
    flow = SimpleNamespace(session=session, now=session.clock)
    return clock, bridge, session, flow


@pytest.mark.parametrize('boundary', ['guard', 'reserve', 'capture'])
def test_local_window_keeps_total_deadline_and_does_not_latch_stop(boundary):
    clock, bridge, session, flow = setup()
    original_ready = session.ready
    commits = []

    def guard():
        clock[0] = 6.001
        return 'safe'

    def act(target, priority_guard, reserve):
        assert session.deadline == 100.
        if boundary == 'guard': priority_guard[0]()
        elif boundary == 'reserve':
            clock[0] = 6.001
            reserve()
        else:
            clock[0] = 6.001
            session.ready()
        pytest.fail('expired local window proceeded')

    flow.act = act
    with pytest.raises(FlowStopped, match='领取前重新取帧达到时限'):
        arena_daily._claim_action(flow, guard, lambda: commits.append(True))
    assert not commits and session.deadline == 100. and session.ready == original_ready
    assert not session._gesture_blocked.is_set() and not session.failure
    session.ready()  # Only the claim scope ended; not the total run budget.


@pytest.mark.parametrize('problem', ['deadline', 'cancel', 'permission', 'foreground', 'gesture_age'])
def test_original_session_checks_keep_priority_and_are_restored(problem):
    clock, bridge, session, flow = setup()
    original_ready = session.ready
    commits = []

    def act(target, priority_guard, reserve):
        clock[0] = 101. if problem == 'deadline' else 6.001
        if problem == 'cancel': bridge.isStopped = lambda: True
        if problem == 'permission': bridge.isReady = lambda: False
        if problem == 'foreground': bridge.isGameForeground = lambda: False
        session.ready(problem == 'gesture_age')

    flow.act = act
    message = {'deadline':'运行时间预算已到', 'cancel':'已停止', 'permission':'无障碍权限不可用',
               'foreground':'游戏不在前台', 'gesture_age':'截图已过期'}[problem]
    with pytest.raises(RuntimeError, match=message):
        arena_daily._claim_action(flow, lambda:'safe', lambda:commits.append(True))
    assert not commits and session.ready == original_ready and session.deadline == 100.
    assert session._gesture_blocked.is_set() is (problem == 'deadline')


def test_unexpected_action_failure_also_restores_ready():
    clock, bridge, session, flow = setup()
    original_ready = session.ready
    def fail(*args, **kwargs): raise OSError('capture error')
    flow.act = fail
    with pytest.raises(OSError, match='capture error'):
        arena_daily._claim_action(flow, lambda:'safe', lambda:pytest.fail('commit'))
    assert session.ready == original_ready and session.deadline == 100.
