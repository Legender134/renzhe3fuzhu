"""Mandatory actual four-item rewards and labeled synthetic rejection controls."""
from pathlib import Path
import hashlib,time
import cv2,numpy as np
import pytest
from test_village_reward_native import reward_native,base_native
from test_gameplay_visuals import in_native_context
from test_village_four_reward import FOUR_PARTS
from ninja_daily.resource_actions import ResourceFlow

ROOT=Path(__file__).resolve().parents[1]
FILES={'1e03f451bf8440ca8f8554142360fb8a-20e798feff61482dbc870598c8e1abfb.png':'456889cf313468b2302160500e61e45d3c3134ba9d238b5fddd3ccd63574b6ae',
 'r199_common_actual_0531_00.png':'5468ba14150807a76cdf923cbcb5a0cc9d013fae65671bf579ba587226b4fcfd',
 'village-5660a511da1e42d98ff261dc6e61634f.png':'30584aefa3a7bf1f409669607e45c180fa718674e5c2ffea5ebbefc29cfe19a8',
 'arena-63309763f152496f953f626a8f5f2f13.png':'fc5a7c57297dbff5527df9adcfc3d5f4b889c7b63e0512f166e302230d79be5f',
 'oct02_r110_progress1.png':'18902ec15c2fb09139df1b4ad7ef6451199a5c5159dbdd364d248a679410e77d'}
ACTUAL=list(FILES)[:2]
def image(name):
 p=ROOT/'.local/expanded-gameplay-20260907'/name;assert p.is_file(),p
 raw=p.read_bytes();assert hashlib.sha256(raw).hexdigest()==FILES[name]
 im=cv2.imdecode(np.frombuffer(raw,np.uint8),1);assert im.shape in ((720,1280,3),(1440,2560,3))
 return im if im.shape[0]==720 else cv2.resize(im,(1280,720),interpolation=cv2.INTER_AREA)

@pytest.mark.parametrize('file',ACTUAL)
def test_actual_four_item_source_amounts_and_fresh_confirm(reward_native,file):
 engine,_=reward_native;im=image(file);calls=[]
 class Session:
  captured=0
  def ready(self,gesture=False):
   if gesture:assert time.monotonic()-self.captured<1.7
  def capture(self):self.captured=time.monotonic();return im
  def click(self,*a):self.ready(True);calls.append(a);return True
  def block_gestures(self,reason):raise AssertionError(reason)
 def check(reco):
  for name in FOUR_PARTS:
   d=reco('预算_'+name,im);assert d.hit,(file,name,d.raw_detail)
  whole=reco('预算_village_receipt_four',im);assert whole.hit
  assert list(whole.box)==list(reco('预算_village_reward_confirm',im).box)
  session=Session();ResourceFlow(session,None,reco,pause=lambda:None)._navigate('village_receipt')
  print('four_reward_fresh_ms',file,round((time.monotonic()-session.captured)*1000,2))
 in_native_context(engine,im,check);assert len(calls)==1

@pytest.mark.parametrize('lost',FOUR_PARTS)
def test_masked_independent_four_item_proof_never_matches_receipt(reward_native,lost):
 engine,graph=reward_native;im=image(ACTUAL[0]);x,y,w,h=graph['预算_'+lost]['recognition']['param']['roi'];im[y:y+h,x:x+w]=0
 def check(reco):
  assert not reco('预算_'+lost,im).hit
  assert ResourceFlow(None,None,reco)._match('village_receipt',im) is None
 in_native_context(engine,im,check)

