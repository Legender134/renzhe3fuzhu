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
import android.os.Handler;
import android.os.Looper;
import android.os.PowerManager;
import android.os.SystemClock;
import android.view.Display;
import android.view.Gravity;
import android.view.WindowManager;
import android.view.accessibility.AccessibilityEvent;
import android.view.accessibility.AccessibilityNodeInfo;
import android.widget.Button;

import java.util.concurrent.CountDownLatch;
import java.util.concurrent.ExecutorService;
import java.util.concurrent.Executors;
import java.util.concurrent.TimeUnit;
import java.util.concurrent.atomic.AtomicBoolean;
import java.util.concurrent.atomic.AtomicReference;

public final class AssistantAccessibilityService extends AccessibilityService {
    static final String GAME="com.pandadastudio.ninjamustdie3";
    static volatile AssistantAccessibilityService current;
    final GestureGate gate=new GestureGate();
    private final Handler main=new Handler(Looper.getMainLooper());
    private final ExecutorService screenshots=Executors.newSingleThreadExecutor();
    private volatile boolean connected;
    private Button overlay;
    private final Rect overlayBounds=new Rect();
    private long lastCaptureRequest;
    private final LosslessFrame losslessFrame=new LosslessFrame();
    volatile int frameWidth,frameHeight;
    volatile String failure="";
    volatile String gestureFailure="";
    volatile long screenshotCallbackMs, imageEncodeMs, captureTotalMs;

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
    byte[] capture(ControlBridge b) {
        if (Looper.myLooper()==Looper.getMainLooper() || !targetAllowed(b)) return null;
        // Android throttles screenshots; this wait counts toward the bounded call.
        long started=SystemClock.uptimeMillis();
        failure=""; screenshotCallbackMs=-1; imageEncodeMs=-1; captureTotalMs=-1;
        CountDownLatch done=new CountDownLatch(1);
        AtomicReference<byte[]> result=new AtomicReference<>();
        AtomicBoolean expired=new AtomicBoolean();
        int[] before=geometry();
        main.post(() -> {
            if (expired.get() || !targetAllowed(b)) { done.countDown(); return; }
            long wait=Math.max(0,350-(SystemClock.uptimeMillis()-lastCaptureRequest));
            main.postDelayed(() -> {
                if (expired.get() || !targetAllowed(b)) { done.countDown(); return; }
                lastCaptureRequest=SystemClock.uptimeMillis();
                try {
                    takeScreenshot(Display.DEFAULT_DISPLAY,screenshots,new TakeScreenshotCallback() {
                        @Override public void onSuccess(ScreenshotResult screenshot) {
                            screenshotCallbackMs=SystemClock.uptimeMillis()-started;
                            try (HardwareBuffer buffer=screenshot.getHardwareBuffer()) {
                                long timestamp=screenshot.getTimestamp();
                                if (expired.get() || !targetAllowed(b) || timestamp<started
                                    || SystemClock.uptimeMillis()-timestamp>1650) return;
                                Bitmap hardware=Bitmap.wrapHardwareBuffer(buffer,screenshot.getColorSpace());
                                if (hardware==null) return;
                                Bitmap bitmap;
                                try { bitmap=hardware.copy(Bitmap.Config.ARGB_8888,false); }
                                finally { hardware.recycle(); }
                                if (bitmap==null) return;
                                try {
                                    int[] now=geometry();
                                    if (now[0]!=before[0] || now[1]!=before[1] || now[2]!=before[2]
                                        || bitmap.getWidth()!=now[0] || bitmap.getHeight()!=now[1]) {
                                        gate.stop(); failure="截图尺寸变化"; return;
                                    }

                                    long encodingStarted=SystemClock.uptimeMillis();
                                    byte[] encoded=losslessFrame.capture(b.token,now[0],now[1],(y,row)->bitmap.getPixels(row,0,now[0],0,y,now[0],1));
                                    imageEncodeMs=SystemClock.uptimeMillis()-encodingStarted;
                                    if (!expired.get() && targetAllowed(b)) {
                                        frameWidth=now[0]; frameHeight=now[1];
                                        gate.frame(b.token,now[0],now[1],now[2],started);
                                        result.set(encoded);
                                    } else losslessFrame.release(b.token);
                                } finally { bitmap.recycle(); }
                            } catch (OutOfMemoryError e) { gate.stop(); failure="截图内存不足，已停止"; }
                            catch (Exception e) { failure="截图失败："+e.getClass().getSimpleName(); }
                            finally { done.countDown(); }
                        }
                        @Override public void onFailure(int code) { failure="截图失败："+code; done.countDown(); }
                    });
                } catch (Exception e) { failure="截图请求失败"; done.countDown(); }
            },wait);
        });
        try {
            if (!done.await(1650,TimeUnit.MILLISECONDS)) { expired.set(true); gate.stop(); failure="截图超时"; }
        } catch (InterruptedException e) { Thread.currentThread().interrupt(); expired.set(true); gate.stop(); }
        captureTotalMs=SystemClock.uptimeMillis()-started;
        if(expired.get() && result.get()!=null) losslessFrame.release(b.token);
        return expired.get()?null:result.get();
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
                if (overlay!=null) { ok.set(true); return; }
                overlay=new Button(this); overlay.setText("运行中 · 停止"); overlay.setTextSize(13);
                overlay.setPadding(0,0,0,0); overlay.setContentDescription("停止所有操作");
                overlay.setOnClickListener(v -> RunCoordinator.get(this).stop("用户停止"));
                float density=getResources().getDisplayMetrics().density;
                WindowManager.LayoutParams p=new WindowManager.LayoutParams(Math.round(112*density),Math.round(40*density),
                    WindowManager.LayoutParams.TYPE_ACCESSIBILITY_OVERLAY,
                    WindowManager.LayoutParams.FLAG_NOT_FOCUSABLE | WindowManager.LayoutParams.FLAG_LAYOUT_IN_SCREEN,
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
        main.post(() -> {
            if (overlay!=null) { try { getSystemService(WindowManager.class).removeView(overlay); } catch (Exception ignored) {} overlay=null; }
            synchronized (overlayBounds) { overlayBounds.setEmpty(); }
        });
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
