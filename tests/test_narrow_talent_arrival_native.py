"""Recorded scaling cards stay read-only; a new complete draft may be chosen."""
import json,time
from types import SimpleNamespace
import pytest
from test_narrow_result_visuals import native,base_native,graph
from test_gameplay_visuals import frame,in_native_context

OPENING='goal_narrow_evening_round_failure-2.png'
STABLE='goal_narrow_evening_cards_stable.png'
HALL='goal_narrow_new_round_lobby.png'
GUARDS=('pve_navigation_friend_overlay','pve_navigation_pause_dialog',
        'pve_navigation_unknown_dialog','pve_navigation_pve_revive')


def test_native_scaling_and_stable_card_leaf_table(native):
    def check(reco):
        for file,expected in ((OPENING,False),(STABLE,True)):
            image=frame(file);rows={}
            for name in (*GUARDS,'talent_title','talent_select','talent_middle','talent_right',
                         'talent_page','talent_animation','talent_free','talent_name'):
                result=reco('玩法_'+name,image)
                rows[name]=dict(hit=result.hit,raw=result.raw_detail)
            print('narrow-card-arrival-leaves',file,json.dumps(rows,ensure_ascii=False),flush=True)
            assert rows['talent_page']['hit'] is expected
            assert all(rows[name]['hit'] is False for name in GUARDS)
            if not expected:assert rows['talent_animation']['hit'] is False
    in_native_context(native,frame(OPENING),check)


def test_native_complete_draft_masks_and_wrong_page_remain_negative(native):
    image=frame(STABLE)
    def check(reco):
        for label,(x,y,w,h) in (('title',(490,125,285,55)),('left',(235,505,200,60)),
                               ('middle',(535,505,200,60)),('right',(835,505,200,60))):
            masked=image.copy();masked[y:y+h,x:x+w]=0
            assert reco('玩法_talent_page',masked).hit is False,label
        for file in (HALL,'goal_3v3_return_team_research.png','expanded_arena_fix9_paused.png'):
            assert reco('玩法_talent_page',frame(file)).hit is False,file
    in_native_context(native,image,check)


def test_native_initial_entry_waits_then_one_fresh_free_choice(native):
    from ninja_daily.duel_modes import GameplayFlow
    from ninja_daily.callbacks import GuardedContext
    from ninja_daily.budget import BudgetLedger
    class ChoiceAcknowledged(Exception):pass
    pictures=[frame(HALL),frame(OPENING),frame(STABLE)]
    class Session:
        def __init__(self):
            self.index=0;self.counts={};self.calls=[];self.deadline=time.monotonic()+20;self.frame_at=0
        def ready(self,*a):
            if time.monotonic()>=self.deadline:raise RuntimeError('deadline')
        def capture(self):
            if len(self.calls)==2:raise ChoiceAcknowledged()
            self.counts[self.index]=self.counts.get(self.index,0)+1
            if self.index==1 and self.counts[1]>1:self.index=2
            self.frame_at=time.monotonic()
            return pictures[self.index]
        def click(self,x,y):
            assert self.index in (0,2),'scaling card dispatched'
            self.calls.append((self.index,x,y,time.monotonic()-self.frame_at))
            if self.index==0:self.index=1
            return True
        def block_gestures(self,reason):raise RuntimeError(reason)
    def check(reco):
        s=Session();original_deadline=s.deadline
        ctx=GuardedContext(SimpleNamespace(run_recognition=reco),s)
        ledger=BudgetLedger({});before=ledger.snapshot()
        f=GameplayFlow(s,ctx.run_recognition,ledger=ledger,pause=lambda:None)
        f.capture();start=time.monotonic()
        with pytest.raises(ChoiceAcknowledged):f.narrow_prepare({'room_wait_seconds':60})
        assert [row[0] for row in s.calls]==[0,2] and s.counts[1]==2
        assert all(row[3]<=1.7 for row in s.calls)
        assert f.starts==f.completed==0 and ledger.snapshot()==before and s.deadline==original_deadline
        choices=[e for e in f.evidence if e.get('kind')=='free_initial_talent']
        assert len(choices)==1 and choices[0]['title']=='充能飞镖'
        assert not any(e.get('kind')=='settlement' for e in f.evidence)
        print('narrow-card-arrival-fresh-choice',time.monotonic()-start,s.calls,flush=True)
    in_native_context(native,pictures[0],check)
