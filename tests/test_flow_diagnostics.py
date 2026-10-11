"""Last judged frames are private diagnostics, never reward evidence."""
import hashlib
import json
import re
import sys
from copy import deepcopy
from pathlib import Path
from types import SimpleNamespace

import cv2
import numpy as np
import pytest

from ninja_daily.duel_modes import GameplayFlow
from ninja_daily.journal import Journal
from ninja_daily.pve_modes import PveFlow
from ninja_daily.visual_flow import StalePreAction


def frame():
    return np.arange(180, dtype=np.uint8).reshape(6, 10, 3)


def untouched_flow(flow_type, journal, image):
    def unexpected(*args, **kwargs):
        pytest.fail("result diagnostics must not capture, recognize or dispatch")

    session = SimpleNamespace(capture=unexpected, ready=unexpected,
                              click=unexpected, swipe=unexpected)
    flow = flow_type(session, unexpected, journal=journal)
    flow.image = image
    flow.capture = unexpected
    flow.starts = 1
    flow.completed = 0
    flow.evidence = [dict(name="existing_attempt", success=True, kind="basic_attempts")]
    return flow


def test_journal_diagnostic_png_uses_active_run_and_preserves_ledger_bytes(tmp_path):
    journal = Journal(tmp_path)
    run = journal.start_run({"tasks": ["arena"]})
    journal.reserve(run["run_id"], "arena", "rice", 1, {"rice": 1})
    before = deepcopy(journal.data)
    ledger_bytes = journal.path.read_bytes()
    image = frame()

    diagnostic = journal.record_diagnostic(image)

    assert diagnostic["run_id"] == run["run_id"]
    assert re.fullmatch("diagnostics/" + run["run_id"] + r"-[a-f0-9]{32}\.png", diagnostic["path"])
    target = tmp_path / diagnostic["path"]
    assert target.resolve().is_relative_to(tmp_path.resolve())
    payload = target.read_bytes()
    assert payload.startswith(b"\x89PNG\r\n\x1a\n")
    assert hashlib.sha256(payload).hexdigest() == diagnostic["sha256"]
    assert np.array_equal(cv2.imdecode(np.frombuffer(payload, np.uint8), cv2.IMREAD_UNCHANGED), image)
    assert journal.data == before and journal.path.read_bytes() == ledger_bytes
    assert not journal.data["receipts"]
    second = journal.record_diagnostic(np.zeros_like(image))
    assert second["path"] != diagnostic["path"] and target.read_bytes() == payload


@pytest.mark.parametrize("active", [False, True])
def test_journal_diagnostic_requires_a_valid_active_run_before_writing(tmp_path, active):
    journal = Journal(tmp_path)
    if active:
        journal.start_run({"tasks": ["arena"]})
        journal.data["active_run"]["run_id"] = "../outside"
    before = deepcopy(journal.data)
    with pytest.raises((RuntimeError, ValueError), match="运行"):
        journal.record_diagnostic(frame())
    assert journal.data == before
    assert not (tmp_path / "diagnostics").exists()


@pytest.mark.parametrize("image", [None, b"not-a-png", np.empty((0, 0), dtype=np.uint8)])
def test_journal_diagnostic_rejects_invalid_images_without_creating_files(tmp_path, image):
    journal = Journal(tmp_path)
    journal.start_run({"tasks": ["arena"]})
    before = deepcopy(journal.data)
    with pytest.raises(ValueError, match="图像"):
        journal.record_diagnostic(image)
    assert journal.data == before
    assert not (tmp_path / "diagnostics").exists()


