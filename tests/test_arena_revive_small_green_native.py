"""Production graph replay of the small revival button; host-only ACK fakes."""
import json,time
from types import SimpleNamespace
from test_arena_revive_small_green import CURRENT,OLD,graph
from test_narrow_result_visuals import native,base_native
from test_gameplay_visuals import frame,in_native_context


def test_native_current_small_button_requires_all_original_five_proofs(native,graph):
    image=frame(CURRENT)
    def check(reco):
        rows=[]
        for name in graph['玩法_arena_revive_wait']['recognition']['param']['all_of']:
            r=reco(name,image);rows.append(dict(name=name,hit=r.hit,raw=r.raw_detail))
        print('arena-small-green-five',json.dumps(rows,ensure_ascii=False),flush=True)
        assert all(row['hit'] for row in rows)
        assert reco('玩法_arena_revive_wait',image).hit
    in_native_context(native,image,check)


def test_native_small_button_still_rejects_every_missing_proof_and_wrong_identity(native,graph):
    image=frame(CURRENT)
    def check(reco):
        rows=[]
        for name in graph['玩法_arena_revive_wait']['recognition']['param']['all_of']:
            x,y,w,h=graph[name]['recognition']['param']['roi'];masked=image.copy();masked[y:y+h,x:x+w]=0
            hit=reco('玩法_arena_revive_wait',masked).hit;rows.append((name,hit))
        green_only=image.copy();green_only[:]=0;green_only[565:620,535:750]=image[565:620,535:750]
        rows.append(('green_only',reco('玩法_arena_revive_wait',green_only).hit))
        for file in ('goal_black_frame_live2.png','shop_d_dialog.png'):
            rows.append((file,reco('玩法_arena_revive_wait',frame(file)).hit))
        print('arena-small-green-refusals',rows,flush=True)
        assert all(hit is False for _,hit in rows)
    in_native_context(native,image,check)


def test_native_production_arena_scope_waits_without_input_until_two_final_frames(native):
    from ninja_daily.combat import BattleFlow
    from ninja_daily.duel_modes import GameplayFlow
    from ninja_daily.callbacks import GuardedContext
    from ninja_daily.budget import BudgetLedger
    files=(CURRENT,OLD[0],'goal_arena_right_classic_observe_01.png','goal_arena_right_classic_observe_01.png')
    images=[frame(file) for file in files]
    def check(reco):
        pictures=iter(images);calls=[];receipts=[];proofs=[];captures=[]
        ledger=BudgetLedger({'rice':1});ledger.reserve('arena','rice',1);before=ledger.snapshot()
        class Session:
            deadline=time.monotonic()+15
            def ready(self,*a):
                if time.monotonic()>=self.deadline:raise RuntimeError('session deadline')
            def capture(self):
                picture=next(pictures);captures.append(picture);return picture
            def click(self,*a):calls.append(list(a));raise AssertionError('no revival or skip input')
            def swipe(self,*a):calls.append(list(a));raise AssertionError('no postbattle gesture')
            def block_gestures(self,reason):raise AssertionError(reason)
        session=Session();deadline=session.deadline
        def measured(name,image):
            start=time.monotonic();r=reco(name,image)
            proofs.append(dict(frame=len(captures),name=name,hit=r.hit,
                               seconds=round(time.monotonic()-start,4),raw=r.raw_detail))
            return r
        journal=SimpleNamespace(record_receipt=lambda task,image,label:
            (receipts.append(dict(task=task,frame=len(captures),label=label)) or {'label':label}))
        context=GuardedContext(SimpleNamespace(run_recognition=measured),session)
        flow=GameplayFlow(session,context.run_recognition,journal=journal,ledger=ledger,pause=lambda:None)
        flow.starts=1;original=flow.recognize;b=BattleFlow(flow);start=time.monotonic()
        b._run=lambda *a,**kw:b._arena_results(session.deadline,battle_seen=True)
        try:b.run('arena')
        finally:print('arena-small-green-production-flow',json.dumps(dict(
            seconds=round(time.monotonic()-start,4),fake_ack=calls,receipts=receipts,proofs=proofs,
            captures=len(captures),starts=flow.starts,completed=flow.completed,
            ledger_unchanged=ledger.snapshot()==before,deadline_unchanged=session.deadline==deadline),
            ensure_ascii=False),flush=True)
        assert calls==[] and receipts==[dict(task='arena',frame=4,label='settlement')]
        assert ledger.snapshot()==before and flow.starts==1 and flow.completed==0 and session.deadline==deadline
        assert flow.recognize==original and not flow.cache and not flow.details and flow.frame_consumed
    in_native_context(native,images[0],check)
