"""Claim-only field scope retains original fallback, atomicity and freshness."""
from copy import deepcopy
from types import SimpleNamespace
import pytest
from ninja_daily import arena_daily as daily
from ninja_daily.visual_flow import FlowStopped, StalePreAction
from test_arena_daily_objectives import make as original_make


def make(tmp_path):
    s,f,j=original_make(tmp_path)
    for page in (s.scenes['before'],s.scenes['after']):
        for key in list(page):
            if key.startswith('arena_daily_weapon_'):page.pop(key)
        page.update(arena_daily_score_title='勤学苦练',arena_daily_score_goal='累计得分达到2000万',
                    arena_daily_score_value='15055675/20000000',arena_daily_score_active=True)
    return s,f,j


def test_other_original_row_combinations_do_not_use_claim_clones(tmp_path):
    s,f,j=original_make(tmp_path);calls=[];f.recognize=light(s,calls)
    assert daily.claim(f)['success'] and s.calls==['claim','confirm']
    assert not any('_claim_fast_' in n for n in calls)


def light(session, calls, fault=None):
    original=session.recognize
    def recognize(name,image):
        calls.append(name)
        if '_claim_fast_' in name:
            name=name.replace('_claim_fast_','_')
            if fault=='miss':return SimpleNamespace(hit=False,box=None)
            if fault=='invalid':return SimpleNamespace(hit=None,box=None)
        return original(name,image)
    return recognize


def test_exact_clone_contract_changes_only_model():
    from arena_daily_graphs import arena_daily_graphs
    graph=arena_daily_graphs()['竞技场挑战目标']
    clones=[n for n in graph if n.startswith('玩法_arena_daily_claim_fast_')]
    assert set(clones)=={'玩法_arena_daily_claim_fast_'+n for n in daily.CLAIM_FAST_FIELDS}
    for field in daily.CLAIM_FAST_FIELDS:
        original=deepcopy(graph['玩法_arena_daily_'+field])
        original['recognition']['param']['model']='pve_navigation'
        assert graph['玩法_arena_daily_claim_fast_'+field]==original


@pytest.mark.parametrize('fault',[None,'miss'])
def test_claim_still_has_complete_before_after_and_single_commit(tmp_path,fault):
    s,f,j=make(tmp_path);calls=[];f.recognize=light(s,calls,fault);original=f.recognize
    result=daily.claim(f)
    assert result['success'] and s.calls==['claim','confirm'] and len(j.data['receipts'])==1
    assert f.recognize is original
    assert any('_claim_fast_' in n for n in calls)
    first=calls.index(next(n for n in calls if '_claim_fast_' in n))
    assert all('_claim_fast_' not in n for n in calls[:first])
    # Completion subsequently fills new original-model after-frame proofs.
    assert f.text('arena_daily_coins_value')=='4000/4000'
    claim=calls.index('玩法_arena_daily_claim_fast_claim')
    assert all('_claim_fast_' not in n for n in calls[claim+2:])


def test_invalid_clone_does_not_fallback_or_reserve(tmp_path):
    s,f,j=make(tmp_path);calls=[];f.recognize=light(s,calls,'invalid');original=f.recognize
    with pytest.raises(FlowStopped,match='字段识别'):daily.claim(f)
    assert f.recognize is original and not s.calls and not j.data['receipts']
    assert not (tmp_path/daily.PENDING_FILE).exists()


@pytest.mark.parametrize('fault',['changed','ambiguous','cancel','stale','wrong_task'])
def test_scope_never_waives_complete_identity_or_original_gates(tmp_path,fault):
    s,f,j=make(tmp_path);calls=[];base=light(s,calls);original=None
    def recognize(name,image):
        detail=base(name,image)
        if name=='玩法_arena_daily_claim_fast_coins_value':
            if fault=='changed':detail.filtered_results=[SimpleNamespace(text='999/1000')]
            elif fault=='ambiguous':detail.filtered_results*=2
            elif fault=='cancel':s.cancelled=True
            elif fault=='stale':s.clock+=1.701
        return detail
    f.recognize=recognize;original=f.recognize
    if fault=='wrong_task':j.data['active_run']['request']['tasks']=['bounty']
    with pytest.raises((FlowStopped,RuntimeError,StalePreAction)):daily.claim(f)
    assert f.recognize is original and not s.calls and not j.data['receipts']
    assert not (tmp_path/daily.PENDING_FILE).exists()


def test_unexpected_exception_restores_scope_and_clears_substituted_proofs(tmp_path):
    s,f,j=make(tmp_path);original=f.recognize
    def fail():
        f.capture();f.cache['arena_daily_coins_value']=[1,1,1,1]
        f.details['arena_daily_coins_value']=object()
        raise OSError('synthetic')
    with pytest.raises(OSError):daily._claim_row_call(f,fail)
    assert f.recognize is original and 'arena_daily_coins_value' not in f.cache
    assert 'arena_daily_coins_value' not in f.details and not s.calls
