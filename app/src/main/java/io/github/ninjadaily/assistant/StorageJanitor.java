package io.github.ninjadaily.assistant;

import java.io.File;
import java.io.FileOutputStream;
import java.io.IOException;
import java.nio.charset.StandardCharsets;
import java.nio.file.Files;
import java.util.Arrays;
import java.util.Comparator;

/** Pure-Java app-private storage janitor and atomic state file helpers (no Android UI deps). */
final class StorageJanitor {
    static final int DEFAULT_MAX_REPORTS = 50;
    static final int DEFAULT_MAX_SELF_TESTS = 1;

    private StorageJanitor() {}

    static void writeAtomically(File target, String content) throws IOException {
        File parent = target.getParentFile();
        if (parent != null && !parent.isDirectory() && !parent.mkdirs() && !parent.isDirectory()) {
            throw new IOException("无法创建状态目录: " + parent);
        }
        File temp = new File(parent, "." + target.getName() + "." + System.nanoTime() + ".tmp");
        boolean moved = false;
        try {
            try (FileOutputStream out = new FileOutputStream(temp)) {
                out.write(content.getBytes(StandardCharsets.UTF_8));
                out.getFD().sync();
            }
            if (temp.renameTo(target)) {
                moved = true;
            } else {
                // Fallback for filesystems where renameTo fails when target exists.
                Files.move(temp.toPath(), target.toPath(), java.nio.file.StandardCopyOption.REPLACE_EXISTING);
                moved = true;
            }
        } finally {
            if (!moved && temp.exists()) {
                temp.delete();
            }
        }
    }

    static String readText(File target) {
        if (target == null || !target.isFile()) return "";
        try {
            return new String(Files.readAllBytes(target.toPath()), StandardCharsets.UTF_8);
        } catch (Exception ignored) {
            return "";
        }
    }

    static boolean deleteFile(File target) {
        if (target == null || !target.exists()) return true;
        return target.delete();
    }

    static int prunePayloads(File filesDir, File activePayloadDir) {
        if (filesDir == null || !filesDir.isDirectory()) return 0;
        File[] children = filesDir.listFiles();
        if (children == null) return 0;
        String activeCanonical = canonicalOrAbsolute(activePayloadDir);
        int deleted = 0;
        for (File child : children) {
            if (!child.isDirectory() || !child.getName().startsWith("payload-")) continue;
            if (activeCanonical != null && activeCanonical.equals(canonicalOrAbsolute(child))) continue;
            if (deleteTree(child)) deleted++;
        }
        return deleted;
    }

    static int pruneReports(File reportsDir, int maxKeep) {
        return pruneMatchingFiles(reportsDir, "report-", ".json", Math.max(0, maxKeep));
    }

    static int pruneSelfTests(File filesDir, int maxKeep) {
        return pruneMatchingFiles(filesDir, "self-test-", ".bmp", Math.max(0, maxKeep));
    }

    private static int pruneMatchingFiles(File dir, String prefix, String suffix, int maxKeep) {
        if (dir == null || !dir.isDirectory()) return 0;
        File[] matched = dir.listFiles((d, name) -> name.startsWith(prefix) && name.endsWith(suffix));
        if (matched == null || matched.length <= maxKeep) return 0;
        Arrays.sort(matched, Comparator.comparingLong(File::lastModified)
                .thenComparing(File::getName)
                .reversed());
        int deleted = 0;
        for (int i = maxKeep; i < matched.length; i++) {
            if (matched[i].isFile() && matched[i].delete()) deleted++;
        }
        return deleted;
    }

    private static String canonicalOrAbsolute(File file) {
        if (file == null) return null;
        try {
            return file.getCanonicalPath();
        } catch (IOException ignored) {
            return file.getAbsolutePath();
        }
    }

    private static boolean deleteTree(File node) {
        if (node == null || !node.exists()) return true;
        if (node.isDirectory()) {
            File[] children = node.listFiles();
            if (children != null) {
                for (File child : children) {
                    if (!deleteTree(child)) return false;
                }
            }
        }
        return node.delete();
    }
}
