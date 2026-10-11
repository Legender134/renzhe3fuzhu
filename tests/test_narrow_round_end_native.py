"""Actual third-loss summary and initial-talent lobby, with fake host input."""
import json
import time
from types import SimpleNamespace
import pytest
from test_narrow_result_visuals import native,base_native,graph
from test_gameplay_visuals import frame,in_native_context

ROUND='goal_narrow_third_loss_lobby.png'
LOBBY='goal_narrow_new_round_lobby.png'
LEAVES=('narrow_round_title','narrow_round_wins','narrow_round_losses','narrow_round_talents','narrow_round_next_text')


def test_native_round_end_complete_leaf_and_guard_table(native):
    image=frame(ROUND)
    def check(reco):
        rows=[]
        for name in (*LEAVES,'narrow_round_end','narrow_round_next','narrow_lobby',
                     'death','pause_dialog','unknown_dialog','friend_overlay','revive','card_shop','relay_selector'):
            result=reco('玩法_'+name,image)
            rows.append(dict(name=name,hit=result.hit,raw=result.raw_detail))
        print('round-end-table',json.dumps(rows,ensure_ascii=False),flush=True)
        assert all(row['hit']==(row['name'] in (*LEAVES,'narrow_round_end','narrow_round_next')) for row in rows)
        assert reco('玩法_narrow_lobby',frame(LOBBY)).hit
    in_native_context(native,image,check)


def test_native_round_end_requires_each_field_and_rejects_other_pages(native,graph):
    image=frame(ROUND)
    def check(reco):
        assert reco('玩法_narrow_round_next',image).hit
        for name in LEAVES:
            x,y,w,h=graph['玩法_'+name]['recognition']['param']['roi']
            masked=image.copy();masked[y:y+h,x:x+w]=0
            assert not reco('玩法_narrow_round_next',masked).hit,name
        for x,y,w,h in ((665,277,35,40),(977,277,30,40)):
            masked=image.copy();masked[y:y+h,x:x+w]=0
            assert not reco('玩法_narrow_round_next',masked).hit,(x,y)
        for name in (LOBBY,'goal_narrow_final_result_stable.png','shop_d_dialog.png',
                     'goal_family_blessing_actual_reward_current.png'):
            assert not reco('玩法_narrow_round_next',frame(name)).hit,name
    in_native_context(native,image,check)


def test_native_score_dismiss_round_next_and_new_lobby_keep_one_receipt(native,tmp_path):
    from ninja_daily.combat import BattleFlow
    from ninja_daily.duel_modes import GameplayFlow
    from ninja_daily.callbacks import GuardedContext
    from ninja_daily.journal import Journal
    images=[frame(name) for name in ('goal_narrow_final_result_stable.png',ROUND,LOBBY)]
    class Session:
        def __init__(self):self.index=0;self.calls=[];self.deadline=time.monotonic()+25
        def ready(self,*a):
            if time.monotonic()>=self.deadline:raise RuntimeError('deadline')
        def capture(self):return images[self.index]
        def click(self,x,y):self.calls.append((self.index,x,y));self.index+=1;return True
        def swipe(self,*a):raise AssertionError('not a swipe')
        def block_gestures(self,r):raise RuntimeError(r)
    def check(reco):
        session=Session();journal=Journal(tmp_path/'journal');journal.start_run({'tasks':['narrow']})
        journal.record_receipt('narrow',images[0],'settlement')
        context=GuardedContext(SimpleNamespace(run_recognition=reco),session)
        flow=GameplayFlow(session,context.run_recognition,journal=journal,pause=lambda:None);flow.completed=1
        BattleFlow(flow).finish_narrow_result()
        assert session.index==2 and [row[0] for row in session.calls]==[0,1]
        assert flow.completed==1 and len(journal.data['receipts'])==1
        assert reco('玩法_narrow_lobby',images[2]).hit
        print('round-end-full-fresh',session.calls,flush=True)
    in_native_context(native,images[0],check)
