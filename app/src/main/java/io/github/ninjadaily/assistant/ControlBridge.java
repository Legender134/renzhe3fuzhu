package io.github.ninjadaily.assistant;

/** One immutable permission scope per operation; Python may call on native worker threads. */
public final class ControlBridge {
    enum Mode { GAME, DIAGNOSIS, SELF_TEST }
    final AssistantAccessibilityService service;
    final long token;
    final Mode mode;
    private final RunCoordinator coordinator;
    ControlBridge(AssistantAccessibilityService s,long t,Mode m,RunCoordinator c) {
        service=s; token=t; mode=m; coordinator=c;
    }
    public byte[] capture() { return service.capture(this); }
    /** The returned buffer stays immutable until this consumer finishes its bulk copy. */
    public void releaseCapture() { service.releaseCapture(this); }
    public long lastFrameId() { return service.lastFrameId; }
    public long lastCallbackMs() { return service.screenshotCallbackMs; }
    public long lastEncodeMs() { return service.imageEncodeMs; }
    public long lastCaptureTotalMs() { return service.captureTotalMs; }
    public boolean tap(int x,int y) { return service.gesture(this,x,y,x,y,80); }
    public boolean swipe(int x1,int y1,int x2,int y2,int durationMs) {
        return durationMs>=1 && durationMs<=1500 && service.gesture(this,x1,y1,x2,y2,durationMs);
    }
    public boolean key(int keyCode) { return service.key(this,keyCode); }
    public boolean launchGame() { return mode==Mode.GAME && !isStopped() && service.launchGame(); }
    public boolean isReady() { return service.ready() && !isStopped(); }
    public boolean isGameForeground() { return service.gameForeground(); }
    public boolean isStopped() { return coordinator.stopped.get() || !service.gate.active(token); }
    public void onStatus(String json) { coordinator.publish(json); }
}
