"""Retry only all-zero RGB captures, before any resource proof or reservation."""
from types import SimpleNamespace

import numpy as np
import pytest

from ninja_daily.budget import BudgetLedger
from ninja_daily.resource_actions import ResourceFlow


class Session:
    def __init__(self, frames):
        self.frames = iter(frames); self.captures = []; self.calls = []
        self.cancel = False; self.clock = 0; self.captured_at = None

    def ready(self, gesture=False):
        if self.cancel: raise RuntimeError('cancelled')
        if gesture: assert self.clock - self.captured_at < 1.7

    def capture(self):
        self.ready(); self.captured_at = self.clock
        image = next(self.frames); self.captures.append(image)
        return image

    def click(self, *args):
        self.ready(True); self.calls.append(args); return True

    def block_gestures(self, reason):
        pass


def make(frames):
    session = Session(frames); recognized = []; ledger = BudgetLedger({'rice': 5})
    def recognize(name, image):
        if name in {'玩法_pve_navigation_friend_overlay', '玩法_pve_navigation_pause_dialog',
                    '玩法_pve_navigation_pve_revive', '玩法_relay_selector'}:
            return SimpleNamespace(hit=False, box=None)
        recognized.append(image)
        return SimpleNamespace(hit=True, box=[1065, 638, 131, 49]) if image is not None and image.any() else None
    def pause(): session.clock += .4
    flow = ResourceFlow(session, ledger, recognize, pause=pause)
    return session, ledger, flow, recognized


@pytest.mark.parametrize('blanks', [1, 2])
def test_black_then_new_frame_reproves_before_one_reservation_and_fresh_gesture(blanks):
    black = np.zeros((720, 1280, 3), np.uint8)
    good = np.ones_like(black)
    session, ledger, flow, recognized = make([black] * blanks + [good])
    flow.image = np.full_like(black, 99)  # Never use the preceding good frame.
    flow.attempt('house_training', 'house_start')
    assert len(session.captures) == blanks + 1 and flow.image is good
    assert len(recognized) == 1 and recognized[0] is good
    assert session.captured_at == session.clock and len(session.calls) == 1
    assert ledger.snapshot()['reserved']['rice'] == 5 and flow.pending


def test_three_black_frames_stop_before_any_proof_or_reserve_and_keep_last_black():
    frames = [np.zeros((720, 1280, 3), np.uint8) for _ in range(3)]
    session, ledger, flow, recognized = make(frames)
    flow.image = np.ones_like(frames[0])
    with pytest.raises(RuntimeError, match='连续|空白'):
        flow.attempt('house_training', 'house_start')
    assert len(session.captures) == 3 and flow.image is frames[-1]
    assert not recognized and not session.calls and not flow.pending
    assert not ledger.snapshot()['actions']


@pytest.mark.parametrize('when', ['before', 'after_black'])
def test_cancel_stops_before_next_capture_or_action(when):
    black = np.zeros((720, 1280, 3), np.uint8)
    session, ledger, flow, recognized = make([black, np.ones_like(black)])
    if when == 'before': session.cancel = True
    else: flow.pause = lambda: setattr(session, 'cancel', True)
    with pytest.raises(RuntimeError, match='cancelled'):
        flow.attempt('house_training', 'house_start')
    assert len(session.captures) == (0 if when == 'before' else 1)
    assert not recognized and not session.calls and not ledger.snapshot()['actions']


@pytest.mark.parametrize('black_first', [False, True])
def test_none_is_immediate_failure_and_retains_last_existing_image(black_first):
    old = np.ones((6, 10, 3), np.uint8)
    black = np.zeros_like(old)
    session, ledger, flow, recognized = make(([black] if black_first else []) + [None, old])
    flow.image = old
    with pytest.raises(RuntimeError, match='截图失败'): flow._capture()
    assert len(session.captures) == (2 if black_first else 1)
    assert flow.image is (black if black_first else old)
    assert not recognized and not session.calls and not ledger.snapshot()['actions']


def test_nonblack_unknown_is_returned_once_then_fails_original_proof():
    unknown = np.zeros((720, 1280, 3), np.uint8); unknown[5, 5, 1] = 1
    session, ledger, flow, recognized = make([unknown])
    flow.recognize = lambda name, image: recognized.append(image) or None
    with pytest.raises(RuntimeError, match='识别不完整'):
        flow.attempt('house_training', 'house_start')
    assert len(session.captures) == 1 and flow.image is unknown
    assert len(recognized) == 1 and recognized[0] is unknown
    assert not session.calls and not ledger.snapshot()['actions']


def test_non_image_fake_transport_is_not_retried():
    marker = object()
    session, _, flow, _ = make([marker])
    assert flow._capture() is marker and len(session.captures) == 1


def test_actual_black_bmp_sample_is_replaced_with_the_recorded_first_confirmation():
    # Real recorded pixels, fake recognition/transport; no native engine/device.
    from test_gameplay_visuals import frame
    black = frame('goal_house_training_first_failed.png')
    panel = frame('goal_house_training_state_current.png')
    assert black.ndim == 3 and not black.any() and panel.any()
    session, ledger, flow, recognized = make([black, panel])
    flow.attempt('house_training', 'house_start')
    assert len(session.captures) == 2 and flow.image is panel
    assert len(recognized) == 1 and recognized[0] is panel
    assert ledger.snapshot()['reserved']['rice'] == 5 and len(session.calls) == 1
