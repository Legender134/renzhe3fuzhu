import time
from types import SimpleNamespace
from test_narrow_result_visuals import native,base_native,graph
from test_gameplay_visuals import frame,in_native_context


def test_actual_weili_cut_in_gets_no_gesture_before_new_hud_and_result(native,tmp_path):
    from ninja_daily.combat import BattleFlow
    from ninja_daily.duel_modes import GameplayFlow
    from ninja_daily.callbacks import GuardedContext
    from ninja_daily.journal import Journal
    images=[frame(n) for n in ('sep22-narrow-r21b-2.png','sep22-narrow-r24b-2.png',
        'sep22-narrow-r23-2.png','goal_narrow_ready_current.png',
        'goal_narrow_result_progress_stable.png','goal_narrow_final_result_stable.png')]
    class Session:
        index=0;cut_seen=False
        def __init__(self):self.calls=[];self.deadline=time.monotonic()+30
        def ready(self,*a):
            if time.monotonic()>=self.deadline:raise RuntimeError('deadline')
        def capture(self):
            if self.index==1:
                if self.cut_seen:self.index=2
                else:self.cut_seen=True
            return images[self.index]
        def click(self,*a):
            self.calls.append(self.index);self.index+=1;return True
        def swipe(self,*a):return self.click(*a)
        def block_gestures(self,r):raise AssertionError(r)
    def check(reco):
        s=Session();j=Journal(tmp_path/'journal');j.start_run({'tasks':['narrow']})
        context=GuardedContext(SimpleNamespace(run_recognition=reco),s)
        f=GameplayFlow(s,context.run_recognition,journal=j,pause=lambda:None)
        BattleFlow(f).run('narrow',seconds=30)
        assert s.calls==[0,2,3,4] and s.index==5
        assert len(j.data['receipts'])==1
    in_native_context(native,images[0],check)
