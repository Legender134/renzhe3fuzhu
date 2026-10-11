import json
from copy import deepcopy
from datetime import datetime

import pytest

from ninja_daily import api
from ninja_daily.budget import BudgetLedger, resolve_resource_plan
from ninja_daily.catalog import load_catalog
from ninja_daily.gameplay import resolve_gameplay, validate_callback_plan
from ninja_daily.journal import Journal
from ninja_daily.policy import prepare_task, validate_request
from ninja_daily.retry import retry_request


ROOT = "vendor/mr3a"


def at(value):
    return datetime.fromisoformat(value)


def result(id_, state):
    return {"id": id_, "name": id_, "state": state, "reason": "test", "evidence": []}


def test_catalog_exposes_closed_experimental_gameplay_options_with_safe_defaults():
    catalog = {item["id"]: item for item in load_catalog(ROOT)}

    assert len(catalog) == 25
    assert catalog["bounty"]["options"] == {
        "执行方式": ["只检查次数", "公开队伍试运行", "加入公开队伍（实验）"],
        "最多完成局数": ["1", "2", "3", "4"],
        "等待队伍秒数": ["60", "30", "120"],
    }
    assert catalog["treasure"]["options"] == {
        "执行方式": ["只检查入口", "加入公开队伍（实验）"],
        "最多完成局数": ["1", "2", "3"],
        "等待队伍秒数": ["60", "30", "120"],
    }
    assert catalog["3v3"]["options"] == {
        "难度": ["新手", "困难四图"],
        "最多完成局数": ["1", "2", "3"],
        "匹配等待秒数": ["60", "30", "120", "180", "300"],
    }
    assert catalog["weekly_summon"]["options"]["召令等级"] == ["S"]
    for task in ("arena", "3v3", "narrow", "weekly_summon", "weekly_prepare", "weekly_abyss"):
        assert catalog[task]["experimental"] is True
    for task in ("weekly_summon", "weekly_summon_ssplus", "weekly_prepare", "weekly_abyss"):
        assert catalog[task]["supported"] is True


@pytest.mark.parametrize(
    "task,options,want",
    [
        ("arena", {"最多完成局数": "3"}, {"mode": "bounded_basic", "max_runs": 3}),
        ("3v3", {"最多完成局数": "2", "匹配等待秒数": "30"}, {
            "mode": "beginner_public", "max_runs": 2, "room_wait_seconds": 30,
            "maps": ["樱之谷", "暗之狱", "鸦之巢", "雾隐湖", "炎之窟"],
        }),
        ("3v3", {"难度": "困难四图", "最多完成局数": "2", "匹配等待秒数": "30"}, {
            "mode": "difficult_public", "max_runs": 2, "room_wait_seconds": 30,
            "maps": ["樱之谷", "炎之窟", "鸦之巢", "雾隐湖"],
        }),
        ("narrow", {}, {"mode": "public", "max_runs": 1, "room_wait_seconds": 60}),
        ("treasure", {}, {"mode": "readonly", "max_runs": 1, "room_wait_seconds": 60}),
        ("bounty", {"执行方式": "加入公开队伍（实验）"}, {
            "mode": "public_general", "max_runs": 1, "room_wait_seconds": 60,
        }),
        ("weekly_summon_ssplus", {"召令等级": "SS+", "等待队伍秒数": "120"}, {
            "mode": "public", "grade": "SS+", "max_runs": 1, "room_wait_seconds": 120,
        }),
        ("weekly_prepare", {"最多完成局数": "2"}, {"mode": "bounded_basic", "max_runs": 2}),
        ("weekly_abyss", {}, {"mode": "public", "max_runs": 1, "room_wait_seconds": 60}),
    ],
)
def test_gameplay_options_resolve_to_exact_callback_plans(task, options, want):
    resolved = resolve_gameplay(task, options)
    assert resolved == want
    callback = {"task": task, **want}
    assert validate_callback_plan(callback) == callback


@pytest.mark.parametrize(
    "task,options",
    [
        ("arena", {"最多完成局数": "4"}),
        ("3v3", {"地图": "普通"}),
        ("bounty", {"执行方式": "创建队伍"}),
        ("treasure", {"等待队伍秒数": "90"}),
        ("weekly_summon", {"召令等级": "SS"}),
        ("weekly_prepare", {"等待队伍秒数": "60"}),
    ],
)
def test_unknown_gameplay_options_are_rejected(task, options):
    with pytest.raises(ValueError, match="玩法|选项"):
        resolve_gameplay(task, options)


