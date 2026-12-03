"""Real BridgeSession tests verifying local step timeouts never trip total-budget latch."""
from types import SimpleNamespace
import numpy as np
import pytest
from ninja_daily.bridge_controller import BridgeSession
from ninja_daily.duel_modes import GameplayFlow
from ninja_daily.invite_settings import InvitationUI
from ninja_daily.three_v_three_daily_rewards import confirm_participation_reward
from ninja_daily.viewport import Viewport
from ninja_daily.visual_flow import FlowStopped, LocalStepTimeout, local_deadline


def make_real_session(total_deadline=100.0):
    clock = [0.0]
    taps = []
    bridge = SimpleNamespace(
        isStopped=lambda: False,
        isReady=lambda: True,
        isGameForeground=lambda: True,
        tap=lambda x, y: (taps.append((x, y)), True)[1],
        swipe=lambda *a: True,
    )
    session = BridgeSession(bridge, deadline=total_deadline, clock=lambda: clock[0])
    session.viewport = Viewport.resolve(1280, 720)
    session.frame_at = 0.0
    frame = np.ones((720, 1280, 3), dtype=np.uint8)
    session.capture = lambda diagnostic=False: (session.ready() if not diagnostic else None) or frame
    return clock, bridge, session, taps, frame


def test_local_deadline_timeout_does_not_latch_bridge_session_and_allows_recovery_click():
    clock, bridge, session, taps, _ = make_real_session(total_deadline=100.0)
    flow = GameplayFlow(session, lambda name, img: SimpleNamespace(hit=False, box=None),
                        pause=lambda: None, now=session.clock)
    with pytest.raises(LocalStepTimeout, match='局部测试超时'):
        with local_deadline(flow, 5.0, '局部测试超时'):
            clock[0] = 5.5
            session.frame_at = clock[0]
            session.ready(True)
    assert session.deadline == 100.0
    assert not session._gesture_blocked.is_set()
    assert not session.failure
    # Recovery gestures (e.g. SafeHomeStop / 3v3 leave team) remain usable!
    session.frame_at = clock[0]
    assert session.click(640, 360) is True
    assert taps == [(640, 360)]


def test_local_deadline_inside_bridge_click_never_dispatches_or_poisons_session():
    clock, bridge, session, taps, _ = make_real_session(total_deadline=100.0)
    flow = GameplayFlow(session, lambda name, img: SimpleNamespace(hit=False, box=None),
                        pause=lambda: None, now=session.clock)
    with pytest.raises(LocalStepTimeout):
        with local_deadline(flow, 5.0, '点击前局部超时'):
            clock[0] = 5.1
            session.frame_at = clock[0]
            session.click(100, 100)
    assert taps == []
    assert not session._gesture_blocked.is_set()
    assert not session.failure
    session.ready(True)


def test_total_deadline_still_wins_and_latches_bridge_session_inside_local_deadline():
    clock, bridge, session, taps, _ = make_real_session(total_deadline=10.0)
    flow = GameplayFlow(session, lambda name, img: SimpleNamespace(hit=False, box=None),
                        pause=lambda: None, now=session.clock)
    with pytest.raises(RuntimeError, match='运行时间预算已到'):
        with local_deadline(flow, 10.0, '局部超时不应掩盖总预算'):
            clock[0] = 10.5
            session.ready()
    assert session._gesture_blocked.is_set()
    assert session.deadline == 10.0
    assert session.click(640, 360) is False
    assert taps == []


def test_invite_close_local_timeout_leaves_session_usable_for_cleanup():
    clock, bridge, session, taps, _ = make_real_session(total_deadline=100.0)
    def reco(name, img):
        if name in ('玩法_dnd_close', '玩法_pve_navigation_friend_overlay', '玩法_arena_menu_dialog_guard'):
            clock[0] += 7.0
            return SimpleNamespace(hit=False, box=None)
        return SimpleNamespace(hit=False, box=None)
    flow = GameplayFlow(session, reco, pause=lambda: None, now=session.clock)
    ui = InvitationUI(flow)
    ui.opened = True
    with pytest.raises(FlowStopped):
        ui.close()
    assert session.deadline == 100.0
    assert not session._gesture_blocked.is_set()
    assert not session.failure
    session.frame_at = clock[0]
    assert session.click(300, 300) is True
    assert taps == [(300, 300)]


