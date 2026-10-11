"""Regression cases from independent review of the narrow transition queue."""
from types import SimpleNamespace

import pytest

from ninja_daily.visual_flow import FlowStopped
from test_duel_modes import make


@pytest.mark.parametrize('hazard', ['friend_overlay', 'pause_dialog', 'unknown_dialog', 'navigation_revive'])
def test_queue_cancel_rechecks_raw_danger_on_its_own_fresh_frame(hazard):
    session, flow, _, journal, _ = make('narrow')
    session.scene = 'queue'
    session.scenes['queue'] = {'narrow_queue', 'queue_cancel'}
    session.scenes['danger'] = {'narrow_queue', 'queue_cancel', hazard}
    session.transitions[('danger', 'queue_cancel')] = 'narrow'
    capture = session.capture
    recognize = session.recognize
    expired_captures = 0

    def take():
        nonlocal expired_captures
        if session.clock >= 1 and session.scene == 'queue':
            expired_captures += 1
            if expired_captures == 2:
                session.scene = 'danger'
        return capture()

    def read(name, image):
        if image == 'danger' and name == '玩法_' + hazard:
            # A danger does not require a valid gesture box to block.
            return SimpleNamespace(hit=True, box=None)
        return recognize(name, image)

    session.capture = take
    flow.recognize = read
    with pytest.raises(FlowStopped):
        flow.queue('narrow', 1)
    assert not session.calls and not journal.receipts


@pytest.mark.parametrize('destination', ['narrow_hud', 'narrow_intro'])
@pytest.mark.parametrize('boundary', ['original_wait', 'known_transition'])
def test_last_destination_recognition_cannot_return_after_a_fixed_queue_deadline(destination, boundary):
    session, flow, _, journal, _ = make('narrow')
    fields = {'hud'} if destination == 'narrow_hud' else {'narrow_intro'}
    session.scenes['destination'] = fields
    session.scene = 'destination'
    wait = 1
    delay = 1.01
    if boundary == 'known_transition':
        wait = 20
        delay = .2
        session.scene = 'loading'
        session.scenes['loading'] = {'loading'}

        def pause():
            session.clock = 14.9
            session.scene = 'destination'

        flow.pause = pause
    recognize = session.recognize

    def read(name, image):
        if image == 'destination' and name == '玩法_' + destination:
            session.clock += delay
        return recognize(name, image)

    flow.recognize = read
    with pytest.raises(FlowStopped):
        flow.queue('narrow', wait)
    assert not session.calls and not journal.receipts
