"""Exact D-book shop flow; private frames are optional recognition evidence."""
import json
import os
from pathlib import Path
from types import SimpleNamespace

import pytest

from ninja_daily.budget import BudgetLedger, resolve_resource_plan
from ninja_daily.journal import Journal
from ninja_daily.shop import ShopFlow
from ninja_daily.visual_flow import FlowStopped


ROOT = Path(__file__).resolve().parents[1]
SHOP_OPTIONS = {
    "shop": {
        "购买方式": "D级悬赏奖册 ×1（3000忍币）",
        "最多购买件数": "1",
    }
}


def hit(name):
    slot = sum(ord(ch) for ch in name) % 900
    return SimpleNamespace(hit=True, box=(slot, 200, 40, 30), filtered_results=[])


class Session:
    def __init__(self, frames, *, fail_click_at=None, capture_changes=None):
        self.frames = frames
        self.index = 0
        self.calls = []
        self.failure = ""
        self.fail_click_at = fail_click_at
        self.capture_changes = capture_changes or {}
        self.capture_counts = {}

    def ready(self, gesture=False):
        if self.failure:
            raise RuntimeError(self.failure)

    def capture(self):
        self.ready()
        count = self.capture_counts.get(self.index, 0) + 1
        self.capture_counts[self.index] = count
        return self.capture_changes.get((self.index, count), self.frames[self.index])

    def click(self, x, y):
        self.ready(True)
        self.calls.append(("click", self.index, x, y))
        if self.fail_click_at == self.index:
            return False
        self.index = min(self.index + 1, len(self.frames) - 1)
        return True

    def block_gestures(self, reason):
        self.failure = reason


class JournalSink:
    def __init__(self, events, *, fail=False):
        self.events = events
        self.fail = fail

    def record_receipt(self, task, image, label):
        self.events.append(("receipt", task, label, image))
        if self.fail:
            raise OSError("receipt disk full")
        return {"task_id": task, "label": label, "path": "receipts/shop.bin"}


def frames(slot=3, *, dialog="shop_purchase", post="shop_reward"):
    return [
        {"shop_home", "shop_enter"},
        {"shop_page", "shop_mystery_tab"},
        {"shop_mystery_page", f"shop_card_{slot}"},
        {"shop_d_dialog", dialog},
        {post, "shop_reward_close"} if post else {"unknown"},
        {"shop_mystery_page", f"shop_soldout_{slot}", "shop_back"},
        {"shop_home"},
    ]


def recognize(name, image):
    plain = name.removeprefix("玩法_")
    if (plain.startswith("shop_price_") and
            'shop_card_'+plain.removeprefix('shop_price_') in image
            or plain=='shop_dialog_price' and 'shop_d_dialog' in image):
        return SimpleNamespace(hit=True,box=(555,620,125,80),
                               filtered_results=[SimpleNamespace(text='3000')])
    if plain.startswith("shop_open_"):
        slot = plain.removeprefix("shop_open_")
        exact = f"shop_card_{slot}" in image
        conflict = any(f"shop_soldout_{other}" in image for other in range(8))
        return hit(plain) if exact and not conflict else SimpleNamespace(hit=False,box=None)
    return hit(plain) if plain in image else SimpleNamespace(hit=False,box=None)


def make_flow(frame_list, *, journal=True, reserve_fail=False, fail_click_at=None,
              capture_changes=None):
    events = []
    session = Session(frame_list, fail_click_at=fail_click_at,
                      capture_changes=capture_changes)
    plan = resolve_resource_plan(SHOP_OPTIONS)

    def persist(*args):
        events.append(("reserve", session.index, *args))
        if reserve_fail:
            raise OSError("reservation disk full")

    ledger = BudgetLedger({"coins": 3000}, reserve_callback=persist, plan=plan)
    sink = JournalSink(events) if journal else None
    value = ShopFlow(session, recognize, ledger=ledger, journal=sink, pause=lambda: None)
    return value, session, ledger, events


