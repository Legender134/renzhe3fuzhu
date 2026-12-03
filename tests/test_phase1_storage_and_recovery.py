"""Phase 1 regression tests: journal phases, receipt pinning, reason codes, janitor, pool, fonts."""
from __future__ import annotations

import datetime as dt
import hashlib
import json
import os
from pathlib import Path
from types import SimpleNamespace
import pytest

from ninja_daily import api, arena_result_recovery, blood_cut_in, reason_codes, storage_janitor
from ninja_daily.journal import Journal
from ninja_daily.visual_flow import FlowStopped


TZ = dt.timezone(dt.timedelta(hours=8))


def _fixed_clock(start_seconds: int = 0):
    base = dt.datetime(2026, 10, 15, 10, 0, 0, tzinfo=TZ)
    offset = [start_seconds]

    def now():
        val = base + dt.timedelta(seconds=offset[0])
        offset[0] += 5
        return val

    return now


# ---------------------------------------------------------------------------
# 1. Journal task delivery phases & crash recovery
# ---------------------------------------------------------------------------

def test_journal_crash_recovery_marks_started_task_failed_and_unstarted_skipped(tmp_path):
    clock = _fixed_clock()
    j1 = Journal(tmp_path, now=clock)
    req = {"tasks": ["mail", "arena", "shop"], "options": {}, "budgets": {"coins": 0, "rice": 0, "buns": 0, "patrol_rations": 0}}
    run = j1.start_run(req)
    assert run["started_tasks"] == []

    # mail completed cleanly; arena started and crashed mid-flight; shop never started.
    j1.mark_task_started(run["run_id"], "mail")
    j1.record_outcome(run["run_id"], {"id": "mail", "name": "邮件", "state": "completed", "reason": "ok", "evidence": []})
    j1.mark_task_started(run["run_id"], "arena")

    # Simulate process crash and fresh Journal reload.
    j2 = Journal(tmp_path, now=clock)
    assert j2.data["active_run"] is None
    archived = j2.data["recent_runs"][-1]
    assert archived["state"] == "interrupted"
    assert "started_tasks" not in archived

    by_id = {row["id"]: row for row in archived["results"]}
    assert by_id["mail"]["state"] == "completed"
    assert by_id["arena"]["state"] == "failed"
    assert by_id["arena"].get("unstarted") is None
    assert by_id["arena"]["reason_code"] == reason_codes.TASK_INTERRUPTED_IN_FLIGHT
    assert by_id["shop"]["state"] == "skipped"
    assert by_id["shop"]["unstarted"] is True


def test_journal_crash_recovery_infers_started_task_from_legacy_journal_receipts(tmp_path):
    clock = _fixed_clock()
    j1 = Journal(tmp_path, now=clock)
    req = {"tasks": ["arena", "shop"], "options": {}, "budgets": {"coins": 0, "rice": 0, "buns": 0, "patrol_rations": 0}}
    run = j1.start_run(req)
    j1.record_receipt("arena", b"fake-png-bytes", "reward")

    # Strip started_tasks from on-disk JSON to mimic a pre-Phase-1 v1 journal crash.
    raw = json.loads((tmp_path / "daily-journal.json").read_text("utf-8"))
    raw["active_run"].pop("started_tasks", None)
    (tmp_path / "daily-journal.json").write_text(json.dumps(raw, ensure_ascii=False), "utf-8")

    j2 = Journal(tmp_path, now=clock)
    by_id = {row["id"]: row for row in j2.data["recent_runs"][-1]["results"]}
    assert by_id["arena"]["state"] == "failed"
    assert by_id["arena"].get("unstarted") is None
    assert by_id["arena"]["reason_code"] == reason_codes.TASK_INTERRUPTED_IN_FLIGHT
    assert by_id["shop"]["state"] == "skipped"
    assert by_id["shop"]["unstarted"] is True


