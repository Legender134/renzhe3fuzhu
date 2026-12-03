package io.github.ninjadaily.assistant;

import android.content.Context;
import android.content.SharedPreferences;
import android.content.res.AssetManager;
import android.os.Build;
import android.os.Handler;
import android.os.Looper;
import android.os.SystemClock;
import android.system.Os;
import android.system.OsConstants;
import com.chaquo.python.PyObject;
import com.chaquo.python.Python;
import com.chaquo.python.android.AndroidPlatform;
import org.json.JSONObject;
import java.io.File;
import java.io.FileOutputStream;
import java.io.InputStream;
import java.nio.charset.StandardCharsets;
import java.util.concurrent.ExecutorService;
import java.util.concurrent.Executors;
import java.util.concurrent.atomic.AtomicBoolean;
import java.util.concurrent.atomic.AtomicInteger;
import java.util.concurrent.atomic.AtomicLong;
import java.util.concurrent.Callable;
import java.util.function.Consumer;

/** Process-owned worker survives Activity recreation; no Activity retained by background work. */
final class RunCoordinator {
    interface Listener { void updated(); }
    interface RetryCallback { void accept(long token,String raw); }
    static final class RetryGate {
        private final AtomicLong generation=new AtomicLong();
        private final AtomicLong pendingToken=new AtomicLong();
        long issue() {
            long token=generation.incrementAndGet();
            pendingToken.set(token);
            return token;
        }
        void cancel() {
            generation.incrementAndGet();
            pendingToken.set(0);
        }
        boolean isValid(long token) {
            return token>0 && pendingToken.get()==token;
        }
        boolean consume(long token) {
            return token>0 && pendingToken.compareAndSet(token,0);
        }
    }
    private static RunCoordinator instance;
    static synchronized RunCoordinator get(Context context) {
        if (instance==null) instance=new RunCoordinator(context.getApplicationContext());
        return instance;
    }
    private final Context context;
    private final SharedPreferences preferences;
    private final Handler main=new Handler(Looper.getMainLooper());
    private final ExecutorService worker=Executors.newSingleThreadExecutor();
    private final ExecutorService cancellation=Executors.newSingleThreadExecutor();
    final AtomicBoolean stopped=new AtomicBoolean(true);
    private final AtomicBoolean busy=new AtomicBoolean();
    private final AtomicInteger pendingStops=new AtomicInteger();
    private final RetryGate retryGate=new RetryGate();
    volatile ControlBridge bridge;
    volatile Listener listener;
    volatile String catalog="{\"tasks\":[]}";
    volatile String dashboard="{}";
    volatile String status="正在准备离线资源…";
    volatile String report="";
    volatile String retryPair="";
    volatile String dataRoot;
    private final File storageRoot;
    private final File reportsDir;
    private final File stateDir;
    private final File lastReportFile;
    private final File retryPairFile;
    private volatile PyObject api;
    private RunCoordinator(Context c) {
        context=c;
        storageRoot=new File(c.getFilesDir(),"daily");
        reportsDir=new File(c.getFilesDir(),"reports");
        stateDir=new File(c.getFilesDir(),"state");
        lastReportFile=new File(stateDir,"last-report.json");
        retryPairFile=new File(stateDir,"retry-pair.dat");
        preferences=c.getSharedPreferences("assistant",0);
        report=loadPersistedState(lastReportFile,"lastReport");
        retryPair=loadPersistedState(retryPairFile,"retryPair");
        worker.execute(() -> {
            try {
                dataRoot=prepareAssets();
                StorageJanitor.prunePayloads(context.getFilesDir(),new File(dataRoot));
                StorageJanitor.pruneReports(reportsDir,StorageJanitor.DEFAULT_MAX_REPORTS);
                StorageJanitor.pruneSelfTests(context.getFilesDir(),StorageJanitor.DEFAULT_MAX_SELF_TESTS);
                if (!Python.isStarted()) Python.start(new AndroidPlatform(context));
                api=Python.getInstance().getModule("ninja_daily.api");
                catalog=api.callAttr("catalog",dataRoot).toString();
                loadDashboard();
                try {
                    api.callAttr("cleanup_storage",storageRoot.getAbsolutePath(),80,
                            reportsDir.getAbsolutePath(),stateDir.getAbsolutePath());
                } catch (Exception ignored) {}
                status="就绪，请先授权并检查运行环境";
            } catch (Exception e) { status="准备失败："+e.getMessage(); }
            notifyUi();
        });
    }
    private String loadPersistedState(File target,String legacyKey) {
        String fromFile=StorageJanitor.readText(target);
        if (!fromFile.isEmpty()) return fromFile;
        String legacy=preferences.getString(legacyKey,"");
        if (legacy!=null && !legacy.isEmpty()) {
            try {
                StorageJanitor.writeAtomically(target,legacy);
                preferences.edit().remove(legacyKey).apply();
            } catch (Exception ignored) {}
            return legacy;
        }
        return "";
    }
    boolean busy() { return busy.get(); }
    File storageRoot() { return storageRoot; }
    private void loadDashboard() {
        if (api!=null && dataRoot!=null) dashboard=api.callAttr("dashboard",dataRoot,storageRoot.getAbsolutePath()).toString();
    }
    void refreshDashboard() {
        worker.execute(() -> { try { loadDashboard(); } catch (Exception e) { status="今日本地记录读取失败："+e.getMessage(); } notifyUi(); });
    }
    boolean setTaskState(String taskId,String value) {
        synchronized (retryGate) {
            if (api==null || busy.get() || pendingStops.get()!=0 || !busy.compareAndSet(false,true)) return false;
            retryGate.cancel();
        }
        worker.execute(() -> {
            try {
                JSONObject result=new JSONObject(api.callAttr("set_task_state",dataRoot,storageRoot.getAbsolutePath(),taskId,value).toString());
                if (result.optString("state").equals("failed") || result.optString("state").equals("busy")) status=result.optString("message","修改失败");
                else { status=value.equals("completed")?"已在本机标记完成":"已在本机重置为未知"; loadDashboard(); }
            } catch (Exception e) { status="修改今日本地记录失败："+e.getMessage(); }
            finally { synchronized (retryGate) { busy.set(false); } notifyUi(); }
        });
        return true;
    }
    static String encodeRetryPair(String request,String report) {
        return request.length()+":"+request+report;
    }
    static String[] decodeRetryPair(String stored) {
        if (stored==null || stored.isEmpty()) return null;
        int separator=stored.indexOf(':');
        if (separator<=0) return null;
        try {
            int requestLength=Integer.parseInt(stored.substring(0,separator));
            int requestStart=separator+1,reportStart=Math.addExact(requestStart,requestLength);
            if (requestLength<0 || reportStart>stored.length()) return null;
            return new String[]{stored.substring(requestStart,reportStart),stored.substring(reportStart)};
        } catch (Exception ignored) { return null; }
    }
    private String prepareRetryValue() {
        if (api==null) return "{\"state\":\"failed\",\"message\":\"离线资源尚未就绪\",\"candidates\":[]}";
        String[] pair=decodeRetryPair(retryPair);
        if (pair==null) return "{\"state\":\"empty\",\"message\":\"没有可用的上次任务运行记录。\",\"candidates\":[]}";
        try { return api.callAttr("retry",pair[0],pair[1]).toString(); }
        catch (Exception e) {
            try { return new JSONObject().put("state","failed").put("message","无法读取重试记录："+e.getMessage())
                .put("candidates",new org.json.JSONArray()).toString(); }
            catch (Exception ignored) { return "{\"state\":\"failed\",\"message\":\"无法读取重试记录\",\"candidates\":[]}"; }
        }
    }
    static void dispatchRetry(ExecutorService executor,Callable<String> work,Consumer<String> callback) {
        executor.execute(() -> { try { callback.accept(work.call()); } catch (Exception e) { callback.accept("{\"state\":\"failed\",\"message\":\"无法准备重试\",\"candidates\":[]}"); } });
    }
    static void dispatchGuardedRetry(ExecutorService executor,RetryGate gate,long token,Callable<String> work,
            Consumer<Runnable> poster,Runnable onWorkerDone,RetryCallback callback) {
        dispatchRetry(executor,work,value -> {
            if (onWorkerDone!=null) onWorkerDone.run();
            poster.accept(() -> {
                if (!gate.isValid(token)) return;
                try { callback.accept(token,value); }
                finally { gate.consume(token); }
            });
        });
    }
    void cancelPendingRetry() {
        synchronized (retryGate) { retryGate.cancel(); }
    }
    boolean prepareRetryAsync(RetryCallback callback) {
        final long token;
        synchronized (retryGate) {
            if (api==null || pendingStops.get()!=0 || !busy.compareAndSet(false,true)) return false;
            token=retryGate.issue();
        }
        dispatchGuardedRetry(worker,retryGate,token,this::prepareRetryValue,r -> main.post(r),
            () -> { synchronized (retryGate) { busy.set(false); } },callback);
        return true;
    }
    private String prepareAssets() throws Exception {
        String identity;
        try (InputStream in=context.getAssets().open("mr3a-payload.sha256")) {
            byte[] digest=new byte[64];
            int count=0, n;
            while (count<digest.length && (n=in.read(digest,count,digest.length-count))>0) count+=n;
            identity=new String(digest,0,count,StandardCharsets.US_ASCII);
        }
        if (!identity.matches("[0-9a-f]{64}")) throw new IllegalStateException("离线资源标识无效");
        String old=context.getSharedPreferences("assistant",0).getString("payload","");
        String oldIdentity=context.getSharedPreferences("assistant",0).getString("payloadIdentity","");
        if (identity.equals(oldIdentity) && !old.isEmpty() && new File(old,".ready").isFile()) return old;
        File dir=new File(context.getFilesDir(),"payload-"+identity.substring(0,16)+"-"+System.currentTimeMillis());
        if (!dir.mkdirs()) throw new IllegalStateException("无法创建资源目录");
        copyAssets(context.getAssets(),"mr3a",dir);
        new File(dir,".ready").createNewFile();
        context.getSharedPreferences("assistant",0).edit().putString("payload",dir.getAbsolutePath()).putString("payloadIdentity",identity).apply();
        return dir.getAbsolutePath();
    }
    private void copyAssets(AssetManager assets,String source,File destination) throws Exception {
        String[] children=assets.list(source);
        if (children!=null && children.length>0) {
            if (!destination.isDirectory() && !destination.mkdirs()) throw new IllegalStateException("资源目录不可写");
            for (String name:children) copyAssets(assets,source+"/"+name,new File(destination,name));
        } else {
            try (InputStream in=assets.open(source); FileOutputStream out=new FileOutputStream(destination)) {
                byte[] buffer=new byte[32768]; int count;
                while ((count=in.read(buffer))!=-1) out.write(buffer,0,count);
            }
        }
    }
    void publish(String json) {
        try {
            JSONObject value=new JSONObject(json);
            // Upstream node names are diagnostic evidence, not normal UI copy.
            String taskName=value.optString("task_name","");
            int completed=value.optJSONArray("results")==null?0:value.optJSONArray("results").length();
            status=value.optString("state").equals("running")?
                (taskName.isEmpty()?"正在准备离线资源…":"正在处理："+taskName+"（已处理 "+completed+"/"+value.optInt("total")+" 项）"):
                value.optString("message","运行结束");
            AssistantAccessibilityService s=AssistantAccessibilityService.current;
            if (s!=null && value.optString("state").equals("running") && !taskName.isEmpty())
                s.updateOverlay(taskName,completed,value.optInt("total"));
        } catch (Exception e) { status="正在运行…"; }
        notifyUi();
    }
    private void notifyUi() { main.post(() -> { Listener l=listener; if (l!=null) l.updated(); }); }
    boolean start(String request,boolean diagnosis) {
        return start(request,diagnosis,false,null,"");
    }
    boolean start(String request,boolean diagnosis,boolean launchForDiagnosis) {
        return start(request,diagnosis,launchForDiagnosis,null,"");
    }
    boolean startRetry(long retryToken,String request,String candidateMessage) {
        return start(request,false,false,retryToken,candidateMessage);
    }
    private boolean start(String request,boolean diagnosis,boolean launchForDiagnosis,Long retryToken,String candidateMessage) {
        AssistantAccessibilityService s;
        synchronized (retryGate) {
            if (api==null || pendingStops.get()!=0 || busy.get()) return false;
            s=AssistantAccessibilityService.current;
            if (s==null || !s.ready()) { status="请先开启无障碍服务"; notifyUi(); return false; }
            if (retryToken!=null) {
                if (!retryGate.consume(retryToken)) return false;
            } else {
                retryGate.cancel();
            }
            if (!busy.compareAndSet(false,true)) return false;
            stopped.set(false);
        }
        if (!diagnosis) {
            retryPair="";
            boolean cleared=StorageJanitor.deleteFile(retryPairFile)
                    && (!preferences.contains("retryPair") || preferences.edit().remove("retryPair").commit());
            if (!cleared) {
                synchronized (retryGate) { stopped.set(true); busy.set(false); }
                status="无法安全清除旧重试记录，请重试"; notifyUi(); return false;
            }
        }
        final String submittedRequest=request;
        ControlBridge b;
        synchronized (retryGate) {
            if (stopped.get() || pendingStops.get()!=0 || !s.ready()) {
                stopped.set(true); busy.set(false); notifyUi(); return false;
            }
            s.gestureFailure="";
            b=new ControlBridge(s,s.gate.begin(),diagnosis?ControlBridge.Mode.DIAGNOSIS:ControlBridge.Mode.GAME,this);
        }
        // Game transition is done before publishing the guarded active bridge.
        boolean enterGame=!diagnosis || launchForDiagnosis;
        if (enterGame && !s.launchGame()) {
            synchronized (retryGate) { stopped.set(true); s.gate.stop(); busy.set(false); }
            status="无法打开游戏，请确认已安装"; notifyUi(); return false;
        }
        status=enterGame?(candidateMessage.isEmpty()?"正在进入游戏…":candidateMessage+"；正在进入游戏…"):"正在检查离线环境…"; notifyUi();
        worker.execute(() -> {
            String result,completedRequest=null;
            try {
                if (enterGame) {
                    long deadline=SystemClock.uptimeMillis()+5000;
                    while (!stopped.get() && !s.gameForeground() && SystemClock.uptimeMillis()<deadline) Thread.sleep(100);
                    if (stopped.get() || !s.gameForeground()) throw new IllegalStateException("游戏未进入前台");
                    // Let the launched window render before taking a read-only screenshot.
                    if (diagnosis) Thread.sleep(1200);
                }
                bridge=b;
                if (b.isStopped()) throw new IllegalStateException("已停止");
                if (!s.showOverlay(b)) throw new IllegalStateException("无法显示停止按钮");
                result=api.callAttr(diagnosis?"diagnose":"run",diagnosis?
                    new Object[]{dataRoot,context.getApplicationInfo().nativeLibraryDir,b}:
                    new Object[]{dataRoot,context.getApplicationInfo().nativeLibraryDir,b,submittedRequest,storageRoot.getAbsolutePath()}).toString();
                JSONObject info=new JSONObject(result);
                info.put("device",device(s)); result=info.toString(2);
                if (!diagnosis) completedRequest=submittedRequest;
            } catch (Exception e) { result=error(e); }
            finish(result,s,completedRequest);
        });
        return true;
    }
    private JSONObject device(AssistantAccessibilityService s) throws Exception {
        return new JSONObject().put("android",Build.VERSION.RELEASE).put("sdk",Build.VERSION.SDK_INT)
            .put("abi",Build.SUPPORTED_ABIS[0]).put("page_size",Os.sysconf(OsConstants._SC_PAGESIZE))
            .put("physical_size",new org.json.JSONArray(new int[]{s.frameWidth,s.frameHeight}))
            .put("gesture_failure",s.gestureFailure)
            .put("capture_java",new JSONObject().put("frame_id",s.lastFrameId).put("callback_ms",s.screenshotCallbackMs).put("encode_ms",s.imageEncodeMs).put("format","BMP24")
                .put("total_ms",s.captureTotalMs).put("failure",s.failure))
            .put("native_library_dir",context.getApplicationInfo().nativeLibraryDir);
    }
    private String error(Exception e) {
        try { return new JSONObject().put("state",stopped.get()?"stopped":"failed").put("message",String.valueOf(e.getMessage())).toString(2); }
        catch (Exception ignored) { return "{}"; }
    }
    void stop(String reason) {
        boolean signalPython;
        synchronized (retryGate) {
            stopped.set(true); // First, on caller thread: never queued behind Python's blocking run.
            retryGate.cancel();
            signalPython=api!=null && busy.get();
            if (signalPython) pendingStops.incrementAndGet();
        }
        AssistantAccessibilityService s=AssistantAccessibilityService.current;
        if (s!=null) { s.gate.stop(); s.hideOverlay(); }
        status=reason; notifyUi();
        if (signalPython) {
            cancellation.execute(() -> { try { api.callAttr("stop"); } catch (Exception ignored) {}
                finally { pendingStops.decrementAndGet(); } });
        }
    }
    private void finish(String result,AssistantAccessibilityService s,String submittedRequest) {
        synchronized (retryGate) { stopped.set(true); }
        s.gate.stop(); s.hideOverlay(); bridge=null;
        report=result;
        try {
            reportsDir.mkdirs();
            File file=new File(reportsDir,"report-"+System.currentTimeMillis()+"-"+System.nanoTime()+".json");
            try (FileOutputStream out=new FileOutputStream(file)) { out.write(result.getBytes(StandardCharsets.UTF_8)); }
            StorageJanitor.writeAtomically(lastReportFile,result);
            if (preferences.contains("lastReport")) {
                preferences.edit().remove("lastReport").apply();
            }
            if (submittedRequest!=null) {
                retryPair=encodeRetryPair(submittedRequest,result);
                StorageJanitor.writeAtomically(retryPairFile,retryPair);
                if (preferences.contains("retryPair")) {
                    preferences.edit().remove("retryPair").apply();
                }
            }
            StorageJanitor.pruneReports(reportsDir,StorageJanitor.DEFAULT_MAX_REPORTS);
            StorageJanitor.pruneSelfTests(context.getFilesDir(),StorageJanitor.DEFAULT_MAX_SELF_TESTS);
            JSONObject value=new JSONObject(result);
            status=value.optString("state").equals("failed")?"检查或运行失败，请查看本机报告":"已结束，请查看各项结果";
        } catch (Exception e) { status="运行已结束，报告保存失败："+e.getMessage(); }
        finally {
            try { loadDashboard(); } catch (Exception e) { status+="；今日本地记录刷新失败："+e.getMessage(); }
            if (api!=null) {
                try {
                    api.callAttr("cleanup_storage",storageRoot.getAbsolutePath(),80,
                            reportsDir.getAbsolutePath(),stateDir.getAbsolutePath());
                } catch (Exception ignored) {}
            }
            synchronized (retryGate) { busy.set(false); }
            notifyUi();
        }
    }
    boolean selfTest(MainActivity.TestSurface surface) {
        AssistantAccessibilityService s;
        ControlBridge b;
        synchronized (retryGate) {
            if (api==null || pendingStops.get()!=0 || busy.get()) return false;
            s=AssistantAccessibilityService.current;
            if (s==null || !s.ready()) { status="请先开启无障碍服务"; notifyUi(); return false; }
            retryGate.cancel();
            if (!busy.compareAndSet(false,true)) return false;
            stopped.set(false);
            b=new ControlBridge(s,s.gate.begin(),ControlBridge.Mode.SELF_TEST,this);
        }
        surface.clear(); bridge=b; status="正在测试本应用的截图、点击、滑动和停止…"; notifyUi();
        worker.execute(() -> {
            String result;
            try {
                if (!s.showOverlay(b)) throw new IllegalStateException("无法显示停止按钮");
                Thread.sleep(400);
                int[] points=surface.testPoints();
                byte[] capture=b.capture();
                if (capture==null) throw new IllegalStateException("自检截图失败："+s.failure);
                File evidence=new File(context.getFilesDir(),"self-test-"+System.currentTimeMillis()+".bmp");
                try (FileOutputStream out=new FileOutputStream(evidence)) { out.write(capture); }
                finally { b.releaseCapture(); }
                boolean first=b.tap(points[0],points[1]); Thread.sleep(150);
                boolean secondFrame=b.capture()!=null; b.releaseCapture();
                boolean second=secondFrame && b.tap(points[2],points[3]); Thread.sleep(150);
                boolean swipeFrame=b.capture()!=null; b.releaseCapture();
                boolean swipe=swipeFrame && b.swipe(points[0],points[1],points[2],points[3],350); Thread.sleep(150);
                if (stopped.get()) throw new InterruptedException("自检已停止");
                boolean coordinates=surface.matches(points);
                int count=surface.count(); long stopAt=SystemClock.uptimeMillis();
                stop("正在检查停止效果…"); boolean blocked=!b.tap(points[0],points[1]);
                long elapsed=SystemClock.uptimeMillis()-stopAt; Thread.sleep(200);
                boolean passed=first && second && swipe && coordinates && blocked && count==surface.count() && elapsed<2000;
                result=new JSONObject().put("state",passed?"self_test_passed":"failed")
                    .put("message",passed?"本应用截图、物理坐标点击、滑动与停止检查通过；这不是游戏任务验证。":"应用内自检未通过")
                    .put("first_tap",first).put("second_tap",second).put("swipe",swipe)
                    .put("physical_coordinates_match",coordinates).put("stopped_gesture_blocked",blocked)
                    .put("stop_ms",elapsed).put("touches",surface.events()).put("device",device(s)).toString(2);
            } catch (Exception e) { result=error(e); }
            finish(result,s,null);
        });
        return true;
    }
}
