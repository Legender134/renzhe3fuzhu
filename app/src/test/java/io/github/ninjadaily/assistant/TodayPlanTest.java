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

    @Test public void explicitSavedSelectionRestoresButNewRestrictedTasksStayOff() {
        assertTrue(TodayPlan.restoreSelection("patrol",true,true,false,true,true));
        assertTrue(TodayPlan.restoreSelection("bounty",true,false,true,true,true));
        assertFalse(TodayPlan.restoreSelection("bounty",true,false,true,false,false));
        assertFalse(TodayPlan.restoreSelection("patrol",true,true,false,false,false));
        assertTrue(TodayPlan.restoreSelection("launch",true,false,false,false,false));
        assertFalse(TodayPlan.restoreSelection("rewards",true,false,false,false,false));
        assertFalse(TodayPlan.restoreSelection("launch",false,false,false,true,true));
    }

    @Test public void selectedOrderUsesChineseCatalogNames() {
        assertEquals("启动 / 签到 → 派通灵兽巡逻",TodayPlan.orderLabel(
            Arrays.asList("launch","patrol"),Map.of("launch","启动 / 签到","patrol","派通灵兽巡逻")));
        assertEquals("未知项目",TodayPlan.orderLabel(List.of("unknown"),Map.of()));
    }

    @Test public void savedOrderAndOptionRestoreOnlyCurrentCatalogValues() {
        assertEquals(Arrays.asList("quiz","mail"),TodayPlan.restoreOrder("quiz,removed,mail",Arrays.asList("mail","quiz")));
        assertEquals("solo",TodayPlan.restoreOption("solo",Arrays.asList("team","solo")));
        assertEquals("team",TodayPlan.restoreOption("obsolete",Arrays.asList("team","solo")));
        assertNull(TodayPlan.restoreOption("anything",List.of()));
    }

    @Test public void dailyRemainderReportsInvalidInputInsteadOfKeepingOldValue() {
        assertEquals("饭团 3，特制兵粮丸 0，包子 0，忍币 0",TodayPlan.remainingText(
            Map.of("rice","5","patrol_rations","0","buns","0","coins","0"),Map.of("rice",2,"patrol_rations",0,"buns",0,"coins",0)));
        assertEquals("每日上限输入无效",TodayPlan.remainingText(Map.of("rice","bad"),Map.of("rice",2)));
    }
}