def test_3v3_participation_reward_local_timeout_does_not_latch_session():
    clock, bridge, session, taps, _ = make_real_session(total_deadline=100.0)
    def reco(name, img):
        clock[0] += 16.0
        return SimpleNamespace(hit=name == '玩法_3v3_daily_participation_reward', box=(10, 10, 20, 20))
    journal = SimpleNamespace(record_receipt=lambda *a: {'path': 'receipts/3v3.png'})
    flow = GameplayFlow(session, reco, journal=journal, pause=lambda: None, now=session.clock)
    with pytest.raises(FlowStopped):
        confirm_participation_reward(flow)
    assert session.deadline == 100.0
    assert not session._gesture_blocked.is_set()
    assert not session.failure
    session.ready()


def test_real_bridge_capture_crossing_claim_local_deadline_does_not_poison_session():
    import cv2
    from ninja_daily import arena_daily
    clock = [5.8]
    released = []
    ok, encoded = cv2.imencode('.bmp', np.full((720, 1280, 3), 32, dtype=np.uint8))
    assert ok
    payload = encoded.tobytes()

    def capture_raw():
        clock[0] += 0.4  # starts before 6.0s local deadline, returns at 6.2s!
        return payload

    bridge = SimpleNamespace(
        isStopped=lambda: False,
        isReady=lambda: True,
        isGameForeground=lambda: True,
        capture=capture_raw,
        releaseCapture=lambda: released.append(True),
        tap=lambda x, y: True,
    )
    session = BridgeSession(bridge, deadline=100.0, clock=lambda: clock[0])
    flow = GameplayFlow(session, lambda name, img: SimpleNamespace(hit=False, box=None),
                        pause=lambda: None, now=session.clock)
    # Start claim window at t=0.0 so local end=6.0, then capture crosses 6.0.
    clock[0] = 0.0
    def advance_then_capture():
        clock[0] = 5.8
        return orig_capture()
    orig_capture = flow.capture
    flow.capture = advance_then_capture
    with pytest.raises(LocalStepTimeout, match='重新取帧达到时限'):
        arena_daily._claim_action(flow, lambda: 'safe', lambda: pytest.fail('must not commit'))
    assert released == [True]
    assert session.deadline == 100.0
    assert not session._gesture_blocked.is_set()
    assert not session.failure
    session.ready()


def test_shared_clock_sample_total_deadline_always_wins_over_equal_local_deadline():
    ticks = iter([9.9, 10.0, 10.1])
    bridge = SimpleNamespace(isStopped=lambda: False, isReady=lambda: True, isGameForeground=lambda: True)
    session = BridgeSession(bridge, deadline=10.0, clock=lambda: next(ticks))
    flow = GameplayFlow(session, lambda name, img: SimpleNamespace(hit=False, box=None),
                        pause=lambda: None, now=session.clock)
    with pytest.raises(RuntimeError, match='运行时间预算已到'):
        with local_deadline(flow, 10.0, '局部超时不应抢先'):
            session.ready()  # t=9.9 -> OK
            session.ready()  # t=10.0 -> single clock sample: total deadline wins!
    assert session._gesture_blocked.is_set()


def test_guarded_context_post_check_rejects_recognition_finishing_after_local_deadline():
    from ninja_daily.callbacks import GuardedContext
    clock, bridge, session, taps, frame = make_real_session(total_deadline=100.0)
    flow = GameplayFlow(session, lambda name, img: SimpleNamespace(hit=False, box=None),
                        pause=lambda: None, now=session.clock)
    def slow_reco(entry, img):
        clock[0] = 16.0
        return SimpleNamespace(hit=False, box=None)
    ctx = GuardedContext(SimpleNamespace(run_recognition=slow_reco), session)
    with pytest.raises(LocalStepTimeout):
        with local_deadline(flow, 15.0, '识别后超时'):
            ctx.run_recognition('玩法_3v3_daily_participation_reward_title', frame)
    assert not session._gesture_blocked.is_set()
    assert not session.failure