@pytest.mark.parametrize("flow_type,task", [(PveFlow, "weekly_prepare"), (GameplayFlow, "arena")])
def test_unverified_result_saves_existing_frame_without_actions_and_reloads_as_diagnostic(tmp_path, flow_type, task):
    journal = Journal(tmp_path)
    run = journal.start_run({"tasks": [task]})
    flow = untouched_flow(flow_type, journal, frame())
    before = deepcopy(journal.data)

    result = flow.result("checked_unverified", "原停止原因")

    assert result["state"] == "checked_unverified" and result["reason"] == "原停止原因"
    diagnostics = [e for e in result["evidence"] if e.get("kind") == "diagnostic"]
    assert len(diagnostics) == 1 and diagnostics[0]["success"] is False
    assert diagnostics[0]["run_id"] == run["run_id"]
    assert (tmp_path / diagnostics[0]["path"]).exists()
    assert journal.data == before
    assert flow.evidence == [dict(name="existing_attempt", success=True, kind="basic_attempts")]
    row = dict(id=task, name=task, **result)
    journal.record_outcome(run["run_id"], row)
    journal.finish_run(run["run_id"], [row])
    reloaded = Journal(tmp_path, recover=False)
    assert reloaded.data["recent_runs"][-1]["results"] == [row]
    assert reloaded.data["receipts"] == []
    assert reloaded.data["recent_runs"][-1]["receipts"] == []
    assert reloaded.task_state(task)["state"] == "checked_unverified"


@pytest.mark.parametrize("flow_type", [PveFlow, GameplayFlow])
@pytest.mark.parametrize("state,image", [("completed", frame()), ("skipped", frame()),
                                          ("checked_unverified", None)])
def test_result_saves_no_diagnostic_for_completion_skip_or_missing_frame(tmp_path, flow_type, state, image):
    journal = Journal(tmp_path)
    journal.start_run({"tasks": ["arena"]})
    flow = untouched_flow(flow_type, journal, image)
    result = flow.result(state, "original")
    assert result["state"] == state and result["reason"] == "original"
    assert not any(e.get("kind") == "diagnostic" for e in result["evidence"])
    assert not (tmp_path / "diagnostics").exists()


@pytest.mark.parametrize("flow_type", [PveFlow, GameplayFlow])
@pytest.mark.parametrize("missing", [False, True])
def test_diagnostic_write_failure_or_legacy_fake_journal_does_not_replace_reason(flow_type, missing):
    calls = []

    def failed_save(image):
        calls.append(image)
        raise OSError("disk unavailable")

    journal = SimpleNamespace() if missing else SimpleNamespace(record_diagnostic=failed_save)
    image = frame()
    flow = untouched_flow(flow_type, journal, image)
    result = flow.result("checked_unverified", "original transition stop")
    assert result["state"] == "checked_unverified" and result["reason"] == "original transition stop"
    assert not any(e.get("kind") == "diagnostic" for e in result["evidence"])
    assert len(calls) == (0 if missing else 1)
    if calls:
        assert calls[0] is image


@pytest.fixture
def callback_resource(monkeypatch):
    """Exercise the actual callback closure without loading the Maa library."""
    import ninja_daily
    from ninja_daily import quiz
    class Action:
        RunResult = SimpleNamespace
    class Recognition:
        AnalyzeResult = SimpleNamespace
    class Count:
        @staticmethod
        def reset_count(): pass
    registry = SimpleNamespace(recognitions={'Count': Count}, actions={'ResetCount': Action})
    monkeypatch.setitem(sys.modules, 'maa.custom_action', SimpleNamespace(CustomAction=Action))
    monkeypatch.setitem(sys.modules, 'maa.custom_recognition', SimpleNamespace(CustomRecognition=Recognition))
    monkeypatch.setitem(sys.modules, 'mr3a_registry', SimpleNamespace(Registry=registry))
    upstream = SimpleNamespace(Count=Count)
    monkeypatch.setitem(sys.modules, 'ninja_daily.upstream_callbacks', upstream)
    monkeypatch.setattr(ninja_daily, 'upstream_callbacks', upstream, raising=False)
    monkeypatch.setattr(quiz, 'make_recognition', lambda root: Recognition())
    class Resource:
        def __init__(self): self.actions = {}
        def register_custom_action(self, name, value): self.actions[name] = value; return True
        def register_custom_recognition(self, *args): return True
    return Resource()


