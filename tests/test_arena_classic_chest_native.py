"""Recorded classic chest production proof and fresh dispatch; fake input only."""
import json,time
from types import SimpleNamespace
from test_narrow_result_visuals import native,base_native,graph
from test_gameplay_visuals import frame,in_native_context

CURRENT='goal_arena_score_animation_natural_end.png'
FINAL='goal_arena_score_animation_manual_chest.png'


def test_native_classic_chest_requires_all_five_fields_and_rejects_other_pages(native,graph):
    image=frame(CURRENT);target='玩法_arena_result_classic_chest'
    def check(reco):
        rows=[]
        for name in graph[target]['recognition']['param']['all_of']:
            result=reco(name,image);rows.append(dict(name=name,hit=result.hit,raw=result.raw_detail))
            assert result.hit is True,name
            x,y,w,h=graph[name]['recognition']['param']['roi']
            masked=image.copy();masked[y:y+h,x:x+w]=0
            assert reco('玩法_arena_result_chest',masked).hit is False,name
        for name in (target,'玩法_arena_result_chest','玩法_arena_result_chest_confirm'):
            assert reco(name,image).hit is True,name
        assert reco('玩法_arena_settlement',image).hit is False
        assert reco('玩法_arena_dismiss',image).hit is False
        for file in (FINAL,'goal_arena_small_green_failure.png','goal_arena_small_green_current.png',
                     'goal_arena_score_animation_failure.png','goal_arena_first_settlement.png',
                     'goal_arena_first_final_result.png','shop_d_dialog.png','goal_family_blessing_actual_reward_current.png'):
            assert reco(target,frame(file)).hit is False,file
        assert reco('玩法_arena_result_chest',frame('goal_arena_first_settlement.png')).hit is True
        print('classic-chest-production-leaves',json.dumps(rows,ensure_ascii=False),flush=True)
    in_native_context(native,image,check)


def test_native_classic_chest_fresh_confirm_then_two_final_reads_and_lobby(native,tmp_path):
    from ninja_daily.combat import BattleFlow
    from ninja_daily.duel_modes import GameplayFlow
    from ninja_daily.callbacks import GuardedContext
    from ninja_daily.journal import Journal
    from ninja_daily.budget import BudgetLedger
    images=[frame(n) for n in (CURRENT,FINAL,'arena_stable.png')]
    class Session:
        def __init__(self):self.index=0;self.calls=[];self.captures=[];self.deadline=time.monotonic()+12
        def ready(self,*a):
            if time.monotonic()>=self.deadline:raise RuntimeError('deadline')
        def capture(self):self.captures.append(self.index);return images[self.index]
        def click(self,x,y):self.calls.append((self.index,x,y));self.index+=1;return True
        def block_gestures(self,r):raise RuntimeError(r)
    def check(reco):
        s=Session();journal=Journal(tmp_path/'journal');journal.start_run({'tasks':['arena']})
        ledger=BudgetLedger({'rice':1});ledger.reserve('arena','rice',1);before=ledger.snapshot()
        context=GuardedContext(SimpleNamespace(run_recognition=reco),s)
        f=GameplayFlow(s,context.run_recognition,journal=journal,ledger=ledger,pause=lambda:None)
        b=BattleFlow(f);ages=[];fresh=f.fresh_ready;original_deadline=s.deadline
        def timed(*a,**kw):
            value=fresh(*a,**kw);ages.append(f.now()-f.captured_at);return value
        f.fresh_ready=timed
        # Earlier current-run HUD is the supplied entry precondition; this
        # exercises actual result scope and graph, not a live Android battle.
        b._run=lambda *a,**kw:b._arena_results(s.deadline,battle_seen=True)
        assert b.run('arena')==1
        assert s.captures[-2:]==[1,1]
        assert [r['label'] for r in journal.data['receipts']]==['reward','settlement']
        b.finish_arena_result()
        assert s.index==2 and [r[0] for r in s.calls]==[0,1]
        # Each gesture checks freshness before dispatch and again at its gate.
        assert all(age<=1.7 for age in ages) and len(ages)==4
        assert ledger.snapshot()==before and s.deadline==original_deadline
        print('classic-chest-production-flow',dict(ages=ages,calls=s.calls,captures=s.captures,
              ledger_unchanged=True,deadline_unchanged=True),flush=True)
    in_native_context(native,images[0],check)