@pytest.mark.parametrize('stall_at', [5, 6, 7, 8])
def test_act_blocks_tap_when_is_game_foreground_crosses_local_deadline(stall_at):
    clock = [4.50]
    taps = []
    fg_calls = [0]
    def foreground():
        fg_calls[0] += 1
        # Stall across the 5.00s local deadline, up to and including the final
        # pre-tap foreground check inside BridgeSession.click().
        if fg_calls[0] >= stall_at:
            clock[0] = 5.10
        return True
    bridge = SimpleNamespace(
        isStopped=lambda: False,
        isReady=lambda: True,
        isGameForeground=foreground,
        tap=lambda x, y: (taps.append((x, y)), True)[1],
        swipe=lambda *a: True,
    )
    session = BridgeSession(bridge, deadline=100.0, clock=lambda: clock[0])
    session.viewport = Viewport.resolve(1280, 720)
    frame = np.ones((720, 1280, 3), dtype=np.uint8)
    def capture(diagnostic=False):
        if not diagnostic: session.ready()
        session.frame_at = clock[0]
        return frame
    session.capture = capture
    flow = GameplayFlow(session, lambda name, img: SimpleNamespace(hit=True, box=(100, 100, 40, 40)),
                        pause=lambda: None, now=session.clock)
    with pytest.raises(LocalStepTimeout, match='前台返回后超时'):
        with local_deadline(flow, 5.00, '前台返回后超时'):
            flow.act('arena_enter')
    assert fg_calls[0] >= stall_at
    assert taps == []
    assert not session._gesture_blocked.is_set()
    assert not session.failure


def test_arena_menu_ready_latches_total_deadline_when_equal_to_local_deadline():
    ticks = iter([9.99, 10.00, 10.00, 10.00])
    bridge = SimpleNamespace(isStopped=lambda: False, isReady=lambda: True, isGameForeground=lambda: True)
    session = BridgeSession(bridge, deadline=10.0, clock=lambda: next(ticks))
    flow = GameplayFlow(session, lambda name, img: SimpleNamespace(hit=False, box=None),
                        pause=lambda: None, now=session.clock)
    with pytest.raises(RuntimeError, match='运行时间预算已到'):
        with local_deadline(flow, 10.0, '局部不应掩盖总预算'):
            flow._arena_menu_ready(10.0)
    assert session._gesture_blocked.is_set()


@pytest.mark.parametrize('stall_at', [6, 7, 8])
def test_simultaneous_local_deadline_and_stale_frame_in_act_keeps_recovery_unlatched(stall_at):
    clock = [3.00]
    taps = []
    fg_calls = [0]
    def foreground():
        fg_calls[0] += 1
        # During fresh_ready() or click()'s pre-gesture check, clock jumps past
        # BOTH local deadline (5.00s) and gesture age (frame_at=3.00 -> 2.10s > 2.0s).
        if fg_calls[0] >= stall_at:
            clock[0] = 5.10
        return True
    bridge = SimpleNamespace(
        isStopped=lambda: False,
        isReady=lambda: True,
        isGameForeground=foreground,
        tap=lambda x, y: (taps.append((x, y)), True)[1],
        swipe=lambda *a: True,
    )
    session = BridgeSession(bridge, deadline=100.0, clock=lambda: clock[0])
    session.viewport = Viewport.resolve(1280, 720)
    frame = np.ones((720, 1280, 3), dtype=np.uint8)
    def capture(diagnostic=False):
        if not diagnostic: session.ready()
        session.frame_at = clock[0]
        return frame
    session.capture = capture
    def reco(name, img):
        clock[0] = 4.60  # still <= 1.7s fresh when fresh_ready() checks
        return SimpleNamespace(hit=True, box=(100, 100, 40, 40))
    flow = GameplayFlow(session, reco, pause=lambda: None, now=session.clock)
    with pytest.raises(LocalStepTimeout, match='同时超时'):
        with local_deadline(flow, 5.00, '同时超时'):
            flow.act('arena_enter')
    assert fg_calls[0] >= stall_at
    assert taps == []
    assert not session._gesture_blocked.is_set()
    assert not session.failure
    # Recovery gestures after exiting local_deadline must still work!
    session.frame_at = clock[0]
    assert session.click(640, 360) is True
    assert taps == [(640, 360)]


