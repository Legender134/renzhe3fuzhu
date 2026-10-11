"""Current empty moon background then an older recorded complete arena surface."""
import json,time
from types import SimpleNamespace
from test_narrow_result_visuals import native,base_native,graph
from test_gameplay_visuals import frame,in_native_context

BACKGROUND='goal_arena_ring_live_failure.png'
SURFACE='goal_arena_low_result_fixed_observe_01.png'
GUARDS=('pve_navigation_friend_overlay','pve_navigation_pause_dialog',
        'pve_navigation_unknown_dialog','pve_navigation_pve_revive')


def test_native_current_background_is_not_surface_and_keeps_all_menu_guards(native):
    def check(reco):
        for file,expected in ((BACKGROUND,False),(SURFACE,True)):
            image=frame(file);rows={}
            for name in (*GUARDS,'arena_surface'):
                result=reco('玩法_'+name,image);rows[name]=dict(hit=result.hit,raw=result.raw_detail)
            print('arena-empty-loading-leaves',file,json.dumps(rows,ensure_ascii=False),flush=True)
            assert all(rows[name]['hit'] is False for name in GUARDS)
            assert rows['arena_surface']['hit'] is expected
    in_native_context(native,frame(BACKGROUND),check)


def test_native_readonly_current_background_then_recorded_surface_preserves_start(native):
    from ninja_daily.duel_modes import GameplayFlow
    from ninja_daily.callbacks import GuardedContext
    from ninja_daily.budget import BudgetLedger,resolve_resource_plan
    # Different runs, deliberately assembled for the arrival transition.
    pictures=[frame(BACKGROUND),frame(SURFACE)]
    class Session:
        def __init__(self):self.index=0;self.count=0;self.deadline=time.monotonic()+20
        def ready(self,*a):
            if time.monotonic()>=self.deadline:raise RuntimeError('deadline')
        def capture(self):
            self.index=min(self.count,1);self.count+=1;return pictures[self.index]
        def click(self,*args):raise AssertionError('read-only arrival clicked')
        def swipe(self,*args):raise AssertionError('read-only arrival swiped')
        def block_gestures(self,reason):raise RuntimeError(reason)
    def check(reco):
        s=Session();original_deadline=s.deadline;reads=[]
        def recognize(name,image):reads.append((s.index,name));return reco(name,image)
        ctx=GuardedContext(SimpleNamespace(run_recognition=recognize),s)
        ledger=BudgetLedger({'rice':1},plan=resolve_resource_plan({'arena':{'最多完成局数':'1'}}))
        ledger.reserve('arena','rice',1) # Explicit already-spent / ACK precondition.
        before=ledger.snapshot();f=GameplayFlow(s,ctx.run_recognition,ledger=ledger,pause=lambda:None)
        f.starts=1;original=f.recognize;start=time.monotonic()
        result=f._arena_menu_call(f._wait_arena_start)
        assert result is pictures[1] and s.count==2
        assert {name for _,name in reads}=={'玩法_'+name for name in (*GUARDS,'arena_surface')}
        assert f.starts==1 and f.completed==0 and not f.evidence and ledger.snapshot()==before
        assert f.recognize is original and f.cache==f.details=={} and s.deadline==original_deadline
        print('arena-empty-loading-to-surface-readonly',time.monotonic()-start,reads,flush=True)
    in_native_context(native,pictures[0],check)