@pytest.mark.parametrize("runs", [1, 2, 3, 10, 30])
def test_family_total_runs_reach_catalog_callback_and_runtime_cap_without_resources(runs):
    from ninja_daily.runtime import gameplay_task_cap

    catalog = {item["id"]: item for item in load_catalog(ROOT)}
    assert catalog["weekly_prepare"]["options"]["最多完成局数"] == ["1", "2", "3", "10", "30"]
    assert catalog["weekly_prepare"]["requires_budget"] is False
    assert resolve_gameplay("weekly_prepare", {}) == {"mode": "bounded_basic", "max_runs": 1}
    item = prepare_task(ROOT, "weekly_prepare", {"最多完成局数": str(runs)}, {})
    assert item["state"] == "ready"
    callback = item["overrides"][item["entry"]]["action"]["param"]["custom_action_param"]
    assert validate_callback_plan(callback) == {
        "task": "weekly_prepare", "mode": "bounded_basic", "max_runs": runs,
    }
    assert gameplay_task_cap(item["gameplay"]) >= 60 + runs * 180


@pytest.mark.parametrize("runs", [0, 4, 9, 11, 29, 31, True, 10.0])
def test_family_callback_run_cap_rejects_values_outside_explicit_choices(runs):
    with pytest.raises(ValueError, match="回调"):
        validate_callback_plan({"task": "weekly_prepare", "mode": "bounded_basic", "max_runs": runs})


@pytest.mark.parametrize("task", ["3v3", "narrow", "bounty", "treasure", "weekly_summon", "weekly_summon_ssplus", "weekly_abyss"])
def test_family_extended_runs_do_not_expand_other_modes(task):
    with pytest.raises(ValueError, match="玩法|选项"):
        resolve_gameplay(task, {"最多完成局数": "10"})
    resolved = resolve_gameplay(task, {})
    with pytest.raises(ValueError, match="回调"):
        validate_callback_plan({"task": task, **resolved, "max_runs": 10})


@pytest.mark.parametrize("selection,mode", [
    ("公开队伍试运行", "public"),
    ("加入公开队伍（实验）", "public_general"),
])
def test_bounty_public_modes_accept_four_runs_and_reject_five(selection, mode):
    options = {"执行方式": selection, "最多完成局数": "4", "等待队伍秒数": "30"}
    resolved = {"mode": mode, "max_runs": 4, "room_wait_seconds": 30}
    assert resolve_gameplay("bounty", options) == resolved
    assert validate_callback_plan({"task": "bounty", **resolved}) == {"task": "bounty", **resolved}
    with pytest.raises(ValueError, match="回调"):
        validate_callback_plan({"task": "bounty", **resolved, "max_runs": 5})

    item = prepare_task(ROOT, "bounty", options, {})
    if mode == "public":
        assert item["state"] == "ready" and item["trial"] == resolved
    else:
        assert item["state"] == "ready" and item["gameplay"] == resolved


def test_callback_plan_rejects_missing_extra_or_untrusted_resolved_values():
    valid = {"task": "narrow", "mode": "public", "max_runs": 1, "room_wait_seconds": 60}
    for invalid in (
        {key: value for key, value in valid.items() if key != "mode"},
        {**valid, "invite": True},
        {**valid, "max_runs": 4},
        {**valid, "mode": "upstream_timeline"},
    ):
        with pytest.raises(ValueError, match="回调"):
            validate_callback_plan(invalid)


def test_3v3_callback_rejects_unknown_mode_or_any_changed_closed_map_plan():
    beginner = {
        "task": "3v3", "mode": "beginner_public", "max_runs": 1,
        "room_wait_seconds": 60,
        "maps": ["樱之谷", "暗之狱", "鸦之巢", "雾隐湖", "炎之窟"],
    }
    assert validate_callback_plan(beginner) == beginner
    for invalid in (
        {**beginner, "mode": "ordinary_public"},
        {**beginner, "mode": "public"},
        {**beginner, "maps": ["樱之谷", "暗之狱", "鸦之巢"]},
        {**beginner, "maps": ["樱之谷", "暗之狱", "鸦之巢", "炎之窟"]},
        {**beginner, "difficulty": "新手"},
    ):
        with pytest.raises(ValueError, match="回调"):
            validate_callback_plan(invalid)


@pytest.mark.parametrize("wait", [30.0, 60.0, 120.0])
def test_callback_plan_rejects_float_wait_values(wait):
    with pytest.raises(ValueError, match="回调"):
        validate_callback_plan({
            "task": "narrow", "mode": "public", "max_runs": 1,
            "room_wait_seconds": wait,
        })


