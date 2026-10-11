package io.github.ninjadaily.assistant;

/** One capture's identity, deadline and cleanup state; independent of Android callbacks. */
final class CaptureRequest {
    enum Cleanup { KEEP, RESTORE, REJECT_KEEP, REJECT_REMOVE }
    static final class Window {
        final int id,display,x,y,width,height;
        final String pkg;
        final boolean application,active,focused;
        Window(int id,int display,int x,int y,int width,int height,String pkg,
               boolean application,boolean active,boolean focused) {
            this.id=id;this.display=display;this.x=x;this.y=y;this.width=width;this.height=height;
            this.pkg=pkg;this.application=application;this.active=active;this.focused=focused;
        }
    }
    final long token,started;
    final int width,height,rotation;
    final Window window;
    final boolean windowCapture;
    private long requestedAt=-1;
    private boolean expired,finishing,restored;
    CaptureRequest(long token,long started,int width,int height,int rotation,Window window,boolean windowCapture) {
        this.token=token;this.started=started;this.width=width;this.height=height;this.rotation=rotation;
        this.window=window;this.windowCapture=windowCapture;
    }
    static boolean useWindow(int sdk,boolean game) { return sdk>=34 && game; }
    private boolean inTime(long now) { return now>=started && now-started<1650; }
    boolean matches(Window current,int w,int h,int r) {
        if(window==null || current==null || width<=0 || height<=0 || w!=width || h!=height || r!=rotation
            || window.id<0 || window.display!=0 || !window.application || !window.active || !window.focused
            || current.id<0 || current.display!=0 || !current.application || !current.active || !current.focused
            || current.id!=window.id || current.display!=window.display || current.pkg==null || current.pkg.isEmpty()
            || !current.pkg.equals(window.pkg) || current.x!=window.x || current.y!=window.y
            || current.width!=window.width || current.height!=window.height) return false;
        return !windowCapture || (current.x==0 && current.y==0 && current.width==w && current.height==h);
    }
    synchronized boolean valid(long now,Window current,int w,int h,int r) {
        return !expired && !finishing && inTime(now) && matches(current,w,h,r);
    }
    synchronized boolean requested(long now) {
        if(expired || finishing || requestedAt>=0 || !inTime(now)) return false;
        requestedAt=now;return true;
    }
    synchronized boolean accepts(long now,long timestamp,Window current,int w,int h,int r) {
        return requestedAt>=0 && timestamp>=requestedAt && timestamp<=now && valid(now,current,w,h,r);
    }
    synchronized void expire() { expired=true; }
    synchronized boolean beginFinish() {
        if(finishing) return false;
        finishing=true;return true;
    }
    synchronized void restored() { if(finishing) restored=true; }
    synchronized boolean deliverable(long now) { return requestedAt>=0 && restored && !expired && inTime(now); }
    synchronized boolean mayRestore(Object hidden,Object current,long currentToken,boolean active) {
        return !expired && hidden!=null && hidden==current && token==currentToken && active;
    }
    synchronized Cleanup cleanup(long now,Window live,int w,int h,int r,boolean allowed,
                                 Object hidden,Object current,long currentToken,boolean active) {
        if(expired || !inTime(now) || !active || !allowed || !matches(live,w,h,r))
            return current!=null && token==currentToken ? Cleanup.REJECT_REMOVE : Cleanup.REJECT_KEEP;
        return mayRestore(hidden,current,currentToken,active) ? Cleanup.RESTORE : Cleanup.KEEP;
    }
}
