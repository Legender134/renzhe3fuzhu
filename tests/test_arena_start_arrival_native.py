"""Recorded post-ACK preparation must not enter the broader combat guards."""
import time,json
from types import SimpleNamespace
import pytest
from test_narrow_result_visuals import native,base_native,graph
from test_gameplay_visuals import frame,in_native_context

DEPART='goal_arena_low_result_fixed_failure.png'
HUD='goal_arena_low_result_fixed_observe_01.png'


def test_native_departure_is_not_surface_or_a_navigation_revive_dialog(native):
    def check(reco):
        rows={}
        for name in ('arena_prep_title','arena_start_text','arena_prep','arena_surface','narrow_fast_revive',
                     'pve_navigation_friend_overlay','pve_navigation_pause_dialog',
                     'pve_navigation_unknown_dialog','pve_navigation_pve_revive'):
            result=reco('玩法_'+name,frame(DEPART));rows[name]=dict(hit=result.hit,raw=result.raw_detail)
        print('arena-departure-all-leaves',json.dumps(rows,ensure_ascii=False),flush=True)
        assert rows['narrow_fast_revive']['hit'] is True
        assert rows['arena_surface']['hit'] is False
        assert all(rows[name]['hit'] is False for name in rows if name.startswith('pve_navigation_'))
        assert reco('玩法_arena_surface',frame(HUD)).hit is True
    in_native_context(native,frame(DEPART),check)


def test_native_departure_wait_restores_scope_then_fresh_control_with_preserved_start(native):
    from ninja_daily.duel_modes import GameplayFlow
    from ninja_daily.combat import BattleFlow
    from ninja_daily.callbacks import GuardedContext
    from ninja_daily.budget import BudgetLedger,resolve_resource_plan
    class EndAfterAction(Exception):pass
    # The observed post-start surface has dim controls. A separate recorded
    # white-control frame exercises the next fresh battle action; this is a
    # test sequence, not a claim that these captures are one real chronology.
    pictures=[frame(DEPART),frame(HUD),frame('goal_capped_arena_first_observe.png')]
    class Session:
        def __init__(self):self.index=0;self.count=0;self.calls=[];self.deadline=time.monotonic()+20
        def ready(self,*a):
            if time.monotonic()>=self.deadline:raise RuntimeError('deadline')
        def capture(self):
            if self.calls:raise EndAfterAction()
            self.count+=1
            self.index=min(self.count-1,2)
            return pictures[self.index]
        def click(self,*args):self.calls.append((self.index,args));return True
        def swipe(self,*args):return self.click(*args)
        def block_gestures(self,reason):raise RuntimeError(reason)
    def check(reco):
        s=Session();seen=[]
        def recognition(name,image):seen.append((s.index,name));return reco(name,image)
        ctx=GuardedContext(SimpleNamespace(run_recognition=recognition),s)
        ledger=BudgetLedger({'rice':1},plan=resolve_resource_plan({'arena':{'最多完成局数':'1'}}))
        ledger.reserve('arena','rice',1) # Explicit already-spent/ACK precondition, not another start.
        before=ledger.snapshot()
        f=GameplayFlow(s,ctx.run_recognition,ledger=ledger,pause=lambda:None);f.starts=1
        original=f.recognize;start=time.monotonic()
        f._arena_menu_call(f._wait_arena_start)
        assert f.recognize is original and not s.calls and f.cache==f.details=={}
        assert not any(index==0 and name=='玩法_narrow_fast_revive' for index,name in seen)
        with pytest.raises(EndAfterAction):BattleFlow(f).run('arena',seconds=15)
        assert len(s.calls)==1 and s.calls[0][0]==2
        assert f.starts==1 and f.completed==0 and ledger.snapshot()==before
        assert not any(row.get('kind')=='settlement' for row in f.evidence)
        assert (2,'玩法_narrow_fast_revive') in seen
        print('arena-departure-then-fresh-control',time.monotonic()-start,s.calls,flush=True)
    in_native_context(native,pictures[0],check)
