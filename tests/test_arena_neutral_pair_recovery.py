"""Observed neutral HUD and prior failed-run chest retain strict provenance."""
import hashlib
import json
from copy import deepcopy
from pathlib import Path
from types import SimpleNamespace
import pytest
from ninja_daily import arena_result_recovery as recovery
from ninja_daily.visual_flow import FlowStopped
from ninja_daily.combat import BattleFlow
from test_arena_result_flow import make
from test_arena_hud import SOURCE
from gameplay_graphs import gameplay_graphs

FILES = {
    'b8cbae256a7b4203840e7b47d49d2cb8-060cf689bc5f4faf9571be018a14dcd2.png':
        '43b291d96c9dcc01b5207706bd986f5ef57748d4adfef78ead5d533240af2dcf',
    'r195_arena_stopped_actual_0322_00.png':
        '24ecf2810d055ffc56e41694cca140529141b755b8916bc037c964d405657cb1',
}
OLD='a'*32
NEW='b'*32
DAY='2026-10-07'

def fixture(tmp_path, scene='chest'):
    s,f,receipts=make(scene)
    s.scenes['chest'].add('arena_result_best_pair_chest')
    payload=b'\x89PNG\r\n\x1a\nsource'
    path='diagnostics/'+OLD+'-'+'c'*32+'.png'
    (tmp_path/'diagnostics').mkdir();(tmp_path/path).write_bytes(payload)
    source=dict(run_id=OLD,day=DAY,state='failed',started_at='2026-10-08T03:00:00+08:00',
        finished_at='2026-10-08T03:10:00+08:00',request=dict(tasks=['arena']),
        results=[dict(id='arena',state='failed',reason='战斗页面未知，已停止后续动作。',evidence=[
            dict(kind='run_counts',started_runs=1,completed_runs=0),
            dict(kind='basic_attempts',success=True,attempts=dict(jump=2)),
            dict(kind='diagnostic',name='玩法_last_frame',run_id=OLD,path=path,
                 sha256=hashlib.sha256(payload).hexdigest())])])
    data=dict(active_run=dict(run_id=NEW,day=DAY,state='running',
        started_at='2026-10-08T03:20:00+08:00',request=dict(tasks=['arena'])),
        recent_runs=[source],receipts=[])
    def record(task,image,label):
        assert task=='arena' and image=='chest' and label=='reward'
        value=dict(run_id=NEW,task_id=task,label=label,path='receipts/arena-'+'d'*32+'.png')
        (tmp_path/'receipts').mkdir(exist_ok=True);(tmp_path/value['path']).write_bytes(payload+b'reward')
        data['receipts'].append(value);receipts.append(value);return value
    f.journal=SimpleNamespace(root=tmp_path,data=data,current_day=lambda:DAY,
        record_diagnostic=lambda *a:None,record_receipt=record)
    return s,f,receipts,source

def test_original_surface_and_gap_remain_with_separate_neutral_full_glyph_branch():
    g=gameplay_graphs(SOURCE)['扩展玩法']
    assert g['玩法_arena_live_pause_gap']['recognition']['param']['count']==80
    assert g['玩法_arena_neutral_pause_gap']['recognition']['param']==dict(
        roi=[1238,12,5,24],lower=[[30,30,30]],upper=[[145,145,145]],count=105,connected=False)
    surface=g['玩法_arena_neutral_surface']['recognition']['param']['all_of']
    assert surface==['玩法_'+n for n in ('arena_pause_left','arena_pause_right',
        'arena_live_pause_left_edge','arena_live_pause_right_edge','arena_neutral_pause_gap','arena_live_score')]
    assert g['玩法_arena_neutral_gray_hud']['recognition']['param']['all_of']==[
        '玩法_arena_neutral_surface','玩法_arena_gray_jump_shape','玩法_arena_gray_movement_shape']
    assert g['玩法_arena_result_best_pair_chest']['recognition']['param']['all_of']==['玩法_'+n for n in (
        'arena_result_chest_yellow','arena_result_chest_best_title','arena_result_chest_title',
        'arena_result_pair_hammer5','arena_result_pair_scroll1','arena_result_chest_button',
        'arena_result_chest_frame_top','arena_result_chest_frame_bottom')]

