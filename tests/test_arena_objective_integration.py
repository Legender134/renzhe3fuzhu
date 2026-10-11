"""Arena's selected intent, finite budget and whole-component orchestration."""
import json
from types import SimpleNamespace

import pytest

from ninja_daily import api, arena_daily, arena_rank, runtime
from ninja_daily.budget import BudgetLedger, resolve_resource_plan
from ninja_daily.gameplay import catalog_options, resolve_gameplay, validate_callback_plan
from ninja_daily.policy import prepare_task
from ninja_daily.visual_flow import FlowStopped
from test_duel_modes import make


def objective_options(runs='3'):
    return {'任务目标': '推进周常挑战', '最多完成局数': runs}


@pytest.mark.parametrize('runs', [1, 2, 3, 5, 10])
def test_explicit_objective_intent_flows_through_catalog_plan_and_reservation_cap(runs):
    options = objective_options(str(runs))
    plan = resolve_gameplay('arena', options)
    assert plan == {'mode': 'objective_progress', 'max_runs': runs}
    assert validate_callback_plan({'task': 'arena', **plan}) == {'task': 'arena', **plan}
    ledger = BudgetLedger({'rice': runs}, plan=resolve_resource_plan({'arena': options}))
    for _ in range(runs):
        ledger.reserve('arena', 'rice', 1)
    with pytest.raises(ValueError):
        ledger.reserve('arena', 'rice', 1)
    assert ledger.snapshot()['reserved']['rice'] == runs


def test_defaults_preserve_selected_run_intent_and_zero_budget():
    assert resolve_gameplay('arena', {}) == {'mode': 'bounded_basic', 'max_runs': 1}
    assert catalog_options('arena')['任务目标'][0] == '完成配置局数'
    assert prepare_task('vendor/mr3a', 'arena', {}, {})['state'] == 'skipped'
    assert prepare_task('vendor/mr3a', 'arena', objective_options(), {})['state'] == 'ready'
    assert resolve_gameplay('3v3', {})['max_runs'] == 1
    with pytest.raises(ValueError):
        resolve_gameplay('3v3', {'最多完成局数': '5'})


def test_zero_budget_objective_check_reaches_runtime_without_pre_reservation(monkeypatch, tmp_path):
    executions = []
    class Engine:
        def __init__(self, *args, **kwargs):
            self.ledger = kwargs['ledger']
        def execute(self, item):
            executions.append(item['gameplay'])
            assert self.ledger.snapshot()['actions'] == []
            return dict(id='arena', name='竞技场', state='checked_unverified', reason='observed', evidence=[])
        def stop(self, *args): pass
    monkeypatch.setattr(runtime, 'Engine', Engine)
    request = dict(tasks=['arena'], options={'arena': objective_options()}, budgets={}, daily_budgets={})
    bridge = SimpleNamespace(isStopped=lambda: False, onStatus=lambda value: None)
    result = json.loads(api.run('vendor/mr3a', 'unused', bridge, json.dumps(request), str(tmp_path)))
    assert executions == [{'mode': 'objective_progress', 'max_runs': 3}], result
    assert result['results'][0]['reason'] == 'observed'


