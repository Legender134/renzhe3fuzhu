package io.github.ninjadaily.assistant;

import java.io.File;
import java.util.ArrayList;
import java.util.LinkedHashMap;
import java.util.List;
import java.util.Map;
import java.util.HashSet;

final class TodayPlan {
    record CatalogTask(String id,boolean supported,boolean budgeted,boolean experimental) {}
    private static final String[] RESOURCES={"rice","patrol_rations","buns","coins"};
    private final List<String> selected=new ArrayList<>();

    void setSelected(String id,boolean value) {
        if (value) { if (!selected.contains(id)) selected.add(id); }
        else selected.remove(id);
    }
    void move(String id,int direction) {
        int from=selected.indexOf(id),to=from+direction;
        if (from>=0 && to>=0 && to<selected.size()) { selected.remove(from); selected.add(to,id); }
    }
    List<String> selected() { return new ArrayList<>(selected); }
    void clear() { selected.clear(); }

    static Map<String,Integer> parseLimits(Map<String,String> raw) {
        Map<String,Integer> result=new LinkedHashMap<>();
        for (String key:RESOURCES) {
            String text=raw.getOrDefault(key,"0"); int value;
            try { value=Integer.parseInt(text==null || text.trim().isEmpty()?"0":text.trim()); }
            catch (NumberFormatException e) { throw new IllegalArgumentException("预算请填写 0 或正整数"); }
            if (value<0 || value>1000000) throw new IllegalArgumentException("预算必须在 0 到 1000000 之间");
            result.put(key,value);
        }
        return result;
    }
    static int minutesToSeconds(int minutes) {
        if (minutes!=10 && minutes!=20 && minutes!=40 && minutes!=60) throw new IllegalArgumentException("运行时长只能选择 10、20、40 或 60 分钟");
        return minutes*60;
    }
    static File privateReceipt(File root,String relative) {
        try {
            if (relative==null || !relative.matches("receipts/[A-Za-z0-9_-]+-[a-f0-9]{32}\\.(?:bin|png)")) return null;
            File base=root.getCanonicalFile(),target=new File(base,relative).getCanonicalFile();
            return target.toPath().startsWith(base.toPath())?target:null;
        } catch (Exception e) { return null; }
    }
    static List<String> freePreset(List<CatalogTask> tasks) {
        List<String> result=new ArrayList<>();
        for (CatalogTask task:tasks) if (task.supported && !task.budgeted && !task.experimental && !task.id.equals("rewards")) result.add(task.id);
        rewardsLast(result);
        return result;
    }
    static List<String> dailyWeeklyPreset(List<CatalogTask> tasks) {
        HashSet<String> supported=new HashSet<>();
        for (CatalogTask task:tasks) if (task.supported) supported.add(task.id);
        List<String> result=new ArrayList<>();
        // Collect finished timers before starting another, and collect task rewards last.
        for (String id:List.of("launch","rice","summon","house","patrol_rewards","family_blessing","quiz",
                "village","house_training","patrol","shop","bounty","treasure","weekly_summon",
                "weekly_summon_ssplus","weekly_prepare","weekly_abyss","arena","3v3","narrow",
                "mail","rank","battle_pass")) if (supported.contains(id)) result.add(id);
        return result;
    }
    static Map<String,String> dailyWeeklyOptions(String id) {
        return switch (id) {
            case "arena" -> Map.of("任务目标","推进周常挑战","最多完成局数","10");
            case "bounty" -> Map.of("执行方式","加入公开队伍（实验）","最多完成局数","4");
            case "treasure" -> Map.of("执行方式","加入公开队伍（实验）","最多完成局数","3");
            case "weekly_prepare" -> Map.of("最多完成局数","30");
            case "weekly_summon" -> Map.of("最多完成局数","7");
            case "weekly_summon_ssplus","weekly_abyss","3v3","narrow" -> Map.of("最多完成局数","3");
            case "shop" -> Map.of("购买方式","D级悬赏奖册 ×1（3000忍币）");
            default -> Map.of();
        };
    }
    private static void rewardsLast(List<String> tasks) {
        List<String> collectors=List.of("rewards","mail","rank","battle_pass");
        tasks.sort((a,b) -> Boolean.compare(collectors.contains(a),collectors.contains(b)));
    }
    static boolean restoreSelection(String id,boolean supported,boolean budgeted,boolean experimental,boolean hasSaved,boolean saved) {
        if (!supported) return false;
        if (hasSaved) return saved;
        return !budgeted && !experimental && !id.equals("rewards");
    }
    static String orderLabel(List<String> selected,Map<String,String> names) {
        List<String> labels=new ArrayList<>();
        for (String id:selected) labels.add(names.getOrDefault(id,"未知项目"));
        return String.join(" → ",labels);
    }
    static List<String> restoreOrder(String saved,List<String> selectedCatalogOrder) {
        List<String> result=new ArrayList<>(); HashSet<String> allowed=new HashSet<>(selectedCatalogOrder);
        if (saved!=null && !saved.isEmpty()) for (String id:saved.split(",")) if (allowed.remove(id)) result.add(id);
        for (String id:selectedCatalogOrder) if (allowed.remove(id)) result.add(id);
        if (saved==null || saved.isEmpty()) rewardsLast(result);
        return result;
    }
    static String restoreOption(String saved,List<String> allowed) {
        if (allowed.isEmpty()) return null;
        return allowed.contains(saved)?saved:allowed.get(0);
    }
    static String remainingText(Map<String,String> limits,Map<String,Integer> reserved) {
        try {
            Map<String,Integer> parsed=parseLimits(limits);
            return "饭团 "+Math.max(0,parsed.get("rice")-reserved.getOrDefault("rice",0))+"，特制兵粮丸 "+Math.max(0,parsed.get("patrol_rations")-reserved.getOrDefault("patrol_rations",0))+
                "，包子 "+Math.max(0,parsed.get("buns")-reserved.getOrDefault("buns",0))+"，忍币 "+Math.max(0,parsed.get("coins")-reserved.getOrDefault("coins",0));
        } catch (IllegalArgumentException e) { return "每日上限输入无效"; }
    }
}