def failed_callback_engine(monkeypatch, callback_resource, tmp_path, task, error,
                           *, stopped=False, image=True, diagnostic='normal', invalid=False):
    from ninja_daily import runtime
    from ninja_daily.callbacks import register_callbacks
    from ninja_daily.budget import BudgetLedger
    from ninja_daily.gameplay import resolve_gameplay
    flow_type = GameplayFlow if task == 'arena' else PveFlow
    journal = Journal(tmp_path)
    active = journal.start_run({'tasks': [task]})
    receipt = journal.record_receipt(task, frame(), 'settlement')
    ledger = BudgetLedger({'rice': 1} if task == 'arena' else {})
    if task == 'arena': ledger.reserve('arena', 'rice', 1)
    budget_before = ledger.snapshot()
    before = deepcopy(journal.data)
    ledger_bytes = journal.path.read_bytes()
    def unexpected(*args): pytest.fail('exception reporting cannot capture, recognize or act')
    session = SimpleNamespace(failure='', day=None, day_provider=None, stopped=lambda: stopped,
                              ready=unexpected, capture=unexpected, click=unexpected, swipe=unexpected)
    blocked = []
    session.block_gestures = blocked.append
    observed = []
    def run(flow, params):
        flow.image = frame() if image else None
        flow.starts = 2; flow.completed = 1
        flow.evidence = [dict(name='玩法_combat', success=True, kind='basic_attempts', attempts={'jump': 5}),
                         dict(name='玩法_saved', success=True, kind='settlement', receipt=receipt)]
        observed.append(flow)
        if error is not None: raise error
        return flow.result('completed', 'original successful route')
    monkeypatch.setattr(flow_type, 'run', run)
    if diagnostic == 'missing': monkeypatch.setattr(journal, 'record_diagnostic', None)
    if diagnostic == 'failure':
        def fail_save(image): raise OSError('diagnostic disk error')
        monkeypatch.setattr(journal, 'record_diagnostic', fail_save)
    register_callbacks(callback_resource, session, Path(__file__).resolve().parents[1]/'vendor/mr3a', ledger, journal)
    params = dict(task=task, **resolve_gameplay(task, {}))
    if invalid: params['unsupported'] = True
    argv = SimpleNamespace(custom_action_param=json.dumps(params))
    callback = callback_resource.actions['GameplayFlow']
    native_results = []
    def post_task(*args):
        result = callback.run(SimpleNamespace(run_recognition=unexpected), argv)
        native_results.append(result)
        node = SimpleNamespace(name='玩法_callback', completed=result.success, action=SimpleNamespace(success=result.success))
        return SimpleNamespace(done=True, succeeded=result.success, get=lambda: SimpleNamespace(nodes=[node]))
    engine = runtime.Engine.__new__(runtime.Engine)
    engine.session = session; engine.tasker = SimpleNamespace(post_task=post_task)
    item = dict(id=task, name=task, entry='unused', overrides={}, gameplay=params)
    return SimpleNamespace(engine=engine, item=item, journal=journal, before=before,
                           ledger=ledger, budget_before=budget_before, ledger_bytes=ledger_bytes, session=session,
                           blocked=blocked, flows=observed, native_results=native_results, active=active)


