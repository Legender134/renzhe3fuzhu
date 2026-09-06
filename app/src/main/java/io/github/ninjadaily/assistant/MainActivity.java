package io.github.ninjadaily.assistant;

import android.app.Activity;
import android.content.Intent;
import android.content.SharedPreferences;
import android.graphics.Canvas;
import android.graphics.Color;
import android.graphics.Paint;
import android.os.Bundle;
import android.provider.Settings;
import android.view.MotionEvent;
import android.view.View;
import android.view.WindowInsets;
import android.widget.Button;
import android.widget.CheckBox;
import android.widget.EditText;
import android.widget.LinearLayout;
import android.widget.ScrollView;
import android.widget.TextView;
import org.json.JSONArray;
import org.json.JSONObject;
import java.util.ArrayList;
import java.util.LinkedHashMap;
import java.util.List;
import java.util.Map;

public final class MainActivity extends Activity implements RunCoordinator.Listener {
    static volatile boolean selfTestVisible;
    private RunCoordinator coordinator;
    private TextView state,permission,results;
    private LinearLayout tasks;
    private String renderedCatalog="";
    private final Map<String,CheckBox> selections=new LinkedHashMap<>();
    private final Map<String,Boolean> support=new LinkedHashMap<>();
    private final Map<String,Boolean> requiresBudget=new LinkedHashMap<>();
    private EditText viewport;
    private final Map<String,EditText> budgets=new LinkedHashMap<>();
    private SharedPreferences prefs;
    private boolean showingTest;
    private int dp(int n) { return Math.round(n*getResources().getDisplayMetrics().density); }
    @Override public void onCreate(Bundle saved) {
        super.onCreate(saved); coordinator=RunCoordinator.get(this); prefs=getSharedPreferences("assistant",0); showMain();
    }
    private LinearLayout base() {
        LinearLayout root=new LinearLayout(this); root.setOrientation(LinearLayout.VERTICAL);
        root.setPadding(dp(20),dp(16),dp(20),dp(16)); root.setBackgroundColor(Color.rgb(245,247,245));
        root.setOnApplyWindowInsetsListener((v,insets) -> {
            android.graphics.Insets bars=insets.getInsets(WindowInsets.Type.systemBars() | WindowInsets.Type.displayCutout());
            v.setPadding(dp(20)+bars.left,dp(16)+bars.top,dp(20)+bars.right,dp(16)+bars.bottom); return insets;
        });
        return root;
    }
    private TextView text(LinearLayout parent,String value,int size) {
        TextView view=new TextView(this); view.setText(value); view.setTextSize(size); view.setTextColor(Color.rgb(25,42,35));
        view.setPadding(0,dp(6),0,dp(6)); parent.addView(view); return view;
    }
    private Button button(LinearLayout parent,String value,View.OnClickListener action) {
        Button view=new Button(this); view.setText(value); view.setAllCaps(false); view.setOnClickListener(action); parent.addView(view); return view;
    }
    private void showMain() {
        showingTest=false; selfTestVisible=false; selections.clear(); support.clear(); requiresBudget.clear(); budgets.clear(); renderedCatalog="";
        ScrollView scroll=new ScrollView(this); LinearLayout body=base(); scroll.addView(body); setContentView(scroll);
        text(body,"忍者日常助手",26);
        text(body,"全部在本机运行。保持游戏横屏、前台、解锁。免费项目及明确设置预算的限定资源项目可用；不购买、不送礼、不使用钥匙。",15);
        permission=text(body,"",15); state=text(body,"",17);
        button(body,"开启无障碍服务",v -> startActivity(new Intent(Settings.ACTION_ACCESSIBILITY_SETTINGS)));
        button(body,"检查离线资源与截图",v -> { save(); coordinator.start("",true); });
        button(body,"打开游戏并只读检查主页（不点击）",v -> { save(); coordinator.start("",true,true); });
        button(body,"应用内截图与手势自检",v -> { if (!coordinator.busy()) showTest(); });
        text(body,"日常项目",21); text(body,"已导入 ≠ 模拟器验证 ≠ 真机验证。未验证项目会明确标注。",14);
        button(body,"免费日常预设",v -> selectFreePreset());
        button(body,"清空选择",v -> clearSelections());
        tasks=new LinearLayout(this); tasks.setOrientation(LinearLayout.VERTICAL); body.addView(tasks);
        text(body,"本次运行用量上限",19);
        text(body,"默认均为 0，资源任务默认不选。饭团由修炼和扫荡共享；巡逻使用特制兵粮丸。修炼最多 1 次×5饭团，扫荡最多 2 次×5饭团，巡逻仅忍村 2小时、1次×2兵粮丸且不加食物。失败也保留预留额度，重试只用剩余预算；实际消费尚未验证。",14);
        String[][] names={{"rice","饭团（修炼和扫荡共用）"},{"patrol_rations","特制兵粮丸（巡逻）"},{"buns","包子（未开放消费）"},{"coins","忍币（未开放消费）"}};
        for (String[] item:names) {
            text(body,item[1],14); EditText e=new EditText(this); e.setSingleLine(true); e.setInputType(2);
            e.setText(prefs.getString("budget_"+item[0],"0")); body.addView(e); budgets.put(item[0],e);
        }
        text(body,"画面区域（可选）",19);
        text(body,"留空仅适用于完整 16:9 横屏。长屏请填写游戏画面的 x,y,宽,高（截图物理像素），例如 120,0,1280,720。尺寸可在诊断报告查看。",14);
        viewport=new EditText(this); viewport.setSingleLine(true); viewport.setHint("x,y,宽,高"); viewport.setText(prefs.getString("viewport","")); body.addView(viewport);
        button(body,"开始所选日常",v -> {
            try { String request=request(); save(); coordinator.start(request,false); }
            catch (Exception e) { state.setText(e.getMessage()); }
        });
        button(body,"重试上次未完成项",v -> retryLastRun());
        button(body,"立即停止",v -> coordinator.stop("用户停止"));
        text(body,"最近结果（仅保存在本机）",19); results=text(body,"",14); results.setTextIsSelectable(true);
        button(body,"查看本机诊断详情",v -> new android.app.AlertDialog.Builder(this).setTitle("本机报告")
            .setMessage(coordinator.report.isEmpty()?"暂无报告":coordinator.report).setPositiveButton("关闭",null).show());
        updated();
    }
    private void renderTasks() {
        if (renderedCatalog.equals(coordinator.catalog)) return;
        renderedCatalog=coordinator.catalog; tasks.removeAllViews(); selections.clear(); support.clear(); requiresBudget.clear();
        try {
            JSONArray list=new JSONObject(coordinator.catalog).getJSONArray("tasks");
            for (int i=0;i<list.length();i++) {
                JSONObject task=list.getJSONObject(i); String id=task.getString("id"); boolean enabled=task.optBoolean("supported");
                CheckBox check=new CheckBox(this); check.setText(task.getString("name")); check.setTextSize(17); check.setEnabled(enabled);
                boolean budgeted=task.optBoolean("requires_budget");
                check.setChecked(enabled && !budgeted && prefs.getBoolean("select_"+id,!id.equals("rewards")));
                tasks.addView(check); selections.put(id,check); support.put(id,enabled); requiresBudget.put(id,budgeted);
                String reason=enabled?"已导入 · "+(task.optBoolean("emulator_verified")?"模拟器已验证":"模拟器待验证")+" · "+(task.optBoolean("phone_verified")?"真机已验证":"真机待验证")+"\n"+task.optString("reason","已开放但验证范围尚未说明"):task.optString("reason","暂不支持");
                if(enabled && !task.optString("verification_scope").isEmpty()) reason+="\n"+task.optString("verification_scope");
                text(tasks,reason,13);
                if (id.equals("summon")) text(tasks,"固定选择：不使用忍币，不使用钥匙；仅免费次数。",13);
                if (id.equals("rewards")) text(tasks,"聚合邮件、忍阶和战令；与这三个单项只能选择一种。",13);
            }
        } catch (Exception e) { text(tasks,"任务目录尚未就绪",14); }
    }
    private void clearSelections() {
        for (CheckBox selection:selections.values()) selection.setChecked(false);
    }
    private void selectFreePreset() {
        clearSelections();
        CheckBox launch=selections.get("launch");
        if (launch!=null && Boolean.TRUE.equals(support.get("launch"))) launch.setChecked(true);
        for (Map.Entry<String,CheckBox> entry:selections.entrySet()) {
            String id=entry.getKey();
            if (!id.equals("launch") && !id.equals("rewards") && Boolean.TRUE.equals(support.get(id))
                    && !Boolean.TRUE.equals(requiresBudget.get(id))) entry.getValue().setChecked(true);
        }
    }
    private void retryLastRun() {
        try {
            JSONObject prepared=new JSONObject(coordinator.prepareRetry());
            String message=prepared.optString("message","无法准备重试");
            if (!prepared.optString("state").equals("ready")) { state.setText(message); return; }
            if (!coordinator.startRetry(prepared.getJSONObject("request").toString(),message)) updated();
        } catch (Exception e) { state.setText(String.format(java.util.Locale.ROOT,"重试记录格式异常：%s",e.getMessage())); }
    }
    private String request() throws Exception {
        JSONArray selected=new JSONArray();
        for (Map.Entry<String,CheckBox> entry:selections.entrySet()) if (entry.getValue().isChecked() && support.get(entry.getKey())) selected.put(entry.getKey());
        if (selected.length()==0) throw new IllegalArgumentException("请至少选择一个可用项目");
        if (checked("rewards") && (checked("mail")||checked("rank")||checked("battle_pass"))) throw new IllegalArgumentException("聚合领奖与邮件、忍阶、战令单项请只选一种");
        JSONObject budget=new JSONObject();
        for (Map.Entry<String,EditText> e:budgets.entrySet()) {
            int value; try { value=Integer.parseInt(e.getValue().getText().toString().trim()); } catch (NumberFormatException ex) { throw new IllegalArgumentException("预算请填写 0 或正整数"); }
            if (value<0 || value>1000000) throw new IllegalArgumentException("预算必须在 0 到 1000000 之间"); budget.put(e.getKey(),value);
        }
        JSONObject options=new JSONObject();
        if (checked("summon")) options.put("summon",new JSONObject().put("忍币召唤白银武库","No"));
        JSONObject value=new JSONObject().put("tasks",selected).put("budgets",budget).put("options",options);
        String raw=viewport.getText().toString().trim();
        if (!raw.isEmpty()) {
            String[] parts=raw.replace('，',',').split(",");
            if (parts.length!=4) throw new IllegalArgumentException("画面区域需要四个整数：x,y,宽,高");
            int[] rect=new int[4];
            try { for (int i=0;i<4;i++) rect[i]=Integer.parseInt(parts[i].trim()); } catch (NumberFormatException e) { throw new IllegalArgumentException("画面区域请填写四个整数"); }
            if (rect[0]<0 || rect[1]<0 || rect[2]<=0 || rect[3]<=0 || Math.abs((double)rect[2]/rect[3]-16.0/9)>0.003) throw new IllegalArgumentException("画面区域必须是有效的 16:9 横屏区域");
            value.put("viewport",new JSONArray(rect));
        }
        return value.toString();
    }
    private boolean checked(String id) { return selections.containsKey(id) && selections.get(id).isChecked(); }
    private void save() {
        if (showingTest || viewport==null) return;
        SharedPreferences.Editor edit=prefs.edit().putString("viewport",viewport.getText().toString());
        for (Map.Entry<String,CheckBox> e:selections.entrySet()) edit.putBoolean("select_"+e.getKey(),e.getValue().isChecked());
        for (Map.Entry<String,EditText> e:budgets.entrySet()) edit.putString("budget_"+e.getKey(),e.getValue().getText().toString()); edit.apply();
    }
    private String summary() {
        if (coordinator.report.isEmpty()) return "暂无结果。未执行不会显示为完成。";
        try {
            JSONObject r=new JSONObject(coordinator.report); StringBuilder out=new StringBuilder(r.optString("message","运行结束"));
            JSONObject device=r.optJSONObject("device"); if (device!=null) out.append("\n物理截图尺寸：").append(device.optJSONArray("physical_size")).append("；页大小：").append(device.optLong("page_size"));
            JSONObject ledger=r.optJSONObject("budget");
            if (ledger!=null) out.append("\n授权预算预留（不代表游戏实际扣款）：").append(budgetSummary(ledger.optJSONObject("reserved")))
                .append("\n剩余预算：").append(budgetSummary(ledger.optJSONObject("remaining")));
            JSONArray rows=r.optJSONArray("results"); if (rows!=null) for (int i=0;i<rows.length();i++) {
                JSONObject row=rows.getJSONObject(i); String code=row.optString("state");
                String label=switch(code) { case "completed" -> "已确认完成"; case "checked_unverified" -> "已检查，未确认完成"; case "failed" -> "失败"; case "stopped" -> "已停止"; case "skipped" -> "已跳过"; default -> "未执行"; };
                out.append("\n").append(row.optString("name")).append("：").append(label).append("\n").append(row.optString("reason"));
            }
            return out.toString();
        } catch (Exception e) { return "报告格式异常，请查看诊断详情"; }
    }
    private String budgetSummary(JSONObject values) {
        if (values==null) return "无预算记录";
        return "饭团 " + values.optLong("rice") + "，特制兵粮丸 " + values.optLong("patrol_rations")
            + "，包子 " + values.optLong("buns") + "，忍币 " + values.optLong("coins");
    }
    @Override public void updated() {
        if (state==null) return; state.setText(coordinator.status);
        if (!showingTest) { permission.setText(AssistantAccessibilityService.current==null?"无障碍：未开启":"无障碍：已连接"); renderTasks(); results.setText(summary()); }
    }
    @Override protected void onResume() { super.onResume(); coordinator.listener=this; selfTestVisible=showingTest; updated(); }
    @Override protected void onPause() {
        save(); selfTestVisible=false;
        if (showingTest && coordinator.busy()) coordinator.stop("自检页面离开，已停止");
        coordinator.listener=null; super.onPause();
    }
    @Override public void onBackPressed() {
        if (showingTest) { if (coordinator.busy()) coordinator.stop("用户停止自检"); showMain(); } else super.onBackPressed();
    }
    private void showTest() {
        save(); showingTest=true; selfTestVisible=true;
        LinearLayout body=base(); setContentView(body); text(body,"应用内安全自检",23);
        text(body,"仅点击下方测试画布，不操作游戏。检查两点坐标、滑动、截图和停止。",14);
        state=text(body,coordinator.status,15);
        TestSurface surface=new TestSurface(this); body.addView(surface,new LinearLayout.LayoutParams(-1,0,1));
        button(body,"开始应用内自检",v -> { coordinator.selfTest(surface); });
        button(body,"停止并返回",v -> { if (coordinator.busy()) coordinator.stop("用户停止自检"); showMain(); });
    }
    static final class TestSurface extends View {
        private final List<float[]> touches=new ArrayList<>(); private final Paint paint=new Paint(3);
        private volatile int[] points;
        TestSurface(Activity activity) { super(activity); setBackgroundColor(Color.rgb(225,236,230)); setContentDescription("自检触摸画布"); }
        @Override protected void onDraw(Canvas c) {
            super.onDraw(c); int[] pos=new int[2]; getLocationOnScreen(pos);
            points=new int[]{pos[0]+getWidth()/4,pos[1]+getHeight()/3,pos[0]+getWidth()*3/4,pos[1]+getHeight()*2/3};
            paint.setColor(Color.rgb(36,107,89)); c.drawCircle(getWidth()/4f,getHeight()/3f,18,paint); c.drawCircle(getWidth()*3/4f,getHeight()*2/3f,18,paint);
        }
        @Override public boolean onTouchEvent(MotionEvent event) {
            if (event.getAction()==MotionEvent.ACTION_DOWN || event.getAction()==MotionEvent.ACTION_UP) synchronized(touches) { touches.add(new float[]{event.getAction(),event.getRawX(),event.getRawY()}); }
            return true;
        }
        int[] testPoints() { int[] p=points; if (p==null) throw new IllegalStateException("自检画布尚未显示"); return p.clone(); }
        void clear() { synchronized(touches) { touches.clear(); } }
        int count() { synchronized(touches) { return touches.size(); } }
        boolean matches(int[] p) {
            synchronized(touches) {
                if (touches.size()!=6) return false;
                int[][] expected={{p[0],p[1]},{p[0],p[1]},{p[2],p[3]},{p[2],p[3]},{p[0],p[1]},{p[2],p[3]}};
                for (int i=0;i<6;i++) if (Math.abs(touches.get(i)[1]-expected[i][0])>8 || Math.abs(touches.get(i)[2]-expected[i][1])>8 || touches.get(i)[0]!=(i%2==0?0:1)) return false;
                return true;
            }
        }
        JSONArray events() throws org.json.JSONException { synchronized(touches) { JSONArray a=new JSONArray(); for (float[] t:touches) a.put(new JSONArray(new float[]{t[0],t[1],t[2]})); return a; } }
    }
}
