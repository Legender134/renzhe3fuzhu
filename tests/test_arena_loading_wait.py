"""After one acknowledged start, wait read-only for surface within 45 seconds."""
from types import SimpleNamespace
import pytest
from test_duel_modes import make
from test_arena_start_arrival import GUARDS
from ninja_daily.visual_flow import FlowStopped


def waiting(arrive_at=6,deadline=100):
    s,f,p,j,ledger=make('arena');s.scene='background';s.scenes['background']=set()
    s.deadline=deadline;f.starts=1;ledger.reserve('arena','rice',1)
    before=ledger.snapshot();reads=[];capture=s.capture;recognize=f.recognize
    def next_frame():
        if s.clock>=arrive_at:s.scene='run'
        return capture()
    def read(name,image):
        reads.append((image,name));return recognize(name,image)
    s.capture=next_frame;f.recognize=read
    return s,f,j,ledger,before,reads


@pytest.mark.parametrize('arrive_at',[4,8,14,20,40])
def test_empty_loading_can_outlast_three_seconds_without_another_start(arrive_at):
    s,f,j,l,before,reads=waiting(arrive_at)
    original=f.recognize;f._arena_menu_call(f._wait_arena_start)
    assert s.scene=='run' and arrive_at<=s.clock<45 and not s.calls
    assert f.starts==1 and f.completed==0 and not j.receipts and l.snapshot()==before
    assert f.recognize is original and f.cache==f.details=={}


def test_entire_wait_only_reads_four_guards_and_complete_surface():
    s,f,j,l,before,reads=waiting(1)
    f._arena_menu_call(f._wait_arena_start)
    allowed={'玩法_'+name for name in GUARDS.values()}|{'玩法_arena_surface'}
    assert {name for _,name in reads}==allowed
    assert not s.calls and l.snapshot()==before


@pytest.mark.parametrize('deadline',[None,100,2])
def test_background_does_not_extend_forty_five_seconds_or_original_deadline(deadline):
    s,f,j,l,before,reads=waiting(100,deadline)
    with pytest.raises(FlowStopped,match='超时'):f._arena_menu_call(f._wait_arena_start)
    end=2 if deadline==2 else 45
    assert end<=s.clock<end+.5 and not s.calls and l.snapshot()==before
    assert f.starts==1 and f.completed==0 and not j.receipts and s.deadline==deadline


@pytest.mark.parametrize('name',GUARDS.values())
@pytest.mark.parametrize('hit',[True,None,1])
def test_guards_remain_strict_on_background_and_before_surface(name,hit):
    s,f,j,l,before,reads=waiting(6);original=f.recognize
    def read(node,image):
        if s.clock>=4 and node=='玩法_'+name:return SimpleNamespace(hit=hit,box=None)
        return original(node,image)
    f.recognize=read
    with pytest.raises(FlowStopped):f._arena_menu_call(f._wait_arena_start)
    assert 4<=s.clock<6 and not s.calls and not j.receipts and l.snapshot()==before


def test_surface_recognition_crossing_local_deadline_does_not_return_success():
    s,f,j,l,before,reads=waiting(0);original=f.recognize
    def late(node,image):
        result=original(node,image)
        if node=='玩法_arena_surface':s.clock=45
        return result
    f.recognize=late
    with pytest.raises(FlowStopped,match='超时'):f._arena_menu_call(f._wait_arena_start)
    assert not s.calls and not j.receipts and l.snapshot()==before


def test_no_clock_progress_still_stops_at_129_polls():
    s,f,j,l,before,reads=waiting(100);f.pause=lambda:None
    with pytest.raises(FlowStopped,match='轮询'):f._arena_menu_call(f._wait_arena_start)
    assert sum(name=='玩法_arena_surface' for _,name in reads)==129
    assert not s.calls and not j.receipts and l.snapshot()==before
