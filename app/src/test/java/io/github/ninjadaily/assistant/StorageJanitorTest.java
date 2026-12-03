package io.github.ninjadaily.assistant;

import org.junit.Rule;
import org.junit.Test;
import org.junit.rules.TemporaryFolder;

import java.io.File;

import static org.junit.Assert.*;

public class StorageJanitorTest {
    @Rule
    public TemporaryFolder tmp = new TemporaryFolder();

    @Test
    public void atomicWriteReadAndDeleteWorkCleanly() throws Exception {
        File target = new File(tmp.getRoot(), "state/last-report.json");
        StorageJanitor.writeAtomically(target, "{\"state\":\"finished\"}");
        assertEquals("{\"state\":\"finished\"}", StorageJanitor.readText(target));

        StorageJanitor.writeAtomically(target, "{\"state\":\"stopped\"}");
        assertEquals("{\"state\":\"stopped\"}", StorageJanitor.readText(target));

        assertTrue(StorageJanitor.deleteFile(target));
        assertFalse(target.exists());
        assertEquals("", StorageJanitor.readText(target));
    }

    @Test
    public void prunePayloadsKeepsActiveAndNonPayloadDirectories() throws Exception {
        File root = tmp.getRoot();
        File active = new File(root, "payload-active-1");
        File stale = new File(root, "payload-old-0");
        File daily = new File(root, "daily");
        assertTrue(new File(active, "nested").mkdirs());
        assertTrue(new File(stale, "nested").mkdirs());
        assertTrue(daily.mkdirs());
        StorageJanitor.writeAtomically(new File(active, "nested/a.txt"), "ok");
        StorageJanitor.writeAtomically(new File(stale, "nested/b.txt"), "old");

        assertEquals(1, StorageJanitor.prunePayloads(root, active));
        assertTrue(active.isDirectory());
        assertFalse(stale.exists());
        assertTrue(daily.isDirectory());
    }

    @Test
    public void pruneReportsAndSelfTestsRetainOnlyNewestEntries() throws Exception {
        File reports = new File(tmp.getRoot(), "reports");
        assertTrue(reports.mkdirs());
        for (int i = 0; i < 5; i++) {
            File f = new File(reports, "report-1000" + i + ".json");
            StorageJanitor.writeAtomically(f, "{}");
            assertTrue(f.setLastModified(10_000L + i * 1_000L));
        }
        assertEquals(3, StorageJanitor.pruneReports(reports, 2));
        assertFalse(new File(reports, "report-10000.json").exists());
        assertFalse(new File(reports, "report-10002.json").exists());
        assertTrue(new File(reports, "report-10003.json").exists());
        assertTrue(new File(reports, "report-10004.json").exists());

        File filesDir = tmp.getRoot();
        for (int i = 0; i < 3; i++) {
            File bmp = new File(filesDir, "self-test-2000" + i + ".bmp");
            StorageJanitor.writeAtomically(bmp, "BM");
            assertTrue(bmp.setLastModified(20_000L + i * 1_000L));
        }
        assertEquals(2, StorageJanitor.pruneSelfTests(filesDir, 1));
        assertFalse(new File(filesDir, "self-test-20000.bmp").exists());
        assertFalse(new File(filesDir, "self-test-20001.bmp").exists());
        assertTrue(new File(filesDir, "self-test-20002.bmp").exists());
    }
}
