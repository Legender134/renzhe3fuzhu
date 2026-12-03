package io.github.ninjadaily.assistant;

import android.accessibilityservice.AccessibilityService;
import android.accessibilityservice.GestureDescription;
import android.app.KeyguardManager;
import android.content.Intent;
import android.content.res.Configuration;
import android.graphics.Bitmap;
import android.graphics.Path;
import android.graphics.Point;
import android.graphics.Rect;
import android.hardware.HardwareBuffer;
import android.os.Build;
import android.os.Handler;
import android.os.Looper;
import android.os.PowerManager;
import android.os.SystemClock;
import android.view.Display;
import android.view.Gravity;
import android.view.WindowManager;
import android.view.ViewTreeObserver;
import android.view.accessibility.AccessibilityEvent;
import android.view.accessibility.AccessibilityNodeInfo;
import android.view.accessibility.AccessibilityWindowInfo;
import android.widget.Button;

import java.util.concurrent.CountDownLatch;
import java.util.concurrent.ExecutorService;
import java.util.concurrent.Executors;
import java.util.concurrent.TimeUnit;
import java.util.concurrent.atomic.AtomicBoolean;
import java.util.concurrent.atomic.AtomicLong;

public final class AssistantAccessibilityService extends AccessibilityService {
    static final String GAME="com.pandadastudio.ninjamustdie3";
    static volatile AssistantAccessibilityService current;
    final GestureGate gate=new GestureGate();
    private final Handler main=new Handler(Looper.getMainLooper());
    private final ExecutorService screenshots=Executors.newSingleThreadExecutor();
    private volatile boolean connected;
    private Button overlay;
    private long overlayToken;
    private final Rect overlayBounds=new Rect();
    private final AtomicBoolean capturePending=new AtomicBoolean();
    private final AtomicLong captureSeq=new AtomicLong();
    private long lastCaptureRequest;
    private final LosslessFrame losslessFrame=new LosslessFrame();
    volatile int frameWidth,frameHeight;
    volatile String failure="";
    volatile String gestureFailure="";
    volatile long lastFrameId, screenshotCallbackMs, imageEncodeMs, captureTotalMs;