def test_native_custom_controller_returns_false_on_local_step_timeout_without_unraisable(monkeypatch):
    import sys, types
    from pathlib import Path
    from enum import StrEnum
    from unittest.mock import patch
    from ninja_daily.bridge_controller import make_controller
    vendor_maa = str(Path(__file__).resolve().parents[1] / 'vendor/maafw/maa')
    maa_pkg = types.ModuleType('maa'); maa_pkg.__path__ = [vendor_maa]
    monkeypatch.setitem(sys.modules, 'maa', maa_pkg)
    monkeypatch.setitem(sys.modules, 'strenum', types.SimpleNamespace(StrEnum=StrEnum))
    from maa.controller import CustomController
    received = []; unraisable = []
    monkeypatch.setattr(sys, 'unraisablehook', lambda info: unraisable.append((info.exc_type.__name__, str(info.exc_value))))
    bridge = SimpleNamespace(
        isReady=lambda: True, isStopped=lambda: False, isGameForeground=lambda: True,
        tap=lambda *a: (received.append('tap'), True)[1],
        swipe=lambda *a: (received.append('swipe'), True)[1],
        key=lambda *a: (received.append('key'), True)[1],
    )
    session = BridgeSession(bridge, deadline=100.0, clock=lambda: 6.0)
    session.viewport = Viewport.resolve(1280, 720); session.frame_at = 3.0
    flow = SimpleNamespace(session=session, now=session.clock)
    with patch.object(CustomController, '__init__', lambda self: setattr(self, '_handle', None)):
        ctl = make_controller(session)
        with local_deadline(flow, 5.0, 'local deadline'):
            assert CustomController._c_click_agent(40, 40, ctl.c_arg) == 0
            assert CustomController._c_swipe_agent(10, 10, 40, 40, 100, ctl.c_arg) == 0
            assert CustomController._c_click_key_agent(4, ctl.c_arg) == 0
    assert unraisable == []
    assert received == []
    assert not session.failure and not session._gesture_blocked.is_set()


def test_nested_heterogeneous_clock_local_deadline_uses_inner_clock():
    session_clock = [10.0]
    inner_clock = [19.0]
    taps = []
    fg_calls = [0]
    def foreground():
        fg_calls[0] += 1
        if fg_calls[0] >= 5:
            inner_clock[0] = 21.0  # crosses inner end=20.0 while session_clock stays 10.0!
        return True
    bridge = SimpleNamespace(
        isStopped=lambda: False, isReady=lambda: True, isGameForeground=foreground,
        tap=lambda x, y: (taps.append((x, y)), True)[1], swipe=lambda *a: True,
    )
    session = BridgeSession(bridge, deadline=100.0, clock=lambda: session_clock[0])
    session.viewport = Viewport.resolve(1280, 720)
    frame = np.ones((720, 1280, 3), dtype=np.uint8)
    def capture(diagnostic=False):
        if not diagnostic: session.ready()
        session.frame_at = session_clock[0]
        return frame
    session.capture = capture
    outer_flow = SimpleNamespace(session=session, now=session.clock)
    inner_flow = GameplayFlow(session, lambda name, img: SimpleNamespace(hit=True, box=(100, 100, 40, 40)),
                              pause=lambda: None, now=lambda: inner_clock[0])
    with pytest.raises(LocalStepTimeout, match='内层异钟超时'):
        with local_deadline(outer_flow, 50.0, '外层超时'):
            with local_deadline(inner_flow, 20.0, '内层异钟超时'):
                inner_flow.act('arena_enter')
    assert taps == []
    assert not session._gesture_blocked.is_set() and not session.failure


@pytest.mark.parametrize('branch', [1, 2])
def test_fresh_ready_1_7s_age_check_does_not_mask_local_step_timeout(branch):
    # Post-reserve fresh_ready(): captured_at=3.000, local end=4.700;
    # branch 1: clock crosses 4.700 during ready(True); branch 2: clock crosses 4.700 right after ready(True).
    now = [4.699]
    def on_fg():
        if branch == 1:
            now[0] = 4.701
        return True
    bridge = SimpleNamespace(isStopped=lambda: False, isReady=lambda: True, isGameForeground=on_fg)
    session = BridgeSession(bridge, deadline=100.0, clock=lambda: now[0])
    session.viewport = Viewport.resolve(1280, 720); session.frame_at = 3.000
    orig_ready = session.ready
    def wrapped_ready(*a, **kw):
        res = orig_ready(*a, **kw)
        if branch == 2:
            now[0] = 4.701
        return res
    session.ready = wrapped_ready
    flow = GameplayFlow(session, lambda name, img: SimpleNamespace(hit=False, box=None),
                        pause=lambda: None, now=session.clock)
    flow.captured_at = 3.000
    with pytest.raises(LocalStepTimeout, match='局部截止应优先于帧龄'):
        with local_deadline(flow, 4.700, '局部截止应优先于帧龄'):
            flow.fresh_ready(pre_action=False)
    assert not session._gesture_blocked.is_set() and not session.failure


