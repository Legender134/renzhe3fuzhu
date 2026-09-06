package io.github.ninjadaily.assistant;

/** One screenshot request: publication, abandonment and ownership transfer are atomic. */
final class FrameHandoff {
    private boolean closed;
    private byte[] frame;
    private Runnable release;

    synchronized void publish(byte[] encoded,Runnable releaseLease) {
        if(closed) { releaseLease.run(); return; }
        frame=encoded; release=releaseLease;
    }
    synchronized void expire() {
        closed=true;
        if(release!=null) release.run();
        frame=null; release=null;
    }
    synchronized byte[] take() {
        closed=true;
        byte[] result=frame;
        frame=null; release=null; // The consumer now releases after its bulk copy.
        return result;
    }
}
