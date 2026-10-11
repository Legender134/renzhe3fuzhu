"""Single old ration loot cannot borrow another source or confirmation intent."""
import hashlib
import json
from copy import deepcopy
from types import SimpleNamespace
import cv2
import numpy as np
import pytest
from ninja_daily import arena_result_recovery as recovery
from ninja_daily.visual_flow import FlowStopped
from test_arena_neutral_pair_recovery import fixture as pair_fixture, OLD, NEW

FILES = {
    'f004e0c4cb414bebb47f63c95eacf520-896b197e226643d0af7e1f73c1240703.png':
        'ddba1cb0c85f1869c277f47cd437b5e47357b204841ad5ed5709524476920187',
    'r207_arena_watch_0747_00.png':
        'dd61b5978b8952c8b60b446c267d292f25045c635549a7aaa747893412a11ea7',
}

def fixture(tmp_path):
    s,f,r,source=pair_fixture(tmp_path)
    s.scenes['chest'].remove('arena_result_best_pair_chest')
    s.scenes['chest'].add('arena_result_classic_ration1_chest')
    source['results'][0]['reason']='竞技场结果与死亡或接力冲突，未继续。'
    ev=source['results'][0]['evidence']
    ev.append(dict(kind='postbattle_steps',attempted=[],acknowledged=[],settlement_confirmed=False,outcome='unverified'))
    diag=next(v for v in ev if v.get('kind')=='diagnostic')
    ok,png=cv2.imencode('.png',np.ones((720,1280,3),np.uint8));assert ok
    raw=png.tobytes();(tmp_path/diag['path']).write_bytes(raw);diag['sha256']=hashlib.sha256(raw).hexdigest()
    original=f.recognize
    def reco(name,image):
        if isinstance(image,np.ndarray):
            return SimpleNamespace(hit=name=='玩法_arena_revive_wait',box=[10,10,30,30])
        return original(name,image)
    f.recognize=reco
    return s,f,r,source

def test_ration_recovery_retains_old_completed_marker_and_failed_source_bytes(tmp_path):
    s,f,r,source=fixture(tmp_path);before=deepcopy(source)
    # A different completed record must survive byte for byte.
    (tmp_path/'old').mkdir()
    s0,f0,r0,_=pair_fixture(tmp_path/'old');recovery.recover(f0)
    old=(tmp_path/'old'/recovery.FILE).read_bytes();(tmp_path/recovery.FILE).write_bytes(old)
    (tmp_path/'receipts').mkdir()
    (tmp_path/r0[0]['path']).write_bytes((tmp_path/'old'/r0[0]['path']).read_bytes())
    original=f.recognize;recovery.recover(f,True)
    assert source==before and (tmp_path/recovery.FILE).read_bytes()==old
    assert s.scene=='lobby' and len(r)==1 and len(s.calls)==3
    assert f.recognize is original and s.deadline==100.
    marker=json.loads((tmp_path/recovery.RATION_FILE).read_text('utf8'))
    assert marker['status']=='completed' and marker['source_run']==OLD and marker['recovery_run']==NEW
    assert next(v for v in f.evidence if v.get('source_run')==OLD)['new_battle'] is False
    assert not any(v.get('kind')=='run_counts' for v in f.evidence)

@pytest.mark.parametrize('fault',['wrong_reason','missing_steps','duplicate_steps','attempted','acknowledged',
    'confirmed','outcome','missing_wait','pause','unknown','friend','malformed_hit','invalid_png',
    'prior_owned','completed_run','changed_hash','different_day','old_profile'])
