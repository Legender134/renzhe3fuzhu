"""Actual #86 HOME pixels; target/ACK checks are host fakes, never device proof."""
import time
from types import SimpleNamespace

import pytest
from test_narrow_result_visuals import native, base_native, graph
from test_gameplay_visuals import frame, in_native_context

FILE = 'goal_arena_whole_battle_diagnostic.png'
CURRENT = 'be46f5bbef054d5d9a2b013ea10b2579-f0ab8eab43434ed99a4f8fce74e17114.png'


@pytest.mark.parametrize('filename',[FILE,CURRENT])
def test_native_actual_home_dispatches_one_fresh_interior_duel_target(native,filename):
    from ninja_daily.callbacks import GuardedContext
    from ninja_daily.duel_modes import GameplayFlow
    image = frame(filename)

    def check(reco):
        for name in ('home', 'duel_icon'):
            assert reco('玩法_' + name, image).hit
        detail = reco('玩法_home_duel', image)
        assert detail.hit and list(detail.box) == [1124, 624, 2, 2]
        calls, ages, seen = [], [], []
        session = SimpleNamespace(capture=lambda: image, ready=lambda *a: None,
                                  deadline=time.monotonic() + 12, block_gestures=lambda reason: None)
        def dispatch(x, y):
            calls.append((x, y)); ages.append(time.monotonic() - flow.captured_at)
            return True
        session.click = dispatch
        context = GuardedContext(SimpleNamespace(run_recognition=reco), session)
        def recognize(name, picture):
            seen.append(name); return context.run_recognition(name, picture)
        flow = GameplayFlow(session, recognize, pause=lambda: None)
        original, deadline = flow.recognize, session.deadline
        assert flow._arena_menu_call(lambda: flow._arena_action('home_duel'))
        assert calls == [(1125, 625)] and max(ages) <= 1.7
        assert all(n in seen for n in ('玩法_pve_navigation_friend_overlay', '玩法_arena_menu_dialog_guard'))
        assert flow.recognize is original and not flow.cache and not flow.details
        assert session.deadline == deadline and flow.starts == flow.completed == 0
        print('actual-home-interior-target-fake-ack', dict(calls=calls, ages=ages), flush=True)

    in_native_context(native, image, check)


@pytest.mark.parametrize('leaf', ['日常试炼_home', '日常试炼_home_gathering_visual', '玩法_duel_icon'])
@pytest.mark.parametrize('filename',[FILE,CURRENT])
def test_native_home_target_rejects_each_missing_identity_leaf(native, leaf,filename):
    from ninja_daily.duel_modes import GameplayFlow
    from ninja_daily.visual_flow import FlowStopped
    image = frame(filename)
    x, y, w, h = native.resource.get_node_data(leaf)['recognition']['param']['roi']
    image[y:y+h, x:x+w] = 0

    def check(reco):
        assert not reco(leaf, image).hit
        assert not reco('玩法_home_duel', image).hit
        calls = []
        session = SimpleNamespace(capture=lambda: image, ready=lambda *a: None,
                                  click=lambda *p: calls.append(p), block_gestures=lambda reason: None)
        flow = GameplayFlow(session, reco, pause=lambda: None)
        with pytest.raises(FlowStopped):
            flow._arena_menu_call(lambda: flow._arena_action('home_duel'))
        assert calls == []

    in_native_context(native, image, check)


@pytest.mark.parametrize('filename', ['duel_hall.png', 'goal_unknown_signin_closed_unclaimed.png'])
def test_native_nonhome_or_modal_cannot_authorize_fixed_home_point(native, filename):
    image = frame(filename)
    in_native_context(native, image, lambda reco: _reject(reco, image))


def _reject(reco, image):
    assert not reco('玩法_home', image).hit
    assert not reco('玩法_home_duel', image).hit