def test_shop_is_fixed_off_by_default_and_exact_when_enabled():
    catalog = {item["id"]: item for item in load_catalog(ROOT)}
    assert catalog["shop"]["options"] == {
        "购买方式": ["不购买", "D级悬赏奖册 ×1（3000忍币）", "风锤 ×3（6000忍币）", "雷锤 ×3（6000忍币）"],
        "最多购买件数": ["1"],
    }
    assert catalog["shop"]["requires_budget"] is True
    assert "shop" not in resolve_resource_plan({})

    options = {"shop": {"购买方式": "D级悬赏奖册 ×1（3000忍币）", "最多购买件数": "1"}}
    assert resolve_resource_plan(options)["shop"] == ("coins", 3000, 1, "shop_d_book", None)
    ledger = BudgetLedger({"coins": 3000}, plan=resolve_resource_plan(options))
    ledger.reserve("shop", "coins", 3000)
    with pytest.raises(ValueError, match="次数"):
        ledger.reserve("shop", "coins", 3000)

    for invalid in (
        {"shop": {"购买方式": "雷纹石 ×1（5000忍币）", "最多购买件数": "1"}},
        {"shop": {"购买方式": "D级悬赏奖册 ×1（3000忍币）", "最多购买件数": "2"}},
        {"shop": {"购买方式": "D级悬赏奖册 ×1（3000忍币）", "价格": "3000"}},
    ):
        with pytest.raises(ValueError, match="商店"):
            resolve_resource_plan(invalid)


def test_arena_candidate_plan_uses_one_ordinary_rice_per_selected_run_cap():
    options = {"arena": {"最多完成局数": "3"}}
    plan = resolve_resource_plan(options)
    assert plan["arena"] == ("rice", 1, 3, "arena_start", "select_ordinary_rice")
    ledger = BudgetLedger({"rice": 3}, plan=plan)
    for _ in range(3):
        ledger.reserve("arena", "rice", 1)
    with pytest.raises(ValueError, match="次数"):
        ledger.reserve("arena", "rice", 1)


@pytest.mark.parametrize('zero_scope', ['run', 'daily'])
def test_run_and_daily_zero_budget_preflight_skip_before_engine(tmp_path, monkeypatch, zero_scope):
    from ninja_daily import runtime
    from ninja_daily.resource_actions import ResourceFlow
    from types import SimpleNamespace

    class Bridge:
        def isStopped(self): return False
        def onStatus(self, value): pass

    limits = {'rice': 5, 'patrol_rations': 2, 'coins': 3000}
    budgets = {} if zero_scope == 'run' else limits
    daily_budgets = {} if zero_scope == 'daily' else limits
    monkeypatch.setattr(runtime, "Engine", lambda *args, **kwargs: pytest.fail("other zero-budget tasks must not create an engine"))
    request = {'tasks': ['patrol', 'house_training', 'arena', 'shop'],
               'options': {'shop': {'购买方式': 'D级悬赏奖册 ×1（3000忍币）'}},
               'budgets': budgets, 'daily_budgets': daily_budgets}
    report = json.loads(api.run(ROOT, "unused", Bridge(), json.dumps(request), str(tmp_path/'other')))
    assert [row['state'] for row in report['results']] == ['skipped'] * 4

    dispatched = []; claims = []
    class RecoveryEngine:
        def __init__(self, *args, ledger=None, journal=None, **kwargs):
            self.ledger = ledger; self.journal = journal
        def execute(self, item):
            assert item['id'] == 'village' and item['recovery_only'] is True
            action = item['overrides'][item['entry']]['action']['param']
            assert action == {'custom_action': 'BudgetedResourceFlow',
                              'custom_action_param': {'task': 'village', 'recovery_only': True}}
            dispatched.append(action['custom_action_param'])
            def claim(task):
                claims.append(task); pytest.fail('zero-cap village cannot enter a generic claim flow')
            session = SimpleNamespace(ready=lambda *args: None, capture=lambda: 'unrelated page',
                click=lambda *args: pytest.fail('unrelated page cannot authorize a gesture'),
                block_gestures=lambda reason: None)
            flow = ResourceFlow(session, self.ledger,
                lambda *args: SimpleNamespace(hit=False, box=None), journal=self.journal, pause=lambda: None)
            outcome = flow.run('village', claim, recovery_only=True)
            return dict(id=item['id'], name=item['name'], **outcome)
    monkeypatch.setattr(runtime, 'Engine', RecoveryEngine)
    request = {'tasks': ['village'], 'budgets': budgets, 'daily_budgets': daily_budgets}
    report = json.loads(api.run(ROOT, "unused", Bridge(), json.dumps(request), str(tmp_path/'village')))
    assert report["results"][0]["state"] == "skipped"
    assert dispatched == [{'task': 'village', 'recovery_only': True}] and not claims
    assert not report['budget']['actions'] and not any(report['budget']['reserved'].values())
    assert not any(report['daily_budget']['reserved'].values()) and not report['journal']['receipts']

    with pytest.raises(ValueError, match="预算"):
        BudgetLedger({"rice": 0}, plan=resolve_resource_plan({"arena": {"最多完成局数": "1"}})).available("arena")