def test_free_shop_transitions_wait_readonly_without_repeating_entry_tab_or_card():
    value, session, ledger, events = make_flow(frames(), capture_changes={
        (0, 1): {"shop_home"}, (0, 2): {"loading"},
        (1, 1): {"loading"}, (1, 2): {"shop_header"},
        (2, 1): {"loading"}, (3, 1): {"loading"},
    })
    result = value.run()
    assert result["state"] == "completed"
    assert [call[1] for call in session.calls] == [0, 1, 2, 3, 4, 5]
    assert len(ledger.snapshot()["actions"]) == 1


def test_covered_initial_shop_button_times_out_without_gesture_or_reservation():
    data = frames(); data[0] = {"shop_home"}
    value, session, ledger, _ = make_flow(data)
    result = value.run()
    assert result["state"] == "checked_unverified" and "等待" in result["reason"]
    assert session.calls == [] and not ledger.snapshot()["actions"]
    assert session.capture_counts[0] <= 16


def test_reward_animation_waits_readonly_without_second_purchase_then_saves_receipt():
    value, session, ledger, events = make_flow(frames(), capture_changes={
        (4, 1): {"shop_reward_title"}, (4, 2): {"shop_reward_title"},
    })
    result = value.run()
    assert result["state"] == "completed"
    assert [call[1] for call in session.calls] == [0, 1, 2, 3, 4, 5]
    assert len(ledger.snapshot()["actions"]) == 1
    assert [event[0] for event in events] == ["reserve", "receipt"]


@pytest.mark.parametrize("stage", [0, 1])
def test_shop_returns_wait_readonly_until_home_after_confirmed_back(stage):
    data = frames()
    if stage == 0:
        data[2] = {"shop_mystery_page", "shop_soldout_3", "shop_back"}
        del data[3:6]
    end = len(data) - 1
    value, session, ledger, _ = make_flow(data, capture_changes={(end, 1): {"loading"}})
    result = value.run()
    assert result["state"] == ("checked_unverified" if stage == 0 else "completed")
    assert "缺少授权" not in result["reason"]
    assert len(ledger.snapshot()["actions"]) == stage


def test_shop_transition_timeout_and_fresh_changed_page_never_buy():
    data = frames(); data[1] = {"loading"}
    value, session, ledger, _ = make_flow(data)
    result = value.run()
    assert result["state"] == "checked_unverified" and "等待" in result["reason"]
    assert len(session.calls) == 1 and session.capture_counts[1] <= 16
    assert not ledger.snapshot()["actions"]

    value, session, ledger, _ = make_flow(frames(), capture_changes={(1, 2): {"unknown"}})
    result = value.run()
    assert result["state"] == "checked_unverified"
    assert len(session.calls) == 1 and not ledger.snapshot()["actions"]


@pytest.mark.parametrize("slot", range(8))
def test_exact_card_in_any_of_eight_slots_reserves_once_then_persists_reward_before_close(slot):
    value, session, ledger, events = make_flow(frames(slot))
    result = value.run()
    assert result["state"] == "completed"
    assert ledger.snapshot()["actions"] == [{"task": "shop", "resource": "coins", "amount": 3000}]
    assert [call[1] for call in session.calls] == [0, 1, 2, 3, 4, 5]
    reserve = next(i for i, event in enumerate(events) if event[0] == "reserve")
    receipt = next(i for i, event in enumerate(events) if event[0] == "receipt")
    assert reserve < receipt
    assert events[reserve][1] == 3
    assert events[receipt][3] == {"shop_reward", "shop_reward_close"}
    assert session.calls[3][1] == 3
    assert session.calls[4][1] == 4


@pytest.mark.parametrize("dialog", [
    "shop_wrong_sku", "shop_wrong_price", "shop_premium_currency",
    "shop_quantity_two", "shop_max_dialog", "shop_generic_buy",
])
def test_dialog_without_complete_exact_sku_currency_price_and_single_pack_never_reserves_or_buys(dialog):
    value, session, ledger, events = make_flow(frames(dialog=dialog))
    result = value.run()
    assert result["state"] == "checked_unverified"
    assert len(session.calls) == 3
    assert ledger.snapshot()["actions"] == []
    assert events == []


