"""Phase 2 regression tests: build --check, policy_fixed, cross-account/S29+ generalization, telemetry."""
from __future__ import annotations

import hashlib
import json
import shutil
import sys
from pathlib import Path
from types import SimpleNamespace

import cv2
import numpy as np
import pytest

from ninja_daily import api, arena_daily, daily_objectives, policy, policy_fixed
from ninja_daily.bridge_controller import BridgeSession
from ninja_daily.budget import BudgetLedger
from ninja_daily.resource_actions import ResourceFlow
from ninja_daily.visual_flow import FlowStopped, GuardedVisualFlow

ROOT = Path(__file__).resolve().parents[1]
SCRIPTS = str(ROOT / "scripts")
if SCRIPTS not in sys.path:
    sys.path.insert(0, SCRIPTS)


# ---------------------------------------------------------------------------
# 1. Build anti-drift (--check), Gradle dual-ABI 7-lib gate, policy_fixed
# ---------------------------------------------------------------------------

def test_policy_fixed_shared_module_breaks_ast_coupling():
    assert policy.FIXED is policy_fixed.FIXED
    assert policy.DENIED is policy_fixed.DENIED
    src = (ROOT / "scripts/gameplay_graphs.py").read_text("utf-8")
    assert "ast.parse" not in src
    assert "policy_fixed.py" in src


def test_gradle_verify_offline_inputs_asserts_exact_dual_abi_and_seven_libraries():
    import prepare_android_native

    gradle = (ROOT / "app/build.gradle").read_text("utf-8")
    for abi in prepare_android_native.RELEASES:
        assert abi in gradle
    for lib in prepare_android_native.LIBRARIES:
        assert lib in gradle
    assert "expectedAbis" in gradle and "expectedLibs" in gradle and "actualLibs != expectedLibs" in gradle


def test_prepare_vendor_check_passes_cleanly_and_catches_drift_readonly(tmp_path):
    import prepare_vendor

    vendor_real = ROOT / "vendor/mr3a"
    assert prepare_vendor.check_vendor(vendor_real, check_staging=False) == []

    # Copy vendor/mr3a into tmp_path and inject dangling all_of + dangling next edge + standalone drift.
    fake_vendor = tmp_path / "mr3a"
    shutil.copytree(vendor_real, fake_vendor)
    p1 = fake_vendor / "resource/pipeline/决斗每日目标.json"
    data = json.loads(p1.read_text("utf-8"))
    data["玩法_phase2_bad_ref"] = {
        "recognition": {"type": "And", "param": {"all_of": ["不存在的节点_xyz"]}},
        "action": {"type": "DoNothing"},
        "next": ["[JumpBack]不存在的跳转目标"],
        "on_error": ["不存在的错误目标"],
    }
    p1.write_text(json.dumps(data, ensure_ascii=False, indent=2) + "\n", encoding="utf-8", newline="\n")
    before_bytes = p1.read_bytes()

    issues = prepare_vendor.check_vendor(fake_vendor, check_staging=False)
    assert any("hash mismatch" in e for e in issues)
    assert any("differs from standalone generator" in e for e in issues)
    assert any("dangling all_of reference" in e and "不存在的节点_xyz" in e for e in issues)
    assert any("dangling next edge" in e and "不存在的跳转目标" in e for e in issues)
    assert any("dangling on_error edge" in e and "不存在的错误目标" in e for e in issues)
    # Read-only guarantee: file untouched.
    assert p1.read_bytes() == before_bytes


# ---------------------------------------------------------------------------
# 2. Cross-account Village (stage N, stage consistency, 1..4 runestone layouts)
# ---------------------------------------------------------------------------

def _ocr_hit(text: str, box=(500, 600, 120, 40)):
    return SimpleNamespace(hit=True, box=box, filtered_results=[SimpleNamespace(text=text)])


def _miss():
    return SimpleNamespace(hit=False, box=None, filtered_results=[])


