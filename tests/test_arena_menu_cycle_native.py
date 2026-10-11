"""Real saved menu frames through fresh guards; host capture/input remain fake."""
import time
from types import SimpleNamespace
from test_narrow_result_visuals import native,base_native,graph
from test_gameplay_visuals import frame,in_native_context


def test_native_arena_home_waits_for_each_destination_with_no_repeated_back(native):
    from ninja_daily.duel_modes import GameplayFlow
    from ninja_daily.callbacks import GuardedContext
    images=[frame(n) for n in ('goal_arena_home_node_failure.png','duel_hall.png','goal_unknown_ready_home.png')]
    class Session:
        def __init__(self):
            self.index=0;self.pending=False;self.left=0;self.calls=[];self.captures=[]
            self.deadline=time.monotonic()+15
        def ready(self,*a):
            if time.monotonic()>=self.deadline:raise RuntimeError('deadline')
        def capture(self):
            if self.pending:
                if self.left:self.left-=1
                else:self.index+=1;self.pending=False
            self.captures.append(self.index);return images[self.index]
        def click(self,x,y):
            assert not self.pending,'a second back before the destination'
            self.calls.append((self.index,x,y));self.pending=True;self.left=2
            return True
        def block_gestures(self,reason):raise RuntimeError(reason)
    def check(reco):
        s=Session();seen=[];ages=[];context=GuardedContext(SimpleNamespace(run_recognition=reco),s)
        def recognition(name,image):seen.append((len(s.captures),name));return context.run_recognition(name,image)
        f=GameplayFlow(s,recognition,pause=lambda:None);original=f.recognize;deadline=s.deadline
        click=s.click
        def timed(x,y):ages.append(time.monotonic()-f.captured_at);return click(x,y)
        s.click=timed;f.home('arena')
        assert len(s.calls)==2 and [c[0] for c in s.calls]==[0,1] and s.index==2
        assert s.captures==[0,0,0,0,1,1,1,1,2]
        assert max(ages)<=1.7 and f.recognize is original and not f.cache and not f.details
        assert s.deadline==deadline and not f.starts and not f.completed and not f.evidence
        assert not any(name=='玩法_arena_lobby' for _,name in seen)
        print('arena-menu-home-native',dict(calls=s.calls,captures=s.captures,ages=ages),flush=True)
    in_native_context(native,images[0],check)
