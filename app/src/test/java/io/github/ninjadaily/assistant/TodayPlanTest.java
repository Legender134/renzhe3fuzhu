package io.github.ninjadaily.assistant;

import org.junit.Test;
import java.io.File;
import java.util.Arrays;
import java.util.LinkedHashMap;
import java.util.List;
import java.util.Map;
import static org.junit.Assert.*;

public class TodayPlanTest {
    @Test public void selectionOrderSurvivesToggleAndCanBeMoved() {
        TodayPlan plan=new TodayPlan();
        plan.setSelected("mail",true); plan.setSelected("quiz",true); plan.setSelected("rice",true);
        plan.move("rice",-1); plan.setSelected("quiz",false); plan.setSelected("quiz",true);
        assertEquals(Arrays.asList("mail","rice","quiz"),plan.selected());
    }

    @Test public void requestSettingsUseZeroCapsAndExplicitControls() {
        Map<String,String> empty=new LinkedHashMap<>();
        assertEquals(Map.of("rice",0,"patrol_rations",0,"buns",0,"coins",0),TodayPlan.parseLimits(empty));
        assertEquals(600,TodayPlan.minutesToSeconds(10));
        assertEquals(1200,TodayPlan.minutesToSeconds(20));
        assertEquals(2400,TodayPlan.minutesToSeconds(40));
        assertThrows(IllegalArgumentException.class,() -> TodayPlan.minutesToSeconds(30));
        assertThrows(IllegalArgumentException.class,() -> TodayPlan.parseLimits(Map.of("rice","-1")));
    }

    @Test public void receiptResolutionCannotEscapePrivateStorage() throws Exception {
        File root=new File("private-root").getCanonicalFile();
        String path="receipts/mail-0123456789abcdef0123456789abcdef.png";
        assertEquals(new File(root,path),TodayPlan.privateReceipt(root,path));
        assertNull(TodayPlan.privateReceipt(root,"../shared.png"));
        assertNull(TodayPlan.privateReceipt(root,"/sdcard/account.png"));
        assertNull(TodayPlan.privateReceipt(root,"receipts/reward.jpg"));
    }

    @Test public void freePresetExcludesBudgetedAndExperimentalTasks() {
        List<String> selected=TodayPlan.freePreset(Arrays.asList(
            new TodayPlan.CatalogTask("launch",true,false,false),
            new TodayPlan.CatalogTask("mail",true,false,false),
            new TodayPlan.CatalogTask("village",true,true,false),
            new TodayPlan.CatalogTask("bounty",true,false,true)));
        assertEquals(Arrays.asList("launch","mail"),selected);
    }
}