def test_village_cross_account_stage35_sweep_and_reward_verification():
    frames = [
        {"stage": "第35关", "sweep": True},  # initial capture in run()
        {"stage": "第35关", "sweep": True},  # attempt() fresh capture
        {"stage": "第35关", "reward": True, "items": [("风纹石", "x2"), ("水纹石", "x1")]},  # receipt frame 1
        {"stage": "第35关", "reward": True, "items": [("风纹石", "x2"), ("水纹石", "x1")]},  # receipt frame 2
        {"stage": "第35关", "reward": True, "items": [("风纹石", "x2"), ("水纹石", "x1")]},  # dismiss capture
        {"home": True},
    ]
    idx = [0]
    clicks = []

    class FakeSession:
        def ready(self, gesture=False):
            pass

        def capture(self):
            cur = frames[min(idx[0], len(frames) - 1)]
            idx[0] += 1
            return cur

        def click(self, x, y):
            clicks.append((x, y))
            return True

        def block_gestures(self, reason):
            raise AssertionError(f"unexpected block_gestures: {reason}")

    def recognize(name, image):
        if name == "玩法_pve_navigation_guard":
            return _miss()
        if name == "预算_village_four_outer_present":
            return _miss()
        if name == "预算_home" and image.get("home"):
            return _ocr_hit("主页")
        if name == "预算_village_sweep" and image.get("sweep"):
            return _ocr_hit("扫荡", box=(827, 630, 87, 44))
        if name == "预算_village_stage_any" and "stage" in image:
            return _ocr_hit(image["stage"])
        if image.get("reward"):
            if name == "预算_village_reward_generic_frame":
                return _ocr_hit("确定", box=(546, 617, 194, 51))
            items = image["items"]
            k = len(items)
            for s, (stone, cnt) in enumerate(items):
                if name == f"预算_village_any_{k}_name_{s}":
                    return _ocr_hit(stone)
                if name == f"预算_village_any_{k}_count_{s}":
                    return _ocr_hit(cnt)
        return _miss()

    ledger = BudgetLedger({"rice": 5})
    flow = ResourceFlow(FakeSession(), ledger, recognize, pause=lambda: None)
    result = flow.run("village")
    assert result["state"] == "completed"
    assert flow.village_stage == "第35关"
    assert flow.last_village_reward == {
        "stage": "第35关",
        "items": [{"name": "风纹石", "count": 2}, {"name": "水纹石", "count": 1}],
        "total_stones": 3,
    }
    assert any(ev.get("stage") == "第35关" for ev in result["evidence"])
    assert any(ev.get("reward_detail", {}).get("total_stones") == 3 for ev in result["evidence"])
    assert len(clicks) == 2  # sweep + confirm


