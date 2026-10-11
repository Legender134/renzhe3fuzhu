"""Production graph and result scope replay; no Android capture or input."""
import json,time
from types import SimpleNamespace
from test_arena_score_animation import CURRENT,FINAL,PARTS,graph
from test_narrow_result_visuals import native,base_native
from test_gameplay_visuals import frame,in_native_context

def test_native_bonus_has_all_five_original_and_new_fields(native):
    image=frame(CURRENT)
    def check(reco):
        for name in PARTS:
            r=reco('玩法_'+name,image)
            print('arena-bonus-leaf',name,r.hit,json.dumps(r.raw_detail,ensure_ascii=False),flush=True)
            assert r.hit is True
        assert reco('玩法_arena_result_score_animation',image).hit is True
        assert reco('玩法_arena_settlement',image).hit is False
        assert reco('玩法_arena_dismiss',image).hit is False
    in_native_context(native,image,check)

def test_native_bonus_rejects_each_missing_field_and_recorded_other_pages(native,graph):
    image=frame(CURRENT)
    def check(reco):
        rows=[]
        for name in PARTS:
            x,y,w,h=graph['玩法_'+name]['recognition']['param']['roi']
            masked=image.copy();masked[y:y+h,x:x+w]=0
            hit=reco('玩法_arena_result_score_animation',masked).hit;rows.append((name,hit));assert hit is False
        only=image.copy();only[:]=0;only[285:340,195:530]=image[285:340,195:530]
        assert reco('玩法_arena_result_score_animation',only).hit is False
        for file in (FINAL,'goal_arena_first_score_page.png','goal_arena_first_settlement.png',
                     'goal_arena_first_final_result.png','goal_arena_first_final_stable.png',
                     'goal_arena_first_passive_end.png','goal_arena_score_model_failure.png',
                     'goal_black_frame_live2.png','shop_d_dialog.png'):
            hit=reco('玩法_arena_result_score_animation',frame(file)).hit;rows.append((file,hit));assert hit is False
        assert reco('玩法_arena_result_classic_score',frame(FINAL)).hit is True
        print('arena-bonus-negative-matrix',json.dumps(rows,ensure_ascii=False),flush=True)
    in_native_context(native,image,check)

def test_native_real_arena_scope_waits_over_three_seconds_then_receipts_only_two_final_frames(native):
    from ninja_daily.combat import BattleFlow
    from ninja_daily.duel_modes import GameplayFlow
    from ninja_daily.callbacks import GuardedContext
    from ninja_daily.budget import BudgetLedger
    pictures={'revive':frame('goal_arena_score_model_failure.png'),'bonus':frame(CURRENT),'final':frame(FINAL)}
    def check(reco):
        captures=[];proofs=[];calls=[];receipts=[];bonus_start=[None]
        ledger=BudgetLedger({'rice':1});ledger.reserve('arena','rice',1);before=ledger.snapshot()
        class Session:
            deadline=time.monotonic()+12
            def ready(self,*a):
                if time.monotonic()>=self.deadline:raise RuntimeError('session deadline')
            def capture(self):
                now=time.monotonic()
                if not captures:key='revive'
                elif bonus_start[0] is None:bonus_start[0]=now;key='bonus'
                elif now-bonus_start[0]<3.2:key='bonus'
                else:key='final'
                captures.append(dict(scene=key,from_bonus=None if bonus_start[0] is None else round(now-bonus_start[0],4)))
                return pictures[key]
            def click(self,*a):calls.append(list(a));raise AssertionError('result wait cannot click')
            def swipe(self,*a):calls.append(list(a));raise AssertionError('result wait cannot swipe')
            def block_gestures(self,reason):raise AssertionError(reason)
        session=Session();deadline=session.deadline
        def measured(name,image):
            start=time.monotonic();r=reco(name,image)
            proofs.append(dict(frame=len(captures),scene=captures[-1]['scene'],name=name,hit=r.hit,
                               seconds=round(time.monotonic()-start,4),raw=r.raw_detail));return r
        journal=SimpleNamespace(record_receipt=lambda task,image,label:
            (receipts.append(dict(task=task,frame=len(captures),scene=captures[-1]['scene'],label=label)) or {'label':label}))
        context=GuardedContext(SimpleNamespace(run_recognition=measured),session)
        flow=GameplayFlow(session,context.run_recognition,journal=journal,ledger=ledger,pause=lambda:time.sleep(.08))
        flow.starts=1;original=flow.recognize;b=BattleFlow(flow);start=time.monotonic()
        b._run=lambda *a,**kw:b._arena_results(session.deadline,battle_seen=True)
        try:b.run('arena')
        finally:print('arena-bonus-production-flow',json.dumps(dict(seconds=round(time.monotonic()-start,4),
            captures=captures,proofs=proofs,fake_ack=calls,receipts=receipts,starts=flow.starts,
            completed=flow.completed,ledger_unchanged=ledger.snapshot()==before,
            deadline_unchanged=session.deadline==deadline),ensure_ascii=False),flush=True)
        assert not calls and receipts==[dict(task='arena',frame=len(captures),scene='final',label='settlement')]
        assert [x['scene'] for x in captures[-2:]]==['final','final'] and captures[-2]['from_bonus']>=3.2
        assert ledger.snapshot()==before and flow.starts==1 and flow.completed==0 and session.deadline==deadline
        guards={'玩法_'+n for n in ('pve_navigation_pause_dialog','pve_navigation_unknown_dialog',
            'pve_navigation_friend_overlay','pve_fast_death','narrow_fast_revive','pve_fast_card_shop','relay_selector')}
        for index in range(1,len(captures)+1):
            assert guards<={p['name'] for p in proofs if p['frame']==index}
        assert flow.recognize==original and not flow.cache and not flow.details and flow.frame_consumed
    in_native_context(native,pictures['bonus'],check)


