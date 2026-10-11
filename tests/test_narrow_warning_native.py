"""Real WARNING frame and components; host captures/gestures remain fake."""
import time
from types import SimpleNamespace
import numpy as np
import pytest
from test_narrow_result_visuals import native,base_native,graph
from test_gameplay_visuals import frame,in_native_context

WARNING='goal_narrow_blood_failure-2.png'


@pytest.mark.parametrize('file',[WARNING,'sep22-narrow-r20-2.png'])
def test_native_warning_requires_word_red_and_both_bars(native,file):
    image=frame(file)
    def check(reco):
        assert reco('玩法_narrow_warning',image).hit
        assert reco('玩法_narrow_intro',image).hit
        masks=[]
        for x,y,w,h in ((3,4,12,52),(1265,4,12,52)):
            masked=image.copy();masked[y:y+h,x:x+w]=0;masks.append(masked)
        masked=image.copy();area=masked[100:450,150:1220]
        area[np.all(area>=220,axis=2)]=0;masks.append(masked)
        masked=image.copy();area=masked[100:560,170:1200];rgb=area[:,:,[2,1,0]]
        area[np.all((rgb>=np.array([150,0,0]))&(rgb<=np.array([255,100,110])),axis=2)]=0
        masks.append(masked)
        for index,masked in enumerate(masks):
            assert not reco('玩法_narrow_intro',masked).hit,index
        for file in ('goal_narrow_results_observe_02.png','goal_narrow_results_observe_03.png',
                     'goal_narrow_final_result_stable.png','expanded_arena_fix9_paused.png'):
            assert not reco('玩法_narrow_warning',frame(file)).hit,file
    in_native_context(native,image,check)


def test_native_warning_waits_for_new_boss_hud_and_only_final_result_is_saved(native,tmp_path):
    from ninja_daily.combat import BattleFlow
    from ninja_daily.duel_modes import GameplayFlow
    from ninja_daily.callbacks import GuardedContext
    from ninja_daily.journal import Journal
    images=[frame(file) for file in (WARNING,'goal_narrow_results_observe_03.png',
        'goal_narrow_ready_current.png','goal_narrow_result_progress_stable.png',
        'goal_narrow_final_result_stable.png','goal_narrow_post_result_stable.png')]
    class Session:
        def __init__(self):
            self.index=0;self.captured_warning=False;self.calls=[];self.first_hud=None
            self.deadline=time.monotonic()+30
        def ready(self,*a):
            if time.monotonic()>=self.deadline:raise RuntimeError('deadline')
        def capture(self):
            if self.index==0:
                if self.captured_warning:self.index=1
                else:self.captured_warning=True
            if self.index==1 and self.first_hud is None:self.first_hud=time.monotonic()
            return images[self.index]
        def click(self,x,y):
            self.calls.append((self.index,x,y,time.monotonic()-self.first_hud))
            self.index+=1;return True
        def swipe(self,*a):return self.click(*a[:2])
        def block_gestures(self,r):raise RuntimeError(r)
    def check(reco):
        session=Session();journal=Journal(tmp_path/'journal');journal.start_run({'tasks':['narrow']})
        context=GuardedContext(SimpleNamespace(run_recognition=reco),session)
        flow=GameplayFlow(session,context.run_recognition,journal=journal,pause=lambda:None)
        battle=BattleFlow(flow);battle.run('narrow',seconds=30,intro=('narrow_intro',))
        assert session.index==4 and len(journal.data['receipts'])==1
        assert session.calls[0][0]==1 and session.calls[0][3]<=1.7
        assert all(index!=0 for index,*_ in session.calls)
        battle.dismiss_narrow_result()
        assert session.index==5 and reco('玩法_narrow_lobby',images[5]).hit
        print('warning-full-chain',session.calls,flush=True)
    in_native_context(native,images[0],check)
