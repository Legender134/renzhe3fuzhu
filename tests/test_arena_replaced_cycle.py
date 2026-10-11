"""A recorded counter reset links a changed panel to its newly earned tier."""
import json,hashlib
from copy import deepcopy
import pytest
from ninja_daily import arena_daily as daily
from ninja_daily.visual_flow import FlowStopped
from test_arena_oct02_challenges import october


def setup(tmp_path):
    s,f,j=october(tmp_path)
    observation=daily.read(f)
    # The real journal's diagnostics have hashes and retain their private files.
    for index,saved in enumerate(observation['diagnostics']):
        p=tmp_path/saved['path'];p.parent.mkdir(exist_ok=True);p.write_bytes(b'fixture-'+bytes([index]))
        saved['sha256']=hashlib.sha256(p.read_bytes()).hexdigest()
    before=deepcopy(observation);before['day']='2026-09-08';before['run_id']='b'*32
    before['objectives']=[
        dict(id='coins',title='金币收集',goal='拾取4500个忍币',current=4500,target=4500,state='tier_claimable'),
        dict(id='weapon',title='武器大师',goal='释放8次武器技能',current=8,target=8,state='tier_claimable'),
        dict(id='monsters',title='击杀怪物',goal='消灭700只怪物',current=700,target=700,state='tier_claimable')]
    before['claimable_ids']=['coins','weapon','monsters']
    daily._write(f,dict(version=1,source='arena_daily',day=before['day'],source_run=before['run_id'],before=before),'attempted')
    s.scenes['before']['arena_daily_monsters_value']='700/700'
    s.scenes['before']['arena_daily_claim']='一键领取'
    raw=(tmp_path/daily.PENDING_FILE).read_bytes()
    return s,f,j,observation,raw


@pytest.mark.parametrize('persisted',[False,True])
def test_saved_lower_counter_allows_exact_archive_before_new_dispatch(tmp_path,monkeypatch,persisted):
    s,f,j,observation,raw=setup(tmp_path)
    if persisted:
        j.data['recent_runs']=[dict(day=j.current_day(),run_id=observation['run_id'],results=[dict(id='arena',evidence=[observation])])]
        f.evidence=[]
    def stop_at_dispatch(flow,guard,attempting):
        archives=list((tmp_path/'arena-daily-history').glob('*.json'))
        assert len(archives)==1 and archives[0].read_bytes()==raw
        flow.capture();assert guard()=='safe'
        raise RuntimeError('verified new dispatch boundary')
    monkeypatch.setattr(daily,'_claim_action',stop_at_dispatch)
    with pytest.raises(RuntimeError,match='verified new dispatch'):daily.claim(f)
    assert not s.calls
    assert any(row.get('cycle_observation_run')==observation['run_id'] for row in f.evidence)


@pytest.mark.parametrize('problem',['missing','corrupt_file','wrong_day','wrong_run','full_counter','one_frame','changed_goal','missing_archive'])
def test_missing_or_inconsistent_reset_proof_cannot_replay_old_tier(tmp_path,monkeypatch,problem):
    s,f,j,observation,raw=setup(tmp_path)
    if problem=='missing':f.evidence=[]
    elif problem=='corrupt_file':(tmp_path/observation['diagnostics'][0]['path']).write_bytes(b'changed')
    elif problem=='wrong_day':observation['day']='2026-09-08'
    elif problem=='wrong_run':observation['run_id']='c'*32
    elif problem=='full_counter':observation['objectives'][2].update(current=700,state='tier_claimable')
    elif problem=='one_frame':observation['diagnostics'].pop()
    elif problem=='changed_goal':observation['objectives'][2]['goal']='消灭1500只怪物'
    else:
        def fail(*a):raise OSError('archive unavailable')
        monkeypatch.setattr(daily,'_archive_historical',fail)
    with pytest.raises((FlowStopped,OSError)):daily.claim(f)
    assert not s.calls and (tmp_path/daily.PENDING_FILE).read_bytes()==raw