def test_native_recorded_unknown_known_unknown_then_settled_restarts_only_unknown_grace(native):
    from ninja_daily.combat import BattleFlow
    from ninja_daily.duel_modes import GameplayFlow
    pictures={
        'unknown':frame('goal_arena_whole_r6_diagnostic-5.png'),
        # The 19:29:10 #93 pending pixels were not saved. This is an earlier
        # recorded complete score-animation frame, used only for that known state.
        'known':frame(CURRENT),
        'final':frame('goal_arena_r6_afterstop_current.png'),
    }
    def check(reco):
        captures=[];proofs=[];calls=[];receipts=[]
        class Session:
            scene='unknown';clock=0.;deadline=20.
            def ready(self,*args):
                if self.clock>=self.deadline:raise RuntimeError('session deadline')
            def capture(self):
                captures.append(dict(scene=self.scene,clock=self.clock));return pictures[self.scene]
            def click(self,*args):calls.append(('click',list(args)));raise AssertionError('read-only transition clicked')
            def swipe(self,*args):calls.append(('swipe',list(args)));raise AssertionError('read-only transition swiped')
            def block_gestures(self,reason):raise AssertionError(reason)
        session=Session()
        def measured(name,image):
            result=reco(name,image)
            proofs.append(dict(frame=len(captures),scene=session.scene,name=name,hit=result.hit))
            return result
        def pause():
            if session.scene=='unknown' and session.clock==0:
                session.scene='known';session.clock=4.
            elif session.scene=='known':
                session.scene='unknown'
            elif session.scene=='unknown':
                session.scene='final';session.clock=5.
        journal=SimpleNamespace(record_receipt=lambda task,image,label:
            (receipts.append(dict(task=task,scene=session.scene,label=label)) or {'label':label}))
        flow=GameplayFlow(session,measured,journal=journal,pause=pause,now=lambda:session.clock)
        battle=BattleFlow(flow);battle._run=lambda *a,**kw:battle._arena_results(20,battle_seen=True)
        assert battle.run('arena')==0
        print('arena-r6-result-transition',json.dumps(dict(captures=captures,proofs=proofs,
            fake_ack=calls,receipts=receipts),ensure_ascii=False),flush=True)
        assert [x['scene'] for x in captures]==['unknown','known','unknown','final','final']
        assert receipts==[dict(task='arena',scene='final',label='settlement')] and not calls
        by_scene=lambda scene,name:any(x['scene']==scene and x['name']==name and x['hit'] for x in proofs)
        assert by_scene('known','玩法_arena_result_score_animation')
        assert by_scene('final','玩法_arena_result_score')
        assert not any(x['scene']=='unknown' and x['name'] in (
            '玩法_arena_result_score_animation','玩法_arena_result_score_pending') and x['hit'] for x in proofs)
    in_native_context(native,pictures['unknown'],check)