# ---------------------------------------------------------------------------
# 2. Receipt pinning against >40 receipt eviction
# ---------------------------------------------------------------------------

def test_journal_receipt_pinning_preserves_pending_recovery_receipt_past_40_limit(tmp_path):
    clock = _fixed_clock()
    j = Journal(tmp_path, now=clock)
    req = {"tasks": ["arena", "mail"], "options": {}, "budgets": {"coins": 0, "rice": 0, "buns": 0, "patrol_rations": 0}}
    run = j.start_run(req)

    pinned = j.record_receipt("arena", b"pinned-receipt-payload", "reward")
    marker_path = tmp_path / "arena-result-recovery-pending.json"
    marker_path.write_text(
        json.dumps({"version": 1, "status": "chest_confirmed", "receipt": pinned}, ensure_ascii=False),
        "utf-8",
    )

    for idx in range(45):
        j.record_receipt("mail", f"other-{idx}".encode(), "reward")

    assert len(j.data["receipts"]) == 40
    paths = [r["path"] for r in j.data["receipts"]]
    assert pinned["path"] in paths

    # Once marker completes, the old receipt is no longer pinned and gets evicted.
    marker_path.write_text(
        json.dumps({"version": 1, "status": "completed", "receipt": pinned}, ensure_ascii=False),
        "utf-8",
    )
    j.record_receipt("mail", b"post-complete-eviction", "reward")
    assert len(j.data["receipts"]) == 40
    assert pinned["path"] not in [r["path"] for r in j.data["receipts"]]


def test_journal_receipt_pinning_ignores_prior_receipts_and_pins_crash_window_receipt(tmp_path):
    clock = _fixed_clock()
    j = Journal(tmp_path, now=clock)
    req = {"tasks": ["arena", "mail"], "options": {}, "budgets": {"coins": 0, "rice": 0, "buns": 0, "patrol_rations": 0}}
    run = j.start_run(req)

    old_prior = j.record_receipt("mail", b"old-prior", "reward")
    crash_window = j.record_receipt("arena", b"crash-window-reward", "reward")

    # Simulate arena-daily-pending.json saved before record_receipt updated pending["receipt"].
    (tmp_path / "arena-daily-pending.json").write_text(
        json.dumps(
            {
                "version": 1,
                "status": "saving_receipt",
                "receipt": None,
                "receipt_run": run["run_id"],
                "prior_receipts": [old_prior["path"]],
            },
            ensure_ascii=False,
        ),
        "utf-8",
    )

    for idx in range(44):
        j.record_receipt("mail", f"filler-{idx}".encode(), "reward")

    paths = [r["path"] for r in j.data["receipts"]]
    assert len(paths) == 40
    assert crash_window["path"] in paths
    assert old_prior["path"] not in paths


# ---------------------------------------------------------------------------
# 3. Reason codes & relaxed multi-task arena_result_recovery
# ---------------------------------------------------------------------------

def _make_recovery_flow(tmp_path, *, tasks, results, classic_ration=False, extra_recent_runs=()):
    day = "2026-10-15"
    src_run_id = "a" * 32
    cur_run_id = "b" * 32
    diag_rel = f"diagnostics/{src_run_id}-{'c' * 32}.png"
    diag_path = tmp_path / diag_rel
    diag_path.parent.mkdir(parents=True, exist_ok=True)
    payload = b"\x89PNG\r\n\x1a\ndiagnostic-frame-bytes"
    diag_path.write_bytes(payload)
    sha = hashlib.sha256(payload).hexdigest()

    for row in results:
        if row.get("id") == "arena":
            row.setdefault("evidence", []).extend(
                [
                    {"kind": "run_counts", "started_runs": 1, "completed_runs": 0},
                    {"kind": "basic_attempts", "success": True, "attempts": {"jump": 2}},
                    {
                        "kind": "diagnostic",
                        "name": "玩法_last_frame",
                        "run_id": src_run_id,
                        "path": diag_rel,
                        "sha256": sha,
                        "created_at": "2026-10-15T10:01:00+08:00",
                    },
                ]
            )

    source_run = {
        "run_id": src_run_id,
        "day": day,
        "state": "failed",
        "started_at": "2026-10-15T10:00:00+08:00",
        "finished_at": "2026-10-15T10:02:00+08:00",
        "request": {"tasks": list(tasks), "options": {}, "budgets": {}},
        "results": results,
    }
    journal = SimpleNamespace(
        root=tmp_path,
        current_day=lambda: day,
        record_diagnostic=lambda image: None,
        record_receipt=lambda task_id, image, label: None,
        data={
            "active_run": {
                "run_id": cur_run_id,
                "day": day,
                "state": "running",
                "started_at": "2026-10-15T10:05:00+08:00",
                "request": {"tasks": ["arena"]},
            },
            "recent_runs": [source_run, *extra_recent_runs],
            "receipts": [],
        },
    )
    return SimpleNamespace(journal=journal), day, cur_run_id, src_run_id


