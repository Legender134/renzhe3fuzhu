"""Navigation OCR model provenance and stop-screen recognition, without gestures."""
import hashlib
import json
from pathlib import Path
import pytest
from test_gameplay_visuals import native,frame,in_native_context,REPO

GUARDS=('friend_overlay','pause_dialog','unknown_dialog','pve_revive')

def test_family_art_header_uses_a_fixed_local_template():
 graph=json.loads((REPO/'vendor/mr3a/resource/pipeline/公共周常.json').read_text('utf8'))
 reco=graph['玩法_family_main_title']['recognition']
 assert reco['type']=='TemplateMatch'
 assert reco['param']['template']==['local-family-main-title.png']
 assert reco['param']['roi']==[90,0,260,105] and reco['param']['threshold']==.9

@pytest.mark.parametrize('file',['prepare_intro_closed.png','expanded_fix14_progress.png'])
def test_family_header_keeps_both_page_proofs(native,file):
 img=frame(file)
 assert in_native_context(native,img,lambda r:r('玩法_prepare_entry',img).hit)
 for x,y,w,h in [(90,0,260,105),(700,51,133,47)]:
  masked=img.copy();masked[y:y+h,x:x+w]=0
  assert not in_native_context(native,masked,lambda r:r('玩法_prepare_entry',masked).hit)

def test_family_title_outside_header_cannot_authorize_entry(native):
 img=frame('expanded_fix14_progress.png');moved=img.copy()
 moved[200:305,90:350]=img[0:105,90:350];moved[0:105,90:350]=0
 assert not in_native_context(native,moved,lambda r:r('玩法_prepare_entry',moved).hit)

def test_navigation_model_preserves_crop_threshold_and_text_contract():
 graph={}
 for path in (REPO/'vendor/mr3a/resource/pipeline').glob('*.json'):
  graph.update(json.loads(path.read_text('utf8')))
 for name in GUARDS:
  original=graph['玩法_'+name]['recognition']
  replacement=graph['玩法_pve_navigation_'+name]['recognition']
  assert replacement==dict(type='OCR',param=dict(original['param'],model='pve_navigation'))
  assert 'model' not in original['param']
 assert graph['玩法_pve_navigation_guard']['recognition']['param']['any_of']==['玩法_pve_navigation_'+n for n in GUARDS]+['玩法_relay_selector']

def test_navigation_model_has_pinned_public_sources_and_exact_files():
 root=REPO/'vendor/mr3a/resource/model/ocr/pve_navigation'
 manifest=json.loads((root/'model-origin.json').read_text('utf8'))
 assert manifest['commit']=='dabcd4681ac990dc4361de26416d986abd80e4aa'
 assert manifest['source']=='https://github.com/MaaXYZ/MaaCommonAssets'
 assert manifest['path']=='OCR/ppocr_v6/tiny'
 assert set(manifest['files'])=={'det.onnx','rec.onnx','keys.txt','README.md'}
 for name,expected in manifest['files'].items():
  assert hashlib.sha256((root/name).read_bytes()).hexdigest()==expected
  assert (root/name).read_bytes()==(REPO/'app/src/main/assets/mr3a/resource/model/ocr/pve_navigation'/name).read_bytes()

@pytest.mark.parametrize('file,blocked',[
 ('expanded_fix10_home_stable.png',False),('family_revisit_right_stable.png',False),
 ('expanded_arena_fix9_paused.png',True),('expanded_closed_duels_fix10_after.png',True),
 ('shop_d_dialog.png',False),('expanded_fix10_arena_exit_dialog.png',True),
 ('expanded_arena_fix8_progress.png',False),
])
def test_navigation_model_recorded_screens(native,file,blocked):
 img=frame(file)
 assert in_native_context(native,img,lambda reco:reco('玩法_pve_navigation_guard',img).hit)==blocked

def test_unrecognized_shop_dialog_cannot_authorize_navigation(native):
 # Its purchase button is below the generic dialog ROI. Absence of a stop
 # phrase never replaces the required positive identity of the target page.
 from ninja_daily.pve_modes import PveFlow
 from ninja_daily.visual_flow import FlowStopped
 img=frame('shop_d_dialog.png');calls=[]
 class Session:
  def ready(self,*a):pass
  def capture(self):return img
  def click(self,*a):calls.append(a);return True
 def run(reco):
  with pytest.raises(FlowStopped):PveFlow(Session(),reco,pause=lambda:None).act('home_family')
 in_native_context(native,img,run)
 assert calls==[]

@pytest.mark.parametrize('file,target,authorizers',[
 ('expanded_fix10_home_stable.png','home_family',()),
 ('family_revisit_right_stable.png','family_portal',('family_adventure',)),
 ('prepare_levels.png','prepare_challenge',('prepare_lobby',)),
 ('goal_first_reward_diagnostic.png','prepare_reward_dismiss',('prepare_reward',)),
 ('goal_earned_tree_live1.png','prepare_reward_dismiss',('prepare_reward',)),
])
def test_navigation_full_fresh_action_path_in_native_callback(native,file,target,authorizers):
 from ninja_daily.pve_modes import PveFlow
 img=frame(file);calls=[]
 class Session:
  def ready(self,*a):pass
  def capture(self):return img
  def click(self,*a):calls.append(a);return True
 in_native_context(native,img,lambda reco:PveFlow(Session(),reco,pause=lambda:None).act(target,authorizers))
 assert len(calls)==1

@pytest.mark.parametrize('node,labels',[
 ('friend_overlay',['来自好友']),
 ('pause_dialog',['继续游戏','回到游戏','重新开始','退出游戏','暂停']),
 ('unknown_dialog',['提示','温馨提示','网络异常','连接中断','购买','确认购买']),
 ('pve_revive',['是否复活','立即复活','复活','继续接力','接力','免费接力','勾玉接力','复活倒计时10']),
])
@pytest.mark.parametrize('edge',['left','right'])
def test_navigation_model_stop_labels_inside_original_crop(native,node,labels,edge):
 # Generated Chinese labels cover all stop expressions at both crop edges;
 # these are synthetic calibration inputs, not real revival-screen evidence.
 from PIL import Image,ImageDraw,ImageFont
 import numpy as np
 font_path=Path('C:/Windows/Fonts/msyh.ttc')
 if not font_path.exists():pytest.skip('Chinese test font unavailable')
 font=ImageFont.truetype(str(font_path),28)
 x,y,w,h=native.resource.get_node_data('玩法_'+node)['recognition']['param']['roi']
 for label in labels:
  img=Image.new('RGB',(1280,720),(235,221,179));draw=ImageDraw.Draw(img)
  bounds=draw.textbbox((0,0),label,font=font);width=bounds[2]-bounds[0]
  tx=x+3 if edge=='left' else x+w-width-3
  draw.text((tx,y+h//2-22),label,font=font,fill=(25,20,15))
  pixels=np.asarray(img)[:,:,::-1].copy()
  assert in_native_context(native,pixels,lambda reco:reco('玩法_pve_navigation_'+node,pixels).hit),(node,label,edge)
