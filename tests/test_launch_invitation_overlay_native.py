"""Recorded Oct7 invitation over sign-in; fake taps are regression evidence only."""
import hashlib
import os
from pathlib import Path
from copy import deepcopy
import pytest
from ninja_daily.policy import FIXED
from test_launch_overlay import launch_graph
from test_gameplay_visuals import native,in_native_context,frame
from test_launch_exit_overlay_native import load,first,actual as exit_actual

FILES={
 'bounty':('r186_oct07_launch_prepare_watch_1226_09.png','1f4bf521075adb17960cf56fbcf6576fde8a0db4de8ecac81a00274f412a6188'),
 'family':('r186_oct07_before_seed_1224.png','cbc2a1b6f6f97d6e1f687371b2918875cf49919db7cdaef8b61d7216047b3402'),
}
def actual(name):
 import cv2,numpy as np
 filename,sha=FILES[name]
 path=Path(__file__).resolve().parents[1]/'.local/expanded-gameplay-20260907'/filename
 if not path.exists():
  path=(Path(os.environ.get('NINJA_DAILY_FRAME_DIR') or Path.home()/'.codex/tmp/ninja-daily-20261003'))/filename
 assert path.is_file(),'mandatory Oct7 invitation frame missing'
 raw=path.read_bytes();assert hashlib.sha256(raw).hexdigest()==sha
 return cv2.resize(cv2.imdecode(np.frombuffer(raw,np.uint8),1),(1280,720),interpolation=cv2.INTER_AREA)

def test_launch_invitation_keeps_original_four_proofs(launch_graph):
 for i,part in enumerate(('标题','来自好友','白色收起标签','黑色上箭头')):
  assert launch_graph['离线启动邀请部分_'+str(i)]['recognition']==deepcopy(FIXED['悬赏邀请'+part]['recognition'])
 assert launch_graph['离线启动收起悬赏邀请']['recognition']['param']=={'all_of':['离线启动邀请部分_'+str(i) for i in range(4)],'box_index':2}
 assert launch_graph['离线启动收起悬赏邀请']['next']==['启动游戏entry']
 assert launch_graph['离线启动收起悬赏邀请']['max_hit']==1

@pytest.mark.parametrize('masked',[None,0,1,2,3])
def test_actual_bounty_requires_complete_identity_before_signin(native,launch_graph,tmp_path,masked):
 load(native,launch_graph,tmp_path);image=actual('bounty')
 if masked is not None:
  x,y,w,h=launch_graph['离线启动邀请部分_'+str(masked)]['recognition']['param']['roi']
  image[y:y+h,x:x+w]=100  # Explicit synthetic missing-proof negative.
 def check(reco):
  assert reco('离线启动收起悬赏邀请',image).hit is (masked is None)
  expected='离线启动收起悬赏邀请' if masked is None else '离线启动邀请任务出错'
  for entry in ('启动游戏entry','离线启动主页等待','离线启动签到页面','离线启动签到没有右侧勾勾','离线启动签到没有上层勾勾','离线启动签到等待关闭'):
   assert first(launch_graph,reco,image,entry)==expected
  if masked is None:
   box=reco(expected,image).box
   assert 1125<=box.x<1240 and 145<=box.y<180
 in_native_context(native,image,check)
 if masked is not None:
  from ninja_daily.runtime import bounded
  from ninja_daily.evidence import classify
  capture,click=native.session.capture,native.session.click;calls=[]
  try:
   native.session.capture=lambda:image
   native.session.click=lambda x,y:calls.append((x,y)) or True
   job=bounded(native.tasker.post_task('启动游戏entry'),30,require_success=False)
   rows=[dict(name=n.name,success=n.completed and (n.action is None or n.action.success)) for n in job.get().nodes]
   assert not calls and classify('launch',rows,job.succeeded,False)['state']=='failed'
  finally:native.session.capture,native.session.click=capture,click

def test_actual_family_invitation_is_not_bounty_and_stops(native,launch_graph,tmp_path):
 load(native,launch_graph,tmp_path);image=actual('family')
 def check(reco):
  assert not reco('离线启动收起悬赏邀请',image).hit
  assert first(launch_graph,reco,image)=='离线启动邀请任务出错'
 in_native_context(native,image,check)

def test_native_fold_recaptures_before_original_day4_claim(native,launch_graph,tmp_path):
 from ninja_daily.runtime import bounded
 load(native,launch_graph,tmp_path)
 capture,click=native.session.capture,native.session.click
 scene=[actual('bounty')];calls=[]
 try:
  native.session.capture=lambda:scene[0]
  def tap(x,y):
   calls.append((x,y))
   if len(calls)==1:
    assert 1134<=x<1230 and 150<=y<180
    scene[0]=exit_actual('signin')
   elif len(calls)==2:
    assert 810<=x<890 and 350<=y<442
    scene[0]=frame('sep22_launch_r11_result.png')
   elif len(calls)==3:
    assert 519<=x<760 and 596<=y<691
    scene[0]=frame('goal_arena_r9_bounded_reset_home.png')
   else:pytest.fail('unexpected extra click')
   return True
  native.session.click=tap
  job=bounded(native.tasker.post_task('启动游戏entry'),45,require_success=False)
  assert job.succeeded and len(calls)==3
  names=[n.name for n in job.get().nodes]
  assert names.index('离线启动收起悬赏邀请')<names.index('离线启动签到领取')<names.index('离线启动签到奖励确认')
  assert names[-1]=='启动游戏到了主页面'
 finally:native.session.capture,native.session.click=capture,click