def test_arena_recovery_accepts_multitask_preset_with_reason_code_or_legacy_reason(tmp_path):
    # Case A: multi-task preset with stable reason_code (even if Chinese prose changed).
    flow, day, cur_id, src_id = _make_recovery_flow(
        tmp_path,
        tasks=["mail", "arena", "shop"],
        results=[
            {"id": "mail", "name": "邮件", "state": "completed", "reason": "ok", "evidence": []},
            {
                "id": "arena",
                "name": "竞技场",
                "state": "failed",
                "reason": "更新后的中文文案",
                "reason_code": reason_codes.ARENA_UNKNOWN_BATTLE_STOP,
                "evidence": [],
            },
            {"id": "shop", "name": "商店", "state": "skipped", "reason": "未开始", "evidence": [], "unstarted": True},
        ],
    )
    assert arena_result_recovery._source(flow) == (day, cur_id, src_id)

    # Case B: legacy run with no reason_code and exact legacy Chinese prose still accepted.
    flow_legacy, day2, cur_id2, src_id2 = _make_recovery_flow(
        tmp_path,
        tasks=["mail", "arena", "shop"],
        results=[
            {"id": "mail", "name": "邮件", "state": "completed", "reason": "ok", "evidence": []},
            {
                "id": "arena",
                "name": "竞技场",
                "state": "failed",
                "reason": "战斗页面未知，已停止后续动作。",
                "evidence": [],
            },
            {"id": "shop", "name": "商店", "state": "skipped", "reason": "未开始", "evidence": [], "unstarted": True},
        ],
    )
    assert arena_result_recovery._source(flow_legacy) == (day2, cur_id2, src_id2)


def test_arena_recovery_rejects_started_trailing_task_and_wrong_reason_code(tmp_path):
    # Trailing task "shop" actually started -> MUST reject!
    flow_trailing, _, _, _ = _make_recovery_flow(
        tmp_path,
        tasks=["mail", "arena", "shop"],
        results=[
            {"id": "mail", "name": "邮件", "state": "completed", "reason": "ok", "evidence": []},
            {
                "id": "arena",
                "name": "竞技场",
                "state": "failed",
                "reason": "战斗页面未知，已停止后续动作。",
                "reason_code": reason_codes.ARENA_UNKNOWN_BATTLE_STOP,
                "evidence": [],
            },
            {"id": "shop", "name": "商店", "state": "failed", "reason": "ran", "evidence": []},
        ],
    )
    with pytest.raises(FlowStopped, match="后续任务已启动"):
        arena_result_recovery._source(flow_trailing)

    # Wrong reason_code takes precedence over matching legacy prose -> MUST reject!
    flow_wrong_code, _, _, _ = _make_recovery_flow(
        tmp_path,
        tasks=["arena"],
        results=[
            {
                "id": "arena",
                "name": "竞技场",
                "state": "failed",
                "reason": "战斗页面未知，已停止后续动作。",
                "reason_code": reason_codes.ARENA_RESULT_CONFLICT_STOP,
                "evidence": [],
            }
        ],
    )
    with pytest.raises(FlowStopped, match="未知战斗停止"):
        arena_result_recovery._source(flow_wrong_code)


