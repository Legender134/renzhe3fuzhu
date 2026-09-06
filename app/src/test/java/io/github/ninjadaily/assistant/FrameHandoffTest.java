package io.github.ninjadaily.assistant;

import org.junit.Test;
import static org.junit.Assert.*;
import java.util.concurrent.CountDownLatch;
import java.util.concurrent.TimeUnit;
import java.util.concurrent.atomic.AtomicInteger;
import java.util.concurrent.atomic.AtomicReference;

public class FrameHandoffTest {
    @Test public void timeoutBeforePublicationReleasesLateLeaseAndAllowsNextCapture() throws Exception {
        LosslessFrame encoder=new LosslessFrame();
        FrameHandoff handoff=new FrameHandoff();
        CountDownLatch beforePublication=new CountDownLatch(1),resume=new CountDownLatch(1),done=new CountDownLatch(1);
        AtomicInteger releases=new AtomicInteger();
        AtomicReference<Throwable> failure=new AtomicReference<>();
        Thread callback=new Thread(() -> {
            try {
                byte[] encoded=encoder.capture(1,3,2,(y,row)->{});
                // The callback has passed its pre-publication validity checks.
                beforePublication.countDown();
                if(!resume.await(5,TimeUnit.SECONDS)) throw new AssertionError("Test did not resume callback");
                handoff.publish(encoded,()->{ releases.incrementAndGet(); encoder.release(1); });
            } catch(Throwable error) { failure.set(error); }
            finally { done.countDown(); }
        });
        callback.start();
        try {
            assertTrue(beforePublication.await(5,TimeUnit.SECONDS));
            assertFalse(done.await(0,TimeUnit.MILLISECONDS)); // The service's bounded wait expires.
            handoff.expire();
            assertNull(handoff.take());
        } finally { resume.countDown(); }
        assertTrue(done.await(5,TimeUnit.SECONDS));
        callback.join(5000);
        assertNull(failure.get());
        assertEquals(1,releases.get());
        assertNull(handoff.take());
        assertNotNull(encoder.capture(2,3,2,(y,row)->{}));
        encoder.release(2);
    }
    @Test public void publishedButAbandonedFrameIsReleasedOnlyOnce() {
        FrameHandoff handoff=new FrameHandoff(); AtomicInteger releases=new AtomicInteger();
        handoff.publish(new byte[1],releases::incrementAndGet);
        handoff.expire(); handoff.expire();
        assertNull(handoff.take()); assertEquals(1,releases.get());
    }
    @Test public void takenFrameRemainsOwnedByConsumer() {
        FrameHandoff handoff=new FrameHandoff(); AtomicInteger releases=new AtomicInteger();
        byte[] frame=new byte[1]; handoff.publish(frame,releases::incrementAndGet);
        assertSame(frame,handoff.take());
        handoff.expire(); assertEquals(0,releases.get());
    }
}