def test_source_rejection_never_inputs_or_reserves(tmp_path,fault):
    s,f,r,source=fixture(tmp_path);ev=source['results'][0]['evidence'];steps=ev[-1]
    if fault=='wrong_reason':source['results'][0]['reason']='战斗页面未知，已停止后续动作。'
    elif fault=='missing_steps':ev.remove(steps)
    elif fault=='duplicate_steps':ev.append(deepcopy(steps))
    elif fault in ('attempted','acknowledged'):steps[fault]=['confirm']
    elif fault=='confirmed':steps['settlement_confirmed']=True
    elif fault=='outcome':steps['outcome']='completed'
    elif fault in ('missing_wait','pause','unknown','friend','malformed_hit'):
        original=f.recognize
        target={'missing_wait':'arena_revive_wait','pause':'pve_navigation_pause_dialog',
            'unknown':'pve_navigation_unknown_dialog','friend':'pve_navigation_friend_overlay',
            'malformed_hit':'arena_revive_wait'}[fault]
        def bad(name,image):
            if isinstance(image,np.ndarray) and name=='玩法_'+target:
                return SimpleNamespace(hit=None if fault=='malformed_hit' else fault!='missing_wait',box=None)
            return original(name,image)
        f.recognize=bad
    elif fault=='invalid_png':
        d=next(v for v in ev if v.get('kind')=='diagnostic');raw=b'\x89PNG\r\n\x1a\nbad'
        (tmp_path/d['path']).write_bytes(raw);d['sha256']=hashlib.sha256(raw).hexdigest()
    elif fault=='prior_owned':f.journal.data['receipts'].append(dict(run_id=OLD,task_id='arena'))
    elif fault=='completed_run':ev[0]['completed_runs']=1
    elif fault=='changed_hash':next(v for v in ev if v.get('kind')=='diagnostic')['sha256']='e'*64
    elif fault=='different_day':source['day']='2026-10-06'
    with pytest.raises(FlowStopped):recovery.recover(f,fault!='old_profile')
    assert not s.calls and not r and not (tmp_path/recovery.RATION_FILE).exists()

@pytest.mark.parametrize('fault',['pair_chest','partial_chest','pause_dialog','unknown_dialog','friend_overlay',
    'death','revive','card_shop','relay_selector','stale','cancel','changed_day'])
def test_current_chest_needs_exact_ration_and_every_original_guard(tmp_path,fault):
    s,f,r,_=fixture(tmp_path)
    if fault in ('pair_chest','partial_chest'):
        s.scenes['chest'].remove('arena_result_classic_ration1_chest')
        if fault=='pair_chest':s.scenes['chest'].add('arena_result_best_pair_chest')
    elif fault=='stale':
        original=f.recognize
        def slow(name,image):s.clock+=2.;return original(name,image)
        f.recognize=slow
    elif fault=='cancel':s.cancel=True
    elif fault=='changed_day':f.journal.current_day=lambda:'2026-10-08'
    else:s.scenes['chest'].add(fault)
    with pytest.raises((FlowStopped,RuntimeError)):recovery.recover(f,True)
    assert not s.calls and not r and not (tmp_path/recovery.RATION_FILE).exists()

@pytest.mark.parametrize('phase',['chest','rank','final'])
def test_uncertain_ack_reservation_is_not_replayed(tmp_path,phase):
    s,f,r,_=fixture(tmp_path);click=s.click
    def uncertain(*args):
        if s.scene==phase:s.calls.append((phase,'failed'));return False
        return click(*args)
    s.click=uncertain
    with pytest.raises(RuntimeError):recovery.recover(f,True)
    before=list(s.calls);s.failure=''
    with pytest.raises(FlowStopped):recovery.recover(f,True)
    assert s.calls==before and len(r)==1

def test_invitation_ration_path_reaches_home_without_new_battle(tmp_path):
    from ninja_daily.invite_settings import InvitationUI
    s,f,r,_=fixture(tmp_path);calls=[]
    def home(task):
        assert task=='arena' and s.scene=='lobby'
        s.scenes['home']={'home'};s.scene='home';calls.append('home')
    f.home=home;f._preproof=lambda operation:calls.append('settings')
    f._arena_menu_call=lambda operation:operation();f.wait=lambda *a,**kw:None
    ui=InvitationUI(f);ui.enter()
    assert calls==['home','settings'] and len(r)==1 and ui.opened