def route(monkeypatch, terminals, runs=3, budget=None, pending=False, rank_pending=False):
    s, flow, params, journal, ledger = make('arena', runs)
    params['mode'] = 'objective_progress'
    journal.data = {'active_run': {'run_id': 'a' * 32, 'request': {'daily_budgets': {'rice': runs}}}}
    journal.available = lambda *args: None
    observations = iter(terminals)
    calls = []
    monkeypatch.setattr(arena_daily, 'has_pending', lambda f: pending, raising=False)
    monkeypatch.setattr(arena_daily, 'guard_historical_navigation', lambda f: None)
    monkeypatch.setattr(arena_daily, 'wait_page', lambda f: None)
    monkeypatch.setattr(arena_rank, 'has_pending', lambda f: rank_pending)
    s.rank_calls = []
    def rank_claim(f):
        s.rank_calls.append(s.scene)
        if rank_pending and len(s.rank_calls) == 1: s.scene = 'arena'
        return {'success': True, 'after': {'state': 'cooldown'}}
    monkeypatch.setattr(arena_rank, 'claim', rank_claim)
    def claim(f):
        assert f is flow
        calls.append(s.scene)
        if pending and len(calls) == 1:
            s.scene = 'arena'
        value = next(observations)
        if isinstance(value, Exception): raise value
        return {'after': value if isinstance(value,dict) else
                {'all_terminal': value, 'objectives': [], 'claimable_ids': []}}
    monkeypatch.setattr(arena_daily, 'claim', claim)
    if budget is not None:
        flow.ledger = ledger = BudgetLedger({'rice': budget}, plan=resolve_resource_plan({'arena': {'最多完成局数': str(runs)}}))
    if pending:
        s.scenes['pending_reward']=set()
        s.scene = 'pending_reward'
    if rank_pending: s.scene = 'pending_rank_reward'
    return s, flow, params, journal, ledger, calls


def scope(result):
    return next(e for e in result['evidence'] if e.get('kind') == 'arena_objective_scope')


def test_all_three_terminal_at_entry_never_starts_or_requires_rice(monkeypatch):
    s, f, p, j, ledger, calls = route(monkeypatch, [True], budget=0)
    result = f.run(p)
    assert result['state'] == 'completed' and s.scene == 'home'
    assert not ledger.snapshot()['actions'] and not j.receipts
    assert calls == ['arena'] and f.starts == f.completed == 0
    assert scope(result)['all_terminal'] is scope(result)['returned_home'] is True


def test_objective_stops_on_terminal_after_one_settlement_with_no_second_start(monkeypatch):
    s, f, p, j, ledger, calls = route(monkeypatch, [False, True])
    result = f.run(p)
    assert result['state'] == 'completed' and s.scene == 'home'
    assert f.starts == f.completed == len(j.receipts) == 1
    assert len(calls) == 2 and ledger.snapshot()['reserved']['rice'] == 1
    assert scope(result)['all_terminal'] is True


def test_recovered_reward_drains_new_claimable_tiers_before_any_battle(monkeypatch):
    checks=[dict(all_terminal=False,claimable_ids=['weapon'],objectives=[dict(target=8)]),
            dict(all_terminal=False,claimable_ids=['weapon'],objectives=[dict(target=16)]),True]
    s,f,p,j,ledger,calls=route(monkeypatch,checks,budget=3,pending=True)
    result=f.run(p)
    assert result['state']=='completed' and s.scene=='home'
    assert len(calls)==3 and len(scope(result)['observations'])==3
    assert not ledger.snapshot()['actions'] and f.starts==f.completed==0


def test_unchanged_claimable_tier_stops_without_battle_or_unbounded_reclaim(monkeypatch):
    check=dict(all_terminal=False,claimable_ids=['weapon'],objectives=[dict(target=8)])
    s,f,p,j,ledger,calls=route(monkeypatch,[check,check],pending=True)
    result=f.run(p)
    assert result['state']=='checked_unverified' and '目标未变化' in result['reason']
    assert len(calls)==2 and not ledger.snapshot()['actions'] and not f.starts


def test_continuous_claimable_tiers_have_bounded_no_battle_exit(monkeypatch):
    checks=[dict(all_terminal=False,claimable_ids=['coins'],objectives=[dict(target=i)]) for i in range(12)]
    s,f,p,j,ledger,calls=route(monkeypatch,checks)
    result=f.run(p)
    assert result['state']=='checked_unverified' and '检查上限' in result['reason']
    assert len(calls)==12 and not ledger.snapshot()['actions'] and not f.starts


def test_run_cap_does_not_falsely_mark_unfinished_challenges_completed(monkeypatch):
    s, f, p, j, ledger, calls = route(monkeypatch, [False] * 4)
    result = f.run(p)
    assert result['state'] == 'checked_unverified' and s.scene == 'home'
    assert f.starts == f.completed == len(j.receipts) == 3
    assert len(calls) == 4 and ledger.snapshot()['reserved']['rice'] == 3
    assert scope(result)['all_terminal'] is False
    assert scope(result)['returned_home'] is True