def test_village_stage_mismatch_and_stage50_strictness_fail_closed():
    blocked = []

    class FakeSession:
        def ready(self, gesture=False):
            pass

        def block_gestures(self, reason):
            blocked.append(reason)

    # Case A: pre-sweep stage 35 vs reward dialog stage 36 -> MUST fail closed!
    def reco_mismatch(name, image):
        if name == "预算_village_four_outer_present":
            return _miss()
        if name == "预算_village_reward_generic_frame":
            return _ocr_hit("确定")
        if name == "预算_village_stage_any":
            return _ocr_hit("第36关")
        return _miss()

    flow = ResourceFlow(FakeSession(), BudgetLedger({"rice": 5}), reco_mismatch, pause=lambda: None)
    flow.village_stage = "第35关"
    with pytest.raises(RuntimeError, match="不一致"):
        flow._match("village_receipt", {})
    assert blocked

    # Case B: stage 50 NEVER falls back to generalized receipt (preserves exact sum==4 contract).
    def reco_stage50(name, image):
        if name == "预算_village_four_outer_present":
            return _miss()
        if name == "预算_village_reward_generic_frame":
            return _ocr_hit("确定")
        if name == "预算_village_stage_any":
            return _ocr_hit("第50关")
        if name == "预算_village_any_1_name_0":
            return _ocr_hit("风纹石")
        if name == "预算_village_any_1_count_0":
            return _ocr_hit("x9")
        return _miss()

    flow50 = ResourceFlow(FakeSession(), BudgetLedger({"rice": 5}), reco_stage50, pause=lambda: None)
    assert flow50._match("village_receipt", {}) is None

    # Case C: partial 4-item layout (outer slot 0 hit, slot 3 missing) must NOT fall back to 2-item.
    def reco_partial4(name, image):
        if name == "预算_village_four_outer_present":
            return _miss()
        if name == "预算_village_reward_generic_frame":
            return _ocr_hit("确定")
        if name == "预算_village_stage_any":
            return _ocr_hit("第42关")
        if name in ("预算_village_any_4_name_0", "预算_village_any_2_name_0", "预算_village_any_2_name_1"):
            return _ocr_hit("水纹石")
        if name in ("预算_village_any_4_count_0", "预算_village_any_2_count_0", "预算_village_any_2_count_1"):
            return _ocr_hit("x1")
        return _miss()

    flow42 = ResourceFlow(FakeSession(), BudgetLedger({"rice": 5}), reco_partial4, pause=lambda: None)
    assert flow42._match("village_receipt", {}) is None

    # Case D (Finding #3): exterior 4-item counts visible while names unreadable MUST NOT degrade to 2-item!
    def reco_partial4_counts_only(name, image):
        if name == "预算_village_four_outer_present":
            return _miss()
        if name == "预算_village_reward_generic_frame":
            return _ocr_hit("确定")
        if name == "预算_village_stage_any":
            return _ocr_hit("第42关")
        if name in ("预算_village_any_4_count_0", "预算_village_any_4_count_3"):
            return _ocr_hit("x1")
        if name in ("预算_village_any_2_name_0", "预算_village_any_2_name_1"):
            return _ocr_hit("水纹石")
        if name in ("预算_village_any_2_count_0", "预算_village_any_2_count_1"):
            return _ocr_hit("x1")
        return _miss()

    flow42_c = ResourceFlow(FakeSession(), BudgetLedger({"rice": 5}), reco_partial4_counts_only, pause=lambda: None)
    assert flow42_c._match("village_receipt", {}) is None

    # Case E (Finding #2): pinned stage-50 receipt rejected when stage 35 was locked!
    def reco_pinned50(name, image):
        if name == "预算_village_four_outer_present":
            return _miss()
        if name == "预算_village_receipt":
            return _ocr_hit("确定")
        return _miss()

    flow35_vs_50 = ResourceFlow(FakeSession(), BudgetLedger({"rice": 5}), reco_pinned50, pause=lambda: None)
    flow35_vs_50.village_stage = "第35关"
    with pytest.raises(RuntimeError, match="不一致"):
        flow35_vs_50._match("village_receipt", {})

    # Case F (Finding #1): locked stage 35 with fresh stage OCR miss fails BEFORE reserve/click!
    ledger_fresh = BudgetLedger({"rice": 5})
    taps = []

    class FreshSession:
        def ready(self, gesture=False):
            pass

        def capture(self):
            return {"sweep": True}

        def click(self, x, y):
            taps.append((x, y))
            return True

        def block_gestures(self, reason):
            pass

    def reco_no_stage(name, image):
        if name == "预算_village_sweep":
            return _ocr_hit("扫荡")
        return _miss()

    flow_miss = ResourceFlow(FreshSession(), ledger_fresh, reco_no_stage, pause=lambda: None)
    flow_miss.village_stage = "第35关"
    with pytest.raises(RuntimeError, match="未能确认当前关卡"):
        flow_miss.attempt("village", "village_sweep")
    assert taps == [] and ledger_fresh.snapshot()["reserved"]["rice"] == 0

    # Case G (Finding #3): consecutive reward readings x1 then x9 MUST NOT clear pending!
    seq_frames = [{"cnt": "x1"}, {"cnt": "x9"}] * 6
    seq_idx = [0]

    class SeqSession:
        def ready(self, gesture=False):
            pass

        def capture(self):
            v = seq_frames[min(seq_idx[0], len(seq_frames) - 1)]
            seq_idx[0] += 1
            return v

        def block_gestures(self, reason):
            pass

    def reco_flapping(name, image):
        if name in ("玩法_pve_navigation_guard", "预算_village_four_outer_present"):
            return _miss()
        if name == "预算_village_reward_generic_frame":
            return _ocr_hit("确定")
        if name == "预算_village_stage_any":
            return _ocr_hit("第35关")
        if name == "预算_village_any_1_name_0":
            return _ocr_hit("风纹石")
        if name == "预算_village_any_1_count_0":
            return _ocr_hit(image["cnt"])
        return _miss()

    flow_flap = ResourceFlow(SeqSession(), BudgetLedger({"rice": 5}), reco_flapping, pause=lambda: None)
    flow_flap.village_stage = "第35关"
    flow_flap.pending = True
    assert flow_flap._stable("village_receipt") is None


