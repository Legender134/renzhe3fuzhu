"""Real native recovery graph; private frames stay outside the shipped source."""
import os
from pathlib import Path
import pytest

ROOT=Path(__file__).resolve().parents[1]
NATIVE=os.environ.get('MAA_NATIVE_DIR')
FRAMES=Path(os.environ.get('NINJA_RESOURCE_FRAMES',str(ROOT/'.local/task3-device')))
pytestmark=pytest.mark.skipif(not NATIVE,reason='MAA_NATIVE_DIR required')


def recorded(name):
    path=FRAMES/name
    if not path.exists(): pytest.skip('private controller frame not shipped')
    import cv2
    import numpy as np
    return cv2.resize(cv2.imdecode(np.frombuffer(path.read_bytes(),np.uint8),1),(1280,720),interpolation=cv2.INTER_AREA)


def run_recovery(tmp_path,frames,transition=None,slow=True):
    import cv2
    import time
    from ninja_daily.runtime import Engine
    from ninja_daily.policy import guard_overrides

    class Bridge:
        def __init__(self):
            self.now=100.; self.captures=0; self.taps=[]; self.trace=[]; self.actions=[]
            self.staged=False; self.stopped=False; self.ready=True; self.foreground=True
            self.confirmation_cost=.043; self.routing_passes=0; self.current_action=None
        def isReady(self): return self.ready
        def isStopped(self): return self.stopped
        def isGameForeground(self): return self.foreground
        def releaseCapture(self): pass
        def capture(self):
            self.captures+=1; self.now+=.05
            image=frames[min(len(self.taps),len(frames)-1)]
            if self.staged and not self.taps and transition:
                image=transition(self,image)
            return cv2.imencode('.png',image)[1].tobytes()
        def tap(self,x,y):
            # Model the stricter Java dispatch deadline as well as real Python gates.
            age=self.now-engine.session.frame_at
            self.taps.append((x,y,self.captures,age))
            self.actions.append(self.current_action)
            return age<=1.8
        def swipe(self,*args): pytest.fail('recovery must not swipe')

    bridge=Bridge()
    engine=Engine(ROOT/'app/src/main/assets/mr3a',NATIVE,bridge,None,log_dir=tmp_path/'logs')
    engine.session.clock=lambda:bridge.now
    from maa.context import ContextEventSink

    class Trace(ContextEventSink):
        def on_raw_notification(self,context,msg,details):
            name=details.get('name')
            if msg=='Node.Recognition.Starting':
                bridge.trace.append((name,bridge.captures))
            if slow and msg=='Node.Recognition.Failed':
                # Observed Android negative invitation + cross costs already exceed
                # 2 s together; recognition itself is still executed by real Maa.
                bridge.now+={'收起悬赏邀请':.432,'处理叉叉弹窗':1.585}.get(name,0)
            if msg=='Node.Recognition.Succeeded' and name in ('点击左上角退出','再次点击左上角退出'):
                bridge.now+=bridge.confirmation_cost if name=='再次点击左上角退出' else .043
            if msg=='Node.Action.Starting': bridge.current_action=name
            if msg=='Node.PipelineNode.Succeeded' and details['node_details']['name']=='点击左上角退出':
                bridge.staged=True
            if msg=='Node.PipelineNode.Succeeded' and details['node_details']['name']=='back':
                bridge.routing_passes+=1

    sink=Trace(); engine.tasker.add_context_sink(sink)
    started=time.monotonic()
    result=engine.execute(dict(id='house',name='recovery probe',entry='back',overrides=guard_overrides({})))
    bridge.elapsed=time.monotonic()-started
    return result,bridge


def test_slow_negative_guards_then_recorded_house_exit_use_a_fresh_recognized_frame(tmp_path):
    result,bridge=run_recovery(tmp_path,[recorded('expansion-retry-seven-second-result.png'),recorded('44-house-after-home.png')])
    assert result['state']=='checked_unverified',result
    assert len(bridge.taps)==1
    x,y,capture,age=bridge.taps[0]
    assert 42<=x<96 and 30<=y<68
    route_frame=next(frame for name,frame in bridge.trace if name=='点击左上角退出')
    confirm_frame=next(frame for name,frame in bridge.trace if name=='再次点击左上角退出')
    assert capture==confirm_frame>route_frame
    assert age<1.8


