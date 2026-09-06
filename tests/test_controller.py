import pytest
from ninja_daily.bridge_controller import BridgeSession
from ninja_daily.viewport import Viewport

class Bridge:
    def __init__(self): self.stopped=False; self.ready=True; self.foreground=True; self.calls=[]
    def isStopped(self): return self.stopped
    def isReady(self): return self.ready
    def releaseCapture(self): pass
    def isGameForeground(self): return self.foreground
    def tap(self,x,y): self.calls.append((x,y)); return True
    def swipe(self,*args): self.calls.append(args); return True

def session():
    b=Bridge(); s=BridgeSession(b); s.viewport=Viewport.resolve(1920,1080); s.frame_at=s.clock(); return b,s

def test_stop_stale_frame_and_foreground_loss_block_every_gesture():
    b,s=session(); assert s.click(640,360); assert b.calls==[(960,540)]
    b.stopped=True; assert not s.click(0,0)
    b.stopped=False; b.foreground=False; assert not s.click(0,0)
    b.foreground=True; s.frame_at-=3; assert not s.click(0,0)
    assert len(b.calls)==1

def test_bad_coordinates_and_long_swipes_are_rejected_without_bridge_action():
    b,s=session()
    assert not s.click(-1,200)
    assert not s.swipe(0,0,100,100,9000)
    assert not s.swipe(0,0,1280,720,200)
    assert b.calls==[]

def test_bridge_failure_is_sticky_and_cannot_report_success():
    b,s=session(); b.ready=False
    assert not s.click(0,0)
    assert s.failure

def test_swipe_uses_same_nonzero_origin_transform_as_click():
    b,s=session(); s.viewport=Viewport.resolve(2400,1080,[240,0,1920,1080])
    assert s.swipe(100,100,1100,600,400)
    assert b.calls==[(390,150,1890,900,400)]

def test_portrait_diagnostic_can_report_screenshot_without_actionable_viewport():
    import numpy as np
    import cv2
    b,s=session(); s.viewport=None
    b.capture=lambda:cv2.imencode('.png',np.zeros((1920,1080,3),np.uint8))[1].tobytes()
    assert s.capture(diagnostic=True) is not None
    assert s.viewport is None
    assert not s.click(0,0)

def test_screenshot_uses_primitive_buffer_without_per_byte_iteration():
    import numpy as np
    import cv2
    class PrimitiveBuffer(bytearray):
        def __iter__(self):
            raise AssertionError('Per-byte Java access must not be used for a screenshot')
    b,s=session()
    frame=np.full((1080,1920,3),173,np.uint8)
    raw=PrimitiveBuffer(cv2.imencode('.bmp',frame)[1].tobytes())
    b.capture=lambda:raw
    released=[]
    def release():
        released.append(True)
        raw[:]=b'\x00'*len(raw)
    b.releaseCapture=release
    decoded=s.capture()
    assert decoded is not None,s.failure
    assert decoded.shape==(720,1280,3)
    assert (decoded==173).all()
    assert released==[True]  # Python owns an independent copy before Java can reuse storage.
