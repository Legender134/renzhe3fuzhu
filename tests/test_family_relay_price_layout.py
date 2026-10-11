"""Native price-layout negatives synthesized only in memory, with no device."""
import time

import pytest

from test_gameplay_visuals import frame, in_native_context, native
from test_family_relay_visuals import relay_graph


ANCHORS = ('jade_left', 'jade_eye', 'jade_right', 'jade_highlight', 'jade_tail',
           'jade_gap', 'jade_no_prefix', 'zero_left', 'zero_right')
AMOUNTS = ('10', '20', '30', '90', '100', '300', '1000')


def price_image(image, amount, centered=False):
    import cv2
    changed = image.copy()
    font, scale, thickness = cv2.FONT_HERSHEY_SIMPLEX, .85, 2
    width = cv2.getTextSize(amount, font, scale, thickness)[0][0]
    assert width <= 90, 'the complete amount must fit inside the fixed number ROI'
    if centered:
        # Preserve the actual jade pixels but shift the icon and text together,
        # as a centered multi-digit price would. All edits stay in slot one.
        shift = (width - 20) // 2
        changed[435:477, 382:540] = image[435:477, 475:476]
        changed[436:474, 404-shift:437-shift] = image[436:474, 404:437]
        origin = (440-shift, 466)
    else:
        changed[435:477, 440:540] = image[435:477, 475:476]
        origin = (440, 466)
    cv2.putText(changed, amount, origin, font, scale, (255, 255, 255), thickness, cv2.LINE_AA)
    assert (changed[430:477, 600:900] == image[430:477, 600:900]).all()
    return changed


@pytest.mark.parametrize('file', ['goal_black_frame_live2.png', 'goal_black_frame_live3.png'])
def test_native_currency_anchor_and_zero_position_are_independent(native, relay_graph, file):
    image = frame(file)
    def check(reco):
        assert reco('玩法_family_free_relay_currency', image, relay_graph).hit
        assert reco('玩法_family_free_relay', image, relay_graph).hit
        for anchor in ANCHORS:
            name = '玩法_family_free_relay_' + anchor
            assert reco(name, image, relay_graph).hit, anchor
            x, y, w, h = relay_graph[name]['recognition']['param']['roi']
            changed = image.copy()
            # White also removes the black outline; black would falsely keep it.
            changed[y:y+h, x:x+w] = (255, 255, 255) if anchor.startswith('jade') else 0
            assert not reco('玩法_family_free_relay', changed, relay_graph).hit, anchor
    in_native_context(native, image, check)


@pytest.mark.parametrize('file', ['goal_black_frame_live2.png', 'goal_black_frame_live3.png'])
@pytest.mark.parametrize('centered', [False, True])
def test_native_complete_paid_amounts_and_other_slots_zero_never_authorize(native, relay_graph, file, centered):
    image = frame(file)
    def check(reco):
        # Confirm this test font is read as zero. Its confidence is independent
        # of the actual game's >=.8 positive controls in the recorded tests.
        zero = price_image(image, '0')
        detail = reco('玩法_family_free_relay_price', zero, relay_graph)
        values = getattr(detail, 'all_results', None) or []
        assert len(values) == 1 and values[0].text == '0', values
        for amount in AMOUNTS:
            changed = price_image(image, amount, centered)
            detail = reco('玩法_family_free_relay_price', changed, relay_graph)
            assert not detail.hit, (amount, getattr(detail, 'all_results', None))
            if centered:
                assert not reco('玩法_family_free_relay_currency', changed, relay_graph).hit, amount
            assert not reco('玩法_family_free_relay', changed, relay_graph).hit, amount
    in_native_context(native, image, check)


@pytest.mark.parametrize('file', ['goal_black_frame_live2.png', 'goal_black_frame_live3.png'])
def test_native_leading_digit_and_missing_prefix_cannot_leave_an_authorized_zero(native, relay_graph, file):
    import cv2
    image = frame(file)
    def check(reco):
        for amount, left in [('1', 420), ('1', 428), ('3', 420), ('10', 409)]:
            changed = image.copy()
            cv2.putText(changed, amount, (left, 466), cv2.FONT_HERSHEY_SIMPLEX,
                        .85, (255, 255, 255), 2, cv2.LINE_AA)
            assert not reco('玩法_family_free_relay_currency', changed, relay_graph).hit, (amount, left)
            assert not reco('玩法_family_free_relay', changed, relay_graph).hit, (amount, left)
        # If leading digits of a fixed-icon 100 are obscured, its trailing 0
        # remains readable farther right but lacks the supported zero position.
        changed = price_image(image, '100')
        changed[440:471, 440:475] = image[440:471, 475:476]
        assert not reco('玩法_family_free_relay_zero_left', changed, relay_graph).hit
        assert not reco('玩法_family_free_relay', changed, relay_graph).hit
        blurred = cv2.GaussianBlur(image, (7, 7), 3)
        assert not reco('玩法_family_free_relay', blurred, relay_graph).hit
    in_native_context(native, image, check)


@pytest.mark.parametrize('file', ['goal_black_frame_live2.png', 'goal_black_frame_live3.png'])
def test_native_free_relay_uses_fresh_public_act_with_all_priority_guards(native, relay_graph, file):
    from ninja_daily.combat import BattleFlow
    from ninja_daily.pve_modes import PveFlow
    from ninja_daily.visual_flow import FlowStopped
    image = frame(file)
    class Session:
        def __init__(self):
            self.deadline = time.monotonic() + 10
            self.captures = 0
            self.calls = []
        def ready(self, gesture=False):
            assert time.monotonic() < self.deadline
        def capture(self):
            self.captures += 1
            return image.copy()
        def click(self, x, y):
            self.calls.append((x, y))
            return True
    def check(reco):
        session = Session()
        f = PveFlow(session, lambda name, img: reco(name, img, relay_graph), pause=lambda: None)
        classifier = BattleFlow(f)
        f.capture()
        assert classifier.priority('weekly_prepare', ('prepare_intro',)) == 'relay'
        assert f.hit('family_free_relay')
        def before_relay():
            state = classifier.priority('weekly_prepare', ('prepare_intro',))
            if any(f.hit(name) for name in ('death', 'card_shop')):
                raise FlowStopped('conflicting relay proof')
            return state
        started = time.monotonic()
        assert f.act('family_free_relay', ('relay_selector',),
                     text_guard=('family_free_relay_price', '0'),
                     priority_guard=(before_relay, 'relay'))
        elapsed = time.monotonic() - started
        assert session.captures == 2 and session.calls == [(442, 350)]
        assert elapsed < 1.7, elapsed
        print(file, 'fresh relay act seconds', round(elapsed, 6))
    in_native_context(native, image, check)
