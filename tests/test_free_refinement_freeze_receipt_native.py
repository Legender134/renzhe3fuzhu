"""Actual Maa pre-freeze callbacks with animated host frames; no device connection."""
from datetime import datetime
from pathlib import Path
import os
import cv2
import numpy as np
import pytest
from ninja_daily.journal import Journal
from ninja_daily.runtime import Engine

NATIVE = os.environ.get('MAA_NATIVE_DIR')
pytestmark = pytest.mark.skipif(not NATIVE, reason='Verified Maa native runtime required')
ROOT = Path(__file__).resolve().parents[1]/'app/src/main/assets/mr3a'


@pytest.mark.parametrize('mode',['animation','wrong_latest_button','failed_ack','unscoped_rice'])
def test_original_two_actions_and_original_captures(mode,tmp_path):
    class Bridge:
        def __init__(self): self.phase=0; self.calls=[]; self.captures=0; self.reward_captures=0
        def isReady(self): return True
        def isStopped(self): return False
        def isGameForeground(self): return True
        def capture(self):
            self.captures += 1
            im=np.full((720,1280,3),50+50*self.phase,np.uint8)
            im[500,500]=self.captures%250
            if self.phase == 1:
                self.reward_captures += 1
                if mode == 'wrong_latest_button' and self.reward_captures > 1: im[:3,:3]=101
            return cv2.imencode('.png',im)[1].tobytes()
        def releaseCapture(self): pass
        def tap(self,*args):
            self.calls.append(args)
            if self.phase == 1 and mode == 'failed_ack': return False
            self.phase += 1; return True
    task='rice' if mode == 'unscoped_rice' else 'summon'
    first,second=('全部收取','确定') if task == 'rice' else ('免费炼化','炼化确定')
    j=Journal(tmp_path/'daily',now=lambda:datetime.fromisoformat('2026-10-08T06:00:00+08:00'))
    run=j.start_run({'tasks':[task]}); b=Bridge()
    e=Engine(ROOT,NATIVE,b,None,log_dir=tmp_path/'logs',journal=j,day=j.current_day(),day_provider=j.current_day)
    graph={name:dict(recognition={'type':'ColorMatch','param':{'roi':[0,0,3,3],
             'lower':[[value]*3],'upper':[[value]*3],'count':9,'connected':False}},
             action={'type':'Click','param':{'target':[640,360,1,1],'target_offset':[0,0,0,0]}},
             next=nxt,on_error=[],pre_delay=0,post_delay=0,timeout=1000)
             for name,nxt,value in [(first,[second],50),(second,[],100)]}
    graph[second]['pre_wait_freezes']={'time':300,'threshold':.85}
    result=e.execute(dict(id=task,name=task,entry=first,overrides=graph))
    assert len(b.calls)==2 and b.captures==4  # Original claim/reco plus two freeze captures.
    if mode == 'animation':
        assert result['state']=='completed' and len(j.data['receipts'])==1
        receipt=j.data['receipts'][0]
        assert receipt['run_id']==run['run_id'] and receipt['task_id']=='summon'
        image=cv2.imread(str(j.root/receipt['path']))
        assert image[500,500,0]==4 and np.all(image[:3,:3]==100)
    else:
        assert not j.data['receipts']
        assert result['state']==('failed' if mode=='failed_ack' else 'checked_unverified')
