"""End-to-end shop continuation_blocked contract across ShopFlow, WindHammerShopFlow, Engine, api.run, and retry."""
import json
from pathlib import Path
from types import SimpleNamespace
import pytest

from ninja_daily import api, runtime
from ninja_daily.bridge_controller import BridgeSession
from ninja_daily.journal import Journal
from ninja_daily.retry import retry_request
from ninja_daily.shop import ShopFlow
from ninja_daily.shop_wind import WindHammerShopFlow
from test_shop_flow import Session, frames, hit


ROOT = str(Path(__file__).resolve().parents[1] / "vendor/mr3a")


def _run_plan_with_shop_result(monkeypatch, tmp_path, *, shop_options, coin_budget, shop_runner):
    executed = []

    class FakeBridge:
        def isReady(self): return True
        def isGameForeground(self): return True
        def isStopped(self): return False
        def onStatus(self, value): pass

    class FakeJob:
        done = True
        succeeded = True
        def get(self): return None

    RealEngine = runtime.Engine

    def make_engine(root, library_dir, bridge, stop_event, viewport=None, notify=None,
                    log_dir=None, ledger=None, deadline=None, day=None, day_provider=None, journal=None):
        e = RealEngine.__new__(RealEngine)
        e.root = Path(root)
        e.journal = journal
        e.deadline = deadline
        e.session = BridgeSession(bridge, stop_event=stop_event)
        e.sink = None
        e.sink_id = None
        e._active_job = None
        e._native_job_undrained = False
        e.execute = e._execute

        def post_task(entry, overrides):
            executed.append(entry)
            if "shop" in entry or "商店" in entry:
                e.session.resource_result = shop_runner(ledger, journal)
            return FakeJob()

        e.tasker = SimpleNamespace(post_task=post_task, post_stop=lambda: None)
        return e

    monkeypatch.setattr(runtime, "Engine", make_engine)
    monkeypatch.setattr(api, "_quarantined", [])
    req = {
        "tasks": ["shop", "mail"],
        "budgets": {"coins": coin_budget},
        "daily_budgets": {"coins": coin_budget},
        "options": shop_options,
    }
    report = json.loads(api.run(ROOT, "unused", FakeBridge(), json.dumps(req), str(tmp_path)))
    return req, report, executed


def test_d_book_missing_reward_receipt_blocks_next_task_and_keeps_reservation(monkeypatch, tmp_path):
    shop_options = {"shop": {"购买方式": "D级悬赏奖册 ×1（3000忍币）", "最多购买件数": "1"}}
    observed = {}

    def run_shop(ledger, journal):
        session = Session(frames(post=None))
        from test_shop_flow import recognize
        flow = ShopFlow(session, recognize, ledger=ledger, journal=journal, pause=lambda: None)
        res = flow.run()
        observed["res"] = dict(res)
        return res

    req, report, executed = _run_plan_with_shop_result(
        monkeypatch, tmp_path, shop_options=shop_options, coin_budget=3000, shop_runner=run_shop
    )
    assert observed["res"]["state"] == "checked_unverified"
    assert observed["res"].get("continuation_blocked") is True
    assert report["state"] == "failed"
    assert len(executed) == 1  # mail must NOT execute while shop modal/result is unverified!
    assert report["results"][0]["id"] == "shop" and report["results"][0]["state"] == "failed"
    assert "continuation_blocked" not in report["results"][0]
    assert report["results"][1]["id"] == "mail" and report["results"][1]["unstarted"] is True
    assert report["budget"]["reserved"]["coins"] == 3000
    assert report["daily_budget"]["reserved"]["coins"] == 3000
    # Reserved shop must NOT be retried, while unstarted mail IS retryable.
    retry = retry_request(req, report)
    assert retry is not None and retry["tasks"] == ["mail"]


