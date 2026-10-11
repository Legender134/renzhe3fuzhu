"""Durable navigation recovery never replays steps or changes failed results."""
from copy import deepcopy
from types import SimpleNamespace
import hashlib,json
import cv2,numpy as np
import pytest
from ninja_daily.three_v_three_result_recovery import recover_navigation,STEPS
from ninja_daily.visual_flow import FlowStopped,StalePreAction
from test_3v3_s29_maps_results import results

SOURCE='8'*32


def setup(tmp_path):
    s,f,j=results();s.scene='notice'
    payload=cv2.imencode('.png',np.full((720,1280,3),90,np.uint8))[1].tobytes()
    relative='diagnostics/'+SOURCE+'-'+'a'*32+'.png'
    path=tmp_path/relative;path.parent.mkdir();path.write_bytes(payload)
    row=dict(id='3v3',state='failed',evidence=[
        dict(kind='basic_attempts',map='鸦之巢',attempts={'jump':3}),
        dict(kind='run_counts',started_runs=1,completed_runs=0),
        dict(kind='diagnostic',name='玩法_last_frame',run_id=SOURCE,path=relative,
             sha256=hashlib.sha256(payload).hexdigest(),created_at='2026-10-08T14:58:36+08:00')])
    source=dict(run_id=SOURCE,day='2026-10-08',state='failed',results=[row],
        started_at='2026-10-08T14:55:08+08:00',finished_at='2026-10-08T14:58:37+08:00')
    data=dict(active_run=dict(run_id='b'*32,day='2026-10-08',request={'tasks':['3v3']}),recent_runs=[source])
    j.root=tmp_path;j.data=data;f.journal=j
    (tmp_path/'invitation-settings.json').write_text(json.dumps(dict(version=1,original=True,pending=True)))
    original=f.recognize
    def recognize(node,image):
        if getattr(image,'ndim',None)==3:
            assert node=='玩法_3v3_spectator'
            return SimpleNamespace(hit=True,box=[592,649,99,36])
        return original(node,image)
    f.recognize=recognize
    return s,f,j,source,tmp_path/('3v3-result-recovery-'+SOURCE+'.json')


def test_source_navigation_finishes_original_chain_once_without_new_receipt(tmp_path):
    s,f,j,source,path=setup(tmp_path);before=deepcopy(j.data);original=f.act
    recover_navigation(f)
    assert s.calls[:4]==list(zip(('notice','progress','personal','score'),(*STEPS[:3],'settlement_dismiss')))
    assert s.scene=='home' and not j.receipts and j.data==before and source['state']=='failed'
    assert f.act==original and json.loads(path.read_text())['status']=='completed'
    assert f.evidence[-1]['new_battle'] is False and f.evidence[-1]['reward_claimed'] is False
    assert not any(e.get('kind')=='settlement' for e in f.evidence)


@pytest.mark.parametrize('bad',['no_task','lease','day','state','two_starts','completed','no_control',
                              'wrong_id','path','sha','time','later_completed','missing_diagnostic'])
def test_unproved_source_stops_before_any_navigation(tmp_path,bad):
    s,f,j,source,path=setup(tmp_path);row=source['results'][0];diag=row['evidence'][-1]
    if bad=='no_task':j.data['active_run']['request']['tasks']=['arena']
    elif bad=='lease':(tmp_path/'invitation-settings.json').write_text('{"version":1,"original":true,"pending":false}')
    elif bad=='day':source['day']='2026-10-07'
    elif bad=='state':source['state']='finished'
    elif bad=='two_starts':row['evidence'][1]['started_runs']=2
    elif bad=='completed':row['evidence'][1]['completed_runs']=1
    elif bad=='no_control':row['evidence'][0]['attempts']={}
    elif bad=='wrong_id':diag['run_id']='a'*32
    elif bad=='path':diag['path']='../outside.png'
    elif bad=='sha':diag['sha256']='0'*64
    elif bad=='time':diag['created_at']='2026-10-08T14:58:38+08:00'
    elif bad=='missing_diagnostic':row['evidence'].pop()
    else:
        newer=deepcopy(source);newer['run_id']='c'*32;newer['results'][0]['evidence'][1]['completed_runs']=1
        j.data['recent_runs'].append(newer)
    with pytest.raises(FlowStopped):recover_navigation(f)
    assert not s.calls and not j.receipts and not path.exists()


@pytest.mark.parametrize('danger',['pause_dialog','unknown_dialog','friend_overlay','death','revive','card_shop','relay_selector'])
def test_original_result_dangers_remain_before_first_input(tmp_path,danger):
    s,f,j,source,path=setup(tmp_path);s.scenes['notice'].add(danger)
    with pytest.raises(FlowStopped):recover_navigation(f)
    assert not s.calls and not j.receipts
    assert json.loads(path.read_text())['attempted']==[]


