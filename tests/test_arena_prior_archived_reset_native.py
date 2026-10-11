"""Mandatory persisted device frames; host boundary checks issue no game input."""
from copy import deepcopy
from datetime import datetime
import hashlib,json
from pathlib import Path
from types import SimpleNamespace
import cv2,numpy as np
import pytest
from ninja_daily import arena_daily as daily
from ninja_daily.journal import Journal
from ninja_daily.visual_flow import GuardedVisualFlow,FlowStopped
from test_arena_daily_native import native,base_native,graph
from test_gameplay_visuals import in_native_context

ROOT=Path(__file__).resolve().parents[1]
SOURCE='b8e7c9d403cd44a9a3517866c9a4a0d7'
CURRENT='c8509311028740fdbf3c24abe57aec7e'
FILES={
 'r193_arena_history_state_0223-daily-journal.json':'865f5ff05f439b618d3b6eb098218bced285a820f2ac222157692816360b89e3',
 'r193_arena_history_state_0223-arena-daily-pending.json':'0241bcff7c439775a260917a9431e07b6d0bde312b3335c9daf8a9d44c7439c7',
 SOURCE+'-5222843646374a6cb3806d54e2196f24.png':'56842b3b19ad76005cde4bc00c9e58152e6cafb11e790f8ecedc67a6c12d2f53',
 SOURCE+'-1aa78cf266694851b487f99cfe4d188f.png':'8be935150d2b60af23e091c9fd780ce1d00ad11cc70767d7823e3d382a174bfc',
 CURRENT+'-3fc45172450f46088bf1206713f58b48.png':'7561f81388fa8e10b19fa3359b38149078d102397c47291409517ac9bf41ed88',
 CURRENT+'-ff448cf42c2e47f68e986062a4cad870.png':'85de36d0db131d26b2e1f99b3d7c6c96f09902c6f11d6a24329ae238087e6e0d'}

def raw(name):
    p=ROOT/'.local/expanded-gameplay-20260907'/name;assert p.is_file(),p
    data=p.read_bytes();assert hashlib.sha256(data).hexdigest()==FILES[name]
    return data

def image(name):
    im=cv2.imdecode(np.frombuffer(raw(name),np.uint8),1)
    assert im.shape==(720,1280,3)
    return im

def journal(tmp_path):
    j=Journal(tmp_path);j.data=json.loads(raw(next(iter(FILES))))
    active=deepcopy(next(r for r in j.data['recent_runs'] if r['run_id']==CURRENT))
    active.update(state='running');j.data['active_run']=active
    j.current_day=lambda:'2026-10-07'
    j.now=lambda:datetime.fromisoformat('2026-10-08T02:22:00+08:00')
    old=raw('r193_arena_history_state_0223-arena-daily-pending.json')
    (tmp_path/daily.PENDING_FILE).write_bytes(old)
    directory=tmp_path/'arena-daily-history';directory.mkdir()
    (directory/(hashlib.sha256(old).hexdigest()+'.json')).write_bytes(old)
    (tmp_path/'diagnostics').mkdir()
    for name in FILES:
        if name.endswith('.png'):(tmp_path/'diagnostics'/name).write_bytes(raw(name))
    return j,old

def flow(reco,pixels,j):
    s=SimpleNamespace(ready=lambda *args:None,capture=lambda:pixels,
        click=lambda *args:pytest.fail('host test cannot issue game input'))
    return GuardedVisualFlow(s,reco,journal=j,pause=lambda:None,now=lambda:0.)

@pytest.mark.parametrize('name',[n for n in FILES if n.endswith('.png')])
def test_actual_saved_before_and_new_claimable_rows_remain_original_native(native,name):
    im=image(name)
    def check(reco):
        f=flow(reco,im,None);f.capture();rows=daily._rows(f)
        expected=[75,314378,0] if name.startswith(SOURCE) else [1000,4257416,1]
        assert [r['id'] for r in rows]==['coins','score','boss']
        assert [r['current'] for r in rows]==expected and [r['target'] for r in rows]==[1000,10000000,2]
        assert not f.evidence
    in_native_context(native,im,check)

def test_actual_prior_archive_chain_reaches_only_fresh_original_claim_guard(native,tmp_path,monkeypatch):
    j,old=journal(tmp_path);count=len(j.data['receipts']);im=image(CURRENT+'-3fc45172450f46088bf1206713f58b48.png')
    boundary=[]
    def stop(f,guard,attempting):
        f.capture();assert guard()=='safe';boundary.append('host-only')
        raise RuntimeError('fresh original boundary')
    monkeypatch.setattr(daily,'_claim_action',stop)
    def check(reco):
        f=flow(reco,im,j)
        with pytest.raises(RuntimeError,match='fresh original boundary'):daily.claim(f)
        assert any(e.get('cycle_observation_run')==SOURCE for e in f.evidence)
    in_native_context(native,im,check)
    assert boundary==['host-only'] and len(j.data['receipts'])==count
    assert (tmp_path/daily.PENDING_FILE).read_bytes()==old

@pytest.mark.parametrize('problem',['archive_corrupt','prior_image_corrupt','witness_missing','run_day','timestamp'])
def test_actual_chain_without_any_one_persisted_requirement_cannot_reach_input(native,tmp_path,monkeypatch,problem):
    j,old=journal(tmp_path);count=len(j.data['receipts'])
    prior=next(r for r in j.data['recent_runs'] if r['run_id']==SOURCE)
    evidence=prior['results'][0]['evidence']
    o=next(e for e in evidence if e.get('kind')=='objective_check')
    if problem=='archive_corrupt':next((tmp_path/'arena-daily-history').iterdir()).write_bytes(b'changed')
    elif problem=='prior_image_corrupt':(tmp_path/o['diagnostics'][0]['path']).write_bytes(b'changed')
    elif problem=='witness_missing':prior['results'][0]['evidence']=[e for e in evidence if e.get('kind')!='historical_pending']
    elif problem=='run_day':prior['day']='2026-10-06'
    else:o['diagnostics'][0]['created_at']='2026-10-08T02:30:00+08:00'
    monkeypatch.setattr(daily,'_claim_action',lambda *a:pytest.fail('unproved host boundary'))
    im=image(CURRENT+'-3fc45172450f46088bf1206713f58b48.png')
    def check(reco):
        with pytest.raises(FlowStopped):daily.claim(flow(reco,im,j))
    in_native_context(native,im,check)
    assert len(j.data['receipts'])==count and (tmp_path/daily.PENDING_FILE).read_bytes()==old

@pytest.mark.parametrize('leaf',['coins_goal','coins_value','score_goal','score_value','boss_goal','boss_value'])
def test_synthetic_mask_of_current_field_cannot_borrow_old_archive(native,graph,tmp_path,monkeypatch,leaf):
    j,old=journal(tmp_path);count=len(j.data['receipts'])
    im=image(CURRENT+'-3fc45172450f46088bf1206713f58b48.png')
    x,y,w,h=graph['玩法_arena_daily_'+leaf]['recognition']['param']['roi'];im[y:y+h,x:x+w]=0
    monkeypatch.setattr(daily,'_claim_action',lambda *a:pytest.fail('masked current guard'))
    def check(reco):
        with pytest.raises(FlowStopped):daily.claim(flow(reco,im,j))
    in_native_context(native,im,check)
    assert len(j.data['receipts'])==count and (tmp_path/daily.PENDING_FILE).read_bytes()==old