# ---------------------------------------------------------------------------
# 3. Cross-season 3v3 (S29+) & Narrow 0..3 bright/dark chests
# ---------------------------------------------------------------------------

def test_3v3_season_reward_generalizes_to_s29_plus():
    state = {"claimed": False}
    taps = []

    class FakeSession:
        deadline = None

        def ready(self, gesture=False):
            pass

        def capture(self):
            return dict(state)

        def click(self, x, y):
            taps.append((x, y))
            state["claimed"] = True
            return True

        def block_gestures(self, reason):
            raise AssertionError(reason)

    def recognize(name, image):
        node = name.removeprefix("玩法_")
        if node in ("pve_navigation_guard", "3v3_daily_season_reward", "3v3_daily_season_reward_received"):
            return _miss()
        if not image["claimed"]:
            mapping = {
                "3v3_daily_season_reward_any": _ocr_hit("领取", box=(588, 497, 108, 40)),
                "3v3_daily_season_reward_title_any": _ocr_hit("S29 赛季奖励"),
                "3v3_daily_season_reward_rank_any": _ocr_hit("精英奖励"),
                "3v3_daily_season_reward_quantity_any": _ocr_hit("150"),
                "3v3_daily_season_reward_surface": _ocr_hit("surface"),
            }
            return mapping.get(node, _miss())
        if node in ("3v3_lobby", "3v3_daily_lobby"):
            return _ocr_hit("lobby")
        return _miss()

    flow = GuardedVisualFlow(FakeSession(), recognize, now=lambda: 0.0, pause=lambda: None)
    daily_objectives.claim_3v3_season_reward(flow)
    assert len(taps) == 1
    assert len(flow.evidence) == 1
    ev = flow.evidence[0]
    assert ev["season"] == "S29" and ev["tier"] == "精英" and ev["offered_jade"] == 150
    assert ev["acknowledged"] is True and ev["lobby_confirmed"] is True

    # Finding #4: S28 non-beginner offer MUST be rejected by S29+ generic path (both graph regex & parser).
    import duel_daily_graphs
    import re as _re

    ddg = duel_daily_graphs.duel_daily_graphs()["决斗每日目标"]
    pat = ddg["玩法_3v3_daily_season_reward_title_any"]["recognition"]["param"]["expected"][0]
    assert not _re.fullmatch(pat, "S28赛季奖励")
    assert _re.fullmatch(pat, "S29赛季奖励") and _re.fullmatch(pat, "S35赛季奖励")

    # Finding #6: close_frame must require full panel_frame (both narrow rules), not just title + close_x.
    assert ddg["玩法_narrow_daily_close_frame"]["recognition"]["param"]["all_of"] == [
        "玩法_narrow_daily_panel_frame",
        "玩法_narrow_daily_close_x",
    ]

    def reco_s28_elite(name, image):
        node = name.removeprefix("玩法_")
        mapping = {
            "3v3_daily_season_reward_any": _ocr_hit("领取"),
            "3v3_daily_season_reward_title_any": _ocr_hit("S28赛季奖励"),
            "3v3_daily_season_reward_rank_any": _ocr_hit("精英奖励"),
            "3v3_daily_season_reward_quantity_any": _ocr_hit("150"),
            "3v3_daily_season_reward_surface": _ocr_hit("surface"),
        }
        return mapping.get(node, _miss())

    s28_taps = []

    class S28Session:
        deadline = None

        def ready(self, gesture=False):
            pass

        def capture(self):
            return {}

        def click(self, x, y):
            s28_taps.append((x, y))
            return True

    flow_s28 = GuardedVisualFlow(S28Session(), reco_s28_elite, now=lambda: 0.0, pause=lambda: None)
    with pytest.raises(FlowStopped, match="奖励遮罩仍在"):
        daily_objectives.claim_3v3_season_reward(flow_s28)
    assert s28_taps == []