@pytest.mark.parametrize('start_time', [0.0, 10.0, 1000.0])
def test_arena_previous_reward_action_local_timeout_leaves_session_usable(monkeypatch, start_time):
    import sys, types
    import ninja_daily
    from pathlib import Path
    from ninja_daily import callbacks
    from mr3a_registry import Registry
    class FakeCustomAction:
        class RunResult:
            def __init__(self, success): self.success = success
        def __init__(self): pass
    class FakeCustomRecognition:
        class AnalyzeResult:
            def __init__(self, box, detail): self.box = box; self.detail = detail
        def __init__(self): pass
    maa_pkg = types.ModuleType('maa'); maa_pkg.__path__ = []
    monkeypatch.setitem(sys.modules, 'maa', maa_pkg)
    monkeypatch.setitem(sys.modules, 'maa.custom_action', types.SimpleNamespace(CustomAction=FakeCustomAction))
    monkeypatch.setitem(sys.modules, 'maa.custom_recognition', types.SimpleNamespace(CustomRecognition=FakeCustomRecognition))
    monkeypatch.setitem(sys.modules, 'maa.define', types.SimpleNamespace(OCRResult=object))
    monkeypatch.setitem(sys.modules, 'maa.pipeline', types.SimpleNamespace(JOCR=object))
    monkeypatch.setitem(Registry.recognitions, 'Count', lambda: SimpleNamespace())
    monkeypatch.setitem(Registry.actions, 'ResetCount', lambda: SimpleNamespace())
    fake_upstream = types.SimpleNamespace(Count=types.SimpleNamespace(reset_count=lambda: None))
    monkeypatch.setitem(sys.modules, 'ninja_daily.upstream_callbacks', fake_upstream)
    monkeypatch.setattr(ninja_daily, 'upstream_callbacks', fake_upstream, raising=False)
    actions = {}
    class FakeResource:
        def register_custom_recognition(self, name, inst): return True
        def register_custom_action(self, name, inst): actions[name] = inst; return True
    clock = [start_time]
    taps = []
    receipt_saved = [False]
    def foreground():
        # Right at the final click() pre-gesture check after receipt persistence,
        # advance clock past BOTH the 12s local deadline AND 2s gesture age!
        if receipt_saved[0] and clock[0] == start_time + 1.0:
            clock[0] = start_time + 12.5
        return True
    bridge = SimpleNamespace(
        isStopped=lambda: False, isReady=lambda: True, isGameForeground=foreground,
        tap=lambda x, y: (taps.append((x, y)), True)[1], swipe=lambda *a: True,
    )
    session = BridgeSession(bridge, deadline=start_time + 100.0, clock=lambda: clock[0])
    session.viewport = Viewport.resolve(1280, 720)
    frame = np.ones((720, 1280, 3), dtype=np.uint8)
    def capture(diagnostic=False):
        if not diagnostic: session.ready()
        session.frame_at = clock[0]
        return frame
    session.capture = capture
    def save_receipt(task, img, label):
        receipt_saved[0] = True
        clock[0] = start_time + 1.0  # still <= 1.7s fresh for fresh_ready(), then click() stalls
        return {'path': 'receipts/coins.png'}
    journal = SimpleNamespace(
        data={'active_run': {'request': {'tasks': ['quiz']}}},
        record_receipt=save_receipt,
    )
    root = str(Path(__file__).resolve().parents[1] / 'vendor/mr3a')
    callbacks.register_callbacks(FakeResource(), session, root, None, journal)
    def reco(entry, img):
        if entry == '玩法_arena_previous_coins':
            return SimpleNamespace(hit=True, box=(100, 100, 40, 40))
        if entry == '玩法_arena_previous_coins_title':
            return SimpleNamespace(hit=True, box=(100, 100, 40, 40))
        if entry == '玩法_arena_previous_coins_amount':
            return SimpleNamespace(hit=True, box=(100, 100, 40, 40),
                                   filtered_results=[SimpleNamespace(text='×120')])
        return SimpleNamespace(hit=False, box=None)
    ctx = SimpleNamespace(run_recognition=reco)
    res = actions['ArenaPreviousReward'].run(ctx, SimpleNamespace(custom_action_param='{}'))
    assert receipt_saved[0] is True
    assert res.success is False
    assert taps == []
    assert not session.failure and not session._gesture_blocked.is_set()
    session.frame_at = clock[0]
    assert session.click(640, 360) is True and taps == [(640, 360)]


