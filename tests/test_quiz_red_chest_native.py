"""Recorded manual red chest frames; all input acknowledgements are simulated."""
import time
import pytest
from test_quiz_weekly_native import native, base_native
from test_gameplay_visuals import frame, in_native_context


@pytest.mark.parametrize('file,closed,opened,claim,reward',[
    ('goal_quiz_red_explore_enter.png',True,False,True,False),
    ('goal_quiz_red_explore_open.png',False,True,False,False),
    ('goal_quiz_red_explore_reward.png',False,False,False,True),
    ('goal_quiz_completed_reopen.png',True,False,False,False),
    ('goal_quiz_weekly_first_closed.png',True,False,False,False),
])
def test_red_actual_states_and_old_blue_pages(native,file,closed,opened,claim,reward):
    im=frame(file)
    def check(reco):
        for node,wanted in [('closed_2',closed),('open_2',opened),('claim_2',claim),('reward',reward)]:
            result=reco('玩法_quiz_weekly_'+node,im)
            assert result.hit is wanted,(file,node,result.raw_detail)
    in_native_context(native,im,check)


def test_each_red_claim_visual_proof_is_required(native):
    im=frame('goal_quiz_red_explore_enter.png')
    def check(reco):
        for roi in [(1150,635,75,35),(1194,613,10,15),(1125,565,120,45),
                    (1215,580,55,80),(838,613,10,15),(1016,613,10,15)]:
            x,y,w,h=roi;masked=im.copy();masked[y:y+h,x:x+w]=0
            assert not reco('玩法_quiz_weekly_claim_2',masked).hit,roi
    in_native_context(native,im,check)


def test_actual_red_protocol_with_real_receipt_and_simulated_gestures(native,tmp_path):
    from ninja_daily.quiz_weekly import QuizWeeklyFlow
    from ninja_daily.journal import Journal
    import cv2
    import numpy as np
    images={name:frame(file) for name,file in {
        'quiz':'goal_quiz_red_explore_enter.png','reward':'goal_quiz_red_explore_reward.png',
        'ack':'goal_quiz_red_explore_open.png','arena':'arena_stable.png',
        'duel':'duel_hall.png','home':'duel_back_home.png'}.items()}
    class Session:
        scene='quiz'
        def __init__(self):self.calls=[]
        def ready(self,*args):pass
        def capture(self):return images[self.scene]
        def click(self,x,y):
            before=self.scene
            if before=='quiz':assert (x,y)==(1191,646)
            elif before=='reward':assert 533<=x<=744 and 604<=y<=683
            else:assert x<125 and y<100
            self.calls.append((before,x,y))
            self.scene={'quiz':'reward','reward':'ack','ack':'arena','arena':'duel','duel':'home'}[before]
            return True
    session=Session();journal=Journal(tmp_path);journal.start_run({'tasks':['quiz']})
    times=[]
    def check(reco):
        flow=QuizWeeklyFlow(session,reco,journal=journal,pause=lambda:None)
        act=flow.act
        def measured(*a,**kw):
            start=time.monotonic();result=act(*a,**kw);times.append(time.monotonic()-start);return result
        flow.act=measured
        result=flow.run()
        assert result['state']=='completed'
        earned=[e for e in result['evidence'] if e.get('status')=='claimed']
        assert len(earned)==1 and earned[0]['slot']==2 and earned[0]['amount']==400
        receipt=earned[0]['receipt']
        saved=cv2.imdecode(np.frombuffer((tmp_path/receipt['path']).read_bytes(),np.uint8),1)
        assert np.array_equal(saved,images['reward'])
    in_native_context(native,images['quiz'],check)
    assert session.scene=='home' and len(session.calls)==5
    assert all(value<1.7 for value in times),times
