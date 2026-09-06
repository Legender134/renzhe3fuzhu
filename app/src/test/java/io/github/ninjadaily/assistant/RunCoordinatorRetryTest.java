package io.github.ninjadaily.assistant;

import org.junit.Test;
import static org.junit.Assert.*;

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
}
