"""Same five combat-state OCR crops with the verified light model."""
import json
import pytest
from test_gameplay_visuals import native,frame,in_native_context,REPO
NAMES=('death','card_shop','opponent_wait','prepare_intro','loading_text')

def test_combat_model_keeps_every_original_roi_threshold_and_expression():
 graph={}
 for p in (REPO/'vendor/mr3a/resource/pipeline').glob('*.json'):graph.update(json.loads(p.read_text('utf8')))
 for n in NAMES:
  original=graph['玩法_'+n]['recognition']
  assert graph['玩法_pve_fast_'+n]['recognition']==dict(type='OCR',param=dict(original['param'],model='pve_navigation'))
  assert 'model' not in original['param']

@pytest.mark.parametrize('file',['expanded_fix15_battle.png','expanded_fix15_battle_now.png','expanded_fix16_loading.png','expanded_fix15_settlement_now.png'])
def test_fast_combat_nodes_agree_on_current_recordings(native,file):
 img=frame(file)
 def check(reco):
  for n in NAMES:assert reco('玩法_pve_fast_'+n,img).hit==reco('玩法_'+n,img).hit,(file,n)
 in_native_context(native,img,check)

@pytest.mark.parametrize('name,labels',[
 ('death',['角色死亡','挑战结束','继续接力','复活倒计时','是否复活','跳过']),
 ('card_shop',['卡片商店']),('opponent_wait',['等待对方结束中']),
 ('prepare_intro',['准备开始','挑战开始']),
 ('loading_text',['加载中','正在加载','准备出发','战斗开始']),
])
def test_fast_combat_positive_state_labels(native,name,labels):
 from PIL import Image,ImageDraw,ImageFont
 import numpy as np
 font=ImageFont.truetype('C:/Windows/Fonts/msyh.ttc',28)
 x,y,w,h=native.resource.get_node_data('玩法_'+name)['recognition']['param']['roi']
 for label in labels:
  img=Image.new('RGB',(1280,720),(220,210,180));d=ImageDraw.Draw(img)
  d.text((x+8,y+h//2-20),label,font=font,fill=(20,20,20))
  pixels=np.asarray(img)[:,:,::-1].copy()
  assert in_native_context(native,pixels,lambda r:r('玩法_pve_fast_'+name,pixels).hit),(name,label)
