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
FILES={'688c9f5580e34a8c8997fdc824054b15-7dd661ba230e46c1849224a33ba2e8e9.png': '217347178992a4d6c4ea120d4389f0afdc51f6c39c8dd4d5d17e4048c72796f6', 'r198_postclaim_4000_0512_00.png': '49e6a687b38a479d1756e617225a65969992ced9855365fa2a1978f1bdd3cd49', 'arena-63309763f152496f953f626a8f5f2f13.png': 'fc5a7c57297dbff5527df9adcfc3d5f4b889c7b63e0512f166e302230d79be5f', '688c9f5580e34a8c8997fdc824054b15-31da1ef01a2746bfb1c1084220c6adb3.png': 'd09b36fcd5f0892db80168bd0feec92a1c8416b559f9708eb085065a5e15cb26', 'r198_coins_state_0507-daily-journal.json': 'fce39bd3b4dccf596a16d28efe8c514e50d5a51bc3dc01e2033c8d9e100d5137', 'r198_coins_state_0507-arena-daily-pending.json': 'adfad2c51cf1ecbf65013e87791159003890986ba96b49bad84c5afefe364ad9'}

def raw(name):
    p=ROOT/'.local/expanded-gameplay-20260907'/name;assert p.is_file(),p
    data=p.read_bytes();assert hashlib.sha256(data).hexdigest()==FILES[name]
    return data

def image(name):
    im=cv2.imdecode(np.frombuffer(raw(name),np.uint8),1)
    assert im.shape in ((720,1280,3),(1440,2560,3))
    return im if im.shape[0]==720 else cv2.resize(im,(1280,720),interpolation=cv2.INTER_AREA)

AFTER='688c9f5580e34a8c8997fdc824054b15-7dd661ba230e46c1849224a33ba2e8e9.png'
WATCH='r198_postclaim_4000_0512_00.png'
REWARD='arena-63309763f152496f953f626a8f5f2f13.png'

def flow(reco,im,j=None):
    s=SimpleNamespace(ready=lambda *a:None,capture=lambda:im,
                      click=lambda *a:pytest.fail('host replay cannot send input'))
    return GuardedVisualFlow(s,reco,journal=j,now=lambda:0.,pause=lambda:None)

@pytest.mark.parametrize('name',[AFTER,WATCH])
def test_actual_2793_of_4000_row_uses_exact_42_and_enabled_strip(native,name):
    im=image(name)
    def check(reco):
        f=flow(reco,im);f.capture();rows=daily._rows(f)
        assert [(r['id'],r['current'],r['target'],r['state']) for r in rows]==[
            ('coins',2793,4000,'in_progress'),('score',9738306,10000000,'in_progress'),
            ('boss',3,4,'in_progress')]
        assert not f.details['arena_daily_coins_active'].hit
        assert f.details['arena_daily_coins_tier4000_active'].hit and not f.evidence
        assert not f.details['arena_daily_boss_active'].hit
        assert f.details['arena_daily_boss_tier4_active'].hit
    in_native_context(native,im,check)

@pytest.mark.parametrize('leaf',['coins_tier4000_amount','coins_tier2500_bright','coins_title','coins_goal',
                               'coins_value','score_goal','score_value','boss_goal','boss_value',
                               'monsters_tier1500_icon','boss_tier4_amount','monsters_tier1500_bright'])
def test_synthetic_mask_of_current_identity_cannot_complete_rows(native,graph,leaf):
    im=image(AFTER).copy();x,y,w,h=graph['玩法_arena_daily_'+leaf]['recognition']['param']['roi']
    im[y:y+h,x:x+w]=0
    def check(reco):
        f=flow(reco,im);f.capture()
        with pytest.raises(FlowStopped):daily._rows(f)
    in_native_context(native,im,check)

@pytest.mark.parametrize('name',[REWARD,'688c9f5580e34a8c8997fdc824054b15-31da1ef01a2746bfb1c1084220c6adb3.png'])
def test_actual_reward_and_old_2000_tier_cannot_supply_4000_state(native,name):
    im=image(name)
    def check(reco):
        assert not reco('玩法_arena_daily_coins_tier4000_active',im).hit
        assert not reco('玩法_arena_daily_boss_tier4_active',im).hit
    in_native_context(native,im,check)

@pytest.mark.parametrize('missing_receipt',[False,True])
def test_actual_confirm_attempted_recovery_only_closes_existing_claim(native,tmp_path,missing_receipt):
    j=Journal(tmp_path,now=lambda:datetime.fromisoformat('2026-10-08T05:15:00+08:00'))
    j.data=json.loads(raw('r198_coins_state_0507-daily-journal.json'))
    active=dict(run_id='d'*32,day='2026-10-08',state='running',results=[],
                request=j.data['recent_runs'][-1]['request'],started_at='2026-10-08T05:15:00+08:00')
    j.data['active_run']=active
    pending=raw('r198_coins_state_0507-arena-daily-pending.json')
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
            assert result['success'] and result['recovering'] and result['claimed_ids']==['coins','boss']
            assert not result.get('claim_attempted') and not result.get('confirm_attempted')
            saved=daily._load(f)
            assert saved['status']=='completed' and saved['source_run']==marker['source_run']
            assert saved['receipt']==marker['receipt']
        assert len(j.data['receipts'])==count
    in_native_context(native,im,check)