def test_vanished_exit_stops_bounded_recovery_without_any_gesture(tmp_path):
    import numpy as np
    result,bridge=run_recovery(tmp_path,[recorded('expansion-retry-seven-second-result.png')],
        transition=lambda bridge,image:np.zeros_like(image),slow=False)
    assert result['state']=='failed',result
    assert bridge.taps==[]
    # The missing target returns to routing, but cannot spin until the 180 s task deadline.
    assert 1<bridge.routing_passes<=12
    assert bridge.elapsed<25


def test_exit_coordinates_are_recognized_again_when_target_moves_between_stages(tmp_path):
    house=recorded('expansion-retry-seven-second-result.png')
    moved=house.copy(); moved[5:205,5:248]=0
    moved[10:90,130:230]=house[10:90,20:120]
    result,bridge=run_recovery(tmp_path,[house,recorded('44-house-after-home.png')],
        transition=lambda bridge,image:moved)
    assert result['state']=='checked_unverified',result
    assert len(bridge.taps)==1
    x,y,_,_=bridge.taps[0]
    assert 152<=x<206 and 30<=y<68  # Fresh box is 110 px right of the routing box.


@pytest.mark.parametrize('gate',['stopped','ready','foreground','stale'])
def test_gate_loss_between_routing_and_confirmation_never_dispatches(tmp_path,gate):
    def transition(bridge,image):
        if gate=='stale': bridge.confirmation_cost=2.1
        else: setattr(bridge,gate,gate=='stopped')
        return image
    result,bridge=run_recovery(tmp_path,[recorded('expansion-retry-seven-second-result.png')],transition)
    assert result['state'] in ('failed','stopped'),result
    assert bridge.taps==[]


def test_invitation_then_cross_keep_priority_over_visible_exit_on_each_pass(tmp_path):
    import cv2
    import numpy as np
    house=recorded('expansion-retry-seven-second-result.png')
    cross=house.copy()
    path=ROOT/'app/src/main/assets/mr3a/resource/image/叉叉0.png'
    template=cv2.imdecode(np.frombuffer(path.read_bytes(),np.uint8),1)
    height,width=template.shape[:2]
    cross[50:50+height,1100:1100+width]=template
    invite=recorded('33-house-stopped-invite.png')
    invite[:180,:250]=house[:180,:250]
    invite[50:50+height,1100:1100+width]=template
    result,bridge=run_recovery(tmp_path,[invite,cross,house,recorded('44-house-after-home.png')])
    assert result['state']=='checked_unverified',result
    assert bridge.actions==['收起悬赏邀请','处理叉叉弹窗','再次点击左上角退出']
    x,y,_,_=bridge.taps[0]
    assert 1125<=x<1240 and 145<=y<180  # Fold, never Accept/Reject.
    x,y,_,_=bridge.taps[1]
    # Another retained cross template recognizes this same icon with a padded box.
    assert 1099<=x<1147 and 48<=y<95


def test_popup_replacing_exit_between_stages_returns_to_priority_routing(tmp_path):
    import cv2
    import numpy as np
    house=recorded('expansion-retry-seven-second-result.png')
    popup=house.copy(); popup[5:205,5:248]=0
    path=ROOT/'app/src/main/assets/mr3a/resource/image/叉叉0.png'
    template=cv2.imdecode(np.frombuffer(path.read_bytes(),np.uint8),1)
    height,width=template.shape[:2]
    popup[50:50+height,1100:1100+width]=template
    result,bridge=run_recovery(tmp_path,[house,recorded('44-house-after-home.png')],
        transition=lambda bridge,image:popup)
    assert result['state']=='checked_unverified',result
    assert bridge.actions==['处理叉叉弹窗']
    x,y,_,_=bridge.taps[0]
    assert 1099<=x<1147 and 48<=y<95