def test_d_book_clean_soldout_at_home_allows_next_task(monkeypatch, tmp_path):
    shop_options = {"shop": {"购买方式": "D级悬赏奖册 ×1（3000忍币）", "最多购买件数": "1"}}
    observed = {}

    def run_shop(ledger, journal):
        pictures = [
            {"shop_home", "shop_enter"},
            {"shop_page", "shop_mystery_tab"},
            {"shop_mystery_page", "shop_soldout_2", "shop_back"},
            {"shop_home"},
        ]
        session = Session(pictures)
        from test_shop_flow import recognize
        flow = ShopFlow(session, recognize, ledger=ledger, journal=journal, pause=lambda: None)
        res = flow.run()
        observed["res"] = dict(res)
        return res

    req, report, executed = _run_plan_with_shop_result(
        monkeypatch, tmp_path, shop_options=shop_options, coin_budget=3000, shop_runner=run_shop
    )
    assert observed["res"]["state"] == "checked_unverified"
    assert observed["res"].get("continuation_blocked") is not True
    assert report["state"] == "finished"
    assert len(executed) == 2  # mail ran cleanly after verified return to HOME!
    assert report["results"][0]["id"] == "shop" and report["results"][0]["state"] == "checked_unverified"
    assert report["budget"]["reserved"]["coins"] == 0


def test_wind_hammer_mid_dialog_stopped_blocks_next_task_and_keeps_reservation(monkeypatch, tmp_path):
    shop_options = {"shop": {"购买方式": "风锤 ×3（6000忍币）", "最多购买件数": "1"}}
    observed = {}

    def run_shop(ledger, journal):
        pictures = [
            {"shop_enter"},
            {"shop_page", "shop_mystery_tab"},
            {"shop_mystery_page", "shop_wind_card_5", "shop_wind_open_5"},
            {"shop_wind_dialog", "shop_wind_purchase"},
            {"unknown"},  # missing reward after purchase!
        ]
        session = Session(pictures)
        def reco(name, image):
            node = name.removeprefix("玩法_")
            return hit(node) if node in image else SimpleNamespace(hit=False, box=None)
        flow = WindHammerShopFlow(session, reco, ledger=ledger, journal=journal, pause=lambda: None)
        res = flow.run()
        observed["res"] = dict(res)
        return res

    req, report, executed = _run_plan_with_shop_result(
        monkeypatch, tmp_path, shop_options=shop_options, coin_budget=6000, shop_runner=run_shop
    )
    assert observed["res"]["state"] == "checked_unverified"
    assert observed["res"].get("continuation_blocked") is True
    assert report["state"] == "failed"
    assert len(executed) == 1
    assert report["results"][0]["id"] == "shop" and report["results"][0]["state"] == "failed"
    assert report["results"][1]["id"] == "mail" and report["results"][1]["unstarted"] is True
    assert report["budget"]["reserved"]["coins"] == 6000
    retry = retry_request(req, report)
    assert retry is not None and retry["tasks"] == ["mail"]


def test_wind_hammer_not_offered_clean_home_return_allows_next_task(monkeypatch, tmp_path):
    shop_options = {"shop": {"购买方式": "风锤 ×3（6000忍币）", "最多购买件数": "1"}}
    observed = {}

    def run_shop(ledger, journal):
        pictures = [
            {"shop_enter"},
            {"shop_page", "shop_mystery_tab"},
            {"shop_mystery_page", "shop_back"},
            {"shop_home"},
        ]
        session = Session(pictures)
        def reco(name, image):
            node = name.removeprefix("玩法_")
            return hit(node) if node in image else SimpleNamespace(hit=False, box=None)
        flow = WindHammerShopFlow(session, reco, ledger=ledger, journal=journal, pause=lambda: None)
        res = flow.run()
        observed["res"] = dict(res)
        return res

    req, report, executed = _run_plan_with_shop_result(
        monkeypatch, tmp_path, shop_options=shop_options, coin_budget=6000, shop_runner=run_shop
    )
    assert observed["res"]["state"] == "checked_unverified"
    assert observed["res"].get("continuation_blocked") is not True
    assert report["state"] == "finished"
    assert len(executed) == 2
    assert report["budget"]["reserved"]["coins"] == 0


