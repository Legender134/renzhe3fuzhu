package io.github.ninjadaily.assistant;

/** Session tokens invalidate queued callbacks. All times are monotonic milliseconds. */
final class GestureGate {
    private long generation;
    private boolean stopped=true;
    private long frameAt=-1;
    private int width,height,rotation;
    synchronized long begin() { generation++; stopped=false; frameAt=-1; return generation; }
    synchronized void stop() { stopped=true; generation++; frameAt=-1; }
    synchronized boolean active(long token) { return !stopped && token==generation; }
    synchronized boolean stopped() { return stopped; }
    synchronized void frame(long token,int w,int h,int r,long at) {
        if (!active(token)) return;
        width=w; height=h; rotation=r; frameAt=at;
    }
    synchronized boolean allow(long token,long now,int w,int h,int r,boolean foreground,
                               boolean unlocked,int x1,int y1,int x2,int y2) {
        if (active(token) && frameAt>=0 && (w!=width || h!=height || r!=rotation)) stop();
        return active(token) && foreground && unlocked && frameAt>=0 && now>=frameAt && now-frameAt<=1800
            && w==width && h==height && r==rotation
            && x1>=0 && x1<w && x2>=0 && x2<w && y1>=0 && y1<h && y2>=0 && y2<h;
    }
}
