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
        assertEquals(3600,TodayPlan.minutesToSeconds(60));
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
    @Test public void dailyWeeklyPresetCollectsTimersBeforeRestartAndRewardsLast() {
        List<TodayPlan.CatalogTask> catalog=new java.util.ArrayList<>();
        for (String id:List.of("battle_pass","patrol","weekly_prepare","arena","house_training","house",
                "patrol_rewards","launch","mail","rewards","close","future"))
            catalog.add(new TodayPlan.CatalogTask(id,true,true,true));
        catalog.add(new TodayPlan.CatalogTask("weekly_abyss",false,false,true));
        assertEquals(List.of("launch","house","patrol_rewards","house_training","patrol","weekly_prepare",
                "arena","mail","battle_pass"),TodayPlan.dailyWeeklyPreset(catalog));
        assertEquals("推进周常挑战",TodayPlan.dailyWeeklyOptions("arena").get("任务目标"));
        assertEquals("7",TodayPlan.dailyWeeklyOptions("weekly_summon").get("最多完成局数"));
        assertEquals("3",TodayPlan.dailyWeeklyOptions("weekly_summon_ssplus").get("最多完成局数"));
        assertEquals("加入公开队伍（实验）",TodayPlan.dailyWeeklyOptions("bounty").get("执行方式"));
        assertTrue(TodayPlan.dailyWeeklyOptions("summon").isEmpty());
        assertEquals(Map.of("rice",0,"patrol_rations",0,"buns",0,"coins",0),TodayPlan.parseLimits(Map.of()));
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

    @Test public void freePresetAndNewPlanCollectAfterProgressButPreserveSavedOrder() {
        List<TodayPlan.CatalogTask> catalog=Arrays.asList(
            new TodayPlan.CatalogTask("rank",true,false,false),
            new TodayPlan.CatalogTask("quiz",true,false,false),
            new TodayPlan.CatalogTask("battle_pass",true,false,false),
            new TodayPlan.CatalogTask("rice",true,false,false),
            new TodayPlan.CatalogTask("mail",true,false,false));
        assertEquals(List.of("quiz","rice","rank","battle_pass","mail"),TodayPlan.freePreset(catalog));
        assertEquals(List.of("quiz","rank","mail"),TodayPlan.restoreOrder("",List.of("rank","quiz","mail")));
        assertEquals(List.of("rank","quiz","mail"),TodayPlan.restoreOrder("rank,quiz,mail",List.of("rank","quiz","mail")));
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

    @Test public void loweredDailyCapsShowZeroWithoutChangingReservationsOrLimits() {
        Map<String,Integer> reserved=new LinkedHashMap<>(Map.of("rice",10,"patrol_rations",4,"buns",2,"coins",3000));
        Map<String,Integer> originalReserved=new LinkedHashMap<>(reserved);
        Map<String,String> limits=new LinkedHashMap<>(Map.of("rice","0","patrol_rations","0","buns","0","coins","0"));
        Map<String,String> originalLimits=new LinkedHashMap<>(limits);
        String zero="饭团 0，特制兵粮丸 0，包子 0，忍币 0";
        assertEquals(zero,TodayPlan.remainingText(limits,reserved));
        assertEquals(originalLimits,limits);
        assertEquals(zero,TodayPlan.remainingText(Map.of("rice","5","patrol_rations","2","buns","1","coins","2000"),reserved));
        assertEquals(zero,TodayPlan.remainingText(Map.of("rice","10","patrol_rations","4","buns","2","coins","3000"),reserved));
        assertEquals("饭团 3，特制兵粮丸 2，包子 0，忍币 0",TodayPlan.remainingText(
            Map.of("rice","13","patrol_rations","6","buns","2","coins","3000"),reserved));
        assertEquals(originalReserved,reserved);
    }

    @Test public void expandedModesPreserveExplicitPreferencesAndIndependentSummonOrder() {
        for (String id:List.of("arena","shop","3v3","narrow","weekly_summon","weekly_summon_ssplus","weekly_prepare","weekly_abyss")) {
            boolean budgeted=id.equals("arena") || id.equals("shop");
            assertFalse(TodayPlan.restoreSelection(id,true,budgeted,true,false,false));
            assertTrue(TodayPlan.restoreSelection(id,true,budgeted,true,true,true));
            assertFalse(TodayPlan.restoreSelection(id,true,budgeted,true,true,false));
            assertTrue(TodayPlan.freePreset(List.of(new TodayPlan.CatalogTask(id,true,budgeted,true))).isEmpty());
        }
        assertEquals(List.of("weekly_summon","mail","weekly_summon_ssplus"),TodayPlan.restoreOrder(
            "weekly_summon,mail",List.of("mail","weekly_summon","weekly_summon_ssplus")));
        assertEquals("公开队伍试运行",TodayPlan.restoreOption("公开队伍试运行",List.of("只检查次数","公开队伍试运行","加入公开队伍（实验）")));
        assertEquals("只检查入口",TodayPlan.restoreOption("removed",List.of("只检查入口","加入公开队伍（实验）")));
        assertEquals("新手",TodayPlan.restoreOption("",List.of("新手","困难四图")));
    }
}
