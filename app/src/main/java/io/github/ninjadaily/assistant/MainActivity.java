package io.github.ninjadaily.assistant;

import android.app.Activity;
import android.content.Intent;
import android.content.SharedPreferences;
import android.graphics.Canvas;
import android.graphics.Color;
import android.graphics.Paint;
import android.graphics.BitmapFactory;
import android.os.Bundle;
import android.provider.Settings;
import android.text.Editable;
import android.text.TextWatcher;
import android.view.MotionEvent;
import android.view.View;
import android.view.WindowInsets;
import android.widget.Button;
import android.widget.CheckBox;
import android.widget.EditText;
import android.widget.LinearLayout;
import android.widget.ImageView;
import android.widget.RadioButton;
import android.widget.RadioGroup;
import android.widget.Spinner;
import android.widget.ArrayAdapter;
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
    private TextView state,permission,results,today,history,receipts,selectedPlan;
    private LinearLayout tasks,todayControls,receiptControls;
    private String renderedCatalog="";
    private final Map<String,CheckBox> selections=new LinkedHashMap<>();
    private final Map<String,Boolean> support=new LinkedHashMap<>();
    private final Map<String,Boolean> requiresBudget=new LinkedHashMap<>();
    private final Map<String,Boolean> experimental=new LinkedHashMap<>();
    private final Map<String,String> taskNames=new LinkedHashMap<>();
    private EditText viewport;
    private final Map<String,EditText> budgets=new LinkedHashMap<>();
    private final Map<String,EditText> dailyBudgets=new LinkedHashMap<>();
    private final TodayPlan plan=new TodayPlan();
    private final Map<String,Map<String,Spinner>> optionInputs=new LinkedHashMap<>();
    private CheckBox skipCompleted, blockInvitations;
    private RadioGroup timeLimit;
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
        showingTest=false; selfTestVisible=false; selections.clear(); support.clear(); requiresBudget.clear(); experimental.clear(); taskNames.clear(); budgets.clear(); dailyBudgets.clear(); optionInputs.clear(); plan.clear(); renderedCatalog="";
        LinearLayout outer=base(),header=new LinearLayout(this); header.setOrientation(LinearLayout.VERTICAL); outer.addView(header);
        text(header,"忍者日常助手",22);
        permission=text(header,"",13); state=text(header,"",15);
        LinearLayout actions=new LinearLayout(this); actions.setOrientation(LinearLayout.HORIZONTAL); header.addView(actions);
        button(actions,"开始",v -> { try { String request=request(); save(); coordinator.start(request,false); } catch (Exception e) { state.setText(e.getMessage()); } });
        button(actions,"重试",v -> retryLastRun()); button(actions,"停止",v -> coordinator.stop("用户停止"));
        LinearLayout nav=new LinearLayout(this); nav.setOrientation(LinearLayout.HORIZONTAL); header.addView(nav);
        ScrollView scroll=new ScrollView(this); LinearLayout body=new LinearLayout(this); body.setOrientation(LinearLayout.VERTICAL); scroll.addView(body);
        outer.addView(scroll,new LinearLayout.LayoutParams(-1,0,1)); setContentView(outer);
        LinearLayout todaySection=new LinearLayout(this),planSection=new LinearLayout(this),settingsSection=new LinearLayout(this),recordSection=new LinearLayout(this);
        LinearLayout[] sections={todaySection,planSection,settingsSection,recordSection};
        for (LinearLayout section:sections) { section.setOrientation(LinearLayout.VERTICAL); body.addView(section); }
        button(nav,"今日",v -> showSection(sections,0)); button(nav,"计划",v -> showSection(sections,1));
        button(nav,"设置",v -> showSection(sections,2)); button(nav,"记录",v -> showSection(sections,3));
        text(todaySection,"今日面板（本机记录）",21);
        text(todaySection,"以下状态来自助手在本机的观察或你的手动修正，不代表实时查询游戏服务器。每日边界为 05:00 UTC+8。",14);
        today=text(todaySection,"正在读取今日本地记录…",14);
        todayControls=new LinearLayout(this); todayControls.setOrientation(LinearLayout.VERTICAL); todaySection.addView(todayControls);
        button(todaySection,"刷新今日本地记录",v -> coordinator.refreshDashboard());
        text(planSection,"日常与实验玩法",21); text(planSection,"已导入 ≠ 模拟器验证 ≠ 真机验证。实验玩法仅使用有界基础动作，不保证胜利、高分或全部奖励；验证范围见各项说明。S 与 SS+ 召令独立选择，奖励次数读取当前页面。",14);
        button(planSection,"免费日常预设",v -> selectFreePreset());
        button(planSection,"日常＋周常预设（含实验战斗）",v -> selectDailyWeeklyPreset());
        text(planSection,"此预设先做通用日常，再做已支持的公开战斗并领取奖励；会启用D级奖册购买，沿用你设置的资源上限。未开放、识别失败或达到局数上限的项目会保留未完成状态。",14);
        button(planSection,"清空选择",v -> clearSelections());
        selectedPlan=text(planSection,"执行顺序：尚未选择",14);
        tasks=new LinearLayout(this); tasks.setOrientation(LinearLayout.VERTICAL); planSection.addView(tasks);
        skipCompleted=new CheckBox(this); skipCompleted.setText("明确跳过今日本机已完成项目"); skipCompleted.setChecked(prefs.getBoolean("skip_completed",false)); planSection.addView(skipCompleted);
        blockInvitations=new CheckBox(this); blockInvitations.setText("运行期间屏蔽组队邀请，结束恢复原设置"); blockInvitations.setChecked(prefs.getBoolean("block_invitations",true)); planSection.addView(blockInvitations);
        text(settingsSection,"运行时长（到限即停止）",19);
        timeLimit=new RadioGroup(this); timeLimit.setOrientation(RadioGroup.HORIZONTAL); int savedMinutes=prefs.getInt("time_minutes",20);
        for (int minutes:new int[]{10,20,40,60}) { RadioButton choice=new RadioButton(this); choice.setText(minutes+" 分钟"); choice.setTag(minutes); timeLimit.addView(choice); if (minutes==savedMinutes) choice.setChecked(true); }
        settingsSection.addView(timeLimit);
        text(settingsSection,"本次运行用量上限",19);
        text(settingsSection,"默认均为 0，资源任务默认不选。饭团由修炼、扫荡和竞技场共享：修炼最多 1次×5，扫荡最多 1/2次（默认2）×5，竞技场每局候选费用1个普通饭团。巡逻1次×2/4/8特制兵粮丸，不加食物。商店须另选购买方式：D级悬赏奖册1包预留3000忍币，或风锤固定3个一包6000忍币；所有商品共享每日最多一次。失败也保留预留额度，重试只用剩余预算且不重复购买；实际扣除以游戏画面和奖励回执为准。",14);
        String[][] names={{"rice","饭团（修炼、扫荡、竞技场共用）"},{"patrol_rations","特制兵粮丸（巡逻）"},{"buns","包子（未开放消费）"},{"coins","忍币（商店商品预留3000或6000/包）"}};
        for (String[] item:names) {
            text(settingsSection,item[1],14); EditText e=new EditText(this); e.setSingleLine(true); e.setInputType(2);
            e.setText(prefs.getString("budget_"+item[0],"0")); settingsSection.addView(e); budgets.put(item[0],e);
        }
        text(settingsSection,"每日累计用量上限",19);
        text(settingsSection,"与本次上限相互独立，默认也为 0；本机预留会跨重启和重试保留，不等于游戏已实际扣除。",14);
        for (String[] item:names) {
            text(settingsSection,item[1],14); EditText e=new EditText(this); e.setSingleLine(true); e.setInputType(2);
            e.setText(prefs.getString("daily_budget_"+item[0],"0")); settingsSection.addView(e); dailyBudgets.put(item[0],e);
            e.addTextChangedListener(new TextWatcher() { public void beforeTextChanged(CharSequence s,int start,int count,int after) {} public void onTextChanged(CharSequence s,int start,int before,int count) { updateDailySummary(); } public void afterTextChanged(Editable s) {} });
        }
        text(settingsSection,"画面区域（可选）",19);
        text(settingsSection,"留空仅适用于完整 16:9 横屏。长屏请填写游戏画面的 x,y,宽,高（截图物理像素），例如 120,0,1280,720。尺寸可在诊断报告查看。",14);
        viewport=new EditText(this); viewport.setSingleLine(true); viewport.setHint("x,y,宽,高"); viewport.setText(prefs.getString("viewport","")); settingsSection.addView(viewport);
        text(settingsSection,"全部在本机运行。保持游戏横屏、前台、解锁。仅明确选择并设置双层预算后允许限定普通资源消费；不使用勾玉等付费货币、不付费复活、不送礼、不使用钥匙。",15);
        button(settingsSection,"开启无障碍服务",v -> startActivity(new Intent(Settings.ACTION_ACCESSIBILITY_SETTINGS)));
        button(settingsSection,"检查离线资源与截图",v -> { save(); coordinator.start("",true); });
        button(settingsSection,"打开游戏并只读检查主页（不点击）",v -> { save(); coordinator.start("",true,true); });
        button(settingsSection,"应用内截图与手势自检",v -> { if (!coordinator.busy()) showTest(); });
        text(recordSection,"最近结果（仅保存在本机）",19); results=text(recordSection,"",14); results.setTextIsSelectable(true);
        text(recordSection,"近期运行与待手动项目",19); history=text(recordSection,"",14);
        text(recordSection,"本机奖励回执",19); receipts=text(recordSection,"暂无可用回执",14); receiptControls=new LinearLayout(this); receiptControls.setOrientation(LinearLayout.VERTICAL); recordSection.addView(receiptControls);
        button(recordSection,"查看本机诊断详情",v -> new android.app.AlertDialog.Builder(this).setTitle("本机报告")
            .setMessage(coordinator.report.isEmpty()?"暂无报告":coordinator.report).setPositiveButton("关闭",null).show());
        showSection(sections,0);
        updated();
    }
    private void showSection(LinearLayout[] sections,int selected) {
        for (int i=0;i<sections.length;i++) sections[i].setVisibility(i==selected?View.VISIBLE:View.GONE);
    }
    private void renderTasks() {
        if (renderedCatalog.equals(coordinator.catalog)) return;
        renderedCatalog=coordinator.catalog; tasks.removeAllViews(); selections.clear(); support.clear(); requiresBudget.clear(); experimental.clear(); taskNames.clear(); optionInputs.clear(); plan.clear();
        try {
            JSONArray list=new JSONObject(coordinator.catalog).getJSONArray("tasks");
            for (int i=0;i<list.length();i++) {
                JSONObject task=list.getJSONObject(i); String id=task.getString("id"); boolean enabled=task.optBoolean("supported");
                boolean isExperimental=task.optBoolean("experimental")||id.equals("bounty")||id.equals("treasure");
                String displayName=task.getString("name"); taskNames.put(id,displayName);
                CheckBox check=new CheckBox(this); check.setText(displayName); check.setTextSize(17); check.setEnabled(enabled);
                boolean budgeted=task.optBoolean("requires_budget");
                String selectionKey="select_"+id;
                check.setChecked(TodayPlan.restoreSelection(id,enabled,budgeted,isExperimental,prefs.contains(selectionKey),prefs.getBoolean(selectionKey,false)));
                if (check.isChecked()) plan.setSelected(id,true);
                check.setOnCheckedChangeListener((v,checked) -> { plan.setSelected(id,checked); updatePlanLabel(); });
                tasks.addView(check); selections.put(id,check); support.put(id,enabled); requiresBudget.put(id,budgeted); experimental.put(id,isExperimental);
                LinearLayout order=new LinearLayout(this); order.setOrientation(LinearLayout.HORIZONTAL); tasks.addView(order);
                button(order,"上移",v -> { plan.move(id,-1); updatePlanLabel(); });
                button(order,"下移",v -> { plan.move(id,1); updatePlanLabel(); });
                String reason=enabled?(isExperimental?"实验选项 · ":"")+"已导入 · "+(task.optBoolean("emulator_verified")?"模拟器部分路径已验证":"模拟器待验证")+" · "+(task.optBoolean("phone_verified")?"真机已验证":"真机待验证")+"\n"+task.optString("reason","已开放但验证范围尚未说明"):task.optString("reason","暂不支持");
                if(enabled && !task.optString("verification_scope").isEmpty()) reason+="\n"+task.optString("verification_scope");
                text(tasks,reason,13);
                JSONObject optionSpec=task.optJSONObject("options");
                if (optionSpec!=null) {
                    Map<String,Spinner> taskInputs=new LinkedHashMap<>();
                    for (java.util.Iterator<String> it=optionSpec.keys();it.hasNext();) {
                        String name=it.next(); JSONArray allowed=optionSpec.optJSONArray(name); if (allowed==null || allowed.length()==0) continue;
                        text(tasks,name,13); Spinner spinner=new Spinner(this); List<String> values=new ArrayList<>();
                        for (int j=0;j<allowed.length();j++) values.add(allowed.optString(j));
                        spinner.setAdapter(new ArrayAdapter<>(this,android.R.layout.simple_spinner_dropdown_item,values)); tasks.addView(spinner); taskInputs.put(name,spinner);
                        String restored=TodayPlan.restoreOption(prefs.getString("option_"+id+"_"+name,""),values); if (restored!=null) spinner.setSelection(values.indexOf(restored));
                    }
                    if (!taskInputs.isEmpty()) optionInputs.put(id,taskInputs);
                }
                if (id.equals("rewards")) text(tasks,"聚合邮件、忍阶和战令；与这三个单项只能选择一种。",13);
            }
            List<String> restored=TodayPlan.restoreOrder(prefs.getString("task_order",""),plan.selected()); plan.clear(); for (String id:restored) plan.setSelected(id,true); updatePlanLabel();
        } catch (Exception e) { text(tasks,"任务目录尚未就绪",14); }
    }
    private void clearSelections() {
        for (CheckBox selection:selections.values()) selection.setChecked(false);
        plan.clear(); updatePlanLabel();
    }
    private void selectFreePreset() {
        clearSelections();
        List<TodayPlan.CatalogTask> catalog=new ArrayList<>();
        for (String id:selections.keySet()) catalog.add(new TodayPlan.CatalogTask(id,Boolean.TRUE.equals(support.get(id)),Boolean.TRUE.equals(requiresBudget.get(id)),Boolean.TRUE.equals(experimental.get(id))));
        for (String id:TodayPlan.freePreset(catalog)) selections.get(id).setChecked(true);
    }
    private void selectDailyWeeklyPreset() {
        clearSelections();
        List<TodayPlan.CatalogTask> catalog=new ArrayList<>();
        for (String id:selections.keySet()) catalog.add(new TodayPlan.CatalogTask(id,Boolean.TRUE.equals(support.get(id)),Boolean.TRUE.equals(requiresBudget.get(id)),Boolean.TRUE.equals(experimental.get(id))));
        for (String id:TodayPlan.dailyWeeklyPreset(catalog)) {
            selections.get(id).setChecked(true);
            Map<String,Spinner> inputs=optionInputs.get(id);
            if (inputs==null) continue;
            for (Map.Entry<String,String> option:TodayPlan.dailyWeeklyOptions(id).entrySet()) {
                Spinner spinner=inputs.get(option.getKey());
                if (spinner==null) continue;
                for (int i=0;i<spinner.getCount();i++) if (option.getValue().equals(spinner.getItemAtPosition(i))) { spinner.setSelection(i); break; }
            }
        }
        updatePlanLabel();
    }
    private void updatePlanLabel() {
        if (selectedPlan!=null) selectedPlan.setText(plan.selected().isEmpty()?"执行顺序：尚未选择":"已选 "+plan.selected().size()+" 项（聚合领奖算1项）\n执行顺序："+TodayPlan.orderLabel(plan.selected(),taskNames));
    }
    private void retryLastRun() {
        if (!coordinator.prepareRetryAsync((token,raw) -> { try {
            JSONObject prepared=new JSONObject(raw);
            String message=prepared.optString("message","无法准备重试");
            if (!prepared.optString("state").equals("ready")) { state.setText(message); return; }
            if (!coordinator.startRetry(token,prepared.getJSONObject("request").toString(),message)) updated();
        } catch (Exception e) { state.setText(String.format(java.util.Locale.ROOT,"重试记录格式异常：%s",e.getMessage())); } })) state.setText("已有任务或停止操作正在处理");
    }
    private String request() throws Exception {
        JSONArray selected=new JSONArray();
        for (String id:plan.selected()) if (checked(id) && Boolean.TRUE.equals(support.get(id))) selected.put(id);
        if (selected.length()==0) throw new IllegalArgumentException("请至少选择一个可用项目");
        if (checked("rewards") && (checked("mail")||checked("rank")||checked("battle_pass"))) throw new IllegalArgumentException("聚合领奖与邮件、忍阶、战令单项请只选一种");
        JSONObject budget=jsonLimits(budgets),dailyBudget=jsonLimits(dailyBudgets);
        JSONObject options=new JSONObject();
        for (String id:plan.selected()) if (checked(id) && optionInputs.containsKey(id)) {
            JSONObject values=new JSONObject(); for (Map.Entry<String,Spinner> e:optionInputs.get(id).entrySet()) values.put(e.getKey(),String.valueOf(e.getValue().getSelectedItem())); options.put(id,values);
        }
        int minutes=20; int checkedId=timeLimit.getCheckedRadioButtonId();
        if (checkedId!=-1) minutes=(Integer)findViewById(checkedId).getTag();
        JSONObject value=new JSONObject().put("tasks",selected).put("budgets",budget).put("daily_budgets",dailyBudget)
            .put("options",options).put("time_limit_seconds",TodayPlan.minutesToSeconds(minutes)).put("skip_completed",skipCompleted.isChecked()).put("block_invitations",blockInvitations.isChecked());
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
    private JSONObject jsonLimits(Map<String,EditText> fields) throws Exception {
        Map<String,String> raw=new LinkedHashMap<>(); for (Map.Entry<String,EditText> e:fields.entrySet()) raw.put(e.getKey(),e.getValue().getText().toString());
        JSONObject result=new JSONObject(); for (Map.Entry<String,Integer> e:TodayPlan.parseLimits(raw).entrySet()) result.put(e.getKey(),e.getValue()); return result;
    }
    private boolean checked(String id) { return selections.containsKey(id) && selections.get(id).isChecked(); }
    private void save() {
        if (showingTest || viewport==null) return;
        int minutes=20; int checkedId=timeLimit==null?-1:timeLimit.getCheckedRadioButtonId(); if (checkedId!=-1) minutes=(Integer)findViewById(checkedId).getTag();
        SharedPreferences.Editor edit=prefs.edit().putString("viewport",viewport.getText().toString()).putBoolean("skip_completed",skipCompleted!=null && skipCompleted.isChecked()).putInt("time_minutes",minutes).putString("task_order",String.join(",",plan.selected()));
        edit.putBoolean("block_invitations",blockInvitations!=null && blockInvitations.isChecked());
        for (Map.Entry<String,CheckBox> e:selections.entrySet()) edit.putBoolean("select_"+e.getKey(),e.getValue().isChecked());
        for (Map.Entry<String,EditText> e:budgets.entrySet()) edit.putString("budget_"+e.getKey(),e.getValue().getText().toString());
        for (Map.Entry<String,EditText> e:dailyBudgets.entrySet()) edit.putString("daily_budget_"+e.getKey(),e.getValue().getText().toString());
        for (Map.Entry<String,Map<String,Spinner>> task:optionInputs.entrySet()) for (Map.Entry<String,Spinner> option:task.getValue().entrySet()) edit.putString("option_"+task.getKey()+"_"+option.getKey(),String.valueOf(option.getValue().getSelectedItem()));
        edit.apply();
    }
    private String summary() {
        if (coordinator.report.isEmpty()) return "暂无结果。未执行不会显示为完成。";
        try {
            JSONObject r=new JSONObject(coordinator.report); StringBuilder out=new StringBuilder(r.optString("message","运行结束"));
            JSONObject invitations=r.optJSONObject("invitation_settings");
            if (invitations!=null) out.append(invitations.optBoolean("restore_pending") ? "\n组队邀请设置待恢复：下次启动时先恢复。" : ("restored".equals(invitations.optString("state")) ? "\n组队邀请已恢复原设置。" : "\n组队邀请设置无需恢复。"));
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
    private void renderDashboard() {
        if (todayControls==null) return; todayControls.removeAllViews(); receiptControls.removeAllViews();
        try {
            JSONObject value=new JSONObject(coordinator.dashboard);
            if (value.has("error")) { today.setText("今日本地记录不可用："+value.optString("error")); history.setText("暂无"); receipts.setText("暂无可用回执"); return; }
            updateDailySummary(value);
            JSONArray taskRows=value.optJSONArray("tasks"); int pending=0;
            if (taskRows!=null) for (int i=0;i<taskRows.length();i++) {
                JSONObject row=taskRows.getJSONObject(i); String id=row.optString("id"),source=row.optString("source","local"),stateCode=row.optString("state","unknown");
                String sourceLabel=source.equals("manual")?"手动":source.equals("observed")?"本机观察":"本机默认"; if (stateCode.equals("unknown")||stateCode.equals("checked_unverified")) pending++;
                text(todayControls,row.optString("name",id)+"："+stateLabel(stateCode)+"（"+sourceLabel+"）"+(row.optString("reason").isEmpty()?"":"\n"+row.optString("reason")),13);
                LinearLayout actions=new LinearLayout(this); actions.setOrientation(LinearLayout.HORIZONTAL); todayControls.addView(actions);
                button(actions,"手动标记完成",v -> { if (!coordinator.setTaskState(id,"completed")) state.setText("运行或停止处理中，不能修改状态"); });
                button(actions,"重置为未知",v -> { if (!coordinator.setTaskState(id,"unknown")) state.setText("运行或停止处理中，不能修改状态"); });
            }
            StringBuilder recent=new StringBuilder("待手动确认：").append(pending).append(" 项"); JSONArray runs=value.optJSONArray("recent_runs");
            if (runs!=null) for (int i=Math.max(0,runs.length()-5);i<runs.length();i++) { JSONObject run=runs.getJSONObject(i); recent.append("\n").append(run.optString("day")).append(" · ").append(stateLabel(run.optString("state"))).append(" · ").append(run.optInt("elapsed_seconds")).append(" 秒"); JSONArray rows=run.optJSONArray("results"); if (rows!=null) for (int j=0;j<rows.length();j++) { JSONObject row=rows.getJSONObject(j); recent.append("\n  ").append(row.optString("name",row.optString("id"))).append("：").append(stateLabel(row.optString("state"))); } }
            history.setText(recent.toString()); JSONArray receiptRows=value.optJSONArray("receipts"); receipts.setText(receiptRows==null || receiptRows.length()==0?"暂无可用回执":"仅在本应用私有目录预览，共 "+receiptRows.length()+" 张");
            if (receiptRows!=null) for (int i=receiptRows.length()-1;i>=Math.max(0,receiptRows.length()-10);i--) { JSONObject row=receiptRows.getJSONObject(i); String path=row.optString("path"); button(receiptControls,row.optString("task_id")+" · "+row.optString("created_at"),v -> previewReceipt(path)); }
        } catch (Exception e) { today.setText("今日本地记录格式异常"); history.setText("暂无"); receipts.setText("暂无可用回执"); }
    }
    private void updateDailySummary() { try { updateDailySummary(new JSONObject(coordinator.dashboard)); } catch (Exception ignored) {} }
    private void updateDailySummary(JSONObject value) {
        if (today==null || dailyBudgets.isEmpty() || value.has("error")) return;
        JSONObject reservedJson=value.optJSONObject("daily_reserved"); Map<String,Integer> reserved=new LinkedHashMap<>(); Map<String,String> limits=new LinkedHashMap<>();
        for (String key:new String[]{"rice","patrol_rations","buns","coins"}) { reserved.put(key,reservedJson==null?0:reservedJson.optInt(key)); EditText field=dailyBudgets.get(key); limits.put(key,field==null?"0":field.getText().toString()); }
        today.setText("账本日："+value.optString("day")+"；边界："+value.optString("boundary")+"\n今日已预留："+budgetSummary(reservedJson)+"\n按当前每日上限剩余："+TodayPlan.remainingText(limits,reserved));
    }
    private String stateLabel(String code) {
        return switch(code) { case "completed","finished" -> "已完成"; case "checked_unverified" -> "已检查，未确认"; case "failed" -> "失败"; case "stopped" -> "已停止"; case "skipped" -> "已跳过"; case "interrupted" -> "曾中断"; case "blocked" -> "受阻"; default -> "未知"; };
    }
    private void previewReceipt(String relative) {
        java.io.File file=TodayPlan.privateReceipt(coordinator.storageRoot(),relative);
        if (file==null || !file.isFile()) { state.setText("本机回执路径无效或文件不存在"); return; }
        android.graphics.Bitmap bitmap=BitmapFactory.decodeFile(file.getAbsolutePath()); if (bitmap==null) { state.setText("本机回执无法预览"); return; }
        ImageView image=new ImageView(this); image.setImageBitmap(bitmap); image.setAdjustViewBounds(true);
        new android.app.AlertDialog.Builder(this).setTitle("本机私有奖励回执").setView(image).setPositiveButton("关闭",null).show();
    }
    @Override public void updated() {
        if (state==null) return; state.setText(coordinator.status);
        if (!showingTest) { permission.setText(AssistantAccessibilityService.current==null?"无障碍：未开启":"无障碍：已连接"); renderTasks(); renderDashboard(); results.setText(summary()); }
    }
    @Override protected void onResume() { super.onResume(); coordinator.listener=this; selfTestVisible=showingTest; updated(); if (!showingTest) coordinator.refreshDashboard(); }
    @Override protected void onPause() {
        save(); selfTestVisible=false;
        if (showingTest && coordinator.busy()) coordinator.stop("自检页面离开，已停止");
        coordinator.listener=null; super.onPause();
    }
    @Override public void onBackPressed() {
        if (showingTest) { coordinator.cancelPendingRetry(); if (coordinator.busy()) coordinator.stop("用户停止自检"); showMain(); } else super.onBackPressed();
    }
    private void showTest() {
        coordinator.cancelPendingRetry();
        save(); showingTest=true; selfTestVisible=true;
        LinearLayout body=base(); setContentView(body); text(body,"应用内安全自检",23);
        text(body,"仅点击下方测试画布，不操作游戏。检查两点坐标、滑动、截图和停止。",14);
        state=text(body,coordinator.status,15);
        TestSurface surface=new TestSurface(this); body.addView(surface,new LinearLayout.LayoutParams(-1,0,1));
        button(body,"开始应用内自检",v -> { coordinator.selfTest(surface); });
        button(body,"停止并返回",v -> { coordinator.cancelPendingRetry(); if (coordinator.busy()) coordinator.stop("用户停止自检"); showMain(); });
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
