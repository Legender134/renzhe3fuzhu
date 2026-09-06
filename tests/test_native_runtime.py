"""Opt-in real MaaFramework 5.12.2 smoke, using synthetic screen/bridge traces."""
import os
from pathlib import Path
import threading
import pytest

NATIVE=os.environ.get('MAA_NATIVE_DIR')
pytestmark=pytest.mark.skipif(not NATIVE,reason='Set MAA_NATIVE_DIR to verified MaaFramework 5.12.2 native directory')

def test_actual_native_load_resource_home_recognition_and_custom_click(tmp_path):
    import cv2
    import numpy as np
    from ninja_daily.runtime import Engine,bounded
    class Bridge:
        def releaseCapture(self): pass
        def __init__(self): self.calls=[]
        def isReady(self): return True
        def isStopped(self): return False
        def isGameForeground(self): return True
        def capture(self): return cv2.imencode('.png',np.zeros((1080,1920,3),np.uint8))[1].tobytes()
        def tap(self,x,y): self.calls.append((x,y)); return True
        def swipe(self,*args): self.calls.append(args); return True
    bridge=Bridge()
    root=Path(__file__).resolve().parents[1]/'app/src/main/assets/mr3a'
    stopped=threading.Event()
    engine=Engine(root,NATIVE,bridge,stopped,log_dir=tmp_path/'logs')
    diagnostic=engine.diagnose()
    assert diagnostic['resource_loaded']
    assert not diagnostic['home_recognized']
    assert bridge.calls==[]
    # A malformed compound-recognition definition can silently become DirectHit.
    # The house-only cancellation must never match an unrelated blank frame.
    from maa.pipeline import JAnd
    cancel=engine.resource.get_node_data('小屋取消继续修炼')
    probe=bounded(engine.tasker.post_recognition('And',JAnd(**cancel['recognition']['param']),np.zeros((720,1280,3),np.uint8)),5,require_success=False)
    assert not any(n.recognition.hit for n in probe.get().nodes)
    for name in ('没有收取饭团红点','战令没红点'):
        node=engine.resource.get_node_data(name)
        probe=bounded(engine.tasker.post_recognition('And',JAnd(**node['recognition']['param']),np.zeros((720,1280,3),np.uint8)),5,require_success=False)
        assert not any(n.recognition.hit for n in probe.get().nodes),name
    invite=engine.resource.get_node_data('收起悬赏邀请')
    probe=bounded(engine.tasker.post_recognition('And',JAnd(**invite['recognition']['param']),np.zeros((720,1280,3),np.uint8)),5,require_success=False)
    assert not any(n.recognition.hit for n in probe.get().nodes)
    # Real native callback -> Python CustomController -> physical Java-style bridge.
    bounded(engine.controller.post_screencap(),5)
    bounded(engine.controller.post_click(640,360),5)
    assert bridge.calls==[(960,540)]
    # Exercise retained upstream ResetCount and Count callbacks in native task execution.
    overrides={'Smoke':{'action':{'type':'Custom','param':{'custom_action':'ResetCount'}},'next':['SmokeCount']},
               'SmokeCount':{'recognition':{'type':'Custom','param':{'custom_recognition':'Count','custom_recognition_param':{'target':1}}}}}
    job=bounded(engine.tasker.post_task('Smoke',overrides),10,engine.session)
    assert job.succeeded
    # A second native task must not inherit a previous task's Count hit budget.
    second=bounded(engine.tasker.post_task('SmokeCount',overrides),10,engine.session)
    assert second.succeeded
    assert engine.resource.get_node_data('使用钥匙召唤')['enabled'] is False
    assert engine.resource.get_node_data('给特定好友送饭团')['enabled'] is False
    assert engine.resource.get_node_data('点击一些返回按钮')['enabled'] is False
    assert '点击一些返回按钮' not in str(engine.resource.get_node_data('back')['next'])
    stopped.set()
    failed=engine.controller.post_click(640,360)
    bounded(failed,5,require_success=False)
    assert failed.failed
    assert bridge.calls==[(960,540)]