def test_single_prior_loot_chain_is_bound_before_dispatch_and_never_counts_new_battle(tmp_path):
    s,f,r,source=fixture(tmp_path);before=deepcopy(source);original=f.recognize;click=s.click
    def dispatch(*args):
        marker=json.loads((tmp_path/recovery.FILE).read_text('utf8'))
        assert marker['source_run']==OLD and marker['recovery_run']==NEW
        assert marker['status']=={'chest':'confirm_attempted','rank':'rank_confirm_attempted',
                                 'final':'score_confirm_attempted'}[s.scene]
        assert len(r)==1 and s.clock-f.captured_at<1.7
        return click(*args)
    s.click=dispatch
    recovery.recover(f)
    assert s.calls==[('chest','arena_result_chest_confirm'),('rank','arena_result_rank_confirm'),('final','arena_dismiss')]
    assert s.scene=='lobby' and len(r)==1 and source==before
    row=next(x for x in f.evidence if x.get('source_run')==OLD)
    assert row['success'] and row['new_battle'] is False and row['passive_prior_result'] is True
    assert not any(x.get('kind') in ('run_counts','basic_attempts') for x in f.evidence)
    assert f.recognize is original and f.frame_consumed and f.cache==f.details=={} and s.deadline==100.
    assert json.loads((tmp_path/recovery.FILE).read_text('utf8'))['status']=='completed'

@pytest.mark.parametrize('fault', ['day','state','reason','count','attempts','diag_run','diag_hash','diag_path',
    'diag_missing','diag_changed','prior_receipt','duplicate_source','last_other','naive','future','request','malformed'])
def test_invalid_prior_source_never_confirms_or_saves(tmp_path,fault):
    s,f,r,source=fixture(tmp_path);ev=source['results'][0]['evidence'];d=ev[-1]
    if fault=='day':source['day']='2026-10-06'
    elif fault=='state':source['state']='finished'
    elif fault=='reason':source['results'][0]['reason']='other'
    elif fault=='count':ev[0]['completed_runs']=1
    elif fault=='attempts':ev[1]['attempts']={'jump':True}
    elif fault=='diag_run':d['run_id']=NEW
    elif fault=='diag_hash':d['sha256']='e'*64
    elif fault=='diag_path':d['path']='../'+d['path']
    elif fault=='diag_missing':(tmp_path/d['path']).unlink()
    elif fault=='diag_changed':(tmp_path/d['path']).write_bytes(b'changed')
    elif fault=='prior_receipt':f.journal.data['receipts'].append(dict(run_id=OLD,task_id='arena'))
    elif fault=='duplicate_source':f.journal.data['recent_runs'].append(deepcopy(source))
    elif fault=='last_other':f.journal.data['recent_runs'].append({})
    elif fault=='naive':source['started_at']='2026-10-08T03:00:00'
    elif fault=='future':source['finished_at']='2026-10-08T04:00:00+08:00'
    elif fault=='request':source['request']=None
    else:ev.append(None)
    # Duplicate identity is not distinguishable even if it is the last record.
    if fault=='duplicate_source':
        with pytest.raises(FlowStopped):recovery._source(f,OLD)
    else:
        with pytest.raises(FlowStopped):recovery.recover(f)
    assert not s.calls and not r and not (tmp_path/recovery.FILE).exists()

@pytest.mark.parametrize('danger',['pause_dialog','unknown_dialog','friend_overlay','death','revive','card_shop','relay_selector'])
def test_every_original_result_guard_blocks_old_chest(tmp_path,danger):
    s,f,r,_=fixture(tmp_path);s.scenes['chest'].add(danger);original=f.recognize
    with pytest.raises(FlowStopped):recovery.recover(f)
    assert not s.calls and not r and f.recognize is original and s.deadline==100.

@pytest.mark.parametrize('failure',['linger','failed_ack','cancel','changed_day','stale'])
def test_confirmation_failures_cannot_replay_consumed_chest(tmp_path,failure):
    s,f,r,_=fixture(tmp_path);click=s.click;original=f.recognize
    if failure=='linger':
        def stuck(*args):value=click(*args);s.scene='chest';return value
        s.click=stuck
    elif failure=='failed_ack':s.click=lambda *args:s.calls.append((s.scene,'failed')) or False
    elif failure=='cancel':s.cancel=True
    elif failure=='changed_day':f.journal.current_day=lambda:'2026-10-08'
    else:
        def slow(name,image):s.clock+=2.;return original(name,image)
        f.recognize=slow
    with pytest.raises((FlowStopped,RuntimeError)):recovery.recover(f)
    assert len(s.calls)<2
    if failure in ('linger','failed_ack'):
        assert len(r)==1 and json.loads((tmp_path/recovery.FILE).read_text('utf8'))['status'] in ('confirm_attempted','chest_confirmed')
        s.failure='';s.scene='chest';calls=list(s.calls)
        with pytest.raises(FlowStopped):recovery.recover(f)
        assert s.calls==calls and len(r)==1
    else:assert not r and not s.calls
    assert s.deadline==100.