@pytest.mark.parametrize('slot',range(4))
def test_synthetic_wrong_or_multidigit_four_item_quantity_is_rejected(reward_native,slot):
 engine,_=reward_native;source=image(ACTUAL[0]);x=(220,465,710,955)[slot]
 def check(reco):
  for amount in (0,2,3,10,100,1000):
   im=source.copy();left=x-13;im[348:388,left:left+134]=(20,20,20)
   text='X'+str(amount);width=cv2.getTextSize(text,cv2.FONT_HERSHEY_SIMPLEX,.75,2)[0][0]
   cv2.putText(im,text,(left+130-width,379),cv2.FONT_HERSHEY_SIMPLEX,.75,(255,255,255),2,cv2.LINE_AA)
   assert not reco('预算_village_four_count_'+str(slot),im).hit,(slot,amount)
   assert ResourceFlow(None,None,reco)._match('village_receipt',im) is None,(slot,amount)
 in_native_context(engine,source,check)

def test_synthetic_middle_two_sum_four_cannot_fall_back_or_dispatch(reward_native):
 engine,_=reward_native;im=image(ACTUAL[0]);im[348:388,452:586]=(20,20,20)
 width=cv2.getTextSize('X3',cv2.FONT_HERSHEY_SIMPLEX,.75,2)[0][0]
 cv2.putText(im,'X3',(582-width,379),cv2.FONT_HERSHEY_SIMPLEX,.75,(255,255,255),2,cv2.LINE_AA);calls=[]
 class Session:
  def ready(self,*a):pass
  def capture(self):return im
  def click(self,*a):calls.append(a);return True
  def block_gestures(self,reason):pass
 def check(reco):
  assert reco('预算_village_random_2',im).hit
  assert reco('预算_village_four_outer_present',im).hit
  assert not reco('预算_village_receipt_four',im).hit
  with pytest.raises(RuntimeError):ResourceFlow(Session(),None,reco,pause=lambda:None)._navigate('village_receipt')
 in_native_context(engine,im,check);assert not calls

@pytest.mark.parametrize('file',list(FILES)[2:4])
def test_actual_other_reward_never_matches_four_item_layout(reward_native,file):
 engine,_=reward_native;im=image(file)
 in_native_context(engine,im,lambda reco:reject_four(reco,im))
def reject_four(reco,im):assert not reco('预算_village_receipt_four',im).hit

@pytest.mark.parametrize('file',['village-5660a511da1e42d98ff261dc6e61634f.png','oct02_r110_progress1.png'])
def test_actual_old_two_and_three_rewards_still_have_complete_legacy_layout(reward_native,file):
 engine,_=reward_native;im=image(file)
 def check(reco):
  assert not reco('预算_village_four_outer_present',im).hit
  assert not reco('预算_village_receipt_four',im).hit
  assert reco('预算_village_receipt',im).hit
  assert ResourceFlow(None,None,reco)._match('village_receipt',im) is not None
 in_native_context(engine,im,check)

@pytest.mark.parametrize('label,x,y',[('来自好友',50,190),('暂停',360,180),('购买',360,180),('复活',360,180)])
def test_synthetic_danger_with_complete_four_reward_never_confirms(reward_native,label,x,y):
 from PIL import Image,ImageDraw,ImageFont
 engine,_=reward_native;im=Image.fromarray(image(ACTUAL[0])[:,:,::-1])
 draw=ImageDraw.Draw(im);font=ImageFont.truetype('C:/Windows/Fonts/msyh.ttc',28)
 draw.rectangle([x-2,y-2,x+160,y+38],fill=(235,221,179));draw.text((x,y),label,font=font,fill=(25,20,15));pixels=np.asarray(im)[:,:,::-1].copy();calls=[]
 class Session:
  def ready(self,*a):pass
  def capture(self):return pixels
  def click(self,*a):calls.append(a);return True
  def block_gestures(self,reason):pass
 def check(reco):
  assert reco('预算_village_receipt_four',pixels).hit
  assert reco('玩法_pve_navigation_guard',pixels).hit
  with pytest.raises(RuntimeError):ResourceFlow(Session(),None,reco,pause=lambda:None)._navigate('village_receipt')
 in_native_context(engine,pixels,check);assert not calls