def test_d_book_occluded_home_return_blocks_next_task(monkeypatch, tmp_path):
    shop_options = {"shop": {"购买方式": "D级悬赏奖册 ×1（3000忍币）", "最多购买件数": "1"}}
    observed = {}

    def run_shop(ledger, journal):
        pictures = [
            {"shop_home", "shop_enter"},
            {"shop_page", "shop_mystery_tab"},
            {"shop_mystery_page", "shop_soldout_2", "shop_back"},
            {"shop_home", "pve_navigation_guard"},
        ]
        session = Session(pictures)
        from test_shop_flow import recognize
        flow = ShopFlow(session, recognize, ledger=ledger, journal=journal, pause=lambda: None)
        res = flow.run()
        observed["res"] = dict(res)
        return res

    req, report, executed = _run_plan_with_shop_result(
        monkeypatch, tmp_path, shop_options=shop_options, coin_budget=3000, shop_runner=run_shop
    )
    assert observed["res"]["state"] == "checked_unverified"
    assert observed["res"].get("continuation_blocked") is True
    assert "遮罩" in observed["res"]["reason"]
    assert report["state"] == "failed"
    assert len(executed) == 1
    assert report["results"][1]["id"] == "mail" and report["results"][1]["unstarted"] is True


@pytest.mark.parametrize("kind", ["d_book_home", "wind_hammer_home", "thunder_hammer_home"])
def test_shop_flows_reject_boxless_guard_hit_and_block_continuation(monkeypatch, tmp_path, kind):
    observed = {}
    if kind == "d_book_home":
        shop_options = {"shop": {"购买方式": "D级悬赏奖册 ×1（3000忍币）", "最多购买件数": "1"}}
        coin_budget = 3000

        def run_shop(ledger, journal):
            pictures = [
                {"shop_home", "shop_enter"},
                {"shop_page", "shop_mystery_tab"},
                {"shop_mystery_page", "shop_soldout_2", "shop_back"},
                {"shop_home", "pve_navigation_guard"},
            ]
            session = Session(pictures)
            guard_hits = []
            def reco(name, image):
                node = name.removeprefix("玩法_")
                if node == "pve_navigation_guard" and node in image:
                    guard_hits.append(True)
                    return SimpleNamespace(hit=True, box=None)
                return hit(node) if node in image else SimpleNamespace(hit=False, box=None)
            flow = ShopFlow(session, reco, ledger=ledger, journal=journal, pause=lambda: None)
            res = flow.run()
            observed["res"] = dict(res)
            observed["guard_hits"] = len(guard_hits)
            return res
    else:
        sku = "shop_wind_hammer" if kind == "wind_hammer_home" else "shop_thunder_hammer"
        label = "风锤 ×3（6000忍币）" if sku == "shop_wind_hammer" else "雷锤 ×3（6000忍币）"
        guard_node = "shop_wind_navigation_guard" if sku == "shop_wind_hammer" else "shop_thunder_navigation_guard"
        shop_options = {"shop": {"购买方式": label, "最多购买件数": "1"}}
        coin_budget = 6000

        def run_shop(ledger, journal):
            pictures = [
                {"shop_enter"},
                {"shop_page", "shop_mystery_tab"},
                {"shop_mystery_page", "shop_back"},
                {"shop_home", guard_node},
            ]
            session = Session(pictures)
            guard_hits = []
            def reco(name, image):
                node = name.removeprefix("玩法_")
                if node == guard_node and node in image:
                    guard_hits.append(True)
                    return SimpleNamespace(hit=True, box=None)
                return hit(node) if node in image else SimpleNamespace(hit=False, box=None)
            flow = WindHammerShopFlow(session, reco, ledger=ledger, journal=journal, pause=lambda: None, sku=sku)
            res = flow.run()
            observed["res"] = dict(res)
            observed["guard_hits"] = len(guard_hits)
            return res

    req, report, executed = _run_plan_with_shop_result(
        monkeypatch, tmp_path, shop_options=shop_options, coin_budget=coin_budget, shop_runner=run_shop
    )
    assert observed["guard_hits"] >= 1
    assert observed["res"]["state"] == "checked_unverified"
    assert observed["res"].get("continuation_blocked") is True
    assert "弹窗或邀请" in observed["res"]["reason"]
    assert report["state"] == "failed"
    assert len(executed) == 1
    assert report["results"][1]["id"] == "mail" and report["results"][1]["unstarted"] is True


