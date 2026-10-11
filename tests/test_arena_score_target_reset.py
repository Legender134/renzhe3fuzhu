"""Finite observed score-target replacement; simulated dispatch is not owned."""
import hashlib
from copy import deepcopy

import cv2
import numpy as np
import pytest

from ninja_daily import arena_daily as daily
from ninja_daily.visual_flow import FlowStopped
from test_arena_daily_objectives import make


def setup(tmp_path):
    s,f,j=make(tmp_path)
    page={'arena_daily_page':True}
    for ident,title,goal,value in (
        ('coins','金币收集','拾取1000个忍币','75/1000'),
        ('score','勤学苦练','累计得分达到1000万','314378/10000000'),
        ('boss','击杀BOSS','消灭2个BOSS','0/2')):
        for part,text in zip(('title','goal','value'),(title,goal,value)):
            page['arena_daily_'+ident+'_'+part]=text
        page['arena_daily_'+ident+'_active']=True
    s.scenes['before']=page
    observation=daily.read(f)
    # Host-only PNG fixtures exercise persisted source/path/hash validation.
    for index,saved in enumerate(observation['diagnostics']):
        saved.pop('synthetic')
        saved['path']='diagnostics/'+observation['run_id']+'-logic-'+str(index)+'.png'
        path=tmp_path/saved['path'];path.parent.mkdir(exist_ok=True)
        ok,encoded=cv2.imencode('.png',np.full((4,4,3),index,np.uint8));assert ok
        path.write_bytes(encoded.tobytes())
        saved['sha256']=hashlib.sha256(path.read_bytes()).hexdigest()
    before=deepcopy(observation);before.update(day='2026-09-08',run_id='b'*32)
    before['objectives']=[
        dict(id='ninjutsu',title='忍术达人',goal='释放12次忍术',current=12,target=12,state='tier_claimable'),
        dict(id='score',title='勤学苦练',goal='累计得分达到2000万',current=20000000,target=20000000,state='tier_claimable'),
        dict(id='monsters',title='击杀怪物',goal='消灭2500只怪物',current=1818,target=2500,state='in_progress')]
    before['claimable_ids']=['ninjutsu','score']
    historical=dict(version=1,source='arena_daily',day=before['day'],source_run=before['run_id'],
        before=before,items=[dict(name='铁锤',quantity=44),dict(name='竞技币',quantity=425)],
        prior_receipts=[],receipt_run='b'*32,receipt={})
    daily._write(f,historical,'completed')
    raw=(tmp_path/daily.PENDING_FILE).read_bytes()
    s.scenes['before'].update(arena_daily_score_value='10000000/10000000',arena_daily_claim='一键领取')
    return s,f,j,observation,raw


def test_only_current_run_lower_two_frame_observation_reaches_archived_single_attempt(tmp_path,monkeypatch):
    s,f,j,observation,raw=setup(tmp_path)
    dispatch=[]
    def boundary(flow,guard,attempting):
        archives=list((tmp_path/'arena-daily-history').glob('*.json'))
        assert len(archives)==1 and archives[0].read_bytes()==raw
        flow.capture();assert guard()=='safe'
        attempting()
        assert daily._load(flow)['status']=='attempted'
        dispatch.append('simulated-uncertain-input')
        return False
    monkeypatch.setattr(daily,'_claim_action',boundary)
    with pytest.raises(FlowStopped,match='领取未执行'):daily.claim(f)
    assert dispatch==['simulated-uncertain-input'] and not s.calls and not j.data['receipts']
    # Conservative attempted marker permits recovery only, never a second claim.
    with pytest.raises(FlowStopped):daily.claim(f)
    assert len(dispatch)==1 and not j.data['receipts']