def test_zero_budget_observes_and_returns_home_without_start(monkeypatch):
    s, f, p, j, ledger, calls = route(monkeypatch, [False], budget=0)
    result = f.run(p)
    assert result['state'] == 'checked_unverified' and s.scene == 'home'
    assert calls == ['arena'] and not s.calls.count(('prep', 'arena_start'))
    assert not ledger.snapshot()['actions'] and not j.receipts


def test_zero_daily_budget_with_positive_run_budget_observes_and_returns_home(monkeypatch, tmp_path):
    from ninja_daily.journal import Journal
    s, f, p, j, ledger, calls = route(monkeypatch, [False], budget=3)
    journal = Journal(tmp_path)
    active = journal.start_run(dict(tasks=['arena'],options={'arena':objective_options()},
                                    budgets={'rice':3},daily_budgets={'rice':0}))
    f.journal = journal
    ledger = f.ledger = BudgetLedger({'rice':3}, plan=resolve_resource_plan({'arena':objective_options()}),
        reserve_callback=lambda task,resource,amount:journal.reserve(active['run_id'],task,resource,amount,{'rice':0}))
    result = f.run(p)
    assert result['state'] == 'checked_unverified' and s.scene == 'home'
    assert '每日剩余额度不足' in result['reason']
    assert not ledger.snapshot()['actions'] and not journal.data['receipts']
    assert f.starts == 0 and calls == ['arena']


def test_unreadable_challenge_stops_before_spending_without_fake_goal_result(monkeypatch):
    s, f, p, j, ledger, calls = route(monkeypatch, [FlowStopped('目标未知')])
    result = f.run(p)
    assert result['state'] == 'checked_unverified' and '目标未知' in result['reason']
    assert not ledger.snapshot()['actions'] and not j.receipts
    assert not scope(result)['returned_home'] and not scope(result)['all_terminal']


def test_pending_claim_resumes_before_home_navigation_and_new_battle(monkeypatch):
    s, f, p, j, ledger, calls = route(monkeypatch, [True], budget=0, pending=True)
    f.enter = lambda task: pytest.fail('pending reward cannot navigate through HOME first')
    result = f.run(p)
    assert result['state'] == 'completed' and s.scene == 'home'
    assert calls == ['pending_reward'] and not ledger.snapshot()['actions']


def test_owned_pending_at_home_enters_arena_before_post_claim_check(monkeypatch):
    s,f,p,j,ledger,calls=route(monkeypatch,[True],budget=0,pending=True)
    s.scene='home'
    result=f.run(p)
    assert result['state']=='completed' and s.scene=='home'
    assert calls==['arena'] and s.calls[:2]==[('home','home_duel'),('duel','arena_entry')]
    assert not ledger.snapshot()['actions'] and not j.receipts and f.starts==f.completed==0


def test_owned_reward_overlay_has_priority_over_home_underlay(monkeypatch):
    s,f,p,j,ledger,calls=route(monkeypatch,[True],budget=0,pending=True)
    s.scenes['pending_reward'].update({'home','arena_daily_reward_title','arena_daily_confirm'})
    f.enter=lambda task:pytest.fail('visible owned reward cannot navigate through HOME')
    result=f.run(p)
    assert result['state']=='completed' and calls==['pending_reward']
    assert not ledger.snapshot()['actions'] and not j.receipts


def test_ranking_pending_resumes_before_challenge_read_or_home_navigation(monkeypatch):
    s, f, p, j, ledger, calls = route(monkeypatch, [True], budget=0, rank_pending=True)
    f.enter = lambda task: pytest.fail('ranking pending cannot navigate first')
    monkeypatch.setattr(arena_daily, 'guard_historical_navigation',
        lambda f: pytest.fail('old generic popup guard must not block current rank recovery'))
    result = f.run(p)
    assert result['state'] == 'completed' and s.scene == 'home'
    assert s.rank_calls == ['pending_rank_reward'] and calls == ['arena']
    assert scope(result)['rank_checked'] is True and not ledger.snapshot()['actions']


