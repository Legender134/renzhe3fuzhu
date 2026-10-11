"""Countdown response must not be delayed by unrelated destination probes."""
import pytest
from test_three_v_three_queue import waiting
from ninja_daily.visual_flow import FlowStopped


def test_complete_ready_returns_without_scanning_queue_or_map():
    s,f,j=waiting();s.scene='arrived';original=f.recognize;queries=[]
    def reco(name,image):
        queries.append(name)
        if name in ('玩法_3v3_map_page','玩法_3v3_queue_beginner','玩法_3v3_queue_difficult'):
            pytest.fail('unrelated recognition delays ready countdown')
        return original(name,image)
    f.recognize=reco;f.queue('3v3',20)
    assert not s.calls and not j.receipts


@pytest.mark.parametrize('hazard',['friend_overlay','pause_dialog','unknown_dialog','navigation_revive'])
def test_prepare_new_frame_hazard_blocks_even_complete_button(hazard):
    s,f,j=waiting();s.scene='arrived';s.scenes['arrived'].update(('3v3_prepare',hazard))
    with pytest.raises(FlowStopped):
        f.act('3v3_prepare',priority_guard=(f._three_v_three_safe,'safe'))
    assert not s.calls and not j.receipts


def test_acknowledged_ready_can_wait_without_clickable_button_then_reach_map():
    s,f,j=waiting();s.scene='confirmed';s.scenes['confirmed']={'3v3_confirmation'}
    s.scenes['map']={'3v3_map_page'}
    def pause():
        s.clock+=.4
        if s.clock>=5:s.scene='map'
    f.pause=pause;f._wait_three_v_three_map()
    assert s.clock>=5 and not s.calls and not j.receipts


@pytest.mark.parametrize('scene,deadline,expected',[('confirmed',100,20),('blank',100,3),('confirmed',2,2)])
def test_after_prepare_wait_is_bounded_and_never_reclicks(scene,deadline,expected):
    s,f,j=waiting();s.scene=scene;s.deadline=deadline
    s.scenes['confirmed']={'3v3_confirmation'}
    with pytest.raises(FlowStopped):f._wait_three_v_three_map()
    assert expected<=s.clock<expected+.5 and s.deadline==deadline
    assert not s.calls and not j.receipts


def test_cooldown_skips_match_and_returns_home():
    from test_duel_modes import make
    s,f,p,j,l=make('3v3');s.scenes['3v3'].add('3v3_cooldown')
    result=f.run(p)
    assert result['state']=='skipped' and '冷却' in result['reason']
    assert s.scene=='home' and f.starts==f.completed==0 and not j.receipts
    assert all(action!='3v3_join' for _,action in s.calls)