@pytest.mark.parametrize('problem',[
    'missing','wrong_day','wrong_run','recent_other_run','one_frame','same_path','corrupt',
    'escape','wrong_directory','wrong_filename','not_png','synthetic','source_mismatch',
    'full_prior','negative_prior','future_counter','changed_goal','changed_target','changed_title',
    'partial_rows','old_not_completed','old_score_target','old_ninjutsu_target',
    'new_score_target','new_coins_target','new_boss_target','archive_failure','cancelled'])
def test_absent_or_inconsistent_transition_proof_keeps_old_bytes_and_zero_input(tmp_path,monkeypatch,problem):
    s,f,j,o,raw=setup(tmp_path)
    if problem=='missing':f.evidence=[]
    elif problem=='wrong_day':o['day']='2026-09-08'
    elif problem=='wrong_run':o['run_id']='c'*32
    elif problem=='recent_other_run':
        o['run_id']='c'*32
        j.data['recent_runs']=[dict(day=j.current_day(),run_id='c'*32,results=[dict(id='arena',evidence=[o])])]
        f.evidence=[]
    elif problem=='one_frame':o['diagnostics'].pop()
    elif problem=='same_path':o['diagnostics'][1]=deepcopy(o['diagnostics'][0])
    elif problem=='corrupt':(tmp_path/o['diagnostics'][0]['path']).write_bytes(b'changed')
    elif problem in ('escape','wrong_directory','wrong_filename','not_png'):
        d=o['diagnostics'][0];old=tmp_path/d['path']
        if problem=='escape':d['path']='../outside-reset-proof.png'
        if problem=='wrong_directory':d['path']='receipts/'+old.name
        if problem=='wrong_filename':d['path']='diagnostics/unrelated.png'
        path=tmp_path/d['path'];path.parent.mkdir(exist_ok=True)
        path.write_bytes(b'not a PNG' if problem=='not_png' else old.read_bytes())
        d['sha256']=hashlib.sha256(path.read_bytes()).hexdigest()
    elif problem=='synthetic':o['diagnostics'][0]['synthetic']=True
    elif problem=='source_mismatch':o['diagnostics'][0]['run_id']='c'*32
    elif problem=='full_prior':o['objectives'][1].update(current=10000000,state='tier_claimable')
    elif problem=='negative_prior':o['objectives'][1]['current']=-1
    elif problem=='future_counter':o['objectives'][0]['current']=76
    elif problem=='changed_goal':o['objectives'][1]['goal']='累计得分达到2000万'
    elif problem=='changed_target':o['objectives'][1]['target']=20000000
    elif problem=='changed_title':o['objectives'][1]['title']='武器大师'
    elif problem=='partial_rows':o['objectives'].pop()
    elif problem.startswith('old_'):
        h=daily._load(f)
        if problem=='old_not_completed':h['status']='attempted'
        elif problem=='old_score_target':h['before']['objectives'][1].update(goal='累计得分达到3500万',target=35000000,current=35000000)
        else:h['before']['objectives'][0].update(goal='释放8次忍术',target=8,current=8)
        daily._write(f,h,h['status']);raw=(tmp_path/daily.PENDING_FILE).read_bytes()
    elif problem.startswith('new_'):
        ident=problem.split('_')[1];target={'score':20000000,'coins':2500,'boss':6}[ident]
        goal={'score':'累计得分达到2000万','coins':'拾取2500个忍币','boss':'消灭6个BOSS'}[ident]
        s.scenes['before']['arena_daily_'+ident+'_goal']=goal
        s.scenes['before']['arena_daily_'+ident+'_value']=str(target)+'/'+str(target)
    elif problem=='archive_failure':
        monkeypatch.setattr(daily,'_archive_historical',lambda *a:(_ for _ in ()).throw(OSError('archive unavailable')))
    else:s.cancelled=True
    monkeypatch.setattr(daily,'_claim_action',lambda *a:pytest.fail('unproved dispatch'))
    with pytest.raises((FlowStopped,RuntimeError,OSError)):daily.claim(f)
    assert not s.calls and not j.data['receipts'] and (tmp_path/daily.PENDING_FILE).read_bytes()==raw
