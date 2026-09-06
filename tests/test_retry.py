import json
from copy import deepcopy

import pytest

from ninja_daily import api
from ninja_daily.retry import retry_request


def row(id_, state, *, unstarted=False):
    value = {"id": id_, "name": id_, "state": state, "reason": "test", "evidence": []}
    if unstarted:
        value["unstarted"] = True
    return value


def test_failed_and_explicitly_unstarted_items_keep_submitted_order():
    request = {"tasks": ["launch", "mail", "rank", "quiz"]}
    report = {"results": [
        row("quiz", "skipped", unstarted=True),
        row("launch", "completed"),
        row("rank", "failed"),
        row("mail", "checked_unverified"),
    ]}

    assert retry_request(request, report) == {"tasks": ["rank", "quiz"]}


def test_stopped_item_is_retryable():
    request = {"tasks": ["mail", "quiz"]}
    report = {"results": [row("mail", "stopped"), row("quiz", "skipped", unstarted=True)]}

    assert retry_request(request, report)["tasks"] == ["mail", "quiz"]


def test_completed_checked_blocked_and_ordinary_skipped_items_are_excluded():
    request = {"tasks": ["launch", "mail", "rank", "arena"]}
    report = {"results": [
        row("launch", "completed"),
        row("mail", "checked_unverified"),
        row("rank", "blocked"),
        row("arena", "skipped"),
    ]}

    assert retry_request(request, report) is None


@pytest.mark.parametrize("report", [
    {"results": [row("mail", "failed"), row("quiz", "failed")]},
    {"results": [row("mail", "failed"), row("mail", "failed")]},
    {"results": [row("mail", "failed")]},
])
def test_report_ids_must_match_current_request_exactly_and_be_unique(report):
    with pytest.raises(ValueError):
        retry_request({"tasks": ["mail", "rank"]}, report)


def test_selected_options_budgets_and_viewport_are_preserved_without_mutation():
    request = {
        "tasks": ["summon", "mail"],
        "options": {"summon": {"忍币召唤白银武库": "No"}},
        "budgets": {"rice": 7, "buns": 0, "coins": 0},
        "viewport": [120, 0, 1280, 720],
    }
    report = {"results": [row("summon", "failed"), row("mail", "completed")]}
    original_request, original_report = deepcopy(request), deepcopy(report)

    retried = retry_request(request, report)

    assert retried == {
        "tasks": ["summon"],
        "options": {"summon": {"忍币召唤白银武库": "No"}},
        "budgets": {"rice": 7, "buns": 0, "coins": 0},
        "viewport": [120, 0, 1280, 720],
    }
    assert request == original_request
    assert report == original_report


def test_options_for_non_retryable_tasks_are_removed_and_result_is_revalidated():
    request = {
        "tasks": ["summon", "mail"],
        "options": {"summon": {"忍币召唤白银武库": "No"}},
    }
    report = {"results": [row("summon", "completed"), row("mail", "failed")]}

    assert retry_request(request, report) == {"tasks": ["mail"], "options": {}}


def test_invalid_request_and_invalid_unstarted_marker_are_rejected():
    with pytest.raises(ValueError, match="选项"):
        retry_request(
            {"tasks": ["mail"], "options": {"rank": {}}},
            {"results": [row("mail", "failed")]},
        )
    invalid = row("mail", "completed")
    invalid["unstarted"] = True
    with pytest.raises(ValueError, match="未开始"):
        retry_request({"tasks": ["mail"]}, {"results": [invalid]})


def test_json_wrapper_rejects_corruption_reports_empty_and_never_runs(monkeypatch):
    monkeypatch.setattr(api, "run", lambda *args: pytest.fail("retry preparation must not start a run"))

    corrupt = json.loads(api.retry('{', '{}'))
    empty = json.loads(api.retry(
        json.dumps({"tasks": ["mail"]}),
        json.dumps({"results": [row("mail", "completed")]})
    ))
    ready = json.loads(api.retry(
        json.dumps({"tasks": ["mail"]}),
        json.dumps({"results": [row("mail", "failed")]})
    ))

    assert corrupt["state"] == "failed" and "重试记录" in corrupt["message"]
    assert empty == {
        "state": "empty",
        "message": "上次运行没有失败、停止或未开始的项目。",
        "candidates": [],
    }
    assert ready["state"] == "ready"
    assert ready["request"] == {"tasks": ["mail"]}
    assert ready["candidates"] == ["mail"]


def test_api_marks_appended_results_with_explicit_unstarted_flag(monkeypatch):
    from ninja_daily import runtime

    class Bridge:
        def isStopped(self): return False
        def onStatus(self, value): pass

    class Engine:
        def __init__(self, *args, **kwargs): pass
        def execute(self, item):
            return row(item["id"], "failed")

    monkeypatch.setattr(runtime, "Engine", Engine)
    result = json.loads(api.run("vendor/mr3a", "unused", Bridge(), '{"tasks":["mail","rank"]}'))

    assert result["results"][1]["id"] == "rank"
    assert result["results"][1]["state"] == "skipped"
    assert result["results"][1]["unstarted"] is True


def test_stop_before_unsupported_items_does_not_make_them_retryable():
    class StoppedBridge:
        def isStopped(self): return True
        def onStatus(self, value): pass

    request = {"tasks": ["arena", "patrol", "mail"]}
    result = json.loads(api.run("vendor/mr3a", "unused", StoppedBridge(), json.dumps(request)))
    rows = {item["id"]: item for item in result["results"]}

    assert rows["arena"]["state"] == "blocked" and "unstarted" not in rows["arena"]
    assert rows["patrol"]["state"] == "skipped" and "unstarted" not in rows["patrol"]
    assert rows["mail"]["state"] == "skipped" and rows["mail"]["unstarted"] is True
    assert retry_request(request, result) == {"tasks": ["mail"], 'budgets':{'rice':0,'buns':0,'coins':0,'patrol_rations':0}}