def test_ambiguous_two_slot_match_never_opens_any_card():
    for card_frame in ({"shop_mystery_page", "shop_card_1", "shop_card_6"},):
        data = frames()
        data[2] = card_frame
        value, session, ledger, _ = make_flow(data)
        result = value.run()
        assert result["state"] == "checked_unverified"
        assert len(session.calls) == 2
        assert ledger.snapshot()["actions"] == []


@pytest.mark.parametrize("soldout_slot", [3, 6])
def test_buyable_card_conflicting_with_same_or_different_soldout_slot_never_opens(
        soldout_slot):
    data = frames(3)
    data[2] = {"shop_mystery_page", "shop_card_3", f"shop_soldout_{soldout_slot}"}
    value, session, ledger, events = make_flow(data)
    result = value.run()
    assert result["state"] == "checked_unverified"
    assert [call[1] for call in session.calls] == [0, 1]
    assert ledger.snapshot()["actions"] == [] and events == []


def test_fresh_card_open_frame_that_adds_soldout_conflict_never_opens_or_reserves():
    changed = {"shop_mystery_page", "shop_card_3", "shop_soldout_3"}
    value, session, ledger, events = make_flow(
        frames(3), capture_changes={(2, 2): changed})
    result = value.run()
    assert result["state"] == "checked_unverified"
    assert [call[1] for call in session.calls] == [0, 1]
    assert ledger.snapshot()["actions"] == [] and events == []


def test_initial_sold_out_is_stable_and_returns_home_without_reserve_or_purchase():
    data = frames(5)
    data[2] = {"shop_mystery_page", "shop_soldout_5", "shop_back"}
    del data[3:6]
    value, session, ledger, events = make_flow(data)
    result = value.run()
    assert result["state"] == "checked_unverified"
    assert [call[1] for call in session.calls] == [0, 1, 2]
    assert ledger.snapshot()["actions"] == [] and events == []


def test_missing_journal_rejects_execution_before_navigation_or_reservation():
    value, session, ledger, events = make_flow(frames(), journal=False)
    with pytest.raises(FlowStopped, match="日志|持久"):
        value.run()
    assert session.calls == [] and ledger.snapshot()["actions"] == [] and events == []


def test_failed_durable_reservation_has_no_spending_click_or_memory_reservation():
    value, session, ledger, events = make_flow(frames(), reserve_fail=True)
    with pytest.raises(OSError, match="reservation disk full"):
        value.run()
    assert [call[1] for call in session.calls] == [0, 1, 2]
    assert ledger.snapshot()["actions"] == []
    assert [event[0] for event in events] == ["reserve"]


def test_uncertain_purchase_click_retains_reservation_and_cannot_retry():
    value, session, ledger, _ = make_flow(frames(), fail_click_at=3)
    with pytest.raises(RuntimeError, match="预留预算不退回"):
        value.run()
    with pytest.raises((RuntimeError, FlowStopped), match="禁止|停止|不退回"):
        value.run()
    assert [call[1] for call in session.calls] == [0, 1, 2, 3]
    assert ledger.snapshot()["reserved"]["coins"] == 3000


def test_missing_or_late_reward_retains_reservation_and_emits_no_more_gestures():
    value, session, ledger, events = make_flow(frames(post=None))
    result = value.run()
    assert result["state"] == "checked_unverified"
    assert "回执" in result["reason"]
    assert [call[1] for call in session.calls] == [0, 1, 2, 3]
    assert ledger.snapshot()["reserved"]["coins"] == 3000
    assert [event[0] for event in events] == ["reserve"]


def test_reward_persistence_failure_never_dismisses_and_keeps_reservation():
    value, session, ledger, events = make_flow(frames())
    value.flow.journal.fail = True
    result = value.run()
    assert result["state"] == "checked_unverified"
    assert "持久" in result["reason"]
    assert [call[1] for call in session.calls] == [0, 1, 2, 3]
    assert ledger.snapshot()["reserved"]["coins"] == 3000
    assert [event[0] for event in events] == ["reserve", "receipt"]