def test_unowned_historical_popup_still_blocks_new_arena_navigation(monkeypatch):
    s, f, p, j, ledger, calls = route(monkeypatch, [True], budget=0)
    def historical_guard(flow):
        raise FlowStopped('历史奖励弹窗')
    monkeypatch.setattr(arena_daily, 'guard_historical_navigation', historical_guard)
    f.enter=lambda task: pytest.fail('cannot navigate an unowned historical reward')
    result=f.run(p)
    assert result['state']=='checked_unverified' and result['reason']=='历史奖励弹窗'
    assert not calls and not s.rank_calls and not ledger.snapshot()['actions']


def test_two_conflicting_pending_sources_do_not_guess_which_reward_is_visible(monkeypatch):
    s, f, p, j, ledger, calls = route(monkeypatch, [True], pending=True, rank_pending=True)
    f.enter = lambda task: pytest.fail('ambiguous pending cannot navigate')
    result = f.run(p)
    assert result['state'] == 'checked_unverified'
    assert not calls and not s.rank_calls and not ledger.snapshot()['actions']


def test_unverified_rank_reward_does_not_claim_whole_arena_complete(monkeypatch):
    s, f, p, j, ledger, calls = route(monkeypatch, [True], budget=0)
    monkeypatch.setattr(arena_rank, 'claim', lambda f: {'success': False, 'after': {'state': 'unknown'}})
    result = f.run(p)
    assert result['state'] == 'checked_unverified'
    assert scope(result)['all_terminal'] is True and not scope(result)['rank_checked']
    assert not ledger.snapshot()['actions']


def test_missing_home_proof_does_not_report_whole_feature_complete(monkeypatch):
    s, f, p, j, ledger, calls = route(monkeypatch, [True], budget=0)
    def home(task): raise FlowStopped('HOME未到达')
    f.home = home
    result = f.run(p)
    assert result['state'] == 'checked_unverified' and scope(result)['all_terminal']
    assert not scope(result)['returned_home']


def test_existing_bounded_run_mode_keeps_exact_count_without_objective_reads(monkeypatch):
    s, f, p, j, ledger = make('arena', 2)
    monkeypatch.setattr(arena_daily, 'claim', lambda f: pytest.fail('different selected intent'))
    result = f.run(p)
    assert result['state'] == 'completed' and f.starts == f.completed == 2


@pytest.mark.parametrize('phase',['historical','daily','rank'])
def test_objective_reads_fold_invitation_before_navigation_or_reward_recovery(monkeypatch,phase):
    s,f,p,j,ledger,calls=route(monkeypatch,[True],budget=0,
        pending=phase=='daily',rank_pending=phase=='rank')
    s.scenes['pending_reward']=set(s.scenes['arena'])
    s.scenes['pending_rank_reward']=set(s.scenes['arena'])
    invited=[True];folds=[];reco=f.recognize;click=s.click
    def recognize(name,image):
        if name=='玩法_pve_navigation_friend_overlay':return SimpleNamespace(hit=invited[0],box=None)
        if name=='玩法_arena_invite_collapse':return SimpleNamespace(hit=invited[0],box=[1160,150,40,25])
        return reco(name,image)
    def dispatch(x,y):
        if (x,y)==(1180,162):
            assert invited[0];invited[0]=False;folds.append((x,y));return True
        return click(x,y)
    f.recognize=recognize;s.click=dispatch
    owner=arena_rank if phase=='rank' else arena_daily
    name='guard_historical_navigation' if phase=='historical' else 'claim'
    original=getattr(owner,name)
    def inspect(flow):
        flow.capture()
        assert not invited[0]
        return original(flow)
    monkeypatch.setattr(owner,name,inspect)
    result=f.run(p)
    assert result['state']=='completed' and folds==[(1180,162)]
    assert s.scene=='home' and not ledger.snapshot()['actions']
    assert not f.starts and not f.completed and not j.receipts
