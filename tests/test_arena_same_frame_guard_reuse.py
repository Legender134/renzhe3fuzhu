"""Synthetic menu epochs; reuse never transfers across captures or guards."""
from types import SimpleNamespace
import pytest
from ninja_daily import arena_daily
from ninja_daily.visual_flow import FlowStopped, StalePreAction
from test_duel_modes import make


def setup():
    s,f,_,j,l=make()
    s.scene='arena';s.deadline=100
    calls=[];original=f.recognize
    def recognize(name,image):
        calls.append((f.frame_epoch,name))
        if name=='玩法_arena_daily_dialog_guard':
            return SimpleNamespace(hit='dialog' in s.scenes[image],box=None)
        return original(name,image)
    f.recognize=recognize
    return s,f,l,calls


def test_capture_negative_is_reused_only_by_its_exact_name_and_epoch():
    s,f,l,calls=setup()
    def run():
        for epoch in (1,2):
            f.capture();arena_daily._safe(f);arena_daily._safe(f)
            names=[name for e,name in calls if e==epoch]
            assert names.count('玩法_pve_navigation_friend_overlay')==1
            assert names.count('玩法_arena_daily_dialog_guard')==1
            assert all('玩法_'+name in names for name in (
                'arena_previous_badge','arena_trophy_title','arena_downgrade_title','arena_previous_coins_title'))
            assert 'pve_navigation_friend_overlay' in f.frame_timings
    f._arena_menu_call(run)
    assert not f.cache and not f.details and not s.calls and not l.snapshot()['actions']


@pytest.mark.parametrize('guard',['friend_overlay','dialog'])
def test_new_frame_positive_still_stops_without_any_gesture(guard):
    s,f,l,calls=setup()
    def run():
        f.capture();arena_daily._safe(f)
        s.scenes['arena'].add(guard)
        with pytest.raises(FlowStopped):
            f.capture();arena_daily._safe(f)
        assert f.cache.get('_arena_daily_safe') is not True
    f._arena_menu_call(run)
    assert not s.calls and not l.snapshot()['actions']


@pytest.mark.parametrize('bad',[None,1,'false'])
def test_invalid_canonical_capture_result_cannot_enter_cache(bad):
    s,f,l,calls=setup();original=f.recognize
    def recognize(name,image):
        if name=='玩法_pve_navigation_friend_overlay':return SimpleNamespace(hit=bad,box=None)
        return original(name,image)
    f.recognize=recognize
    with pytest.raises(FlowStopped):f._arena_menu_call(lambda:f.capture())
    assert not f.cache and not f.details and not s.calls


def test_failed_second_guard_discards_partial_negative_proofs():
    s,f,l,calls=setup();s.scenes['arena'].add('dialog')
    def run():
        f.capture()
        for _ in range(2):
            with pytest.raises(FlowStopped):arena_daily._safe(f)
            assert all(name not in f.cache for name in arena_daily.GUARDS)
        assert sum(name=='玩法_pve_navigation_friend_overlay' for _,name in calls)==2
    f._arena_menu_call(run)
    assert not s.calls


def test_cached_negative_does_not_waive_freshness_or_cancellation():
    s,f,l,calls=setup()
    def run():
        f.capture();arena_daily._safe(f)
        s.clock=1.701
        with pytest.raises(StalePreAction):f.fresh_ready(pre_action=True)
        s.cancel=True
        with pytest.raises(RuntimeError,match='已停止'):arena_daily._safe(f)
    f._arena_menu_call(run)
    assert not s.calls and not l.snapshot()['actions']