@pytest.mark.parametrize("present_slots", [(), ("left",), ("left", "right")])
def test_narrow_daily_rewards_generalizes_to_zero_one_two_bright_chests(present_slots):
    scene = {"page": "lobby"}

    class FakeSession:
        deadline = None

        def ready(self, gesture=False):
            pass

        def capture(self):
            return dict(scene)

        def click(self, x, y):
            if scene["page"] == "lobby":
                scene["page"] = "panel"
            else:
                scene["page"] = "lobby"
            return True

        def block_gestures(self, reason):
            raise AssertionError(reason)

    def recognize(name, image):
        node = name.removeprefix("玩法_")
        if node in ("pve_navigation_guard", "narrow_daily_detail"):
            return _miss()
        if image["page"] == "lobby":
            if node in ("narrow_daily_lobby", "narrow_daily_open"):
                return _ocr_hit("任务", box=(865, 65, 65, 35))
            return _miss()
        # Panel page with < 3 bright chests (narrow_daily_panel is False, narrow_daily_panel_frame is True)
        if node == "narrow_daily_panel_frame":
            return _ocr_hit("奖励")
        if node == "narrow_daily_close_frame":
            return _ocr_hit("X", box=(965, 57, 94, 94))
        if node == "narrow_daily_rule_1":
            return _ocr_hit("赛季开启时每日5:00刷新一个宝箱，至多可以积累3个")
        if node == "narrow_daily_rule_2":
            return _ocr_hit("宝箱，获得胜利可以解锁一个宝箱奖励。")
        for slot in ("left", "middle", "right"):
            if slot in present_slots:
                if node == f"narrow_daily_{slot}_icon":
                    return _ocr_hit("icon")
                if node == f"narrow_daily_{slot}_quantity":
                    return _ocr_hit("1")
            else:
                if node == f"narrow_daily_{slot}_dark_icon":
                    return _ocr_hit("dark")
        return _miss()

    journal = SimpleNamespace(record_diagnostic=lambda img: {"path": "diagnostics/narrow.png"})
    flow = GuardedVisualFlow(FakeSession(), recognize, journal=journal, now=lambda: 0.0, pause=lambda: None)
    flow.completed = 1
    ev = daily_objectives.read_narrow_rewards(flow, phase="after")
    assert ev["success"] is True and ev["inspection_complete"] is True
    assert ev["visible_slot_count"] == len(present_slots)
    assert [s["presence"] for s in ev["slots"]] == [
        "observed" if slot in present_slots else "absent" for slot in ("left", "middle", "right")
    ]


def test_narrow_daily_rewards_rejects_unclassified_or_conflicting_empty_slot():
    # Finding #5: missed bright icon with visible quantity "1" OR missing dark_icon MUST fail closed.
    for case in ("visible_qty_without_icon", "no_dark_proof"):
        scene = {"page": "lobby"}

        class FakeSession:
            deadline = None

            def ready(self, gesture=False):
                pass

            def capture(self):
                return dict(scene)

            def click(self, x, y):
                scene["page"] = "panel"
                return True

        def recognize(name, image):
            node = name.removeprefix("玩法_")
            if node in ("pve_navigation_guard", "narrow_daily_detail"):
                return _miss()
            if image["page"] == "lobby":
                return _ocr_hit("任务") if node in ("narrow_daily_lobby", "narrow_daily_open") else _miss()
            if node == "narrow_daily_panel_frame":
                return _ocr_hit("奖励")
            if node == "narrow_daily_rule_1":
                return _ocr_hit("赛季开启时每日5:00刷新一个宝箱，至多可以积累3个")
            if node == "narrow_daily_rule_2":
                return _ocr_hit("宝箱，获得胜利可以解锁一个宝箱奖励。")
            if case == "visible_qty_without_icon" and node == "narrow_daily_left_quantity":
                return _ocr_hit("1")
            return _miss()

        journal = SimpleNamespace(record_diagnostic=lambda img: {"path": "diagnostics/narrow.png"})
        flow = GuardedVisualFlow(FakeSession(), recognize, journal=journal, now=lambda: 0.0, pause=lambda: None)
        flow.completed = 0
        with pytest.raises(FlowStopped):
            daily_objectives.read_narrow_rewards(flow, phase="before")


