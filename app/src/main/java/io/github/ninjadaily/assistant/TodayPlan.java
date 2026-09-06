package io.github.ninjadaily.assistant;

import java.io.File;
import java.util.ArrayList;
import java.util.LinkedHashMap;
import java.util.List;
import java.util.Map;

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
        if (minutes!=10 && minutes!=20 && minutes!=40) throw new IllegalArgumentException("运行时长只能选择 10、20 或 40 分钟");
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
        return result;
    }
}