@pytest.mark.parametrize("stage", ["soldout_back", "post_purchase_back"])
def test_d_book_soldout_and_post_purchase_back_reject_boxless_guard_and_block_mail(monkeypatch, tmp_path, stage):
    shop_options = {"shop": {"购买方式": "D级悬赏奖册 ×1（3000忍币）", "最多购买件数": "1"}}
    observed = {}
    if stage == "post_purchase_back":
        # Allow synthetic frame sets in this test to pass reward receipt persistence
        # so execution actually reaches the post-purchase shop_back guard!
        monkeypatch.setattr(
            Journal,
            "record_receipt",
            lambda self, task_id, image, label="settlement": {
                "task_id": task_id,
                "label": label,
                "path": "receipts/synthetic_shop.png",
            },
        )

    def run_shop(ledger, journal):
        if stage == "soldout_back":
            pictures = [
                {"shop_home", "shop_enter"},
                {"shop_page", "shop_mystery_tab"},
                {"shop_mystery_page", "shop_soldout_2", "shop_back", "pve_navigation_guard"},
                {"shop_home"},  # clean home on next frame must NOT be reached!
            ]
        else:
            pictures = frames()
            pictures[5] = set(pictures[5]) | {"pve_navigation_guard"}
        session = Session(pictures)
        from test_shop_flow import recognize as base_reco
        guard_hits = []
        def reco(name, image):
            if name == "玩法_pve_navigation_guard" and "pve_navigation_guard" in image:
                guard_hits.append(True)
                return SimpleNamespace(hit=True, box=None)
            return base_reco(name, image)
        flow = ShopFlow(session, reco, ledger=ledger, journal=journal, pause=lambda: None)
        res = flow.run()
        observed["calls"] = list(session.calls)
        observed["guard_hits"] = len(guard_hits)
        observed["result"] = dict(res)
        return res

    req, report, executed = _run_plan_with_shop_result(
        monkeypatch, tmp_path, shop_options=shop_options, coin_budget=3000, shop_runner=run_shop
    )
    # ALL assertions execute OUTSIDE api.run()'s try/except so failures can never be masked!
    expected_calls = 2 if stage == "soldout_back" else 5
    assert observed["guard_hits"] >= 1
    assert len(observed["calls"]) == expected_calls
    assert observed["result"]["state"] == "checked_unverified"
    assert observed["result"].get("continuation_blocked") is True
    assert "商店返回时出现弹窗或邀请" in observed["result"]["reason"]
    assert report["state"] == "failed"
    assert len(executed) == 1
    assert report["results"][1]["id"] == "mail" and report["results"][1]["unstarted"] is True


def test_d_book_receipt_persistence_failure_blocks_next_task_and_keeps_reservation(monkeypatch, tmp_path):
    shop_options = {"shop": {"购买方式": "D级悬赏奖册 ×1（3000忍币）", "最多购买件数": "1"}}
    observed = {}
    monkeypatch.setattr(
        Journal,
        "record_receipt",
        lambda self, task_id, image, label="settlement": (_ for _ in ()).throw(OSError("receipt disk full")),
    )

    def run_shop(ledger, journal):
        session = Session(frames())
        from test_shop_flow import recognize
        flow = ShopFlow(session, recognize, ledger=ledger, journal=journal, pause=lambda: None)
        res = flow.run()
        observed["calls"] = list(session.calls)
        observed["res"] = dict(res)
        return res

    req, report, executed = _run_plan_with_shop_result(
        monkeypatch, tmp_path, shop_options=shop_options, coin_budget=3000, shop_runner=run_shop
    )
    assert len(observed["calls"]) == 4  # stopped before reward_close
    assert observed["res"]["state"] == "checked_unverified"
    assert observed["res"].get("continuation_blocked") is True
    assert "回执无法持久化" in observed["res"]["reason"]
    assert report["state"] == "failed"
    assert len(executed) == 1
    assert report["results"][1]["id"] == "mail" and report["results"][1]["unstarted"] is True
    assert report["budget"]["reserved"]["coins"] == 3000