def test_ration_home_source_allows_multitask_unstarted_trailing_and_rejects_started_trailing(tmp_path):
    day = "2026-10-15"
    src_id = "a" * 32
    rec_id = "d" * 32
    cur_id = "e" * 32
    receipt = {
        "run_id": rec_id,
        "task_id": "arena",
        "label": "reward",
        "path": f"receipts/arena-{'1' * 32}.png",
        "created_at": "2026-10-15T10:03:10+08:00",
    }
    marker = {"source_run": src_id, "recovery_run": rec_id, "receipt": receipt}

    def build_flow(trailing_result):
        return SimpleNamespace(
            journal=SimpleNamespace(
                root=tmp_path,
                data={
                    "active_run": {"run_id": cur_id, "day": day, "started_at": "2026-10-15T10:06:00+08:00"},
                    "recent_runs": [
                        {"run_id": src_id, "finished_at": "2026-10-15T10:02:00+08:00"},
                        {
                            "run_id": rec_id,
                            "day": day,
                            "state": "failed",
                            "started_at": "2026-10-15T10:03:00+08:00",
                            "finished_at": "2026-10-15T10:04:00+08:00",
                            "request": {"tasks": ["mail", "arena", "shop"]},
                            "results": [
                                {"id": "mail", "name": "邮件", "state": "completed", "reason": "ok", "evidence": []},
                                {
                                    "id": "arena",
                                    "name": "竞技场",
                                    "state": "skipped",
                                    "reason": "运行已中断，未开始此项。",
                                    "evidence": [],
                                    "unstarted": True,
                                },
                                trailing_result,
                            ],
                            "receipts": [receipt],
                        },
                    ],
                },
            )
        )

    # Trailing shop unstarted -> accepted.
    arena_result_recovery._ration_home_source(
        build_flow({"id": "shop", "name": "商店", "state": "skipped", "reason": "未开始", "evidence": [], "unstarted": True}),
        marker,
        day,
    )

    # Trailing shop started -> rejected.
    with pytest.raises(FlowStopped, match="尚未开始"):
        arena_result_recovery._ration_home_source(
            build_flow({"id": "shop", "name": "商店", "state": "completed", "reason": "ok", "evidence": []}),
            marker,
            day,
        )

    # Trailing shop already marked journal_completed -> accepted as explicit nonexecution.
    arena_result_recovery._ration_home_source(
        build_flow({"id": "shop", "name": "商店", "state": "skipped", "reason": "今日本地记录已完成。", "evidence": [], "journal_completed": True}),
        marker,
        day,
    )

    # Missing trailing shop row -> rejected (no evidence that shop never started).
    missing_trailing_flow = build_flow({"id": "shop", "name": "商店", "state": "skipped", "reason": "未开始", "evidence": [], "unstarted": True})
    missing_trailing_flow.journal.data["recent_runs"][1]["results"] = [
        r for r in missing_trailing_flow.journal.data["recent_runs"][1]["results"] if r["id"] != "shop"
    ]
    with pytest.raises(FlowStopped, match="尚未开始"):
        arena_result_recovery._ration_home_source(missing_trailing_flow, marker, day)


