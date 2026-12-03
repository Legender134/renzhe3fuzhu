package io.github.ninjadaily.assistant;

import org.junit.Test;
import static org.junit.Assert.*;
import java.util.concurrent.BlockingQueue;
import java.util.concurrent.CountDownLatch;
import java.util.concurrent.ExecutorService;
import java.util.concurrent.Executors;
import java.util.concurrent.LinkedBlockingQueue;
import java.util.concurrent.TimeUnit;
import java.util.concurrent.atomic.AtomicBoolean;
import java.util.concurrent.atomic.AtomicInteger;
import java.util.concurrent.atomic.AtomicReference;

public class RunCoordinatorRetryTest {
    @Test public void retryPairIsOneLosslessValueEvenWhenJsonContainsDelimiters() {
        String request="{\"tasks\":[\"mail\"],\"note\":\"}:\\n中文\"}";
        String report="{\"state\":\"failed\",\"results\":[]}";

        String stored=RunCoordinator.encodeRetryPair(request,report);
        String[] restored=RunCoordinator.decodeRetryPair(stored);

        assertArrayEquals(new String[]{request,report},restored);
    }

    @Test public void corruptRetryPairIsRejected() {
        assertNull(RunCoordinator.decodeRetryPair(""));
        assertNull(RunCoordinator.decodeRetryPair("x:anything"));
        assertNull(RunCoordinator.decodeRetryPair("99:short"));
        assertNull(RunCoordinator.decodeRetryPair("-1:value"));
    }

    @Test public void retryPreparationRunsOnWorkerAndReturnsAsynchronously() throws Exception {
        ExecutorService worker=Executors.newSingleThreadExecutor(); CountDownLatch release=new CountDownLatch(1),done=new CountDownLatch(1);
        AtomicReference<String> workerThread=new AtomicReference<>(),result=new AtomicReference<>(); String caller=Thread.currentThread().getName();
        try {
            RunCoordinator.dispatchRetry(worker,() -> { workerThread.set(Thread.currentThread().getName()); release.await(2,TimeUnit.SECONDS); return "ready"; },value -> { result.set(value); done.countDown(); });
            assertNull(result.get()); release.countDown(); assertTrue(done.await(2,TimeUnit.SECONDS));
            assertEquals("ready",result.get()); assertNotEquals(caller,workerThread.get());
        } finally { worker.shutdownNow(); }
    }

    @Test public void stopBeforeDelayedMainDeliveryBlocksRetryLaunchAndGestureToken() throws Exception {
        ExecutorService worker=Executors.newSingleThreadExecutor();
        BlockingQueue<Runnable> mainQueue=new LinkedBlockingQueue<>();
        RunCoordinator.RetryGate gate=new RunCoordinator.RetryGate();
        AtomicBoolean busy=new AtomicBoolean(true);
        AtomicInteger launches=new AtomicInteger();
        GestureGate gestureGate=new GestureGate();
        long token=gate.issue();
        try {
            RunCoordinator.dispatchGuardedRetry(worker,gate,token,() -> "{\"state\":\"ready\"}",
                mainQueue::add,() -> busy.set(false),
                (t,raw) -> {
                    if (gate.consume(t)) {
                        gestureGate.begin();
                        launches.incrementAndGet();
                    }
                });
            Runnable posted=mainQueue.poll(2,TimeUnit.SECONDS);
            assertNotNull(posted);
            assertFalse(busy.get());

            // User taps Stop after worker cleared busy but before main queue runs the callback.
            gate.cancel();
            gestureGate.stop();

            posted.run();
            assertEquals(0,launches.get());
            assertFalse(gate.consume(token));
            assertTrue(gestureGate.stopped());

            // Subsequent explicit start still obtains a fresh token normally.
            long manualToken=gestureGate.begin();
            assertFalse(gestureGate.stopped());
            assertTrue(gestureGate.active(manualToken));
        } finally { worker.shutdownNow(); }
    }

    @Test public void nonReadyOrThrowingRetryDeliveryStillClearsPendingToken() throws Exception {
        ExecutorService worker=Executors.newSingleThreadExecutor();
        BlockingQueue<Runnable> mainQueue=new LinkedBlockingQueue<>();
        RunCoordinator.RetryGate gate=new RunCoordinator.RetryGate();
        long token=gate.issue();
        try {
            RunCoordinator.dispatchGuardedRetry(worker,gate,token,() -> "{\"state\":\"empty\"}",
                mainQueue::add,null,(t,raw) -> { /* non-ready does not call startRetry */ });
            Runnable posted=mainQueue.poll(2,TimeUnit.SECONDS);
            assertNotNull(posted);
            posted.run();
            assertFalse(gate.isValid(token));
            assertFalse(gate.consume(token));
        } finally { worker.shutdownNow(); }
    }

    @Test public void retryTokenIsConsumedAtMostOnceAndInvalidatedByNewStart() {
        RunCoordinator.RetryGate gate=new RunCoordinator.RetryGate();
        long first=gate.issue();
        assertTrue(gate.isValid(first));
        assertTrue(gate.consume(first));
        assertFalse(gate.isValid(first));
        assertFalse(gate.consume(first));

        long second=gate.issue();
        assertTrue(gate.isValid(second));
        gate.cancel();
        assertFalse(gate.isValid(second));
        assertFalse(gate.consume(second));
    }
}
