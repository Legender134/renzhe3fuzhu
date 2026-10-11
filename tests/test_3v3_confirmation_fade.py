"""Immediate matching bypasses the queue ribbon, not the complete ready gate."""
import pytest
from ninja_daily.visual_flow import FlowStopped
from test_three_v_three_queue import waiting


def test_known_confirmation_ends_initial_unknown_grace_without_a_click():
    s,f,j=waiting();s.scene='fade';s.scenes['fade']={'3v3_confirmation'}
    original=f.recognize
    def recognize(n,image):
        if n=='玩法_3v3_confirmation':s.clock+=3.1
        return original(n,image)
    f.recognize=recognize
    def pause():s.clock+=.4;s.scene='arrived'
    f.pause=pause
    f.queue('3v3',60)
    assert s.clock>=3.5 and not s.calls and not j.receipts


def test_confirmation_has_fixed_twenty_second_wait_and_never_retries_match():
    s,f,j=waiting();s.scene='fade';s.scenes['fade']={'3v3_confirmation'}
    with pytest.raises(FlowStopped,match='过渡'):f.queue('3v3',60)
    assert 20<=s.clock<20.5 and not s.calls and not j.receipts


def test_confirmation_wait_never_extends_original_total_deadline():
    s,f,j=waiting();s.scene='fade';s.scenes['fade']={'3v3_confirmation'}
    with pytest.raises(FlowStopped):f.queue('3v3',5)
    assert 5<=s.clock<5.5 and not s.calls and not j.receipts


@pytest.mark.parametrize('surface',['title_only','count_only','unknown'])
def test_partial_confirmation_keeps_initial_unknown_bound(surface):
    s,f,j=waiting();s.scene=surface;name={
        'title_only':'3v3_ready_title','count_only':'3v3_ready_count','unknown':'unrelated'
    }[surface]
    s.scenes[surface]={name}
    with pytest.raises(FlowStopped):f.queue('3v3',60)
    assert 3<=s.clock<3.5 and not s.calls and not j.receipts


def test_complete_immediate_ready_ends_only_initial_unknown_grace():
    s,f,j=waiting();s.scene='arrived';original=f.recognize
    def recognize(n,image):
        if n=='玩法_3v3_ready':s.clock=3.1
        return original(n,image)
    f.recognize=recognize
    f.queue('3v3',60)
    assert not s.calls and not j.receipts


@pytest.mark.parametrize('mode',['beginner_public','difficult_public'])
def test_s29_flame_map_is_a_full_destination_for_either_supported_difficulty(mode):
    s,f,j=waiting(mode);s.scene='map'
    s.scenes['map']={'3v3_map_page','map_炎之窟',
                     'beginner' if mode=='beginner_public' else 'difficult'}
    f.queue('3v3',60)
    assert not s.calls and not j.receipts