def test_reward_without_stable_same_slot_soldout_is_not_completed_or_retried():
    data = frames(4)
    data[5] = {"shop_mystery_page", "shop_card_4", "shop_back"}
    value, session, ledger, _ = make_flow(data)
    result = value.run()
    assert result["state"] == "checked_unverified"
    assert [call[1] for call in session.calls] == [0, 1, 2, 3, 4]
    assert ledger.snapshot()["reserved"]["coins"] == 3000


def test_real_journal_reservation_and_reward_reload_before_completion(tmp_path):
    request = {"tasks": ["shop"], "options": SHOP_OPTIONS, "budgets": {"coins": 3000},
               "daily_budgets": {"coins": 3000}}
    journal = Journal(tmp_path)
    run = journal.start_run(request)
    token_frames = [b"home", b"page", b"cards", b"dialog", b"reward", b"soldout", b"home"]
    names = {
        b"home": {"shop_home", "shop_enter"},
        b"page": {"shop_page", "shop_mystery_tab"},
        b"cards": {"shop_mystery_page", "shop_card_7"},
        b"dialog": {"shop_d_dialog", "shop_purchase"},
        b"reward": {"shop_reward", "shop_reward_close"},
        b"soldout": {"shop_mystery_page", "shop_soldout_7", "shop_back"},
    }
    session = Session(token_frames)
    plan = resolve_resource_plan(SHOP_OPTIONS)
    ledger = BudgetLedger(request["budgets"], plan=plan,
        reserve_callback=lambda task, resource, amount: journal.reserve(
            run["run_id"], task, resource, amount, request["daily_budgets"]))
    value = ShopFlow(session,
        lambda node, frame: recognize(node, names.get(frame, set())),
        ledger=ledger, journal=journal, pause=lambda: None)
    assert value.run()["state"] == "completed"
    reopened = Journal(tmp_path, recover=False)
    assert reopened.daily_snapshot()["reserved"]["coins"] == 3000
    assert len(reopened.data["receipts"]) == 1
    receipt = reopened.data["receipts"][0]
    assert receipt["task_id"] == "shop" and (tmp_path / receipt["path"]).read_bytes() == b"reward"


def test_shop_graph_is_read_only_except_exact_closed_dispatch():
    graph = json.loads((ROOT / "vendor/mr3a/resource/pipeline/预算商店.json").read_text("utf-8"))
    for name, node in graph.items():
        assert node.get("next", []) == [] and node.get("on_error", []) == []
        if name == "玩法_shopentry":
            assert node["action"] == {"type": "Custom", "param": {
                "custom_action": "ShopFlow", "custom_action_param": {
                    "task": "shop", "sku": "shop_d_book", "currency": "coins",
                    "price": 3000, "quantity": 1}}}
        else:
            assert node.get("action", {}).get("type", "DoNothing") == "DoNothing"
    for slot in range(8):
        assert graph[f"玩法_shop_open_{slot}"]["recognition"]["param"]["all_of"] == [
            f"玩法_shop_card_{slot}", f"玩法_shop_no_soldout_{slot}"]


def test_purchase_off_and_missing_durable_journal_never_construct_native_engine(monkeypatch):
    from ninja_daily import api, runtime

    class Bridge:
        def isStopped(self): return False
        def onStatus(self, value): pass

    monkeypatch.setattr(
        runtime, "Engine",
        lambda *args, **kwargs: pytest.fail("shop preflight must not construct an engine"))
    off = json.loads(api.run(
        ROOT / "vendor/mr3a", "unused", Bridge(),
        json.dumps({"tasks": ["shop"], "budgets": {"coins": 3000},
                    "daily_budgets": {"coins": 3000}})))
    assert off["results"][0]["state"] == "skipped"
    assert "关闭" in off["results"][0]["reason"]

    request = {"tasks": ["shop"], "options": SHOP_OPTIONS, "budgets": {"coins": 3000},
               "daily_budgets": {"coins": 3000}}
    missing = json.loads(api.run(
        ROOT / "vendor/mr3a", "unused", Bridge(), json.dumps(request)))
    assert missing["results"][0]["state"] in ("blocked", "failed", "skipped")
    assert "日志" in missing["results"][0]["reason"]