def test_d_book_unstable_soldout_after_dismiss_blocks_next_task_and_keeps_reservation(monkeypatch, tmp_path):
    shop_options = {"shop": {"购买方式": "D级悬赏奖册 ×1（3000忍币）", "最多购买件数": "1"}}
    observed = {}
    monkeypatch.setattr(
        Journal,
        "record_receipt",
        lambda self, task_id, image, label="settlement": {
            "task_id": task_id,
            "label": label,
            "path": "receipts/synthetic_shop.png",
        },
    )

    def run_shop(ledger, journal):
        # Frame 5 has shop_mystery_page on capture 1, but loses shop_soldout_3 on capture 2.
        session = Session(frames(), capture_changes={(5, 2): {"shop_mystery_page"}})
        from test_shop_flow import recognize
        flow = ShopFlow(session, recognize, ledger=ledger, journal=journal, pause=lambda: None)
        res = flow.run()
        observed["calls"] = list(session.calls)
        observed["res"] = dict(res)
        return res

    req, report, executed = _run_plan_with_shop_result(
        monkeypatch, tmp_path, shop_options=shop_options, coin_budget=3000, shop_runner=run_shop
    )
    assert len(observed["calls"]) == 5  # dismissed reward, did NOT click shop_back
    assert observed["res"]["state"] == "checked_unverified"
    assert observed["res"].get("continuation_blocked") is True
    assert "未稳定确认同一卡位售罄" in observed["res"]["reason"]
    assert report["state"] == "failed"
    assert len(executed) == 1
    assert report["results"][1]["id"] == "mail" and report["results"][1]["unstarted"] is True
    assert report["budget"]["reserved"]["coins"] == 3000


@pytest.mark.parametrize("sku", ["shop_wind_hammer", "shop_thunder_hammer"])
def test_hammer_purchase_boxless_guard_blocks_gesture_reservation_and_mail(monkeypatch, tmp_path, sku):
    label = "风锤 ×3（6000忍币）" if sku == "shop_wind_hammer" else "雷锤 ×3（6000忍币）"
    prefix = "shop_wind" if sku == "shop_wind_hammer" else "shop_thunder"
    guard_node = f"{prefix}_purchase_guard"
    shop_options = {"shop": {"购买方式": label, "最多购买件数": "1"}}
    observed = {}

    def run_shop(ledger, journal):
        pictures = [
            {"shop_enter"},
            {"shop_page", "shop_mystery_tab"},
            {"shop_mystery_page", f"{prefix}_card_5", f"{prefix}_open_5"},
            {f"{prefix}_dialog", f"{prefix}_purchase", guard_node},
        ]
        # Allow wait('shop_wind_dialog') to see clean dialog, then inject boxless purchase_guard on act() frame!
        session = Session(pictures, capture_changes={(3, 1): {f"{prefix}_dialog"}})
        guard_hits = []
        def reco(name, image):
            node = name.removeprefix("玩法_")
            if node == guard_node and node in image:
                guard_hits.append(True)
                return SimpleNamespace(hit=True, box=None)
            return hit(node) if node in image else SimpleNamespace(hit=False, box=None)
        flow = WindHammerShopFlow(session, reco, ledger=ledger, journal=journal, pause=lambda: None, sku=sku)
        res = flow.run()
        observed["calls"] = list(session.calls)
        observed["guard_hits"] = len(guard_hits)
        observed["res"] = dict(res)
        return res

    req, report, executed = _run_plan_with_shop_result(
        monkeypatch, tmp_path, shop_options=shop_options, coin_budget=6000, shop_runner=run_shop
    )
    assert observed["guard_hits"] >= 1
    assert len(observed["calls"]) == 3  # enter, mystery_tab, open (NOT purchase!)
    assert observed["res"]["state"] == "checked_unverified"
    assert observed["res"].get("continuation_blocked") is True
    assert "弹窗或邀请" in observed["res"]["reason"]
    assert report["state"] == "failed"
    assert len(executed) == 1
    assert report["results"][1]["id"] == "mail" and report["results"][1]["unstarted"] is True
    assert report["budget"]["reserved"]["coins"] == 0
