"""Phase 3 regression tests: RecognizerScope, UnifiedShopFlow, RecoveryRegistry, catalog map, sub-states."""
from __future__ import annotations

import json
from pathlib import Path
from types import SimpleNamespace

import pytest

from ninja_daily import catalog, evidence, invite_settings, recovery_registry, shop, shop_wind
from ninja_daily.budget import BudgetLedger
from ninja_daily.journal import Journal
from ninja_daily.visual_flow import FlowStopped, GuardedVisualFlow, RecognizerScope, StalePreAction

ROOT = Path(__file__).resolve().parents[1]


# ---------------------------------------------------------------------------
# 1. RecognizerScope stack safety, cache invalidation, and clean restoration
# ---------------------------------------------------------------------------

def test_recognizer_scope_nested_lifo_and_exception_cleanup():
    calls = []

    class DummySession:
        def ready(self, gesture=False):
            pass

        def capture(self):
            return {"img": 1}

    base_reco = lambda name, img: (calls.append(("base", name)), SimpleNamespace(hit=True, box=(0, 0, 10, 10)))[1]
    flow = GuardedVisualFlow(DummySession(), base_reco, now=lambda: 0.0, pause=lambda: None)
    flow.capture()
    flow.cache["keep"] = [1, 2, 3, 4]
    flow.cache["drop_me"] = [5, 6, 7, 8]
    flow.details["drop_me"] = SimpleNamespace(hit=True)

    assert "capture" not in flow.__dict__
    assert "act" not in flow.__dict__

    outer_reco = lambda name, img: (calls.append(("outer", name)), SimpleNamespace(hit=True, box=(0, 0, 10, 10)))[1]
    inner_reco = lambda name, img: (calls.append(("inner", name)), SimpleNamespace(hit=True, box=(0, 0, 10, 10)))[1]
    custom_act = lambda *a, **kw: "custom_act"

    with pytest.raises(RuntimeError, match="inner-boom"):
        with flow.scoped(recognize=outer_reco, act=custom_act, clear_cache=False, invalidate_keys=("drop_me",)):
            assert "drop_me" not in flow.cache and "keep" in flow.cache
            assert flow.act("x") == "custom_act"
            flow.box("a")
            with RecognizerScope(flow, recognize=inner_reco, clear_cache=True, consume_frame=True):
                assert flow.frame_consumed is True
                assert flow.cache == {}
                flow.box("b")
                raise RuntimeError("inner-boom")

    # Outer and inner scopes restored cleanly; class methods are not leaked into __dict__.
    assert flow.recognize is base_reco
    assert "capture" not in flow.__dict__
    assert "act" not in flow.__dict__
    assert flow.frame_consumed is True
    assert calls == [("outer", "玩法_a"), ("inner", "玩法_b")]


# ---------------------------------------------------------------------------
# 2. UnifiedShopFlow: shared ShopFlow / WindHammerShopFlow & StalePreAction retry
# ---------------------------------------------------------------------------