@pytest.mark.parametrize(("run_coins", "day_coins"), [(0, 3000), (3000, 0)])
def test_zero_run_or_day_coin_budget_stops_shop_before_native_engine(
        monkeypatch, tmp_path, run_coins, day_coins):
    from ninja_daily import api, runtime

    class Bridge:
        def isStopped(self): return False
        def onStatus(self, value): pass

    monkeypatch.setattr(
        runtime, "Engine",
        lambda *args, **kwargs: pytest.fail("zero shop budget must not construct an engine"))
    request = {
        "tasks": ["shop"], "options": SHOP_OPTIONS,
        "budgets": {"coins": run_coins}, "daily_budgets": {"coins": day_coins},
    }
    result = json.loads(api.run(
        ROOT / "vendor/mr3a", "unused", Bridge(), json.dumps(request),
        storage_root=tmp_path))
    assert result["results"][0]["state"] == "skipped"
    assert any(word in result["results"][0]["reason"] for word in ("预算", "额度"))


@pytest.mark.skipif(not os.environ.get("MAA_NATIVE_DIR"), reason="native callback base classes required")
def test_registered_shop_callback_requires_exact_plan_and_journal_before_any_gesture():
    from ninja_daily.callbacks import register_callbacks

    class Resource:
        def __init__(self): self.actions = {}; self.recognitions = {}
        def register_custom_action(self, name, value): self.actions[name] = value; return True
        def register_custom_recognition(self, name, value): self.recognitions[name] = value; return True

    params = {"task": "shop", "sku": "shop_d_book", "currency": "coins",
              "price": 3000, "quantity": 1}
    for journal, changed in ((None, params), (JournalSink([]), {**params, "price": 5000})):
        session = Session(frames())
        resource = Resource()
        ledger = BudgetLedger({"coins": 3000}, plan=resolve_resource_plan(SHOP_OPTIONS))
        retained = register_callbacks(resource, session, ROOT / "vendor/mr3a", ledger, journal)
        argv = SimpleNamespace(custom_action_param=json.dumps(changed))
        context = SimpleNamespace(run_recognition=recognize)
        assert not resource.actions["ShopFlow"].run(context, argv).success
        assert session.calls == [] and ledger.snapshot()["actions"] == [] and retained
        assert "ShopNoSoldout" in resource.recognitions


@pytest.mark.skipif(not os.environ.get("MAA_NATIVE_DIR"), reason="native callback base classes required")
@pytest.mark.parametrize("change", [
    None, "filtered_fallback", "no_detail", "empty_all", "missing_count", "malformed",
    "bad_box", "cross_slot", "low_score", "nan_score", "bad_count", "same_soldout",
    "other_soldout", "ambiguous_low_score",
])
def test_shop_availability_callback_fails_closed_on_incomplete_or_conflicting_ocr(change):
    from maa.define import OCRResult
    from ninja_daily.callbacks import register_callbacks

    class Resource:
        def __init__(self): self.recognitions = {}
        def register_custom_action(self, name, value): return True
        def register_custom_recognition(self, name, value):
            self.recognitions[name] = value
            return True

    rows = []
    for slot in range(8):
        x = (20, 258, 496, 733)[slot % 4]
        y = 112 if slot < 4 else 382
        rows.extend([
            OCRResult(box=[x + 40, y + 4, 140, 25], score=.95,
                      text="D级悬赏奖册" if slot == 3 else "火纹石"),
            OCRResult(box=[x + 40, y + 42, 140, 25], score=.95, text="剩余次数：1/1"),
        ])
    valid = list(rows)
    detail = SimpleNamespace(hit=True, all_results=rows, filtered_results=valid)
    if change == "filtered_fallback": del detail.all_results
    elif change == "no_detail": detail = None
    elif change == "empty_all": detail.all_results = []
    elif change == "missing_count": rows.pop(1)
    elif change == "malformed": rows[0] = SimpleNamespace(text="火纹石")
    elif change == "bad_box": rows[0].box = [60, 116, -1, 25]
    elif change == "cross_slot": rows[0].box = [100, 116, 200, 25]
    elif change == "low_score": rows[0].score = .79
    elif change == "nan_score": rows[0].score = float("nan")
    elif change == "bad_count": rows[1].text = "剩余次数：1/?"
    elif change == "same_soldout": rows[7].text = "剩余次数：0/1"
    elif change == "other_soldout":
        rows[0].text = "D级悬赏奖册"
        rows[1].text = "剩余次数：0/1"
    elif change == "ambiguous_low_score":
        rows.append(OCRResult(box=[60, 154, 140, 25], score=.4, text="剩余次数：0/1"))
    session = Session(frames())
    resource = Resource()
    retained = register_callbacks(resource, session, ROOT / "vendor/mr3a")
    scan_calls = []
    frame = object()

    def scan(name, value):
        scan_calls.append((name, value))
        return detail

    callback = resource.recognitions["ShopNoSoldout"]
    argv = SimpleNamespace(image=frame, custom_recognition_param='{"slot":3}')
    result = callback.analyze(SimpleNamespace(run_recognition=scan), argv)
    assert (result is not None) is (change in (None, "filtered_fallback"))
    assert scan_calls == [("玩法_shop_availability_scan", frame)] and retained
    assert session.calls == []
    if session.failure:
        # A rejected session cannot regain authority from a later clean frame.
        detail = SimpleNamespace(hit=True, all_results=valid, filtered_results=valid)
        assert callback.analyze(SimpleNamespace(run_recognition=scan), argv) is None
        assert len(scan_calls) == 1


