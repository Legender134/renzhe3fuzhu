package io.github.ninjadaily.assistant;

import org.junit.Test;
import static org.junit.Assert.*;
import java.util.concurrent.CountDownLatch;
import java.util.concurrent.ExecutorService;
import java.util.concurrent.Executors;
import java.util.concurrent.TimeUnit;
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
}
