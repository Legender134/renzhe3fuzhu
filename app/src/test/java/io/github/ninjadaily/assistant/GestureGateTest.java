package io.github.ninjadaily.assistant;
import org.junit.Test;
import static org.junit.Assert.*;
public class GestureGateTest {
    @Test public void stopInvalidatesQueuedAndFutureInput() {
        GestureGate gate=new GestureGate(); long token=gate.begin();
        gate.frame(token,1280,720,0,100);
        assertTrue(gate.allow(token,101,1280,720,0,true,true,10,20,100,200));
        gate.stop();
        assertFalse(gate.allow(token,102,1280,720,0,true,true,10,20,100,200));
        long next=gate.begin(); gate.frame(next,1280,720,0,103);
        assertFalse(gate.allow(token,104,1280,720,0,true,true,10,20,100,200));
    }
    @Test public void ageBoundsForegroundLockAndRotationFailClosed() {
        GestureGate gate=new GestureGate(); long t=gate.begin(); gate.frame(t,1280,720,0,100);
        assertFalse(gate.allow(t,2101,1280,720,0,true,true,10,20,100,200));
        assertFalse(gate.allow(t,101,1280,720,0,false,true,10,20,100,200));
        assertFalse(gate.allow(t,101,1280,720,0,true,false,10,20,100,200));
        assertFalse(gate.allow(t,101,1280,720,0,true,true,1280,20,100,200));
        assertFalse(gate.allow(t,101,1280,720,0,true,true,10,20,-1,200));
        assertFalse(gate.allow(t,101,720,1280,1,true,true,10,20,100,200));
    }
    @Test public void changedGeometryPermanentlyInvalidatesSession() {
        GestureGate gate=new GestureGate(); long t=gate.begin(); gate.frame(t,1280,720,0,100);
        assertFalse(gate.allow(t,101,720,1280,1,true,true,10,20,100,200));
        // Returning to the old orientation cannot reauthorize an old callback.
        assertFalse(gate.allow(t,102,1280,720,0,true,true,10,20,100,200));
    }
    @Test public void oldScreenshotCannotReviveCancelledSession() {
        GestureGate gate=new GestureGate(); long old=gate.begin(); gate.stop();
        long current=gate.begin(); gate.frame(old,1280,720,0,100);
        assertFalse(gate.allow(current,101,1280,720,0,true,true,10,20,100,200));
        gate.frame(current,1280,720,0,102);
        assertTrue(gate.allow(current,103,1280,720,0,true,true,10,20,100,200));
    }
}