@pytest.fixture
def native(tmp_path_factory):
    if not os.environ.get("MAA_NATIVE_DIR"):
        pytest.skip("native opt in required")
    from ninja_daily.runtime import Engine
    class Bridge:
        def isReady(self): return True
        def isStopped(self): return False
        def isGameForeground(self): return True
        def tap(self, *args): pytest.fail("recognition probe cannot tap")
        def swipe(self, *args): pytest.fail("recognition probe cannot swipe")
    return Engine(ROOT / "app/src/main/assets/mr3a", os.environ["MAA_NATIVE_DIR"],
                  Bridge(), None, log_dir=tmp_path_factory.mktemp("shop-native"))


def image(name):
    import cv2
    import numpy as np
    path = ROOT / ".local/expanded-gameplay-20260907" / name
    if not path.exists():
        pytest.skip("private shop frame unavailable: " + name)
    return cv2.resize(cv2.imdecode(np.frombuffer(path.read_bytes(), np.uint8), 1), (1280, 720), interpolation=cv2.INTER_AREA)


def native_detail(engine, name, value):
    from ninja_daily.runtime import bounded
    from maa.pipeline import (JAnd, JColorMatch, JCustomRecognition, JDirectHit,
                              JOCR, JOr, JTemplateMatch)
    node = engine.resource.get_node_data(name)
    assert node is not None, name
    kind = node["recognition"]["type"]
    cls = {"And": JAnd, "Or": JOr, "OCR": JOCR, "TemplateMatch": JTemplateMatch,
           "ColorMatch": JColorMatch, "DirectHit": JDirectHit,
           "Custom": JCustomRecognition}[kind]
    result = bounded(engine.tasker.post_recognition(
        kind, cls(**node["recognition"]["param"]), value), 20, require_success=False).get()
    return next((part.recognition for part in result.nodes if part.recognition and part.recognition.hit), None)


def probe(engine, name, value):
    return native_detail(engine, "玩法_" + name, value) is not None


def test_native_current_card_and_dialog_are_exact_while_thunder_max_dialog_is_rejected(native):
    mystery = image("shop_mystery.png")
    assert [slot for slot in range(8) if probe(native, f"shop_card_{slot}", mystery)] == [3]
    assert probe(native, "shop_purchase", image("shop_d_dialog.png"))
    assert not probe(native, "shop_purchase", image("shop_thunder_dialog.png"))


