"""Mandatory actual post-confirm frames; host recovery never sends game input."""
from datetime import datetime
from pathlib import Path
from types import SimpleNamespace
import hashlib,json
import cv2,numpy as np
import pytest
from ninja_daily import arena_daily as daily
from ninja_daily.journal import Journal
from ninja_daily.visual_flow import GuardedVisualFlow,FlowStopped
from test_arena_daily_native import native,base_native,graph
from test_gameplay_visuals import in_native_context

ROOT=Path(__file__).resolve().parents[1]
FILES={'637e5c98e6104e078a8d11ac4589616b-0582343b5a624e2e9e3cdfe8b3a54b47.png': 'fd8f2a10ad01febb75cb58c6810eea8b9285cb6573cdac9c3409e873cc21e008', 'r194_postclaim_actual_0253_00.png': 'ce96bfcfc5cf88ae91967f8e1573b6c05c82d2e9ac172ac34edc4c7e10c7a808', 'arena-e874d2f1d6474f50b7f590f6c0c366fb.png': '30c0af75097a12695f4cbfa7419848bfa3d476ec9681175e612dbc396b2fc11e', 'c8509311028740fdbf3c24abe57aec7e-3fc45172450f46088bf1206713f58b48.png': '7561f81388fa8e10b19fa3359b38149078d102397c47291409517ac9bf41ed88', 'r194_arena_state_0252-daily-journal.json': '249f4b17f13898960c379d1ca04670b5835d37412eecf9762b12ff391eba81a5', 'r194_arena_state_0252-arena-daily-pending.json': '6a55fa0ee47bc44e464a9a8779e53f94b8be2ea0aa35979aac810b03463e512f'}

def raw(name):
    p=ROOT/'.local/expanded-gameplay-20260907'/name;assert p.is_file(),p
    data=p.read_bytes();assert hashlib.sha256(data).hexdigest()==FILES[name]
    return data

def image(name):
    im=cv2.imdecode(np.frombuffer(raw(name),np.uint8),1)
    assert im.shape in ((720,1280,3),(1440,2560,3))
    return im if im.shape[0]==720 else cv2.resize(im,(1280,720),interpolation=cv2.INTER_AREA)

AFTER='637e5c98e6104e078a8d11ac4589616b-0582343b5a624e2e9e3cdfe8b3a54b47.png'
WATCH='r194_postclaim_actual_0253_00.png'
REWARD='arena-e874d2f1d6474f50b7f590f6c0c366fb.png'

def flow(reco,im,j=None):
    s=SimpleNamespace(ready=lambda *a:None,capture=lambda:im,
                      click=lambda *a:pytest.fail('host replay cannot send input'))
    return GuardedVisualFlow(s,reco,journal=j,now=lambda:0.,pause=lambda:None)

@pytest.mark.parametrize('name',[AFTER,WATCH])
def test_actual_1312_of_2000_row_uses_exact_27_and_enabled_strip(native,name):
    im=image(name)
    def check(reco):
        f=flow(reco,im);f.capture();rows=daily._rows(f)
        assert [(r['id'],r['current'],r['target'],r['state']) for r in rows]==[
            ('coins',1312,2000,'in_progress'),('score',4257416,10000000,'in_progress'),
            ('boss',1,2,'in_progress')]
        assert not f.details['arena_daily_coins_active'].hit
        assert f.details['arena_daily_coins_tier2000_active'].hit and not f.evidence
    in_native_context(native,im,check)

@pytest.mark.parametrize('leaf',['coins_tier2000_amount','coins_tier2500_bright','coins_title','coins_goal',
                               'coins_value','score_goal','score_value','boss_goal','boss_value'])
def test_synthetic_mask_of_current_identity_cannot_complete_rows(native,graph,leaf):
    im=image(AFTER).copy();x,y,w,h=graph['玩法_arena_daily_'+leaf]['recognition']['param']['roi']
    im[y:y+h,x:x+w]=0
    def check(reco):
        f=flow(reco,im);f.capture()
        with pytest.raises(FlowStopped):daily._rows(f)
    in_native_context(native,im,check)

@pytest.mark.parametrize('name',[REWARD,'c8509311028740fdbf3c24abe57aec7e-3fc45172450f46088bf1206713f58b48.png'])
def test_actual_reward_and_old_1000_tier_cannot_supply_2000_state(native,name):
    im=image(name)
    def check(reco):assert not reco('玩法_arena_daily_coins_tier2000_active',im).hit
    in_native_context(native,im,check)

@pytest.mark.parametrize('missing_receipt',[False,True])
def test_actual_confirm_attempted_recovery_only_closes_existing_claim(native,tmp_path,missing_receipt):
    j=Journal(tmp_path,now=lambda:datetime.fromisoformat('2026-10-08T02:55:00+08:00'))
    j.data=json.loads(raw('r194_arena_state_0252-daily-journal.json'))
    active=dict(run_id='d'*32,day='2026-10-07',state='running',results=[],
                request=j.data['recent_runs'][-1]['request'],started_at='2026-10-08T02:55:00+08:00')
    j.data['active_run']=active
    pending=raw('r194_arena_state_0252-arena-daily-pending.json')
    (tmp_path/daily.PENDING_FILE).write_bytes(pending)
    marker=json.loads(pending);target=tmp_path/marker['receipt']['path'];target.parent.mkdir()
    if not missing_receipt:target.write_bytes(raw(REWARD))
    count=len(j.data['receipts']);im=image(AFTER)
    def check(reco):
        f=flow(reco,im,j)
        if missing_receipt:
            with pytest.raises(FlowStopped,match='文件缺失'):daily.claim(f)
            assert (tmp_path/daily.PENDING_FILE).read_bytes()==pending
        else:
            result=daily.claim(f)
            assert result['success'] and result['recovering'] and result['claimed_ids']==['coins']
            assert not result.get('claim_attempted') and not result.get('confirm_attempted')
            saved=daily._load(f)
            assert saved['status']=='completed' and saved['source_run']==marker['source_run']
            assert saved['receipt']==marker['receipt']
        assert len(j.data['receipts'])==count
    in_native_context(native,im,check)
