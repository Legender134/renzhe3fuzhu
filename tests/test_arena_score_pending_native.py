"""Recorded complete card proof and original final reproof, without device input."""
import json,time
from types import SimpleNamespace
from test_arena_score_pending import CURRENT,FINAL,PARTS,graph
from test_narrow_result_visuals import native,base_native
from test_gameplay_visuals import frame,in_native_context

def test_native_recorded_card_waits_but_is_not_settlement_or_dismiss(native):
    image=frame(CURRENT)
    def check(reco):
        for name in PARTS:
            r=reco('玩法_'+name,image)
            print('pending-leaf',name,r.hit,json.dumps(r.raw_detail,ensure_ascii=False),flush=True)
            assert r.hit is True
        assert reco('玩法_arena_result_score_pending',image).hit is True
        for name in ('arena_result_score_animation','arena_result_classic_score','arena_settlement','arena_dismiss'):
            assert reco('玩法_'+name,image).hit is False
        final=frame(FINAL)
        assert reco('玩法_arena_result_classic_score',final).hit is True
        assert reco('玩法_arena_dismiss',final).hit is True
    in_native_context(native,image,check)

def test_native_card_requires_each_complete_field_and_rejects_other_pages(native,graph):
    image=frame(CURRENT)
    def check(reco):
        for name in PARTS:
            x,y,w,h=graph['玩法_'+name]['recognition']['param']['roi']
            masked=image.copy();masked[y:y+h,x:x+w]=0
            assert reco('玩法_arena_result_score_pending',masked).hit is False,name
        for file in ('goal_arena_first_settlement.png','goal_arena_first_final_result.png',
                     'goal_arena_score_model_failure.png','goal_black_frame_live2.png',
                     'shop_d_dialog.png','goal_narrow_final_result_stable.png',
                     'expanded_arena_fix9_progress.png'):
            hit=reco('玩法_arena_result_score_pending',frame(file)).hit
            print('pending-other-page',file,hit,flush=True);assert hit is False
    in_native_context(native,image,check)

def test_native_result_scope_waits_for_two_fresh_final_frames_without_control_or_budget_change(native):
    from ninja_daily.combat import BattleFlow
    from ninja_daily.duel_modes import GameplayFlow
    from ninja_daily.callbacks import GuardedContext
    from ninja_daily.budget import BudgetLedger
    pictures={'pending':frame(CURRENT),'final':frame(FINAL)}
    def check(reco):
        captures=[];proofs=[];calls=[];receipts=[];started=time.monotonic()
        ledger=BudgetLedger({'rice':1});ledger.reserve('arena','rice',1);before=ledger.snapshot()
        class Session:
            deadline=started+12
            def ready(self,*a):
                if time.monotonic()>=self.deadline:raise RuntimeError('session deadline')
            def capture(self):
                elapsed=time.monotonic()-started
                key='pending' if elapsed<3.2 else 'final'
                captures.append(dict(scene=key,seconds=round(elapsed,4)));return pictures[key]
            def click(self,*a):calls.append(a);raise AssertionError('readonly card cannot click')
            def swipe(self,*a):calls.append(a);raise AssertionError('readonly card cannot swipe')
            def block_gestures(self,reason):raise AssertionError(reason)
        session=Session();deadline=session.deadline
        def measured(name,image):
            r=reco(name,image);proofs.append((len(captures),name,r.hit));return r
        journal=SimpleNamespace(record_receipt=lambda task,image,label:
            (receipts.append(dict(task=task,label=label,frame=len(captures),scene=captures[-1]['scene'])) or {'label':label}))
        context=GuardedContext(SimpleNamespace(run_recognition=measured),session)
        flow=GameplayFlow(session,context.run_recognition,journal=journal,ledger=ledger,pause=lambda:time.sleep(.08))
        flow.starts=1;original=flow.recognize;b=BattleFlow(flow)
        b._run=lambda *a,**kw:b._arena_results(session.deadline,battle_seen=True)
        try:b.run('arena')
        finally:print('pending-production-flow',json.dumps(dict(captures=captures,proofs=proofs,
            calls=calls,receipts=receipts,seconds=round(time.monotonic()-started,4)),ensure_ascii=False),flush=True)
        assert not calls and receipts==[dict(task='arena',label='settlement',frame=len(captures),scene='final')]
        assert [x['scene'] for x in captures[-2:]]==['final','final'] and captures[-2]['seconds']>=3.2
        assert ledger.snapshot()==before and flow.starts==1 and flow.completed==0 and session.deadline==deadline
        guards={'玩法_'+n for n in ('pve_navigation_pause_dialog','pve_navigation_unknown_dialog',
            'pve_navigation_friend_overlay','pve_fast_death','narrow_fast_revive','pve_fast_card_shop','relay_selector')}
        for index in range(1,len(captures)+1):assert guards<={name for i,name,hit in proofs if i==index}
        assert flow.recognize==original and not flow.cache and not flow.details and flow.frame_consumed
    in_native_context(native,pictures['pending'],check)