# ---------------------------------------------------------------------------
# 4. Arena arbitrary 3-row permutations & duplicate rejection
# ---------------------------------------------------------------------------

def test_arena_daily_accepts_arbitrary_3_row_permutation_and_rejects_duplicates():
    def run_rows(slot_rows):
        class FakeSession:
            def ready(self, gesture=False):
                pass

            def capture(self):
                return {"rows": slot_rows}

        def recognize(name, image):
            node = name.removeprefix("玩法_")
            if node in ("pve_navigation_friend_overlay", "arena_daily_dialog_guard"):
                return _miss()
            if node == "arena_daily_page":
                return _ocr_hit("page")
            for idx, (title, goal, val, state) in enumerate(image["rows"]):
                prefix = f"arena_daily_slot{idx}_"
                if node == prefix + "title":
                    return _ocr_hit(title)
                if node == prefix + "goal":
                    return _ocr_hit(goal)
                if node == prefix + "value":
                    return _ocr_hit(val)
                if state == "arrow" and node == prefix + "active_arrow":
                    return _ocr_hit("arrow")
                if state == "tier" and node == prefix + "active_tier":
                    return _ocr_hit("tier")
                if state == "claimable" and node == prefix + "claimable_tier":
                    return _ocr_hit("claimable")
                if state == "terminal" and node == prefix + "terminal":
                    return _ocr_hit("已完成")
            return _miss()

        flow = GuardedVisualFlow(FakeSession(), recognize, now=lambda: 0.0, pause=lambda: None)
        flow.capture()
        return arena_daily._rows(flow)

    # Arbitrary permutation NOT in legacy ROW_ORDERS: boss in row 0, coins in row 1, weapon in row 2
    rows = run_rows([
        ("击杀BOSS", "消灭4个BOSS", "4/4", "claimable"),
        ("金币收集", "拾取3000个忍币", "1200/3000", "tier"),
        ("武器大师", "释放16次武器技能", "16/16", "terminal"),
    ])
    assert [(r["id"], r["state"], r["current"], r["target"]) for r in rows] == [
        ("boss", "tier_claimable", 4, 4),
        ("coins", "in_progress", 1200, 3000),
        ("weapon", "terminal", 16, 16),
    ]

    # Duplicate row type across non-standard slots must be rejected!
    with pytest.raises(FlowStopped, match="重复或不完整"):
        run_rows([
            ("击杀BOSS", "消灭2个BOSS", "1/2", "arrow"),
            ("击杀BOSS", "消灭4个BOSS", "1/4", "arrow"),
            ("武器大师", "释放8次武器技能", "4/8", "arrow"),
        ])

    # Finding #7: standard-slot BOSS 4/4 via generic slot2 MUST NOT bypass pinned boss_tier4 proof!
    with pytest.raises(FlowStopped, match="活跃或已完成状态未知"):
        run_rows([
            ("击杀怪物", "消灭100只怪物", "50/100", "arrow"),
            ("忍术达人", "释放4次忍术", "2/4", "arrow"),
            ("击杀BOSS", "消灭4个BOSS", "4/4", "claimable"),
        ])