def test_arena_recovery_rejects_missing_trailing_row_and_accepts_journal_completed(tmp_path):
    # Missing trailing "shop" row must be rejected by _source().
    flow_missing, _, _, _ = _make_recovery_flow(
        tmp_path,
        tasks=["mail", "arena", "shop"],
        results=[
            {"id": "mail", "name": "邮件", "state": "completed", "reason": "ok", "evidence": []},
            {
                "id": "arena",
                "name": "竞技场",
                "state": "failed",
                "reason": "战斗页面未知，已停止后续动作。",
                "reason_code": reason_codes.ARENA_UNKNOWN_BATTLE_STOP,
                "evidence": [],
            },
        ],
    )
    with pytest.raises(FlowStopped, match="缺少未执行证明"):
        arena_result_recovery._source(flow_missing)

    # Trailing "shop" skipped via skip_completed (journal_completed=True) must be accepted.
    flow_jc, day, cur_id, src_id = _make_recovery_flow(
        tmp_path,
        tasks=["mail", "arena", "shop"],
        results=[
            {"id": "mail", "name": "邮件", "state": "completed", "reason": "ok", "evidence": []},
            {
                "id": "arena",
                "name": "竞技场",
                "state": "failed",
                "reason": "战斗页面未知，已停止后续动作。",
                "reason_code": reason_codes.ARENA_UNKNOWN_BATTLE_STOP,
                "evidence": [],
            },
            {
                "id": "shop",
                "name": "商店",
                "state": "skipped",
                "reason": "今日本地记录已完成。",
                "evidence": [],
                "journal_completed": True,
            },
        ],
    )
    assert arena_result_recovery._source(flow_jc) == (day, cur_id, src_id)

    # api._append_unstarted() must preserve journal_completed=True on skipped trailing items.
    results = []
    api._append_unstarted(
        [
            {"id": "shop", "name": "商店", "state": "skipped", "reason": "今日本地记录已完成。", "journal_completed": True},
            {"id": "mail", "name": "邮件", "state": "ready", "reason": ""},
        ],
        results,
        "已停止",
    )
    by_id = {row["id"]: row for row in results}
    assert by_id["shop"]["journal_completed"] is True
    assert by_id["mail"]["unstarted"] is True


def test_record_receipt_aborts_cleanly_when_pending_marker_unreadable_at_eviction(tmp_path):
    clock = _fixed_clock()
    j = Journal(tmp_path, now=clock)
    req = {"tasks": ["arena", "mail"], "options": {}, "budgets": {"coins": 0, "rice": 0, "buns": 0, "patrol_rations": 0}}
    j.start_run(req)
    for idx in range(40):
        j.record_receipt("mail", f"seed-{idx}".encode(), "reward")

    # Corrupt pending marker before receipt #41 triggers eviction.
    (tmp_path / "arena-result-recovery-pending.json").write_text("{corrupt", "utf-8")
    before_receipts = list(j.data["receipts"])
    before_files = set((tmp_path / "receipts").iterdir())

    with pytest.raises(RuntimeError, match="待恢复标记不可读"):
        j.record_receipt("mail", b"receipt-41", "reward")

    assert j.data["receipts"] == before_receipts
    assert set((tmp_path / "receipts").iterdir()) == before_files


# ---------------------------------------------------------------------------
# 4. Storage janitor & api.cleanup_storage
# ---------------------------------------------------------------------------