@pytest.mark.parametrize('fault',['missing','changed','not_png'])
def test_resume_requires_exact_saved_reward_pixels(tmp_path,fault):
    s,f,r,_=fixture(tmp_path);click=s.click
    def linger(*args):value=click(*args);s.scene='chest';return value
    s.click=linger
    with pytest.raises(FlowStopped):recovery.recover(f)
    path=tmp_path/r[0]['path']
    if fault=='missing':path.unlink()
    elif fault=='changed':path.write_bytes(path.read_bytes()+b'changed')
    else:path.write_bytes(b'not png')
    before=list(s.calls)
    with pytest.raises(FlowStopped):recovery.recover(f)
    assert s.calls==before and len(r)==1

def test_partial_chest_without_marker_does_not_use_generic_result_confirm(tmp_path):
    s,f,r,_=fixture(tmp_path);s.scenes['chest'].remove('arena_result_best_pair_chest')
    with pytest.raises(FlowStopped):recovery.recover(f)
    assert not s.calls and not r

def test_invitation_recovery_uses_source_chain_before_generic_score_route(tmp_path):
    from ninja_daily.invite_settings import InvitationUI
    s,f,r,source=fixture(tmp_path);calls=[]
    def home(task):
        assert task=='arena' and s.scene=='lobby'
        s.scenes['home']={'home'};s.scene='home';calls.append('home')
    f.home=home;f._preproof=lambda operation:calls.append('settings')
    f._arena_menu_call=lambda operation:operation();f.wait=lambda *a,**kw:None
    ui=InvitationUI(f);ui.enter()
    assert calls==['home','settings'] and ui.opened and len(r)==1
    assert [target for _,target in s.calls]==['arena_result_chest_confirm','arena_result_rank_confirm','arena_dismiss']

@pytest.mark.parametrize('field',['source_run','recovery_run','receipt','status','day'])
def test_corrupted_pending_marker_cannot_reconfirm(tmp_path,field):
    s,f,r,_=fixture(tmp_path);click=s.click
    def linger(*args):value=click(*args);s.scene='chest';return value
    s.click=linger
    with pytest.raises(FlowStopped):recovery.recover(f)
    path=tmp_path/recovery.FILE;marker=json.loads(path.read_text('utf8'));marker[field]=None
    path.write_text(json.dumps(marker),'utf8');calls=list(s.calls)
    with pytest.raises(FlowStopped):recovery.recover(f)
    assert s.calls==calls and len(r)==1

@pytest.mark.parametrize('phase',['rank','final'])
def test_uncertain_later_confirmation_is_not_replayed_on_next_recovery(tmp_path,phase):
    s,f,r,_=fixture(tmp_path);click=s.click
    def uncertain(*args):
        if s.scene==phase:s.calls.append((phase,'failed'));return False
        return click(*args)
    s.click=uncertain
    with pytest.raises(RuntimeError):recovery.recover(f)
    before=list(s.calls);s.failure=''
    with pytest.raises(FlowStopped):recovery.recover(f)
    assert s.calls==before and len(r)==1

@pytest.mark.parametrize('phase',['chest','rank'])
def test_acknowledged_overlay_fade_is_readonly_then_continues_once(tmp_path,phase):
    s,f,r,_=fixture(tmp_path);click=s.click;fade=[];pause=f.pause
    def delay(*args):
        previous=s.scene;value=click(*args)
        if previous==phase:fade.append((s.clock+2,s.scene));s.scene=previous
        return value
    def advance():
        pause()
        if fade and s.clock>=fade[0][0]:s.scene=fade.pop(0)[1]
    s.click=delay;f.pause=advance
    recovery.recover(f)
    assert s.scene=='lobby' and len(s.calls)==3 and len(r)==1 and s.clock>=2

def test_interrupted_score_return_already_at_lobby_is_observed_without_reconfirmation(tmp_path):
    s,f,r,_=fixture(tmp_path);click=s.click
    def uncertain(*args):
        previous=s.scene;value=click(*args)
        if previous=='final':raise RuntimeError('interrupted after dispatch')
        return value
    s.click=uncertain
    with pytest.raises(RuntimeError):recovery.recover(f)
    assert s.scene=='lobby';before=list(s.calls);s.failure=''
    recovery.recover(f)
    assert s.calls==before and len(r)==1
