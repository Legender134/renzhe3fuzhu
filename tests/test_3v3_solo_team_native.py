"""Recorded solo team and complete leave chain; all host input is fake."""
import json
import time
from types import SimpleNamespace
import pytest
from test_narrow_result_visuals import native,base_native,graph
from test_gameplay_visuals import frame,in_native_context

TEAM='goal_3v3_return_team_research.png'
HALL='goal_3v3_team_exit_lobby_stable.png'
LEAVE='goal_3v3_team_leave_confirmation_research.png'
PARTS=('3v3_matching_page','3v3_team_captain','3v3_empty_head_1','3v3_empty_body_1',
 '3v3_empty_question_1','3v3_empty_head_2','3v3_empty_body_2','3v3_empty_question_2',
 '3v3_current_selection','3v3_selected_beginner_text','3v3_selected_beginner',
 '3v3_join_text','3v3_solo_team','3v3_join')


def test_native_solo_full_leaf_table_before_any_dispatch(native):
    rows=[]
    def check(reco):
        for file in (TEAM,'goal_3v3_team_before_exit_research.png'):
            image=frame(file)
            for name in PARTS:
                value=reco('玩法_'+name,image)
                rows.append(dict(file=file,name=name,hit=value.hit,raw=value.raw_detail))
        for file,names in ((HALL,('3v3_lobby','3v3_return_team')),
                           (LEAVE,('3v3_leave_team_dialog','3v3_leave_team_confirm'))):
            for name in names:
                value=reco('玩法_'+name,frame(file))
                rows.append(dict(file=file,name=name,hit=value.hit,raw=value.raw_detail))
        print('solo-all-leaves',json.dumps(rows,ensure_ascii=False),flush=True)
        assert all(row['hit'] is True for row in rows),[(r['file'],r['name']) for r in rows if r['hit'] is not True]
    in_native_context(native,frame(TEAM),check)


def test_native_solo_component_masks_occupied_seats_and_wrong_pages(native,graph):
    original=frame(TEAM)
    def check(reco):
        assert reco('玩法_3v3_join',original).hit
        leaves=['3v3_team_captain','3v3_join_text',
                *('3v3_empty_'+part+'_'+str(slot) for slot in (1,2) for part in ('head','body','question'))]
        for name in leaves:
            x,y,w,h=graph['玩法_'+name]['recognition']['param']['roi']
            image=original.copy();image[y:y+h,x:x+w]=255
            assert not reco('玩法_3v3_join',image).hit,name
        for x in (290,554):
            image=original.copy();image[160:610,x:x+250]=original[160:610,20:270]
            assert not reco('玩法_3v3_join',image).hit,('synthetic occupied seat',x)
        for file in (HALL,LEAVE,'shop_d_dialog.png','expanded_arena_fix9_paused.png'):
            assert not reco('玩法_3v3_join',frame(file)).hit,file
    in_native_context(native,original,check)


def test_native_complete_fresh_return_team_and_single_join_stops_at_queue_boundary(native):
    from ninja_daily.duel_modes import GameplayFlow
    from ninja_daily.callbacks import GuardedContext
    pictures=[frame(HALL),frame(TEAM)]
    class QueueReached(Exception):pass
    class Session:
        def __init__(self):self.index=0;self.calls=[];self.deadline=time.monotonic()+20
        def ready(self,*a):
            if time.monotonic()>=self.deadline:raise RuntimeError('deadline')
        def capture(self):return pictures[min(self.index,1)]
        def click(self,x,y):self.calls.append((self.index,x,y));self.index+=1;return True
        def swipe(self,*a):raise AssertionError('not a swipe')
        def block_gestures(self,reason):raise RuntimeError(reason)
    def check(reco):
        session=Session();ctx=GuardedContext(SimpleNamespace(run_recognition=reco),session)
        f=GameplayFlow(session,ctx.run_recognition,pause=lambda:None)
        def boundary(task,wait):
            assert task=='3v3' and f.starts==1 and f.three_v_three_return_safe is False
            raise QueueReached()
        f.queue=boundary;start=time.monotonic()
        with pytest.raises(QueueReached):f.team_prepare({'mode':'beginner_public','room_wait_seconds':60,'maps':['樱之谷']})
        assert [v[0] for v in session.calls]==[0,1] and f.completed==0
        print('solo-return-and-match-fresh',time.monotonic()-start,session.calls,flush=True)
    in_native_context(native,pictures[0],check)


def test_native_real_solo_leave_sequence_reaches_real_home_without_retry(native):
    from ninja_daily.duel_modes import GameplayFlow
    from ninja_daily.callbacks import GuardedContext
    files=['goal_3v3_team_before_exit_research.png','goal_3v3_team_exit_first_research.png',
           HALL,LEAVE,'goal_3v3_team_left_home_research.png','goal_3v3_team_exit_final_home.png']
    pictures=[frame(file) for file in files]
    class Session:
        def __init__(self):self.index=0;self.calls=[];self.counts={};self.deadline=time.monotonic()+25
        def ready(self,*a):
            if time.monotonic()>=self.deadline:raise RuntimeError('deadline')
        def capture(self):
            self.counts[self.index]=self.counts.get(self.index,0)+1
            if self.index==1 and self.counts[1]>1:self.index=2
            return pictures[self.index]
        def click(self,x,y):
            self.calls.append((self.index,x,y));self.index={0:1,2:3,3:4,4:5}[self.index];return True
        def swipe(self,*a):raise AssertionError('not a swipe')
        def block_gestures(self,reason):raise RuntimeError(reason)
    def check(reco):
        session=Session();ctx=GuardedContext(SimpleNamespace(run_recognition=reco),session)
        f=GameplayFlow(session,ctx.run_recognition,pause=lambda:None)
        f.three_v_three_team_known=True;f.three_v_three_return_safe=True
        f.home('3v3')
        assert session.index==5 and [v[0] for v in session.calls]==[0,2,3,4]
        assert not f.three_v_three_team_known and not f.three_v_three_return_safe
        assert f.starts==f.completed==0 and not f.evidence
        print('solo-real-leave-fresh',session.calls,flush=True)
    in_native_context(native,pictures[0],check)