@pytest.mark.parametrize("file", ["expanded_shop_fix1_after.png", "expanded_shop_fix2_after.png", "shop_stable.png"])
def test_native_shop_navigation_requires_back_and_all_four_fixed_tabs(native, file):
    current = image(file)
    assert probe(native, "shop_page", current)
    assert probe(native, "shop_mystery_tab", current)
    for roi in ((0, 0, 100, 100), (250, 660, 135, 60), (475, 660, 135, 60),
                (710, 660, 145, 60), (960, 660, 135, 60)):
        masked = current.copy(); x, y, w, h = roi
        masked[y:y+h, x:x+w] = 0
        assert not probe(native, "shop_page", masked)
        assert not probe(native, "shop_mystery_tab", masked)
    assert not probe(native, "shop_page", image("before_shop.png"))
    assert not probe(native, "shop_page", image("shop_d_dialog.png"))


def test_native_price_currency_quantity_and_title_changes_remove_purchase_authority(native):
    import cv2
    original = image("shop_d_dialog.png")
    for roi in ([570, 640, 95, 55], [515, 640, 55, 55], [555, 48, 260, 90]):
        changed = original.copy()
        x, y, w, h = roi
        cv2.rectangle(changed, (x, y), (x + w, y + h), (0, 0, 0), -1)
        assert not probe(native, "shop_purchase", changed)
    assert not probe(native, "shop_purchase", image("shop_thunder_dialog.png"))


@pytest.mark.parametrize("change", [None, "missing", "duplicate"])
def test_native_shop_availability_callback_accepts_real_grid_and_rejects_missing_or_mismatch(native, change):
    import cv2
    original = image("shop_mystery.png")
    if change == "missing":
        cv2.rectangle(original, (20, 146), (235, 201), (0, 0, 0), -1)
    elif change == "duplicate":
        original[112:155, 496:721] = original[112:155, 733:958]
    assert probe(native, "shop_no_soldout_3", original) is (change is None)


def test_native_full_fresh_spending_chain_reserves_before_one_fake_sink_click(native):
    import numpy as np
    source = [image("before_shop.png"), image("shop_stable.png"), image("shop_mystery.png"),
              image("shop_d_dialog.png"), np.zeros((720, 1280, 3), np.uint8)]
    events = []
    class NativeSession(Session):
        def click(self, x, y):
            if self.index == 3:
                assert any(event[0] == "reserve" for event in events)
            return super().click(x, y)
    session = NativeSession(source)
    plan = resolve_resource_plan(SHOP_OPTIONS)
    ledger = BudgetLedger({"coins": 3000}, plan=plan,
        reserve_callback=lambda *args: events.append(("reserve", session.index, *args)))
    value = ShopFlow(session, lambda name, frame: native_detail(native, name, frame),
                     ledger=ledger, journal=JournalSink(events), pause=lambda: None)
    result = value.run()
    assert result["state"] == "checked_unverified" and "回执" in result["reason"]
    assert [call[1] for call in session.calls] == [0, 1, 2, 3]
    assert ledger.snapshot()["actions"] == [{"task": "shop", "resource": "coins", "amount": 3000}]


def test_native_captured_purchase_receipt_and_soldout_complete_in_fake_sink(native):
    source = [image("before_shop.png"), image("shop_stable.png"), image("shop_mystery.png"),
              image("shop_d_dialog.png"), image("expanded_shop_fix5_after.png"),
              image("expanded_shop_reward_close_observed.png"), image("expanded_arena_home_observed.png")]
    events = []
    session = Session(source)
    ledger = BudgetLedger({"coins": 3000}, plan=resolve_resource_plan(SHOP_OPTIONS),
        reserve_callback=lambda *args: events.append(("reserve", session.index)))
    value = ShopFlow(session, lambda name, frame: native_detail(native, name, frame),
                    ledger=ledger, journal=JournalSink(events), pause=lambda: None)
    result = value.run()
    assert result["state"] == "completed", result["reason"]
    assert [call[1] for call in session.calls] == [0, 1, 2, 3, 4, 5]
    assert [event[0] for event in events] == ["reserve", "receipt"]
    assert ledger.snapshot()["reserved"]["coins"] == 3000
