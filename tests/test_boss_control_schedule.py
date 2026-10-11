"""Boss scheduling on slow current frames; no native or obstacle claims.

The recorded rope-boss HUD proves jump and flip together. Tests retain that
coexistence instead of hiding jump to make a flip action possible. Recognition
and the bridge are deterministic doubles; the real battle loop, priorities,
current-frame action primitive, cooldowns and dispatch are exercised.
"""
from dataclasses import dataclass
from types import SimpleNamespace

import pytest

from ninja_daily.combat import BattleFlow
from ninja_daily.visual_flow import FlowStopped, GuardedVisualFlow


BOSS = frozenset({'hud', 'boss_hud', 'jump', 'flip'})
BOXES = {name: (40 + index * 100, 580, 40, 40) for index, name in enumerate(
    ('jump', 'flip', 'slide', 'ultimate', 'weapon_left', 'weapon_right'))}


class EndOfFrames(RuntimeError):
    pass


@dataclass(frozen=True)
class Frame:
    epoch: int
    names: frozenset
    analysis: float


class Bridge:
    def __init__(self, frames, delays):
        self.frames = iter(Frame(i, frozenset(names), delay)
                           for i, (names, delay) in enumerate(zip(frames, delays), 1))
        self.clock = 0
        self.image = None
        self.reads = {}
        self.calls = []
        self.failure = None
        self.ack = True

    def ready(self, gesture=False):
        if self.failure:
            raise RuntimeError(self.failure)

    def capture(self):
        try:
            self.image = next(self.frames)
        except StopIteration:
            raise EndOfFrames('bounded schedule fixture exhausted') from None
        self.reads[self.image.epoch] = []
        return self.image

    def recognize(self, name, image):
        key = name.removeprefix('玩法_')
        # This double describes already-proven per-frame semantics. Keep the
        # same control geometry/assertions after arena's native name scoping.
        aliases={**{'pve_navigation_'+n:n for n in ('friend_overlay','pause_dialog','unknown_dialog')},
                 **{'pve_fast_'+n:n for n in ('death','card_shop','opponent_wait','loading')},
                 'narrow_fast_relay_selector':'relay_selector','narrow_fast_revive':'revive','narrow_cut_in':'cut_in',
                 'arena_live_hud':'hud','arena_surface':'hud','3v3_hud':'hud',
                 '3v3_boss_hud':'boss_hud','narrow_fast_loading':'loading'}
        key=aliases.get(key,key)
        if key=='arena_battle_text_guard':
            # Exercise full individual priority reads in this scheduler fixture.
            hit=True
            self.reads[image.epoch].append(key)
            return SimpleNamespace(hit=hit,box=(5,5,20,20) if hit else None)
        if key=='arena_loading_without_center_text':key='loading'
        if key.startswith('arena_') and key.endswith('_ready'):
            key=key.removeprefix('arena_').removesuffix('_ready')
        if key in ('3v3_jump_ready','3v3_flip_ready'):
            key=key.removeprefix('3v3_').removesuffix('_ready')
        reads = self.reads[image.epoch]
        if not reads:
            self.clock += image.analysis
        reads.append(key)
        hit = key in image.names
        return SimpleNamespace(hit=hit, box=BOXES.get(key, (5, 5, 20, 20)) if hit else None)

    def click(self, x, y):
        return self.dispatch(x, y, False)

    def swipe(self, x, y, end_x, end_y, duration):
        assert (end_x, end_y, duration) == (x, y + 35, 80)
        return self.dispatch(x, y, True)

    def dispatch(self, x, y, swipe):
        name = next(name for name, (bx, by, w, h) in BOXES.items()
                    if (x, y) == (bx + w // 2, by + h // 2))
        self.calls.append((self.image.epoch, name, self.clock, swipe))
        return self.ack

    def pause(self):
        self.clock += .4

    def block_gestures(self, reason):
        self.failure = reason


def case(frames, delay=.8):
    delays = [delay] * len(frames) if isinstance(delay, (int, float)) else delay
    bridge = Bridge(frames, delays)
    flow = GuardedVisualFlow(bridge, bridge.recognize, pause=bridge.pause, now=lambda: bridge.clock)
    return bridge, flow


def run_to_last_frame(flow):
    with pytest.raises(EndOfFrames):
        BattleFlow(flow).run('arena', seconds=60)


def targets(bridge):
    return [call[1] for call in bridge.calls]


@pytest.mark.parametrize('delay', [.65, .8, 1.2])
def test_visible_jump_and_flip_do_not_starve_flip_at_slow_frame_cadence(delay):
    bridge, flow = case([BOSS] * 6, delay)
    run_to_last_frame(flow)
    assert targets(bridge) == ['jump', 'flip', 'jump', 'flip', 'jump', 'flip']


def test_ready_skills_keep_priority_without_spending_the_next_movement_turn():
    frames = [BOSS, BOSS | {'ultimate', 'weapon_left', 'weapon_right'},
              BOSS | {'ultimate', 'weapon_left', 'weapon_right'},
              BOSS | {'ultimate', 'weapon_left', 'weapon_right'}, BOSS, BOSS]
    bridge, flow = case(frames)
    run_to_last_frame(flow)
    assert targets(bridge) == ['jump', 'ultimate', 'weapon_left', 'weapon_right', 'flip', 'jump']


def test_unavailable_flip_never_blocks_a_proven_jump_and_gets_a_turn_when_visible():
    bridge, flow = case([BOSS, BOSS - {'flip'}, BOSS, BOSS])
    run_to_last_frame(flow)
    assert targets(bridge) == ['jump', 'jump', 'flip', 'jump']


def test_movement_cooldowns_still_wait_on_short_frames():
    bridge, flow = case([BOSS] * 4, .1)
    run_to_last_frame(flow)
    assert targets(bridge) == ['jump', 'flip', 'jump']
    assert [call[0] for call in bridge.calls] == [1, 2, 4]


def test_each_ack_uses_a_distinct_current_frame_with_target_and_full_priority_reads():
    bridge, flow = case([BOSS] * 4)
    run_to_last_frame(flow)
    assert len(bridge.calls) == 4
    assert len({call[0] for call in bridge.calls}) == 4
    for epoch, target, _, swipe in bridge.calls:
        assert set(('pause_dialog', 'unknown_dialog', 'friend_overlay', 'arena_settlement',
                    'relay_selector', 'death', 'revive', 'card_shop', 'hud', target)) <= set(bridge.reads[epoch])
        assert swipe is (target == 'flip')


@pytest.mark.parametrize('hazard', ['pause_dialog', 'unknown_dialog', 'friend_overlay',
                                   'relay_selector', 'revive', 'death', 'card_shop'])
def test_new_danger_keeps_priority_over_the_pending_flip_turn(hazard):
    bridge, flow = case([BOSS, BOSS | {hazard}])
    # Arena's complete relay selector now locks controls and requests a new
    # read-only result frame. This finite fixture deliberately has no such frame.
    with pytest.raises(EndOfFrames if hazard=='relay_selector' else FlowStopped):
        BattleFlow(flow).run('arena', seconds=60)
    assert targets(bridge) == ['jump']


def test_stale_frame_does_not_advance_the_next_movement_turn_or_dispatch():
    bridge, flow = case([BOSS] * 3, [.8, 1.71, .8])
    run_to_last_frame(flow)
    assert targets(bridge) == ['jump', 'flip']
    assert [call[0] for call in bridge.calls] == [1, 3]


def test_expired_replan_after_ack_and_targetless_frames_enters_readonly_settlement():
    targetless = frozenset({'hud'})
    frames = [BOSS, BOSS, *([targetless] * 5), BOSS]
    bridge, flow = case(frames, [.8, 1.71, 1.0, 1.0, 1.0, 1.0, 1.0, .8])
    battle = BattleFlow(flow)
    suspended = []

    def readonly(task, end, classify, attempts, stale_attempts, error, battle_seen=False):
        suspended.append((task, dict(attempts), stale_attempts, str(error), battle_seen))

    battle._readonly_settlement = readonly
    battle.run('arena', seconds=60)
    assert targets(bridge) == ['jump']
    assert suspended == [('arena', {'jump': 1}, 1, '玩法截图已过期', True)]


def test_second_stale_analysis_crossing_replan_end_enters_arena_readonly_settlement():
    targetless = frozenset({'hud'})
    frames = [BOSS, BOSS, targetless, targetless, targetless, BOSS]
    bridge, flow = case(frames, [.2, .2, 1.0, 1.0, 1.0, .2])
    battle = BattleFlow(flow)
    original = flow._act_battle_frame
    action_frames = 0

    def stale_action(*args, **kwargs):
        nonlocal action_frames
        action_frames += 1
        if action_frames == 1:
            return original(*args, **kwargs)
        if action_frames == 3:
            bridge.clock += 1.3
        from ninja_daily.visual_flow import StalePreAction
        raise StalePreAction('玩法截图已过期')

    flow._act_battle_frame = stale_action
    suspended = []
    battle._readonly_settlement = lambda task, end, classify, attempts, stale_attempts, error, battle_seen=False: suspended.append(
        (task, dict(attempts), stale_attempts, str(error), battle_seen))
    battle.run('arena', seconds=60)
    assert targets(bridge) == ['jump'] and action_frames == 3
    assert suspended == [('arena', {'jump': 1}, 2, '玩法截图已过期', True)]


def test_expired_replan_without_any_ack_still_stops_instead_of_suspending():
    targetless = frozenset({'hud'})
    frames = [BOSS, *([targetless] * 5), BOSS]
    bridge, flow = case(frames, [1.71, 1.0, 1.0, 1.0, 1.0, 1.0, .8])
    battle = BattleFlow(flow)
    battle._readonly_settlement = lambda *args, **kwargs: pytest.fail('unacknowledged run suspended')
    with pytest.raises(FlowStopped, match='重新判断已达到等待上限'):
        battle.run('arena', seconds=60)
    assert not bridge.calls


def test_failed_ack_stops_instead_of_continuing_the_schedule():
    bridge, flow = case([BOSS] * 3)
    bridge.ack = False
    with pytest.raises(RuntimeError, match='动作结果不确定'):
        BattleFlow(flow).run('arena', seconds=60)
    assert targets(bridge) == ['jump']
    assert not flow.evidence and bridge.failure


def test_3v3_runner_uses_jumps_without_blind_down_controls():
    runner = {'hud', 'jump', 'slide'}
    bridge, flow = case([runner] * 4)
    with pytest.raises(EndOfFrames):
        BattleFlow(flow).run('3v3', seconds=60)
    assert targets(bridge) == ['jump'] * 4
