"""A complete queue frame retires only the unknown-entry grace period."""
import pytest
from ninja_daily.visual_flow import FlowStopped
from test_three_v_three_queue import waiting


@pytest.mark.parametrize('cost_node',['3v3_queue_beginner','3v3_queue_difficult'])
def test_complete_queue_with_slow_recognition_waits_for_real_destination(cost_node):
    s,f,j=waiting();original=f.recognize;queries=[]
    def reco(name,image):
        queries.append((image,name))
        if image=='queued' and name=='玩法_'+cost_node:s.clock+=3.1
        return original(name,image)
    def pause():s.clock+=.4;s.scene='arrived'
    f.recognize=reco;f.pause=pause
    f.queue('3v3',20)
    assert s.clock>=3.5 and not s.calls and not j.receipts
    assert ('queued','玩法_3v3_map_page') not in queries


def test_known_queue_never_extends_original_total_wait():
    s,f,j=waiting();original=f.recognize
    def reco(name,image):
        if name=='玩法_3v3_queue_beginner':s.clock=20
        return original(name,image)
    f.recognize=reco
    with pytest.raises(FlowStopped,match='等待超时'):f.queue('3v3',20)
    assert not s.calls and not j.receipts and s.deadline==100


def test_unknown_initial_frame_keeps_three_second_bound():
    s,f,j=waiting();s.scene='blank';original=f.recognize
    def reco(name,image):
        if name=='玩法_3v3_queue_beginner':s.clock=3.1
        return original(name,image)
    f.recognize=reco
    with pytest.raises(FlowStopped,match='过渡'):f.queue('3v3',20)
    assert not s.calls and not j.receipts
