"""Actual sliding-in frame must remain read-only until the solo room is full."""
import time
from types import SimpleNamespace
import pytest
from test_narrow_result_visuals import native,base_native,graph
from test_gameplay_visuals import frame,in_native_context

SLIDING='goal_3v3_fast_guards_failure.png'
STABLE='goal_3v3_fast_guards_observe_01.png'


def test_native_matching_header_is_not_complete_solo_arrival(native):
    def check(reco):
        for file,expected in ((SLIDING,False),(STABLE,True)):
            image=frame(file)
            header=reco('玩法_3v3_matching_page',image);solo=reco('玩法_3v3_solo_team',image)
            print('solo-arrival-truth',file,header.hit,solo.hit,solo.raw_detail,flush=True)
            assert header.hit is True and solo.hit is expected
    in_native_context(native,frame(SLIDING),check)


@pytest.mark.parametrize('returning',[False,True])
def test_native_entry_waits_readonly_for_sliding_room_then_fresh_matches(native,returning):
    from ninja_daily.duel_modes import GameplayFlow
    from ninja_daily.callbacks import GuardedContext
    hall='goal_3v3_team_exit_lobby_stable.png' if returning else 'goal_3v3_solo_fixed_failure.png'
    pictures=[frame(hall),frame(SLIDING),frame(STABLE)]
    class QueueReached(Exception):pass
    class Session:
        def __init__(self):self.index=0;self.counts={};self.calls=[];self.deadline=time.monotonic()+20
        def ready(self,*a):
            if time.monotonic()>=self.deadline:raise RuntimeError('deadline')
        def capture(self):
            self.counts[self.index]=self.counts.get(self.index,0)+1
            if self.index==1 and self.counts[1]>1:self.index=2
            return pictures[self.index]
        def click(self,x,y):
            self.calls.append((self.index,x,y))
            if self.index==0:self.index=1
            elif self.index!=2:raise AssertionError('sliding frame dispatched a gesture')
            return True
        def block_gestures(self,reason):raise RuntimeError(reason)
    def check(reco):
        s=Session();ctx=GuardedContext(SimpleNamespace(run_recognition=reco),s)
        f=GameplayFlow(s,ctx.run_recognition,pause=lambda:None)
        def boundary(task,wait):
            assert task=='3v3' and f.starts==1 and not f.three_v_three_return_safe
            raise QueueReached()
        f.queue=boundary;start=time.monotonic()
        with pytest.raises(QueueReached):f.team_prepare({'mode':'beginner_public','room_wait_seconds':60,'maps':['樱之谷']})
        assert [call[0] for call in s.calls]==[0,2] and s.counts[1]==2
        assert f.completed==0 and not f.evidence
        print('solo-arrival-full-fresh',returning,time.monotonic()-start,s.calls,flush=True)
    in_native_context(native,pictures[0],check)