def test_arena_daily_recovery_load_accepts_permuted_three_row_marker(tmp_path):
    # Finding #8: _load() must reload pending markers written for arbitrary 3-row orders.
    day = "2026-10-15"
    run_id = "a" * 32
    journal = SimpleNamespace(
        root=tmp_path,
        current_day=lambda: day,
        record_diagnostic=lambda img: None,
        record_receipt=lambda t, i, l: None,
        data={
            "active_run": {"run_id": run_id, "day": day, "state": "running", "request": {"tasks": ["arena"]}},
            "receipts": [],
        },
    )
    flow = SimpleNamespace(journal=journal)
    marker = {
        "version": 1,
        "source": "arena_daily",
        "source_run": run_id,
        "day": day,
        "status": "attempted",
        "receipt": None,
        "before": {
            "day": day,
            "run_id": run_id,
            "objectives": [
                {"id": "boss", "title": "击杀BOSS", "goal": "消灭4个BOSS", "current": 4, "target": 4, "state": "tier_claimable"},
                {"id": "coins", "title": "金币收集", "goal": "拾取3000个忍币", "current": 1200, "target": 3000, "state": "in_progress"},
                {"id": "weapon", "title": "武器大师", "goal": "释放16次武器技能", "current": 16, "target": 16, "state": "terminal"},
            ],
            "claimable_ids": ["boss"],
        },
    }
    (tmp_path / arena_daily.PENDING_FILE).write_text(json.dumps(marker, ensure_ascii=False), "utf-8")
    loaded = arena_daily._load(flow)
    assert loaded is not None and [r["id"] for r in loaded["before"]["objectives"]] == ["boss", "coins", "weapon"]


# ---------------------------------------------------------------------------
# 5. End-to-end frame_id & Engine init timing telemetry
# ---------------------------------------------------------------------------

def test_bridge_session_and_api_record_end_to_end_frame_id_and_init_telemetry(monkeypatch):
    # Encode a valid 1280x720 BMP frame in memory.
    img = np.zeros((720, 1280, 3), dtype=np.uint8)
    ok, buf = cv2.imencode(".bmp", img)
    assert ok
    payload = buf.tobytes()

    class InstrumentedBridge:
        def __init__(self):
            self.seq = 0
            self.released = 0

        def isReady(self):
            return True

        def isGameForeground(self):
            return True

        def isStopped(self):
            return False

        def capture(self):
            self.seq += 1
            return payload

        def releaseCapture(self):
            self.released += 1

        def lastFrameId(self):
            return 100 + self.seq

        def lastCallbackMs(self):
            return 42

        def lastEncodeMs(self):
            return 18

        def lastCaptureTotalMs(self):
            return 65

    bridge = InstrumentedBridge()
    session = BridgeSession(bridge)
    frame1 = session.capture()
    frame2 = session.capture()
    assert frame1 is not None and frame2 is not None
    assert bridge.released == 2
    assert session.capture_metrics["frame_id"] == 2
    assert session.capture_metrics["java_frame_id"] == 102
    assert session.capture_metrics["java_callback_ms"] == 42
    assert session.capture_metrics["java_encode_ms"] == 18
    assert "resize_ms" in session.capture_metrics

    snap = session.telemetry_snapshot()
    assert snap["count"] == 2
    assert snap["max_java_callback_ms"] == 42.0
    assert snap["max_java_encode_ms"] == 18.0
    assert [f["frame_id"] for f in snap["recent_frames"]] == [1, 2]

    # Verify api.run() aggregates engine_init + capture telemetry into the final report JSON.
    class FakeEngine:
        def __init__(self, *args, **kwargs):
            self.init_metrics = {"native_ms": 10.0, "callbacks_ms": 5.0, "bundle_ms": 120.0, "bind_ms": 15.0, "total_ms": 150.0}
            self.session = session

        def execute(self, item):
            return {"id": item["id"], "name": item["name"], "state": "completed", "reason": "ok", "evidence": []}

        def close(self):
            pass

        def needs_quarantine(self):
            return False

    from ninja_daily import runtime

    monkeypatch.setattr(runtime, "Engine", FakeEngine)

    class RunBridge(InstrumentedBridge):
        def onStatus(self, payload_json):
            pass

    report = json.loads(
        api.run(
            str(ROOT / "vendor/mr3a"),
            "unused",
            RunBridge(),
            json.dumps({"tasks": ["mail"], "budgets": {}}),
        )
    )
    assert report["state"] == "finished"
    tel = report["telemetry"]
    assert tel["engine_init_count"] == 1
    assert tel["engine_init_total_ms"] == 150.0
    assert tel["capture_count"] == 2
    assert tel["capture_max_java_callback_ms"] == 42.0
    assert len(tel["recent_frames"]) == 2