def test_shop_daily_authorization_is_one_across_runs_and_preflight_is_read_only(tmp_path):
    options = {"shop": {"购买方式": "D级悬赏奖册 ×1（3000忍币）", "最多购买件数": "1"}}
    request = {"tasks": ["shop"], "options": options, "daily_budgets": {"coins": 6000}}
    journal = Journal(tmp_path, now=lambda: at("2026-09-07T12:00:00+08:00"))
    first = journal.start_run(request)
    journal.available(first["run_id"], "shop", "coins", 3000, request["daily_budgets"])
    assert journal.daily_snapshot()["reserved"]["coins"] == 0
    journal.reserve(first["run_id"], "shop", "coins", 3000, request["daily_budgets"])
    journal.finish_run(first["run_id"], [])

    second = journal.start_run(request)
    before = deepcopy(journal.data)
    with pytest.raises(ValueError, match="今日|次数"):
        journal.available(second["run_id"], "shop", "coins", 3000, request["daily_budgets"])
    assert journal.data == before


def test_journal_v1_accepts_exact_shop_action_and_rejects_other_shop_prices(tmp_path):
    base = {
        "version": 1, "active_run": None, "recent_runs": [], "receipts": [],
        "days": {"2026-09-07": {
            "tasks": {},
            "daily_reserved": {"rice": 0, "buns": 0, "coins": 3000, "patrol_rations": 0},
            "actions": [{
                "run_id": "a" * 32, "task": "shop", "resource": "coins", "amount": 3000,
                "reserved_at": "2026-09-07T12:00:00+08:00",
            }],
        }},
    }
    path = tmp_path / "daily-journal.json"
    path.write_text(json.dumps(base), encoding="utf-8")
    assert Journal(tmp_path, recover=False).daily_snapshot("2026-09-07")["reserved"]["coins"] == 3000
    base["days"]["2026-09-07"]["daily_reserved"]["coins"] = 2999
    base["days"]["2026-09-07"]["actions"][0]["amount"] = 2999
    path.write_text(json.dumps(base), encoding="utf-8")
    with pytest.raises(ValueError, match="日志"):
        Journal(tmp_path, recover=False)


def test_reserved_shop_is_never_selected_for_automatic_retry():
    options = {"shop": {"购买方式": "D级悬赏奖册 ×1（3000忍币）", "最多购买件数": "1"}}
    request = {"tasks": ["shop", "mail"], "options": options, "budgets": {"coins": 6000}}
    ledger = BudgetLedger(request["budgets"], plan=resolve_resource_plan(options))
    ledger.reserve("shop", "coins", 3000)
    report = {"results": [result("shop", "failed"), result("mail", "failed")], "budget": ledger.snapshot()}
    retried = retry_request(request, report)
    assert retried["tasks"] == ["mail"]
    assert retried["options"] == {}
    assert retried["budgets"]["coins"] == 3000


def test_unreserved_shop_failure_remains_retryable_with_same_exact_plan():
    options = {"shop": {"购买方式": "D级悬赏奖册 ×1（3000忍币）", "最多购买件数": "1"}}
    request = {"tasks": ["shop"], "options": options, "budgets": {"coins": 3000}}
    ledger = BudgetLedger(request["budgets"], plan=resolve_resource_plan(options))
    retried = retry_request(request, {"results": [result("shop", "failed")], "budget": ledger.snapshot()})
    assert retried == {"tasks": ["shop"], "options": options,
                       "budgets": {"rice": 0, "buns": 0, "coins": 3000, "patrol_rations": 0}}


def test_request_capacity_allows_weekly_expansion_but_remains_bounded():
    assert len(validate_request({"tasks": ["task_%02d" % i for i in range(32)]})["tasks"]) == 32
    with pytest.raises(ValueError, match="32"):
        validate_request({"tasks": ["task_%02d" % i for i in range(33)]})
