"""Real Maa callbacks, immutable reward PNG and original freeze; host bridge only."""
from pathlib import Path
from datetime import datetime
import os
import cv2,numpy as np
import pytest
from ninja_daily.evidence import PROOF
from ninja_daily.journal import Journal
from ninja_daily.runtime import Engine

NATIVE=os.environ.get('MAA_NATIVE_DIR')
pytestmark=pytest.mark.skipif(not NATIVE,reason='Verified Maa 5.12.2 native runtime required')
ROOT=Path(__file__).resolve().parents[1]/'app/src/main/assets/mr3a'

class Bridge:
    def __init__(self,fail):self.phase=0;self.fail=fail;self.calls=[]
    def isReady(self):return True
    def isStopped(self):return False
    def isGameForeground(self):return True
    def capture(self):return cv2.imencode('.png',np.full((720,1280,3),50+50*self.phase,np.uint8))[1].tobytes()
    def releaseCapture(self):pass
    def tap(self,*args):
        self.calls.append(args)
        if self.phase==1 and self.fail:return False
        self.phase+=1;return True

@pytest.mark.parametrize('task,index',[(task,index) for task in
    ['mail','house','rank','battle_pass','patrol_rewards','rice','summon','launch']
    for index in range(len(PROOF[task]))])
@pytest.mark.parametrize('fail',[False,True])
def test_native_scoped_execution_uses_original_two_actions_and_acks(tmp_path,task,index,fail):
    j=Journal(tmp_path/'daily',now=lambda:datetime.fromisoformat('2026-10-08T04:30:00+08:00'))
    run=j.start_run({'tasks':[task]});b=Bridge(fail);notifications=[]
    e=Engine(ROOT,NATIVE,b,None,log_dir=tmp_path/'logs',journal=j,
             day=j.current_day(),day_provider=j.current_day,notify=notifications.append)
    first,second=PROOF[task][index]
    graph={name:dict(recognition={'type':'ColorMatch','param':{'roi':[0,0,3,3],
           'lower':[[value]*3],'upper':[[value]*3],'count':9,'connected':False}},
           action={'type':'Click','param':{'target':[640,360,1,1],'target_offset':[0,0,0,0]}},
           next=nxt,on_error=[],pre_delay=0,post_delay=0,timeout=1000)
           for name,nxt,value in [(first,[second],50),(second,[],100)]}
    graph[second]['pre_wait_freezes']={'time':300,'threshold':.85}
    original=e.session.capture; prior=set(e.tasker._sink_holder)
    result=e.execute(dict(id=task,name=task,entry=first,overrides=graph))
    assert e.session.capture==original and set(e.tasker._sink_holder)==prior
    assert len(b.calls)==2 and notifications
    receipts=j.data['receipts']
    if fail:
        assert result['state']=='failed' and not receipts
    else:
        assert result['state']=='completed' and len(receipts)==1
        saved=receipts[0];assert saved['run_id']==run['run_id'] and saved['task_id']==task and saved['label']=='reward'
        im=cv2.imread(str(j.root/saved['path']));assert im.shape==(720,1280,3) and np.all(im==100)
        assert sum(row.get('kind')=='reward_receipt' for row in result['evidence'])==1
        proof=next(row for row in result['evidence'] if row.get('kind')=='reward_receipt')
        assert proof['claim']==first and proof['confirmation']==second