def test_acknowledged_notice_is_not_replayed_after_crash_but_next_page_can_resume(tmp_path):
    s,f,j,source,path=setup(tmp_path);s.transitions[('notice',STEPS[0])]='notice'
    with pytest.raises(FlowStopped):recover_navigation(f)
    assert s.calls==[('notice',STEPS[0])]
    with pytest.raises(FlowStopped,match='未重复点击'):recover_navigation(f)
    assert len(s.calls)==1
    s.scene='progress';recover_navigation(f)
    assert [target for _,target in s.calls[:4]]==[*STEPS[:3],'settlement_dismiss'] and not j.receipts


def test_stale_action_is_durable_attempt_without_ack_and_cannot_retry(tmp_path):
    s,f,j,source,path=setup(tmp_path);reco=f.recognize
    def slow(node,image):
        result=reco(node,image)
        if isinstance(image,str) and image=='notice' and node=='玩法_3v3_notice_continue':s.clock+=1.71
        return result
    f.recognize=slow
    with pytest.raises(StalePreAction):recover_navigation(f)
    marker=json.loads(path.read_text())
    assert marker['attempted']==[STEPS[0]] and marker['acknowledged']==[] and not s.calls
    with pytest.raises(FlowStopped,match='未重复点击'):recover_navigation(f)
    assert not s.calls and not j.receipts


def test_original_deadline_and_cancel_still_win_before_source_check(tmp_path):
    s,f,j,source,path=setup(tmp_path);s.cancel=True
    with pytest.raises(RuntimeError):recover_navigation(f)
    assert not path.exists() and not s.calls


def test_non_spectator_diagnostic_cannot_authorize_result_recovery(tmp_path):
    s,f,j,source,path=setup(tmp_path);reco=f.recognize
    f.recognize=lambda name,image:SimpleNamespace(hit=False,box=None) if getattr(image,'ndim',None)==3 else reco(name,image)
    with pytest.raises(FlowStopped,match='完整观战身份'):recover_navigation(f)
    assert not path.exists() and not s.calls


def test_invitation_routes_selected_result_recovery_before_settings(monkeypatch):
    from test_invitation_3v3_lobby_recovery import Flow
    from ninja_daily.invite_settings import InvitationUI
    from ninja_daily import three_v_three_result_recovery
    f=Flow();f.page='result';f.nodes={'3v3_result_notice'}
    f.journal=SimpleNamespace(data={'active_run':{'request':{'tasks':['3v3']}}})
    def recover(flow):flow.calls.append('source_recovery');flow.page='home'
    monkeypatch.setattr(three_v_three_result_recovery,'recover_navigation',recover)
    InvitationUI(f).enter()
    assert f.calls==['source_recovery','settings']


def test_unselected_result_is_never_given_recovery_authorization(monkeypatch):
    from test_invitation_3v3_lobby_recovery import Flow
    from ninja_daily.invite_settings import InvitationUI
    from ninja_daily import three_v_three_result_recovery
    f=Flow();f.page='result';f.nodes={'3v3_result_notice'}
    f.journal=SimpleNamespace(data={'active_run':{'request':{'tasks':['rice']}}})
    monkeypatch.setattr(three_v_three_result_recovery,'recover_navigation',lambda *a:pytest.fail('unselected recovery'))
    with pytest.raises(FlowStopped):InvitationUI(f).enter()
    assert not f.calls


@pytest.mark.parametrize('fault',['completed','source','sha','duplicate','unknown_ack'])
def test_existing_invalid_or_consumed_marker_never_replays(tmp_path,fault):
    s,f,j,source,path=setup(tmp_path)
    record=dict(version=1,source_run=SOURCE,diagnostic_sha256=source['results'][0]['evidence'][-1]['sha256'],
                attempted=[],acknowledged=[],status='pending')
    if fault=='completed':record['status']='completed'
    elif fault=='source':record['source_run']='a'*32
    elif fault=='sha':record['diagnostic_sha256']='0'*64
    elif fault=='duplicate':record['attempted']=[STEPS[0],STEPS[0]]
    else:record['acknowledged']=[STEPS[0]]
    raw=json.dumps(record);path.write_text(raw)
    with pytest.raises(FlowStopped):recover_navigation(f)
    assert path.read_text()==raw and not s.calls and not j.receipts


def test_failed_persistence_prevents_dispatch(tmp_path,monkeypatch):
    from ninja_daily import three_v_three_result_recovery
    s,f,j,source,path=setup(tmp_path)
    monkeypatch.setattr(three_v_three_result_recovery,'_write',lambda *a:(_ for _ in ()).throw(OSError('write failed')))
    with pytest.raises(OSError):recover_navigation(f)
    assert not path.exists() and not s.calls


def test_shorter_session_deadline_bounds_animation_and_is_restored(tmp_path):
    s,f,j,source,path=setup(tmp_path);s.deadline=2.;ready=s.ready
    def limited(gesture=False):
        if s.clock>=s.deadline:raise RuntimeError('deadline')
        ready(gesture)
    s.ready=limited;s.scenes['animation']=set();s.transitions[('notice',STEPS[0])]='animation'
    with pytest.raises(RuntimeError,match='deadline'):recover_navigation(f)
    assert s.deadline==2. and 2<=s.clock<2.5 and s.calls==[('notice',STEPS[0])] and not j.receipts
