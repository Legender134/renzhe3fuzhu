"""Recorded narrow close identity; opt-in native replay, no device claims."""
import time
from types import SimpleNamespace as NS
import pytest
from test_narrow_daily_rewards_native import native, base_native
from test_gameplay_visuals import frame, in_native_context

PREFIX='玩法_narrow_daily_'
POSITIVES=('goal_narrow_talent_failure-2.png','goal_day8_narrow_rewards.png',
           'goal_day8_narrow_detail_dismissed.png')
MASKS=(('title',(595,108,115,45)),('close_x',(965,57,94,94)),
       ('left_icon',(407,208,103,102)),('middle_icon',(588,208,103,102)),
       ('right_icon',(768,208,103,102)))
WRONG=('goal_day8_narrow_lobby.png','goal_day8_narrow_chest_detail.png',
       'expanded_arena_fix9_paused.png','goal_day8_3v3_daily_panel.png',
       'goal_quiz_glow_reward_stale.png')


def guarded_flow(reco,session,journal=None):
    from ninja_daily.callbacks import GuardedContext
    from ninja_daily.duel_modes import GameplayFlow
    ctx=GuardedContext(NS(run_recognition=reco),session)
    return GameplayFlow(session,ctx.run_recognition,journal=journal,pause=lambda:None)


def close(flow):
    from ninja_daily.visual_flow import FlowStopped
    def safe():
        for name in ('玩法_pve_navigation_guard',PREFIX+'detail'):
            detail=flow.recognize(name,flow.image)
            if type(getattr(detail,'hit',None)) is not bool or detail.hit:
                raise FlowStopped('original strict narrow close guard')
        return 'safe'
    return flow.act('narrow_daily_close',priority_guard=(safe,'safe'))


def test_native_three_recorded_panels_keep_original_title_and_x_box(native):
    def check(reco):
        for file in POSITIVES:
            image=frame(file)
            assert reco(PREFIX+'panel',image).hit
            assert reco(PREFIX+'close_identity',image).hit
            actual=reco(PREFIX+'close',image);button=reco(PREFIX+'close_x',image)
            assert actual.hit and list(actual.box)==list(button.box)
            assert not reco(PREFIX+'detail',image).hit
            print('narrow_close_identity_positive',file,list(actual.box),flush=True)
    in_native_context(native,frame(POSITIVES[0]),check)


def test_native_each_identity_mask_and_wrong_page_reject_actual_fresh_close(native):
    from ninja_daily.visual_flow import FlowStopped
    actual=frame(POSITIVES[0]); cases=[]
    for name,(x,y,w,h) in MASKS:
        masked=actual.copy();masked[y:y+h,x:x+w]=0;cases.append(('mask_'+name,masked))
    cases.extend((file,frame(file)) for file in WRONG)
    def check(reco):
        for label,image in cases:
            calls=[]
            s=NS(capture=lambda:image,ready=lambda *a:None,
                 click=lambda *a:calls.append(a) or True,block_gestures=lambda reason:None)
            f=guarded_flow(reco,s)
            with pytest.raises(FlowStopped):close(f)
            assert calls==[]
            print('narrow_close_identity_fresh_negative',label,'ack',len(calls),flush=True)
    in_native_context(native,actual,check)


def test_native_full_two_reads_diagnostic_fresh_close_and_no_reward_receipt(native,tmp_path):
    from ninja_daily.daily_objectives import read_narrow_rewards
    from ninja_daily.journal import Journal
    images={'lobby':frame('goal_day8_narrow_lobby.png'),'panel':frame(POSITIVES[0])}
    class Session:
        def __init__(self):self.scene='lobby';self.calls=[]
        def ready(self,*a):pass
        def capture(self):return images[self.scene]
        def click(self,x,y):
            if self.scene=='lobby':assert 865<=x<=930 and 65<=y<=100
            else:assert 965<=x<=1059 and 57<=y<=151
            self.calls.append((self.scene,x,y));self.scene='panel' if self.scene=='lobby' else 'lobby'
            return True
    def check(reco):
        s=Session();j=Journal(tmp_path/'journal');j.start_run({'tasks':['narrow']})
        f=guarded_flow(reco,s,j);timings=[];act=f.act
        def timed_act(*a,**kw):
            started=time.monotonic();result=act(*a,**kw)
            timings.append((a[0],time.monotonic()-started));return result
        f.act=timed_act
        evidence=read_narrow_rewards(f)
        assert evidence['inspection_complete'] and s.scene=='lobby' and len(s.calls)==2
        assert not j.data['receipts'] and f.starts==f.completed==0
        assert evidence['claimable_count']==evidence['claimed_count']=='unknown'
        diagnostic=next(e for e in f.evidence if e['kind']=='diagnostic')
        assert (j.root/diagnostic['path']).exists()
        assert all(elapsed<=1.7 for _,elapsed in timings)
        print('narrow_close_identity_full_read_fakehost',timings,'receipts',0,flush=True)
        # Two matched full fresh actions compare only this graph hunk. Host
        # capture/ACK are fake; these numbers do not establish Android timing.
        for mode in ('old','candidate','candidate','old'):
            calls=[];image=images['panel']
            session=NS(capture=lambda:image,ready=lambda *a:None,
                click=lambda *a:calls.append(a) or True,block_gestures=lambda reason:None)
            override={PREFIX+'close':{'recognition':{'type':'And','param':{
                'all_of':[PREFIX+('panel' if mode=='old' else 'close_identity'),PREFIX+'close_x'],
                'box_index':1}}}}
            flow=guarded_flow(lambda n,im:reco(n,im,override),session)
            started=time.monotonic();assert close(flow)
            elapsed=time.monotonic()-started
            assert len(calls)==1 and elapsed<=1.7
            print('narrow_close_identity_fresh_compare',mode,round(elapsed,3),calls,flush=True)
    in_native_context(native,images['lobby'],check)