    @Override protected void onServiceConnected() { connected=true; current=this; }
    @Override public void onAccessibilityEvent(AccessibilityEvent event) {
        // Read the live active window, never trust a delayed event's package name.
        RunCoordinator c=RunCoordinator.get(this);
        ControlBridge b=c.bridge;
        if (b!=null && !gate.stopped() && !targetAllowed(b)) c.stop("前台窗口已变化，已停止");
    }
    @Override public void onInterrupt() { revoke(); }
    @Override public void onDestroy() { revoke(); screenshots.shutdown(); super.onDestroy(); }
    @Override public boolean onUnbind(Intent intent) { revoke(); return super.onUnbind(intent); }
    @Override public void onConfigurationChanged(Configuration config) {
        super.onConfigurationChanged(config); RunCoordinator.get(this).stop("屏幕方向已变化，请重新检查");
    }
    private void revoke() {
        connected=false; gate.stop();
        if (current==this) current=null;
        RunCoordinator.get(this).stop("无障碍服务已断开"); hideOverlay();
    }
    boolean ready() { return connected && current==this; }
    private boolean unlocked() {
        return !getSystemService(KeyguardManager.class).isKeyguardLocked()
            && getSystemService(PowerManager.class).isInteractive();
    }
    private String foreground() {
        AccessibilityNodeInfo node=getRootInActiveWindow();
        if (node==null) return "";
        try { return String.valueOf(node.getPackageName()); } finally { node.recycle(); }
    }
    boolean gameForeground() { return ready() && GAME.equals(foreground()); }
    private boolean targetAllowed(ControlBridge b) {
        if (!ready() || !unlocked() || b.isStopped()) return false;
        String pkg=foreground();
        if (b.mode==ControlBridge.Mode.GAME) return GAME.equals(pkg);
        if (b.mode==ControlBridge.Mode.SELF_TEST)
            return getPackageName().equals(pkg) && MainActivity.selfTestVisible;
        return GAME.equals(pkg) || getPackageName().equals(pkg);
    }
    private int[] geometry() {
        Display d=getSystemService(WindowManager.class).getDefaultDisplay();
        Point size=new Point(); d.getRealSize(size);
        return new int[]{size.x,size.y,d.getRotation()};
    }
    private CaptureRequest.Window captureWindow() {
        AccessibilityNodeInfo root=getRootInActiveWindow();
        if(root==null) return null;
        AccessibilityWindowInfo window=null;
        try {
            window=root.getWindow();
            if(window==null || window.getId()!=root.getWindowId()) return null;
            Rect bounds=new Rect();window.getBoundsInScreen(bounds);
            return new CaptureRequest.Window(window.getId(),window.getDisplayId(),bounds.left,bounds.top,
                bounds.width(),bounds.height(),String.valueOf(root.getPackageName()),
                window.getType()==AccessibilityWindowInfo.TYPE_APPLICATION,window.isActive(),window.isFocused());
        } finally { if(window!=null) window.recycle();root.recycle(); }
    }
    private boolean captureWindowAllowed(ControlBridge b,CaptureRequest.Window window) {
        if(window==null) return false;
        if(b.mode==ControlBridge.Mode.GAME) return GAME.equals(window.pkg);
        if(b.mode==ControlBridge.Mode.SELF_TEST) return getPackageName().equals(window.pkg) && MainActivity.selfTestVisible;
        return GAME.equals(window.pkg) || getPackageName().equals(window.pkg);
    }
    private final class CaptureOperation {
        final ControlBridge bridge;
        final CaptureRequest request;
        final FrameHandoff result=new FrameHandoff();
        final CountDownLatch done=new CountDownLatch(1);
        Button hidden;
        ViewTreeObserver observer;
        Runnable committed,afterCommit;
        CaptureOperation(ControlBridge bridge,long started,int[] size,CaptureRequest.Window window) {
            this.bridge=bridge;
            request=new CaptureRequest(bridge.token,started,size[0],size[1],size[2],
                captureWindowAllowed(bridge,window)?window:null,
                CaptureRequest.useWindow(Build.VERSION.SDK_INT,window!=null && GAME.equals(window.pkg)));
        }
        boolean valid() {
            if(!targetAllowed(bridge)) return false;
            int[] g=geometry();
            if(g[0]!=request.width || g[1]!=request.height || g[2]!=request.rotation) {
                stopFailure("截图尺寸变化");return false;
            }
            CaptureRequest.Window window=captureWindow();
            return captureWindowAllowed(bridge,window) && request.valid(SystemClock.uptimeMillis(),window,g[0],g[1],g[2]);
        }
        void stopFailure(String reason) {
            synchronized(gate) { if(gate.active(bridge.token)) { gate.stop();failure=reason; } }
        }
        void finish() {
            if(!request.beginFinish()) return;
            main.post(() -> {
                try {
                    if(observer!=null && observer.isAlive() && committed!=null)
                        observer.unregisterFrameCommitCallback(committed);
                    if(hidden!=null && afterCommit!=null) hidden.removeCallbacks(afterCommit);
                    int[] g=geometry();
                    CaptureRequest.Cleanup cleanup=request.cleanup(SystemClock.uptimeMillis(),captureWindow(),
                        g[0],g[1],g[2],targetAllowed(bridge),hidden,overlay,overlayToken,!bridge.isStopped() && ready());
                    if(cleanup==CaptureRequest.Cleanup.REJECT_REMOVE || cleanup==CaptureRequest.Cleanup.REJECT_KEEP) {
                        request.expire();result.expire();stopFailure("截图窗口已变化");
                        if(cleanup==CaptureRequest.Cleanup.REJECT_REMOVE && overlayToken==request.token) removeOverlayNow();
                    } else if(cleanup==CaptureRequest.Cleanup.RESTORE) {
                        hidden.setAlpha(1f);
                    }
                } catch(Exception e) {
                    result.expire();
                    stopFailure("停止按钮恢复失败");
                    if(overlayToken==request.token) removeOverlayNow();
                }
                finally { request.restored();capturePending.set(false);done.countDown(); }
            });
        }
        void prepare() {
            try {
                if(!valid()) { finish();return; }
                if(request.windowCapture) { take();return; }
                if(overlay==null || overlayToken!=request.token || !overlay.isHardwareAccelerated()) {
                    failure="停止按钮未就绪，未截图";finish();return;
                }
                hidden=overlay;observer=hidden.getViewTreeObserver();
                // Keep the stop button's input window/listener/bounds while its
                // pixels are absent. A timer alone cannot prove a rendered frame.
                afterCommit=this::take;
                committed=() -> main.post(() -> {
                    if(valid() && hidden==overlay && overlayToken==request.token) hidden.postOnAnimation(afterCommit);
                    else finish();
                });
                observer.registerFrameCommitCallback(committed);
                hidden.setAlpha(0f);hidden.invalidate();
            } catch(Exception e) { failure="停止按钮隐藏失败";finish(); }
        }
        void take() {
            try {
                if(!valid() || (!request.windowCapture && (hidden!=overlay || overlayToken!=request.token))) {
                    finish();return;
                }
                long issued=SystemClock.uptimeMillis();
                if(!request.requested(issued)) { finish();return; }
                lastCaptureRequest=issued;
                TakeScreenshotCallback callback=new TakeScreenshotCallback() {
                    @Override public void onSuccess(ScreenshotResult screenshot) {
                        if(gate.active(bridge.token)) screenshotCallbackMs=SystemClock.uptimeMillis()-request.started;
                        try(HardwareBuffer buffer=screenshot.getHardwareBuffer()) {
                            int[] g=geometry();long timestamp=screenshot.getTimestamp();
                            if(!targetAllowed(bridge) || !request.accepts(SystemClock.uptimeMillis(),timestamp,
                                captureWindow(),g[0],g[1],g[2])) return;
                            Bitmap hardware=Bitmap.wrapHardwareBuffer(buffer,screenshot.getColorSpace());
                            if(hardware==null) return;
                            Bitmap bitmap;
                            try { bitmap=hardware.copy(Bitmap.Config.ARGB_8888,false); }
                            finally { hardware.recycle(); }
                            if(bitmap==null) return;
                            try {
                                if(bitmap.getWidth()!=g[0] || bitmap.getHeight()!=g[1]) {
                                    stopFailure("截图尺寸变化");return;
                                }
                                long encodingStarted=SystemClock.uptimeMillis();
                                byte[] encoded=losslessFrame.capture(bridge.token,g[0],g[1],
                                    (y,row)->bitmap.getPixels(row,0,g[0],0,y,g[0],1));
                                imageEncodeMs=SystemClock.uptimeMillis()-encodingStarted;
                                if(valid()) {
                                    frameWidth=g[0];frameHeight=g[1];
                                    gate.frame(bridge.token,g[0],g[1],g[2],request.started);
                                    result.publish(encoded,()->losslessFrame.release(bridge.token));
                                } else losslessFrame.release(bridge.token);
                            } finally { bitmap.recycle(); }
                        } catch(OutOfMemoryError e) { stopFailure("截图内存不足，已停止"); }
                        catch(Exception e) { if(gate.active(bridge.token)) failure="截图失败："+e.getClass().getSimpleName(); }
                        finally { finish(); }
                    }
                    @Override public void onFailure(int code) {
                        if(gate.active(bridge.token)) failure="截图失败："+code;finish();
                    }
                };
                if(Build.VERSION.SDK_INT>=34 && request.windowCapture)
                    takeScreenshotOfWindow(request.window.id,screenshots,callback);
                else takeScreenshot(Display.DEFAULT_DISPLAY,screenshots,callback);
            } catch(Exception e) { failure="截图请求失败";finish(); }
        }
    }
    byte[] capture(ControlBridge b) {
        if(Looper.myLooper()==Looper.getMainLooper() || !targetAllowed(b) || !capturePending.compareAndSet(false,true)) return null;
        long started=SystemClock.uptimeMillis();
        lastFrameId=captureSeq.incrementAndGet();
        failure="";screenshotCallbackMs=-1;imageEncodeMs=-1;captureTotalMs=-1;
        CaptureOperation operation;
        try { operation=new CaptureOperation(b,started,geometry(),captureWindow()); }
        catch(Exception e) { capturePending.set(false);failure="截图窗口不可用";return null; }
        main.post(() -> {
            long wait=Math.max(0,350-(SystemClock.uptimeMillis()-lastCaptureRequest));
            main.postDelayed(operation::prepare,wait);
        });
        try {
            long remaining=Math.max(0,1650-(SystemClock.uptimeMillis()-started));
            if(!operation.done.await(remaining,TimeUnit.MILLISECONDS)) {
                operation.request.expire();operation.result.expire();operation.stopFailure("截图超时");operation.finish();
            }
        } catch(InterruptedException e) {
            Thread.currentThread().interrupt();operation.request.expire();operation.result.expire();operation.stopFailure("截图被中断");operation.finish();
        }
        captureTotalMs=SystemClock.uptimeMillis()-started;
        // Main-thread restoration and the last live-window check are included
        // in done, hence in the original total deadline rather than another wait.
        if(!operation.request.deliverable(SystemClock.uptimeMillis()) || b.isStopped()) operation.result.expire();
        return operation.result.take();
    }
    void releaseCapture(ControlBridge b) { losslessFrame.release(b.token); }
    private boolean canGesture(ControlBridge b,int x1,int y1,int x2,int y2) {
        if (b.mode==ControlBridge.Mode.DIAGNOSIS) { gestureFailure="read_only_mode"; return false; }
        int[] g=geometry();
        if (!gate.allow(b.token,SystemClock.uptimeMillis(),g[0],g[1],g[2],targetAllowed(b),unlocked(),x1,y1,x2,y2)) { gestureFailure=gate.rejection(); return false; }
        Rect pathBounds=new Rect(Math.min(x1,x2),Math.min(y1,y2),Math.max(x1,x2)+1,Math.max(y1,y2)+1);
        synchronized (overlayBounds) {
            if (Rect.intersects(overlayBounds,pathBounds)) { gestureFailure="stop_overlay_overlap"; return false; }
        }
        return true;
    }
    boolean gesture(ControlBridge b,int x1,int y1,int x2,int y2,int duration) {
        gestureFailure="";
        if (Looper.myLooper()==Looper.getMainLooper() || !canGesture(b,x1,y1,x2,y2)) return false;
        CountDownLatch done=new CountDownLatch(1); AtomicBoolean ok=new AtomicBoolean();
        AtomicBoolean expired=new AtomicBoolean();
        main.post(() -> {
            // This check occurs immediately before dispatch, not only on the worker.
            if (expired.get() || !canGesture(b,x1,y1,x2,y2)) { done.countDown(); return; }
            Path path=new Path(); path.moveTo(x1,y1); if (x1!=x2 || y1!=y2) path.lineTo(x2,y2);
            GestureDescription gesture=new GestureDescription.Builder()
                .addStroke(new GestureDescription.StrokeDescription(path,0,duration)).build();
            try {
                if (!dispatchGesture(gesture,new GestureResultCallback() {
                    @Override public void onCompleted(GestureDescription g) { ok.set(!expired.get()&&!b.isStopped()); done.countDown(); }
                    @Override public void onCancelled(GestureDescription g) { gestureFailure="system_cancelled"; done.countDown(); }
                },main)) { gestureFailure="system_dispatch_rejected"; done.countDown(); }
            } catch (Exception e) { failure="手势执行失败"; gestureFailure="dispatch_exception:"+e.getClass().getSimpleName(); done.countDown(); }
        });
        try {
            if (!done.await(Math.min(1900,duration+400),TimeUnit.MILLISECONDS)) { expired.set(true); gate.stop(); gestureFailure="gesture_callback_timeout"; }
        } catch (InterruptedException e) { Thread.currentThread().interrupt(); expired.set(true); gate.stop(); }
        return ok.get() && !expired.get();
    }
    boolean key(ControlBridge b,int key) {
        if (key!=3 && key!=4) return false;
        if (b.mode!=ControlBridge.Mode.GAME || Looper.myLooper()==Looper.getMainLooper()) return false;
        CountDownLatch done=new CountDownLatch(1); AtomicBoolean ok=new AtomicBoolean(); AtomicBoolean expired=new AtomicBoolean();
        main.post(() -> {
            try { if (!expired.get() && canGesture(b,0,0,0,0)) ok.set(performGlobalAction(key==3?GLOBAL_ACTION_HOME:GLOBAL_ACTION_BACK)); }
            finally { done.countDown(); }
        });
        try { if (!done.await(400,TimeUnit.MILLISECONDS)) { expired.set(true); gate.stop(); } }
        catch (InterruptedException e) { Thread.currentThread().interrupt(); expired.set(true); gate.stop(); }
        return !expired.get() && ok.get();
    }
    boolean launchGame() {
        Intent intent=getPackageManager().getLaunchIntentForPackage(GAME);
        if (intent==null) return false;
        try { intent.addFlags(Intent.FLAG_ACTIVITY_NEW_TASK); startActivity(intent); return true; }
        catch (Exception e) { return false; }
    }
    boolean showOverlay(ControlBridge bridge) {
        if (Looper.myLooper()==Looper.getMainLooper()) return false;
        CountDownLatch done=new CountDownLatch(1); AtomicBoolean ok=new AtomicBoolean();
        AtomicBoolean expired=new AtomicBoolean();
        main.post(() -> {
            try {
                if (expired.get() || bridge.isStopped()) return;
                if (overlay!=null && overlayToken==bridge.token) { ok.set(true); return; }
                if (overlay!=null) removeOverlayNow();
                overlay=new Button(this); overlay.setText("运行中 · 停止"); overlay.setTextSize(13);
                overlayToken=bridge.token;
                overlay.setPadding(0,0,0,0); overlay.setContentDescription("停止所有操作");
                overlay.setOnClickListener(v -> RunCoordinator.get(this).stop("用户停止"));
                float density=getResources().getDisplayMetrics().density;
                WindowManager.LayoutParams p=new WindowManager.LayoutParams(Math.round(112*density),Math.round(40*density),
                    WindowManager.LayoutParams.TYPE_ACCESSIBILITY_OVERLAY,
                    WindowManager.LayoutParams.FLAG_NOT_FOCUSABLE | WindowManager.LayoutParams.FLAG_LAYOUT_IN_SCREEN
                        | WindowManager.LayoutParams.FLAG_HARDWARE_ACCELERATED,
                    android.graphics.PixelFormat.TRANSLUCENT);
                p.gravity=Gravity.TOP|Gravity.CENTER_HORIZONTAL; p.y=8;
                getSystemService(WindowManager.class).addView(overlay,p);
                // Reserve conservative screen-space bounds even before first layout.
                int[] g=geometry();
                int left=(g[0]-p.width)/2;
                synchronized (overlayBounds) { overlayBounds.set(left-16,0,left+p.width+16,p.height+32); }
                ok.set(true);
            } catch (Exception e) { gate.stop(); failure="无法显示停止按钮"; overlay=null; }
            finally { done.countDown(); }
        });
        try { if (!done.await(400,TimeUnit.MILLISECONDS)) { expired.set(true); gate.stop(); } }
        catch (InterruptedException e) { Thread.currentThread().interrupt(); expired.set(true); gate.stop(); }
        return !expired.get() && ok.get() && !bridge.isStopped();
    }
    void hideOverlay() {
        main.post(this::removeOverlayNow);
    }
    private void removeOverlayNow() {
        if (overlay!=null) { try { getSystemService(WindowManager.class).removeView(overlay); } catch (Exception ignored) {} overlay=null; }
        synchronized (overlayBounds) { overlayBounds.setEmpty(); }
    }
    void updateOverlay(String taskName,int completed,int total) {
        main.post(() -> {
            if (overlay==null || gate.stopped()) return;
            String shortName=taskName.split("（",2)[0];
            if (shortName.length()>8) shortName=shortName.substring(0,8);
            overlay.setTextSize(11);
            overlay.setText(shortName+"\n"+completed+"/"+total+" · 停止");
            overlay.setContentDescription(taskName+"，已处理 "+completed+"/"+total+"，停止所有操作");
        });
    }
}
