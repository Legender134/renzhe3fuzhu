from test_village_reward_native import reward_native,base_native
from test_gameplay_visuals import frame,in_native_context
from ninja_daily.resource_actions import ResourceFlow
import time
import pytest


@pytest.mark.parametrize('file',['sep26_r35_village_last.png','sep26_r38_village_last.png'])
def test_actual_random_runestones_form_four_and_confirm_fresh_without_spending(reward_native,file):
    engine,graph=reward_native;im=frame(file);calls=[]
    class Session:
        captured=0
        def ready(self,gesture=False):
            if gesture:assert time.monotonic()-self.captured<1.7
        def capture(self):self.captured=time.monotonic();return im
        def click(self,x,y):calls.append((x,y));return True
        def block_gestures(self,reason):raise AssertionError(reason)
    def check(reco):
        for slot in range(3):
            label=reco('预算_village_random_3_name_'+str(slot),im)
            assert label.hit,(slot,label.raw_detail)
        assert reco('预算_village_random_3',im).hit
        assert reco('预算_village_receipt',im).hit
        for roi in ([0,0,350,100],[1100,209,130,49],[552,85,182,58],
                    [342,419,116,42],[587,419,116,42],[832,419,116,42],
                    [416,348,50,40],[661,348,50,40],[906,348,50,40],[546,617,194,51]):
            masked=im.copy();x,y,w,h=roi;masked[y:y+h,x:x+w]=0
            assert not reco('预算_village_receipt',masked).hit,roi
        flow=ResourceFlow(Session(),None,reco,pause=lambda:None)
        flow._navigate('village_receipt')
    in_native_context(engine,im,check)
    assert len(calls)==1


def test_random_reward_rejects_changed_total_and_nonreward_page(reward_native):
    import cv2
    engine,_=reward_native;im=frame('sep26_r35_village_last.png')
    def check(reco):
        for amount in (0,2,3,10):
            bad=im.copy();bad[348:388,820:960]=(20,20,20)
            text='X'+str(amount)
            width=cv2.getTextSize(text,cv2.FONT_HERSHEY_SIMPLEX,.75,2)[0][0]
            cv2.putText(bad,text,(949-width,379),cv2.FONT_HERSHEY_SIMPLEX,.75,(255,255,255),2,cv2.LINE_AA)
            assert not reco('预算_village_receipt',bad).hit,amount
        for name in ('sep26_r32_blessing.png','sep26_r34_patrol_last.png','shop_d_dialog.png'):
            assert not reco('预算_village_receipt',frame(name)).hit,name
    in_native_context(engine,im,check)


def test_confirmed_village_can_return_on_fresh_guarded_frame(reward_native):
    engine,_=reward_native;im=frame('sep26_r37_village_last.png');calls=[]
    class Session:
        captured=0
        def ready(self,gesture=False):
            if gesture:assert time.monotonic()-self.captured<1.7
        def capture(self):self.captured=time.monotonic();return im
        def click(self,*point):self.ready(True);calls.append(point);return True
        def block_gestures(self,reason):raise AssertionError(reason)
    def check(reco):
        flow=ResourceFlow(Session(),None,reco,pause=lambda:None)
        assert flow._village_reward_cleared(im)
        flow._navigate('village_back',village_recovery=True)
        assert not flow._village_reward_cleared(frame('sep26_r35_village_last.png'))
    in_native_context(engine,im,check)
    assert len(calls)==1


def test_current_exhausted_page_needs_zero_label_and_exhaustion_text(reward_native):
    engine,graph=reward_native;im=frame('sep26_r40_village_last.png')
    def check(reco):
        assert reco('预算_village_exhausted',im).hit
        assert reco('预算_village_after_reward',im).hit
        assert ResourceFlow(None,None,reco)._village_reward_cleared(im)
        for name in ('sweep_exhausted_current_digit','sweep_exhausted_current_label','sweep_exhausted_today'):
            masked=im.copy();x,y,w,h=graph['预算_'+name]['recognition']['param']['roi']
            masked[y:y+h,x:x+w]=0
            assert not reco('预算_village_exhausted',masked).hit,name
        assert not reco('预算_village_exhausted',frame('sep26_r37_village_last.png')).hit
    in_native_context(engine,im,check)
