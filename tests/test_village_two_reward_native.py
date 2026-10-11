"""Two actual village-reward frames; synthetic masks/counts are labeled controls."""
import json,time
from types import SimpleNamespace
import pytest
from test_gameplay_visuals import frame,in_native_context
from test_village_reward_native import reward_native,base_native
from test_village_two_reward import TWO_PARTS

CURRENT='goal_daily_resources_sep9_village_failure.png'
LATER='goal_daily_resources_sep9_progress0843.png'

@pytest.mark.parametrize('file',[CURRENT,LATER])
def test_native_actual_two_item_source_amounts_and_fresh_confirm(reward_native,file):
    from ninja_daily.resource_actions import ResourceFlow
    engine,graph=reward_native;image=frame(file)
    def check(reco):
        for name in TWO_PARTS:
            result=reco('预算_'+name,image)
            print('village-two-leaf',file,name,result.hit,json.dumps(result.raw_detail,ensure_ascii=False),flush=True)
            assert result.hit is True
        assert reco('预算_village_receipt_three',image).hit is False
        assert reco('预算_village_receipt_two',image).hit is True
        whole=reco('预算_village_receipt',image)
        assert whole.hit is True and list(whole.box)==list(reco('预算_village_reward_confirm',image).box)
        class Session:
            captured=0;calls=[]
            def ready(self,gesture=False):
                if gesture:assert time.monotonic()-self.captured<1.7
            def capture(self):self.captured=time.monotonic();return image
            def click(self,*args):self.ready(True);self.calls.append(args);return True
            def block_gestures(self,reason):raise AssertionError(reason)
        session=Session();flow=ResourceFlow(session,None,reco,pause=lambda:None)
        flow._navigate('village_receipt')
        assert len(session.calls)==1
        print('village-two-fresh-confirm-ms',round((time.monotonic()-session.captured)*1000,2),flush=True)
        assert not flow._village_reward_cleared(image)
    in_native_context(engine,image,check)

def test_native_new_reward_loses_each_independent_field_and_rejects_other_pages(reward_native):
    engine,graph=reward_native;image=frame(CURRENT)
    def check(reco):
        for name in TWO_PARTS:
            x,y,w,h=graph['预算_'+name]['recognition']['param']['roi']
            masked=image.copy();masked[y:y+h,x:x+w]=0
            assert reco('预算_'+name,masked).hit is False
            assert reco('预算_village_receipt',masked).hit is False,name
        for file in ('prepare_rewards.png','goal_family_forest_x4_diagnostic.png',
                     'shop_d_dialog.png','expanded_arena_fix9_paused.png','goal_black_frame_live2.png'):
            assert reco('预算_village_receipt',frame(file)).hit is False,file
    in_native_context(engine,image,check)

@pytest.mark.parametrize('item,left',[('water',452),('wind',697)])
def test_native_new_quantity_rejects_wrong_and_multidigit_values(reward_native,item,left):
    import cv2
    engine,graph=reward_native;source=frame(CURRENT)
    values=[0,1,2,13,30,100,1000] if item=='water' else [0,2,3,10,13,100,1000]
    def check(reco):
        for amount in values:
            image=source.copy();image[348:388,left:left+134]=(20,20,20)
            text='X'+str(amount);width=cv2.getTextSize(text,cv2.FONT_HERSHEY_SIMPLEX,.75,2)[0][0]
            cv2.putText(image,text,(left+130-width,379),cv2.FONT_HERSHEY_SIMPLEX,.75,(255,255,255),2,cv2.LINE_AA)
            assert reco('预算_village_reward_two_'+item+'_count',image).hit is False,(item,amount)
            assert reco('预算_village_receipt',image).hit is False,(item,amount)
    in_native_context(engine,source,check)

def test_native_current_receipt_saves_exact_second_frame_once_and_fresh_confirms(reward_native,tmp_path):
    from ninja_daily.journal import Journal
    from ninja_daily.resource_actions import ResourceFlow
    import cv2,numpy as np
    engine,_=reward_native;first=frame(CURRENT);second=frame(LATER);pictures=iter([first,second,second])
    journal=Journal(tmp_path);journal.start_run({'tasks':['village']});calls=[];captured=[0]
    def capture():captured[0]=time.monotonic();return next(pictures)
    def ready(gesture=False):
        if gesture:assert time.monotonic()-captured[0]<1.7
    session=SimpleNamespace(ready=ready,capture=capture,block_gestures=lambda reason:None,
        click=lambda *args:(ready(True) or calls.append(args) or True))
    def check(reco):
        flow=ResourceFlow(session,None,reco,pause=lambda:None,journal=journal)
        flow.pending=True  # Seed only the previously acknowledged-spend state.
        flow.receipt('village')
        assert flow.image is second and not flow.pending and len(journal.data['receipts'])==1
        receipt=journal.data['receipts'][0]
        saved=cv2.imdecode(np.frombuffer((tmp_path/receipt['path']).read_bytes(),np.uint8),1)
        assert np.array_equal(saved,second) and receipt['label']=='reward'
        flow._navigate('village_receipt');assert len(calls)==1
    in_native_context(engine,first,check)