def test_storage_janitor_prunes_orphans_and_preserves_all_referenced_files(tmp_path):
    daily_root = tmp_path / "daily"
    reports_dir = tmp_path / "reports"
    state_dir = tmp_path / "state"
    daily_root.mkdir()
    reports_dir.mkdir()
    state_dir.mkdir()

    # Create a schema-valid v1 Journal with an active run, one journal receipt, and one recent diagnostic.
    clock = _fixed_clock()
    j = Journal(daily_root, now=clock)
    req = {"tasks": ["arena", "mail"], "options": {}, "budgets": {"coins": 0, "rice": 0, "buns": 0, "patrol_rations": 0}}
    run1 = j.start_run(req)
    d_journal = f"diagnostics/{run1['run_id']}-{'1' * 32}.png"
    (daily_root / "diagnostics").mkdir(parents=True, exist_ok=True)
    (daily_root / d_journal).write_bytes(b"diag-bytes")
    j.finish_run(
        run1["run_id"],
        [{"id": "arena", "name": "竞技场", "state": "failed", "reason": "err", "evidence": [{"path": d_journal}]}],
        state="failed",
    )
    run2 = j.start_run(req)
    active_run_id = run2["run_id"]
    r_journal = j.record_receipt("arena", b"journal-receipt", "reward")["path"]

    history_dir = daily_root / "arena-daily-history"
    history_dir.mkdir()

    r_pending = f"receipts/arena-{'2' * 32}.png"
    r_history = f"receipts/arena-{'3' * 32}.png"
    r_report = f"receipts/arena-{'5' * 32}.png"
    r_last_report = f"receipts/arena-{'6' * 32}.png"
    r_orphan = f"receipts/mail-{'4' * 32}.png"
    for rel in (r_pending, r_history, r_report, r_last_report, r_orphan):
        (daily_root / rel).write_bytes(b"receipt-bytes")

    v3_source_run = "e" * 32
    d_active = f"diagnostics/{active_run_id}-{'2' * 32}.png"
    d_3v3 = f"diagnostics/{v3_source_run}-{'3' * 32}.png"
    d_old1 = f"diagnostics/{'b' * 32}-{'4' * 32}.png"
    d_old2 = f"diagnostics/{'b' * 32}-{'5' * 32}.png"
    d_new = f"diagnostics/{'b' * 32}-{'6' * 32}.png"
    for idx, rel in enumerate((d_active, d_3v3, d_old1, d_old2, d_new), start=1):
        p = daily_root / rel
        p.write_bytes(b"diag-bytes")
        ts = 1_700_000_000 + idx * 10
        os.utime(p, (ts, ts))

    (daily_root / "arena-result-recovery-pending.json").write_text(
        json.dumps({"status": "chest_confirmed", "receipt": {"path": r_pending}}), "utf-8"
    )
    (history_dir / "record.json").write_text(json.dumps({"receipt": {"path": r_history}}), "utf-8")
    (daily_root / f"3v3-result-recovery-{v3_source_run}.json").write_text(
        json.dumps({"status": "pending", "source_run": v3_source_run}), "utf-8"
    )
    (reports_dir / "report-1000.json").write_text(
        json.dumps({"state": "finished", "results": [{"evidence": [{"path": r_report}]}]}), "utf-8"
    )
    (state_dir / "last-report.json").write_text(
        json.dumps({"state": "finished", "results": [{"evidence": [{"path": r_last_report}]}]}), "utf-8"
    )

    summary = storage_janitor.cleanup_daily_storage(
        daily_root, max_diagnostics=1, reports_dir=reports_dir, state_dir=state_dir
    )
    assert summary["deleted_receipts"] == 1
    assert summary["deleted_diagnostics"] == 2
    assert summary["freed_bytes"] == len(b"receipt-bytes") + 2 * len(b"diag-bytes")

    # All referenced/protected files (including retained reports & last-report) remain; orphans are removed.
    for keep in (r_journal, r_pending, r_history, r_report, r_last_report, d_journal, d_active, d_3v3, d_new):
        assert (daily_root / keep).is_file(), keep
    for gone in (r_orphan, d_old1, d_old2):
        assert not (daily_root / gone).exists(), gone


def test_storage_janitor_fails_closed_on_corrupt_or_schema_invalid_journal(tmp_path):
    (tmp_path / "receipts").mkdir()
    orphan = tmp_path / f"receipts/mail-{'9' * 32}.png"
    orphan.write_bytes(b"keep-me-when-invalid")

    # Case 1: syntactically broken JSON.
    (tmp_path / "daily-journal.json").write_text("{not valid json", "utf-8")
    assert storage_janitor.cleanup_daily_storage(tmp_path, max_diagnostics=0) == {
        "deleted_receipts": 0,
        "deleted_diagnostics": 0,
        "freed_bytes": 0,
    }
    assert orphan.is_file()

    # Case 2: valid JSON but schema-invalid `{}` journal must ALSO fail closed.
    (tmp_path / "daily-journal.json").write_text("{}", "utf-8")
    assert storage_janitor.cleanup_daily_storage(tmp_path, max_diagnostics=0) == {
        "deleted_receipts": 0,
        "deleted_diagnostics": 0,
        "freed_bytes": 0,
    }
    assert orphan.is_file()


