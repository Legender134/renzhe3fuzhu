package io.github.ninjadaily.assistant;

/** Session tokens invalidate queued callbacks. All times are monotonic milliseconds. */
final class GestureGate {
    private long generation;
    private boolean stopped=true;
    private long frameAt=-1;
    private int width,height,rotation;
    private String rejection="";
    synchronized long begin() { generation++; stopped=false; frameAt=-1; rejection=""; return generation; }
    synchronized String rejection() { return rejection; }
    private boolean reject(String reason) { rejection=reason; return false; }
    synchronized void stop() { stopped=true; generation++; frameAt=-1; }
    synchronized boolean active(long token) { return !stopped && token==generation; }
    synchronized boolean stopped() { return stopped; }
    synchronized void frame(long token,int w,int h,int r,long at) {
        if (!active(token)) return;
        width=w; height=h; rotation=r; frameAt=at;
    }
    synchronized boolean allow(long token,long now,int w,int h,int r,boolean foreground,
                               boolean unlocked,int x1,int y1,int x2,int y2) {
        if (active(token) && frameAt>=0 && (w!=width || h!=height || r!=rotation)) { stop(); return reject("geometry_changed"); }
        if (!active(token)) return reject("session_invalid");
        if (!foreground) return reject("target_not_allowed");
        if (!unlocked) return reject("screen_locked");
        if (frameAt<0) return reject("no_frame");
        if (now<frameAt || now-frameAt>1800) return reject("stale_frame age_ms="+(now-frameAt));
        if (w!=width || h!=height || r!=rotation) return reject("geometry_mismatch");
        if (x1<0 || x1>=w || x2<0 || x2>=w || y1<0 || y1>=h || y2<0 || y2>=h) return reject("out_of_bounds");
        rejection=""; return true;
    }
}
