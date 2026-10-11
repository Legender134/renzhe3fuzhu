"""Completed host run provenance can retain its already archived reset proof."""
from copy import deepcopy
import pytest
from ninja_daily import arena_daily as daily
from ninja_daily.visual_flow import FlowStopped
from test_arena_score_target_reset import setup as original_setup


def setup(tmp_path):
    s,f,j,o,raw=original_setup(tmp_path)
    source='c'*32
    o['run_id']=source
    for index,saved in enumerate(o['diagnostics']):
        old=tmp_path/saved['path']
        saved.update(run_id=source,path='diagnostics/'+source+'-'+str(index+1)*32+'.png',
                     created_at='2026-09-09T01:18:0'+str(6+index)+'+08:00')
        (tmp_path/saved['path']).write_bytes(old.read_bytes())
    o['day']='2026-09-08'
    historical=daily._load(f)
    # Move the host ledger day only, preserving the original old marker.
    j.current_day=lambda:'2026-09-09'
    o['day']=j.current_day()
    for index,saved in enumerate(o['diagnostics']):
        saved['created_at']='2026-09-09T07:18:0'+str(6+index)+'+08:00'
    j.data['active_run']['started_at']='2026-09-09T08:00:00+08:00'
    archive=daily._archive_historical(f,historical).replace('\\','/')
    witness=dict(kind='historical_pending',success=False,source_run=historical['source_run'],
        day=historical['day'],status='completed',superseded=True,counter_reset=True,
        archive=archive,cycle_observation_run=source)
    run=dict(run_id=source,day=j.current_day(),state='failed',
        started_at='2026-09-09T07:17:00+08:00',finished_at='2026-09-09T07:25:00+08:00',
        request={'tasks':['arena']},results=[dict(id='arena',evidence=[o,witness])])
    j.data['recent_runs']=[run]
    f.evidence=[]
    return s,f,j,o,witness,run,raw


def test_archived_prior_reset_reaches_only_new_guarded_dispatch_boundary(tmp_path,monkeypatch):
    s,f,j,o,witness,run,raw=setup(tmp_path)
    calls=[]
    def boundary(flow,guard,attempting):
        assert (tmp_path/witness['archive']).read_bytes()==raw
        flow.capture();assert guard()=='safe'
        calls.append('host-boundary-only')
        raise RuntimeError('new guarded boundary')
    monkeypatch.setattr(daily,'_claim_action',boundary)
    with pytest.raises(RuntimeError,match='new guarded boundary'):daily.claim(f)
    assert calls==['host-boundary-only'] and not s.calls and not j.data['receipts']
    assert (tmp_path/daily.PENDING_FILE).read_bytes()==raw
    assert any(e.get('cycle_observation_run')==run['run_id'] for e in f.evidence)


@pytest.mark.parametrize('problem',[
    'no_witness','witness_before','duplicate_witness','wrong_archive','missing_archive','corrupt_archive',
    'wrong_old_source','wrong_old_day','not_superseded','not_reset','wrong_cycle','witness_success',
    'wrong_old_status','wrong_task','run_running','run_stopped','wrong_run_day','duplicate_run',
    'no_start','no_finish','future_finish','reverse_time','naive_time','wrong_ledger_day',
    'not_before','claimable_prior','terminal_prior','wrong_panel','one_diagnostic',
    'reverse_diagnostics','outside_run','naive_diagnostic','missing_stamp','wrong_filename',
    'synthetic','corrupt_image','wrong_hash','wrong_diag_source','cancelled'])
def test_incomplete_persisted_chain_keeps_old_marker_and_never_dispatches(tmp_path,monkeypatch,problem):
    s,f,j,o,w,run,raw=setup(tmp_path)
    evidence=run['results'][0]['evidence']
    if problem=='no_witness':evidence.pop()
    elif problem=='witness_before':evidence.reverse()
    elif problem=='duplicate_witness':evidence.append(deepcopy(w))
    elif problem=='wrong_archive':w['archive']='arena-daily-history/unrelated.json'
    elif problem=='missing_archive':w['archive']='arena-daily-history/'+'0'*64+'.json'
    elif problem=='corrupt_archive':(tmp_path/w['archive']).write_bytes(b'changed')
    elif problem=='wrong_old_source':w['source_run']='d'*32
    elif problem=='wrong_old_day':w['day']='2026-09-07'
    elif problem=='not_superseded':w['superseded']=False
    elif problem=='not_reset':w['counter_reset']=False
    elif problem=='wrong_cycle':w['cycle_observation_run']='d'*32
    elif problem=='witness_success':w['success']=True
    elif problem=='wrong_old_status':w['status']='attempted'
    elif problem=='wrong_task':run['request']['tasks']=['quiz']
    elif problem.startswith('run_'):run['state']=problem.split('_')[1]
    elif problem=='wrong_run_day':run['day']='2026-09-08'
    elif problem=='duplicate_run':j.data['recent_runs'].append(deepcopy(run))
    elif problem=='no_start':run.pop('started_at')
    elif problem=='no_finish':run.pop('finished_at')
    elif problem=='future_finish':run['finished_at']='2026-09-09T09:00:00+08:00'
    elif problem=='reverse_time':run['finished_at']=run['started_at']
    elif problem=='naive_time':run['started_at']='2026-09-09T07:17:00'
    elif problem=='wrong_ledger_day':run['started_at']='2026-09-09T01:17:00+08:00'
    elif problem=='not_before':o['phase']='after'
    elif problem=='claimable_prior':o['claimable_ids']=['coins']
    elif problem=='terminal_prior':o['all_terminal']=True
    elif problem=='wrong_panel':o['panel']='日常挑战'
    elif problem=='one_diagnostic':o['diagnostics'].pop()
    elif problem=='reverse_diagnostics':o['diagnostics'].reverse()
    elif problem=='outside_run':o['diagnostics'][0]['created_at']='2026-09-09T07:16:00+08:00'
    elif problem=='naive_diagnostic':o['diagnostics'][0]['created_at']='2026-09-09T07:18:06'
    elif problem=='missing_stamp':o['diagnostics'][0].pop('created_at')
    elif problem=='wrong_filename':o['diagnostics'][0]['path']='diagnostics/'+run['run_id']+'-logic.png'
    elif problem=='synthetic':o['diagnostics'][0]['synthetic']=True
    elif problem=='corrupt_image':(tmp_path/o['diagnostics'][0]['path']).write_bytes(b'changed')
    elif problem=='wrong_hash':o['diagnostics'][0]['sha256']='0'*64
    elif problem=='wrong_diag_source':o['diagnostics'][0]['run_id']='d'*32
    else:s.cancelled=True
    monkeypatch.setattr(daily,'_claim_action',lambda *a:pytest.fail('unproved dispatch'))
    with pytest.raises((FlowStopped,RuntimeError)):daily.claim(f)
    assert not s.calls and not j.data['receipts'] and (tmp_path/daily.PENDING_FILE).read_bytes()==raw