def test_api_cleanup_storage_reports_ok_and_busy(tmp_path):
    (tmp_path / "receipts").mkdir()
    orphan = tmp_path / f"receipts/mail-{'8' * 32}.png"
    orphan.write_bytes(b"orphan")

    with api._operation:
        busy = json.loads(api.cleanup_storage(str(tmp_path)))
        assert busy["state"] == "busy"
        assert orphan.is_file()

    ok = json.loads(api.cleanup_storage(str(tmp_path)))
    assert ok["state"] == "ok"
    assert ok["deleted_receipts"] == 1
    assert not orphan.exists()


# ---------------------------------------------------------------------------
# 5. BloodCutIn shared thread pool reuse
# ---------------------------------------------------------------------------

def test_blood_cut_in_reuses_module_thread_pool_and_drains_both_futures_on_error(monkeypatch):
    import cv2
    import numpy as np

    pools_created = []
    real_executor = blood_cut_in.ThreadPoolExecutor

    class TrackingPool(real_executor):
        def __init__(self, *args, **kwargs):
            super().__init__(*args, **kwargs)
            pools_created.append(self)

    blood_cut_in._shutdown_pool()
    monkeypatch.setattr(blood_cut_in, "ThreadPoolExecutor", TrackingPool)

    matcher = blood_cut_in.BloodCutIn(Path("."))
    tpl = np.zeros((16, 16, 3), dtype=np.uint8)
    tpl[:8, :8] = 255
    matcher._templates = ((tpl, None), (tpl, None))
    frame = np.zeros((720, 1280, 3), dtype=np.uint8)

    # Multiple match() calls must reuse a single ThreadPoolExecutor.
    assert matcher.match(frame) is None
    assert matcher.match(frame) is None
    assert len(pools_created) == 1

    # Even when the first template raises, both futures must finish before raising.
    calls = []

    def flaky_match(image, template, method, mask=None):
        calls.append(1)
        if len(calls) == 1:
            raise RuntimeError("boom-template-1")
        return np.zeros((10, 10), dtype=np.float32)

    monkeypatch.setattr(cv2, "matchTemplate", flaky_match)
    with pytest.raises(RuntimeError, match="boom-template-1"):
        matcher.match(frame)
    assert len(calls) == 2
    blood_cut_in._shutdown_pool()


# ---------------------------------------------------------------------------
# 6. Cross-OS font discovery & verified_session_factory
# ---------------------------------------------------------------------------

def test_cross_os_font_discovery_env_override_and_fallback(monkeypatch, tmp_path):
    from _support.fonts import FONT_ENV_VAR, find_cjk_font, load_cjk_font

    fake_font = tmp_path / "dummy.ttc"
    fake_font.write_bytes(b"placeholder")

    monkeypatch.setenv(FONT_ENV_VAR, str(fake_font))
    assert find_cjk_font() == fake_font

    monkeypatch.setenv(FONT_ENV_VAR, str(tmp_path / "missing.ttc"))
    assert find_cjk_font() is None
    with pytest.raises(FileNotFoundError):
        load_cjk_font(28, required=True)

    monkeypatch.delenv(FONT_ENV_VAR, raising=False)
    assert find_cjk_font(candidates=(tmp_path / "nope.ttf", fake_font)) == fake_font


def test_verified_session_factory_enforces_real_bridge_session_invariants(verified_session_factory):
    session, bridge = verified_session_factory()
    session.ready()
    session.block_gestures("manual-stop")
    with pytest.raises(RuntimeError, match="manual-stop"):
        session.ready(gesture=True)
    assert bridge.taps == []