def test_shop_flow_unified_hierarchy_and_stale_preaction_retry():
    assert issubclass(shop.ShopFlow, shop.UnifiedShopFlow)
    assert issubclass(shop_wind.WindHammerShopFlow, shop.UnifiedShopFlow)
    assert set(shop.SHOP_SPECS) == {"shop_d_book", "shop_wind_hammer", "shop_thunder_hammer"}

    # Verify ShopFlow retries StalePreAction cleanly before reservation and succeeds on fresh retry.
    clock = [0.0]
    clicks = []
    stage = ["enter"]
    stale_once = [True]

    class FakeSession:
        def ready(self, gesture=False):
            pass

        def capture(self):
            return {"stage": stage[0]}

        def click(self, x, y):
            clicks.append((stage[0], x, y))
            transitions = {
                "enter": "shop",
                "shop": "mystery",
                "mystery": "dialog",
                "dialog": "reward",
                "reward": "soldout",
                "soldout": "home",
            }
            stage[0] = transitions[stage[0]]
            return True

        def block_gestures(self, reason):
            raise AssertionError(reason)

    def _hit(text="", box=(100, 100, 40, 40)):
        return SimpleNamespace(hit=True, box=box, filtered_results=[SimpleNamespace(text=text)] if text else [])

    def _miss():
        return SimpleNamespace(hit=False, box=None, filtered_results=[])

    def recognize(name, image):
        node = name.removeprefix("玩法_")
        cur = image["stage"]
        if node == "pve_navigation_guard":
            return _miss()
        if cur == "enter" and node == "shop_enter":
            # Age frame past 1.7s on first act attempt to trigger StalePreAction before click.
            if stale_once[0] and len(clicks) == 0 and flow.flow.frame_epoch == 2:
                stale_once[0] = False
                clock[0] += 2.0
            return _hit("商店")
        if cur == "shop" and node in ("shop_page", "shop_mystery_tab"):
            return _hit("神秘商店")
        if cur == "mystery" and node in ("shop_mystery_page", "shop_card_2", "shop_open_2"):
            return _hit("D级悬赏奖册")
        if cur == "mystery" and node == "shop_price_2":
            return _hit("2700")
        if cur == "dialog" and node in ("shop_d_dialog", "shop_purchase"):
            return _hit("购买")
        if cur == "dialog" and node == "shop_dialog_price":
            return _hit("2700")
        if cur == "reward" and node in ("shop_reward", "shop_reward_close"):
            return _hit("确定")
        if cur == "soldout" and node in ("shop_mystery_page", "shop_soldout_2", "shop_back"):
            return _hit("已售罄")
        if cur == "home" and node == "shop_home":
            return _hit("主页")
        return _miss()

    from ninja_daily.budget import resolve_resource_plan

    ledger = BudgetLedger({"coins": 3000}, plan=resolve_resource_plan({"shop": {"购买方式": "D级悬赏奖册 ×1（3000忍币）"}}))
    journal = SimpleNamespace(record_receipt=lambda t, img, lbl: {"path": "receipts/shop-1.png"})
    flow = shop.ShopFlow(FakeSession(), recognize, ledger=ledger, journal=journal, pause=lambda: None)
    flow.flow.now = lambda: clock[0]

    res = flow.run()
    assert res["state"] == "completed"
    assert any(ev.get("kind") == "shop_stale_preaction" for ev in res["evidence"])
    assert ledger.snapshot()["reserved"]["coins"] == 3000
    assert flow.pending is False


# ---------------------------------------------------------------------------
# 3. RecoveryRegistry decoupling InvitationUI from 9 domain modules
# ---------------------------------------------------------------------------

def test_recovery_registry_ordering_duplicate_rejection_and_invitation_ui_decoupling():
    # Confirm invite_settings.py no longer directly imports the 9 domain recovery modules.
    src = (ROOT / "app/src/main/python/ninja_daily/invite_settings.py").read_text("utf-8")
    for module_name in (
        "arena_daily",
        "arena_rank",
        "arena_result_recovery",
        "three_v_three_result_recovery",
        "three_v_three_daily_rewards",
        "quiz_weekly",
        "resource_actions",
        "pve_modes",
        "daily_objectives",
    ):
        assert module_name not in src

    order = []
    reg = recovery_registry.RecoveryRegistry()
    reg.register(recovery_registry.RecoveryProvider("second", 20, lambda f, ctx: (order.append("second"), True)[1]))
    reg.register(recovery_registry.RecoveryProvider("first", 10, lambda f, ctx: (order.append("first"), True)[1]))
    with pytest.raises(ValueError, match="Duplicate"):
        reg.register(recovery_registry.RecoveryProvider("first", 30, lambda f, ctx: False))

    default_names = [p.name for p in recovery_registry.default_recovery_registry().providers()]
    assert default_names.index("arena_daily_pending") < default_names.index("arena_result_chest")
    assert default_names.index("arena_result_chest") < default_names.index("arena_final_score")

    # Inject custom registry into InvitationUI and verify enter() executes providers in priority order.
    hits = {"home": True, "dnd_open": True, "dnd_page": False}

    class FakeFlow:
        def __init__(self):
            self.details = {}

        def capture(self):
            pass

        def hit(self, name):
            return hits.get(name, False)

        def _preproof(self, fn):
            return fn()

        def act(self, name, *args, **kwargs):
            hits["dnd_page"] = True
            return True

        def _arena_menu_call(self, fn):
            return fn()

        def wait(self, names, **kwargs):
            return "dnd_page"

    ui = invite_settings.InvitationUI(FakeFlow(), recovery_registry=reg)
    ui.enter()
    assert order == ["first", "second"]
    assert ui.opened is True


# ---------------------------------------------------------------------------
# 4. Catalog explicit upstream entry mapping & Evidence generalized projection / sub-states
# ---------------------------------------------------------------------------

