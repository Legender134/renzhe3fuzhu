"""Maa receives a normalized 1280x720 crop; Accessibility uses physical pixels."""
import time
import threading
from .viewport import Viewport

class BridgeSession:
    def __init__(self,bridge,viewport=None,stop_event=None,deadline=None,day=None,day_provider=None,clock=None):
        self.bridge=bridge; self.rect=viewport; self.stop_event=stop_event
        self.viewport=None; self.frame_at=0; self.clock=clock or time.monotonic; self.failure=''
        self.deadline=deadline; self.day=day; self.day_provider=day_provider
        self.capture_metrics={}
        self._gesture_blocked=threading.Event()
        self._cancellation_reason='引擎已停止'

    def block_gestures(self,reason='引擎已停止'):
        # Irreversible for this session, independent of the resettable user event.
        if not self._gesture_blocked.is_set(): self._cancellation_reason=reason
        self._gesture_blocked.set()

    def stopped(self):
        return bool((self.stop_event and self.stop_event.is_set()) or self.bridge.isStopped())

    def ready(self,gesture=False):
        if self._gesture_blocked.is_set(): raise RuntimeError(self._cancellation_reason)
        if self.stopped(): raise RuntimeError('已停止')
        if not self.bridge.isReady(): raise RuntimeError('无障碍权限不可用')
        if not self.bridge.isGameForeground(): raise RuntimeError('游戏不在前台')
        if self.failure: raise RuntimeError(self.failure)
        if self.deadline is not None and self.clock() >= self.deadline:
            self.block_gestures('运行时间预算已到，已停止'); raise RuntimeError(self._cancellation_reason)
        if self.day is not None and self.day_provider and self.day_provider() != self.day:
            self.block_gestures('运行跨越每日边界，已停止'); raise RuntimeError(self._cancellation_reason)
        if gesture and (self.viewport is None or self.clock()-self.frame_at>2): raise RuntimeError('截图已过期')

    def capture(self,diagnostic=False):
        import cv2
        import numpy as np
        try:
            if not diagnostic: self.ready()
            started=self.clock()
            raw=self.bridge.capture()
            received=self.clock()
            self.capture_metrics={'bridge_ms':round((received-started)*1000,2)}
            if raw is None: raise RuntimeError('截图返回空数据')
            # Chaquopy primitive arrays expose the buffer protocol: one bulk copy
            # preserves signed byte bits without millions of per-element JNI calls.
            try:
                encoded=bytes(raw)
            finally:
                self.bridge.releaseCapture()
                del raw
            converted=self.clock()
            self.capture_metrics.update(bytes=len(encoded),conversion_ms=round((converted-received)*1000,2))
            image=cv2.imdecode(np.frombuffer(encoded,dtype=np.uint8),cv2.IMREAD_COLOR)
            self.capture_metrics.update(decode_ms=round((self.clock()-converted)*1000,2),total_ms=round((self.clock()-started)*1000,2))
            if image is None or self.clock()-started>2: raise RuntimeError('截图失败或超时')
            h,w=image.shape[:2]
            try: viewport=Viewport.resolve(w,h,self.rect)
            except ValueError:
                if diagnostic:
                    self.viewport=None
                    return image
                raise
            if self.viewport and viewport!=self.viewport: raise RuntimeError('截图尺寸发生变化，请重新校准')
            if not diagnostic: self.ready()
            self.viewport=viewport; self.frame_at=started
            x,y,cw,ch=viewport.x,viewport.y,viewport.width,viewport.height
            return cv2.resize(image[y:y+ch,x:x+cw],(1280,720),interpolation=cv2.INTER_AREA)
        except Exception as exc:
            self.failure=str(exc)
            return None

    def click(self,x,y):
        try:
            self.ready(True); point=self.viewport.point(x,y)
            self.ready(True)
            if not self.bridge.tap(*point): raise RuntimeError('点击失败')
            return True
        except Exception as exc: self.failure=str(exc); return False

    def swipe(self,x1,y1,x2,y2,duration):
        try:
            self.ready(True)
            if not 1<=duration<=1500: raise ValueError('滑动时长超限')
            start=self.viewport.point(x1,y1); end=self.viewport.point(x2,y2)
            self.ready(True)
            if not self.bridge.swipe(*start,*end,duration): raise RuntimeError('滑动失败')
            return True
        except Exception as exc: self.failure=str(exc); return False

def make_controller(session):
    from maa.controller import CustomController
    class AccessibilityController(CustomController):
        def get_features(self): return 0
        def connect(self): return bool(session.bridge.isReady())
        def connected(self): return bool(session.bridge.isReady())
        def request_uuid(self): return 'android-local-accessibility'
        def start_app(self,intent): return False  # User enters game; no task launches other apps.
        def stop_app(self,intent): return False
        def screencap(self):
            import numpy as np
            result=session.capture()
            return result if result is not None else np.zeros((0,0,3),dtype=np.uint8)
        def click(self,x,y): return session.click(x,y)
        def swipe(self,x1,y1,x2,y2,duration): return session.swipe(x1,y1,x2,y2,duration)
        def touch_down(self,contact,x,y,pressure): return False
        def touch_move(self,contact,x,y,pressure): return False
        def touch_up(self,contact): return False
        def click_key(self,keycode):
            try:
                session.ready(True)
                return keycode in (3,4) and bool(session.bridge.key(keycode))
            except Exception as exc: session.failure=str(exc); return False
        def input_text(self,text): return False
        def key_down(self,keycode): return False
        def key_up(self,keycode): return False
    return AccessibilityController()
