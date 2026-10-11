"""A settled selected run must not hide unfinished daily objectives."""
from copy import deepcopy
import json

import pytest

from ninja_daily import api, evidence, runtime
from ninja_daily.journal import Journal
from test_journal import Bridge


PARTIAL = ('arena', '3v3', 'narrow', 'treasure', 'bounty',
           'weekly_summon', 'weekly_summon_ssplus', 'weekly_abyss')


def result(task, **fields):
    return dict(id=task, name=task, state='completed', reason='所选局数已结算',
                evidence=[dict(kind='run_counts', success=True, completed_runs=1)], **fields)


@pytest.mark.parametrize('task', PARTIAL)
def test_selected_run_is_retained_but_does_not_complete_daily_plan(task):
    raw = result(task)
    before = deepcopy(raw)
    actual = evidence.daily_result(raw)
    assert actual['state'] == 'checked_unverified'
    assert actual['evidence'] == raw['evidence']
    assert '每日或周常' in actual['reason']
    assert raw == before
    assert evidence.daily_result(actual) == actual


@pytest.mark.parametrize('task,counter', [
    ('bounty', 'bounty_count'), ('weekly_summon', 'summon_S_count'),
    ('weekly_summon_ssplus', 'summon_SS+_count')])
def test_exact_final_reward_counter_allows_completion(task, counter):
    raw = result(task)
    raw['evidence'] += [dict(kind='reward', success=True, receipt={'path': 'saved.png'}),
        dict(kind='counter', counter=counter, success=True, before=1, after=0)]
    assert evidence.daily_result(raw) == raw
    raw['evidence'][-1]['after'] = 1
    assert evidence.daily_result(raw)['state'] == 'checked_unverified'


@pytest.mark.parametrize('change', [
    {'after': False}, {'after': '0'}, {'before': 2},
    {'success': False}, {'counter': 'summon_S_count'}])
def test_nonfinal_or_other_task_counter_is_not_daily_proof(change):
    raw = result('bounty')
    last = dict(kind='counter', counter='bounty_count', success=True, before=1, after=0)
    last.update(change)
    raw['evidence'] += [dict(kind='reward', success=True, receipt={'path': 'saved.png'}), last]
    assert evidence.daily_result(raw)['state'] == 'checked_unverified'


def test_legacy_bounty_requires_exhaustion_and_recorded_reward():
    raw = result('bounty', remaining=0, completed_runs=1)
    assert evidence.daily_result(raw)['state'] == 'checked_unverified'
    raw['evidence'].append(dict(kind='reward_receipt', success=True, receipt={'path': 'saved.png'}))
    assert evidence.daily_result(raw) == raw
    raw['remaining'] = 3
    assert evidence.daily_result(raw)['state'] == 'checked_unverified'


def test_old_partial_status_is_projected_without_rewriting_history_or_budget(tmp_path):
    journal = Journal(tmp_path)
    run = journal.start_run({'tasks': ['arena'], 'daily_budgets': {'rice': 1}})
    journal.reserve(run['run_id'], 'arena', 'rice', 1, {'rice': 1})
    journal.finish_run(run['run_id'], [result('arena')])
    # Simulate the old writer's completed row, keeping its original run evidence.
    journal.data['days'][journal.current_day()]['tasks']['arena']['state'] = 'completed'
    journal._write()
    before = journal.path.read_bytes()
    reopened = Journal(tmp_path, recover=False)
    assert reopened.task_state('arena')['state'] == 'checked_unverified'
    view = reopened.dashboard([{'id': 'arena', 'name': '竞技场'}])
    assert view['tasks'][0]['state'] == 'checked_unverified'
    assert view['recent_runs'][-1]['results'][0]['state'] == 'completed'
    assert view['daily_reserved']['rice'] == 1
    assert journal.path.read_bytes() == before


def test_api_runs_old_partial_again_and_reports_partial_but_respects_manual_completion(tmp_path, monkeypatch):
    journal = Journal(tmp_path)
    run = journal.start_run({'tasks': ['3v3']})
    journal.finish_run(run['run_id'], [result('3v3')])
    journal.data['days'][journal.current_day()]['tasks']['3v3']['state'] = 'completed'
    journal._write()
    executed = []

    class Engine:
        def __init__(self, *args, **kwargs): pass
        def execute(self, item):
            executed.append(item['id'])
            return result(item['id'])

    monkeypatch.setattr(runtime, 'Engine', Engine)
    request = json.dumps({'tasks': ['3v3'], 'skip_completed': True})
    actual = json.loads(api.run('vendor/mr3a', 'unused', Bridge(), request, str(tmp_path)))
    assert executed == ['3v3']
    assert actual['results'][0]['state'] == 'checked_unverified'
    assert Journal(tmp_path, recover=False).task_state('3v3')['state'] == 'checked_unverified'
    Journal(tmp_path).set_task_state('3v3', 'completed')
    again = json.loads(api.run('vendor/mr3a', 'unused', Bridge(), request, str(tmp_path)))
    assert executed == ['3v3']
    assert again['results'][0]['journal_completed'] is True


def test_ordinary_reward_and_failed_run_states_remain_unchanged():
    for raw in (result('mail'), dict(result('arena'), state='failed')):
        assert evidence.daily_result(raw) == raw


@pytest.mark.parametrize('old_writer', [False, True])
def test_proven_completion_survives_thirty_skips_and_history_rotation(tmp_path, old_writer):
    journal = Journal(tmp_path)
    run = journal.start_run({'tasks': ['bounty']})
    raw = result('bounty')
    raw['evidence'] += [dict(kind='reward', success=True, receipt={'path': 'saved.png'}),
        dict(kind='counter', counter='bounty_count', success=True, before=1, after=0)]
    journal.finish_run(run['run_id'], [raw])
    if old_writer:
        journal.data['days'][journal.current_day()]['tasks']['bounty']['reason'] = raw['reason']
        journal._write()
    for _ in range(30):
        assert journal.task_state('bounty')['state'] == 'completed'
        run = journal.start_run({'tasks': ['bounty']})
        journal.finish_run(run['run_id'], [dict(id='bounty', name='bounty', state='skipped',
            reason='今日本地记录已完成。', evidence=[], journal_completed=True)])
    before = journal.path.read_bytes()
    assert Journal(tmp_path, recover=False).task_state('bounty')['state'] == 'completed'
    assert journal.path.read_bytes() == before