def test_catalog_uses_explicit_upstream_entry_map_independent_of_task_order(tmp_path):
    original_data = json.loads((ROOT / "vendor/mr3a/daily.json").read_text("utf-8"))
    reversed_data = dict(original_data, task=list(reversed(original_data["task"])))
    (tmp_path / "daily.json").write_text(json.dumps(reversed_data, ensure_ascii=False), "utf-8")

    expected_catalog = catalog.load_catalog(ROOT / "vendor/mr3a")
    reordered_catalog = catalog.load_catalog(tmp_path)
    assert reordered_catalog == expected_catalog

    # Missing expected entry must fail closed instead of silently mis-pairing tasks.
    missing_data = dict(original_data, task=[t for t in original_data["task"] if t["entry"] != "领取饭团entry"])
    (tmp_path / "daily.json").write_text(json.dumps(missing_data, ensure_ascii=False), "utf-8")
    with pytest.raises(ValueError, match="缺少预期入口"):
        catalog.load_catalog(tmp_path)


def test_evidence_generalizes_arena_all_terminal_and_classifies_unverified_substates(tmp_path):
    run_id = "a" * 32
    sha = "b" * 64

    def make_arena_result(row_ids):
        return {
            "id": "arena",
            "name": "竞技场",
            "state": "completed",
            "reason": "all done",
            "evidence": [
                {
                    "kind": "arena_objective_scope",
                    "success": True,
                    "all_terminal": True,
                    "returned_home": True,
                    "rank_checked": True,
                    "observations": [
                        {
                            "check": {
                                "kind": "objective_check",
                                "success": True,
                                "all_terminal": True,
                                "claimable_ids": [],
                                "run_id": run_id,
                                "objectives": [{"id": rid, "state": "terminal"} for rid in row_ids],
                                "diagnostics": [
                                    {"run_id": run_id, "path": f"diagnostics/{run_id}-{'1' * 32}.png", "sha256": sha},
                                    {"run_id": run_id, "path": f"diagnostics/{run_id}-{'2' * 32}.png", "sha256": sha},
                                ],
                            }
                        }
                    ],
                }
            ],
        }

    # All 8 valid row0/row1/row2 cross-account combinations (beyond old 4-tuple) project cleanly as completed!
    assert evidence.daily_result(make_arena_result(["ninjutsu", "weapon", "boss"]))["state"] == "completed"
    assert evidence.daily_result(make_arena_result(["coins", "score", "monsters"]))["state"] == "completed"
    # Reversed or duplicate row IDs downgrade cleanly to checked_unverified!
    downgraded = evidence.daily_result(make_arena_result(["boss", "score", "coins"]))
    assert downgraded["state"] == "checked_unverified"
    assert evidence.classify_unverified_substate(downgraded) == "partial_runs_completed"

    # All 5 sub-states distinguish clearly.
    assert evidence.classify_unverified_substate({"state": "completed"}) is None
    assert (
        evidence.classify_unverified_substate(
            {"state": "checked_unverified", "reason": "失败", "continuation_blocked": True}
        )
        == "action_uncertain_blocked"
    )
    assert (
        evidence.classify_unverified_substate(
            {"state": "checked_unverified", "reason": "已收尾奖励", "evidence": [{"kind": "reward_recovery"}]}
        )
        == "reward_recovered_no_new_spend"
    )
    assert (
        evidence.classify_unverified_substate(
            {"state": "checked_unverified", "reason": "D级悬赏奖册今日已售罄"}
        )
        == "already_exhausted_or_soldout"
    )
    assert (
        evidence.classify_unverified_substate({"state": "checked_unverified", "reason": "已检查流程，但没有充分领奖证据。"})
        == "no_reward_evidence"
    )

    # Journal.dashboard() surfaces sub_state on checked_unverified rows without altering disk schema.
    j = Journal(tmp_path)
    req = {"tasks": ["mail"], "options": {}, "budgets": {"coins": 0, "rice": 0, "buns": 0, "patrol_rations": 0}}
    run = j.start_run(req)
    j.finish_run(
        run["run_id"],
        [{"id": "mail", "name": "领取邮件", "state": "checked_unverified", "reason": "已检查流程，但没有充分领奖证据。", "evidence": []}],
        state="finished",
    )
    dash = j.dashboard(catalog.load_catalog(ROOT / "vendor/mr3a"))
    mail_row = next(row for row in dash["tasks"] if row["id"] == "mail")
    assert mail_row["state"] == "checked_unverified"
    assert mail_row["sub_state"] == "no_reward_evidence"