@pytest.mark.parametrize('task', ['arena', 'weekly_prepare'])
@pytest.mark.parametrize('error_type', [RuntimeError, StalePreAction])
@pytest.mark.parametrize('stopped', [False, True])
def test_callback_runtime_exception_retains_existing_proof_and_last_frame_without_changing_state(
        monkeypatch, callback_resource, tmp_path, task, error_type, stopped):
    case = failed_callback_engine(monkeypatch, callback_resource, tmp_path, task,
                                  error_type('original bridge failure'), stopped=stopped)
    result = case.engine.execute(case.item)
    assert result['state'] == ('stopped' if stopped else 'failed')
    assert result['reason'] == case.session.failure == 'original bridge failure'
    assert case.blocked == ['original bridge failure'] and not case.native_results[0].success
    evidence = result['evidence']
    assert evidence[0] == dict(name='玩法_callback', success=False)
    assert next(e for e in evidence if e.get('kind') == 'basic_attempts')['attempts'] == {'jump': 5}
    counts = next(e for e in evidence if e.get('kind') == 'run_counts')
    assert (counts['started_runs'], counts['completed_runs']) == (2, 1)
    assert next(e for e in evidence if e.get('kind') == 'settlement')['receipt'] == case.before['receipts'][0]
    diagnostic = next(e for e in evidence if e.get('kind') == 'diagnostic')
    assert diagnostic['success'] is False and diagnostic['run_id'] == case.active['run_id']
    payload = (tmp_path/diagnostic['path']).read_bytes()
    assert hashlib.sha256(payload).hexdigest() == diagnostic['sha256']
    assert np.array_equal(cv2.imdecode(np.frombuffer(payload, np.uint8), 1), case.flows[0].image)
    assert case.journal.data == case.before and case.journal.path.read_bytes() == case.ledger_bytes
    assert case.ledger.snapshot() == case.budget_before
    assert len(case.flows[0].evidence) == 2


@pytest.mark.parametrize('task', ['arena', 'weekly_prepare'])
@pytest.mark.parametrize('mode', ['missing', 'failure', 'no_frame'])
def test_callback_diagnostic_unavailable_keeps_original_failure_and_existing_evidence(
        monkeypatch, callback_resource, tmp_path, task, mode):
    case = failed_callback_engine(monkeypatch, callback_resource, tmp_path, task,
                                  RuntimeError('bridge failure'), image=mode != 'no_frame', diagnostic=mode)
    result = case.engine.execute(case.item)
    assert result['state'] == 'failed' and result['reason'] == 'bridge failure'
    assert any(e.get('kind') == 'run_counts' for e in result['evidence'])
    assert any(e.get('kind') == 'settlement' for e in result['evidence'])
    assert not any(e.get('kind') == 'diagnostic' for e in result['evidence'])
    assert not (tmp_path/'diagnostics').exists() and case.journal.data == case.before


@pytest.mark.parametrize('task', ['arena', 'weekly_prepare'])
def test_successful_gameplay_callback_retains_original_result_without_failure_diagnostic(
        monkeypatch, callback_resource, tmp_path, task):
    case = failed_callback_engine(monkeypatch, callback_resource, tmp_path, task, None)
    result = case.engine.execute(case.item)
    assert result['state'] == 'completed' and result['reason'] == 'original successful route'
    assert case.native_results[0].success and not case.blocked and not case.session.failure
    assert not any(e.get('kind') == 'diagnostic' for e in result['evidence'])
    assert not (tmp_path/'diagnostics').exists() and case.journal.data == case.before


@pytest.mark.parametrize('previous_task', ['arena', 'weekly_prepare'])
def test_invalid_callback_cannot_reuse_an_earlier_flow_failure_or_frame(
        monkeypatch, callback_resource, tmp_path, previous_task):
    case = failed_callback_engine(monkeypatch, callback_resource, tmp_path, 'arena',
                                  RuntimeError('unused'), invalid=True)
    case.session.gameplay_failure = dict(task=previous_task, evidence=[dict(name='old_diagnostic', kind='diagnostic')])
    result = case.engine.execute(case.item)
    assert result['state'] == 'failed' and not case.flows
    assert result['evidence'] == [dict(name='玩法_callback', success=False)]
    assert not (tmp_path/'diagnostics').exists()


def test_runtime_rejects_failure_evidence_tagged_for_another_current_task(
        monkeypatch, callback_resource, tmp_path):
    case = failed_callback_engine(monkeypatch, callback_resource, tmp_path, 'arena',
                                  RuntimeError('unused'), invalid=True)
    original = case.engine.tasker.post_task
    def post_task(*args):
        result = original(*args)
        case.session.gameplay_failure = dict(task='weekly_prepare', evidence=[dict(name='wrong_task')])
        return result
    case.engine.tasker.post_task = post_task
    result = case.engine.execute(case.item)
    assert result['state'] == 'failed'
    assert result['evidence'] == [dict(name='玩法_callback', success=False)]