def test_arena_previous_result_heterogeneous_clocks_do_not_prematurely_timeout():
    session_clock = [10.0]
    flow_clock = [1000.0]
    taps = []
    bridge = SimpleNamespace(
        isStopped=lambda: False, isReady=lambda: True, isGameForeground=lambda: True,
        tap=lambda x, y: (taps.append((x, y)), True)[1], swipe=lambda *a: True,
    )
    session = BridgeSession(bridge, deadline=100.0, clock=lambda: session_clock[0])
    session.viewport = Viewport.resolve(1280, 720)
    frame = np.ones((720, 1280, 3), dtype=np.uint8)
    def capture(diagnostic=False):
        if not diagnostic: session.ready()
        session.frame_at = session_clock[0]
        return frame
    session.capture = capture
    step = [0]
    def reco(name, img):
        # First capture sees previous result badge & dismiss target; after click sees arena.
        if step[0] == 0 and name == '玩法_arena_previous_result':
            return SimpleNamespace(hit=True, box=(200, 200, 60, 40))
        if step[0] > 0 and name == '玩法_arena':
            return SimpleNamespace(hit=True, box=(20, 20, 60, 40))
        return SimpleNamespace(hit=False, box=None)
    flow = GameplayFlow(session, reco, pause=lambda: None, now=lambda: flow_clock[0])
    def do_capture():
        flow.capture()
        if taps:
            step[0] = 1
    # Session has 90s left (10..100), flow clock is at 1000. Must NOT prematurely timeout!
    flow._dismiss_previous_arena_result(do_capture)
    assert len(taps) == 1
    assert not session.failure and not session._gesture_blocked.is_set()


def test_local_deadline_leaves_no_self_reference_cycle_on_bridge_session():
    import gc, weakref
    class SimpleBridge:
        def isStopped(self): return False
        def isReady(self): return True
        def isGameForeground(self): return True
    gc.disable()
    try:
        bridge = SimpleBridge()
        session = BridgeSession(bridge, deadline=100.0, clock=lambda: 1.0)
        flow = SimpleNamespace(session=session, now=session.clock)
        session_ref = weakref.ref(session)
        bridge_ref = weakref.ref(bridge)
        with local_deadline(flow, 5.0, 'cycle check'):
            session.ready()
        assert 'ready' not in session.__dict__
        del flow, session, bridge
        assert session_ref() is None and bridge_ref() is None
    finally:
        gc.enable()


def test_day_provider_latency_past_local_deadline_blocks_final_gesture():
    clock = [4.9]
    taps = []
    bridge = SimpleNamespace(
        isStopped=lambda: False,
        isReady=lambda: True,
        isGameForeground=lambda: True,
        tap=lambda x, y: (taps.append((x, y)), True)[1],
        swipe=lambda *a: True,
    )
    def slow_same_day():
        clock[0] = 5.1
        return '2026-10-01'
    session = BridgeSession(
        bridge,
        deadline=100.0,
        day='2026-10-01',
        day_provider=slow_same_day,
        clock=lambda: clock[0],
    )
    session.viewport = Viewport.resolve(1280, 720)
    session.frame_at = 4.9
    flow = SimpleNamespace(session=session, now=session.clock)
    with local_deadline(flow, 5.0, 'day lookup latency exceeded local budget'):
        with pytest.raises(LocalStepTimeout, match='day lookup latency exceeded local budget'):
            session.click(640, 360)
    assert taps == []
    assert not session._gesture_blocked.is_set()
    assert not session.failure
