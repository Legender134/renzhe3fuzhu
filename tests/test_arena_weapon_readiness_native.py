"""Actual ring geometry and real Maa scope; fake input is not Android proof."""
import json,time
from types import SimpleNamespace
import numpy as np
import pytest
from test_narrow_result_visuals import native,base_native,graph
from test_gameplay_visuals import frame,in_native_context
from test_arena_weapon_readiness import ACTUAL,READY,CD,EARLY,MIXED,SIDES,PARTS,part_roi
from ninja_daily.callbacks import GuardedContext
from ninja_daily.combat import BattleFlow
from ninja_daily.visual_flow import GuardedVisualFlow,FlowStopped,StalePreAction


def test_native_actual_weapon_ring_truth(native):
    def check(reco):
        for file,expected in ACTUAL:
            image=frame(file)
            for side,want in zip(SIDES,expected):
                result=reco('玩法_arena_weapon_'+side+'_ready',image)
                print('arena-ring-actual',file,side,result.hit,json.dumps(result.raw_detail,ensure_ascii=False),flush=True)
                assert result.hit is want
    in_native_context(native,frame(READY),check)


def test_native_ring_masks_and_bright_backgrounds(native,graph):
    def check(reco):
        for side in SIDES:
            for part in PARTS:
                image=frame(READY);x,y,w,h=part_roi(graph,side,part)
                image[y:y+h,x:x+w]=255 if part.startswith(('inner','outside')) else 0
                assert not reco('玩法_arena_weapon_'+side+'_ready',image).hit,(side,part)
                other='right' if side=='left' else 'left'
                assert reco('玩法_arena_weapon_'+other+'_ready',image).hit,(side,part,other)
        for value in (235,245,255):
            image=np.full((720,1280,3),value,dtype=np.uint8)
            assert not any(reco('玩法_arena_weapon_'+side+'_ready',image).hit for side in SIDES)
        image=np.full((720,1280,3),255,dtype=np.uint8);source=frame(CD)
        for dx in (0,520):image[584:672,336+dx:424+dx]=source[584:672,336+dx:424+dx]
        assert not any(reco('玩法_arena_weapon_'+side+'_ready',image).hit for side in SIDES)
        print('arena-ring-native-negative-components',16,'and backgrounds',4,flush=True)
    in_native_context(native,frame(READY),check)


def scoped_attempt(reco,image,side,*,stale=False,danger=None):
    calls=[];offset=[0.];readiness=[];start=time.monotonic()
    s=SimpleNamespace(deadline=start+15,ready=lambda *a:None,capture=lambda:image,
        click=lambda *xy:calls.append(xy) or True,block_gestures=lambda reason:None)
    def recognition(name,picture):
        if name==danger:return SimpleNamespace(hit=True,box=None)
        # A fake positive OCR leaf must also invalidate the existing union's
        # negative proof; real native OCR sees the same text in both crops.
        if name=='玩法_arena_battle_text_guard' and danger in (
                '玩法_pve_navigation_pause_dialog','玩法_pve_navigation_unknown_dialog',
                '玩法_pve_fast_death','玩法_narrow_fast_revive'):
            return SimpleNamespace(hit=True,box=None)
        result=reco(name,picture)
        if name=='玩法_arena_weapon_'+side+'_ready':
            readiness.append(result.hit)
            if stale:offset[0]+=1.71
        return result
    ctx=GuardedContext(SimpleNamespace(run_recognition=recognition),s)
    f=GuardedVisualFlow(s,ctx.run_recognition,pause=lambda:None,now=lambda:time.monotonic()+offset[0])
    b=BattleFlow(f);states=[]
    # Limit this test to one already captured frame and the actual private
    # arena control scope. Do not manufacture battle or settlement outcomes.
    def one_frame(task,*a,**kw):
        f.capture();state=b.priority(task);states.append(state)
        if state=='combat':
            try:f._act_battle_frame('weapon_'+side,f.frame_epoch,lambda:b.priority(task),deadline=s.deadline)
            except (FlowStopped,StalePreAction):pass
    b._run=one_frame
    b.run('arena',seconds=15)
    return dict(calls=calls,states=states,readiness=readiness,age=f.now()-f.captured_at,evidence=f.evidence)


def test_native_actual_scope_only_ready_left_can_dispatch(native):
    def check(reco):
        rows=[]
        for file,side,expected in [(MIXED,'left',1),(MIXED,'right',0),(EARLY,'left',0),(EARLY,'right',0),
                                   (CD,'left',0),(READY,'left',0),(READY,'right',0)]:
            row=scoped_attempt(reco,frame(file),side);rows.append((file,side,row))
            assert len(row['calls'])==expected,(file,side,row)
            assert not row['evidence']
            if expected:assert row['calls']==[(367,614)] and row['age']<=1.7
        print('arena-ring-full-scope',json.dumps(rows,ensure_ascii=False),flush=True)
    in_native_context(native,frame(MIXED),check)


def test_native_missing_left_component_never_dispatches(native,graph):
    def check(reco):
        for part in PARTS:
            image=frame(MIXED);x,y,w,h=part_roi(graph,'left',part)
            image[y:y+h,x:x+w]=255 if part.startswith(('inner','outside')) else 0
            row=scoped_attempt(reco,image,'left')
            assert row['states']==['combat'] and row['calls']==[] and not row['evidence'],(part,row)
        print('arena-ring-masked-scope-zero-actions',len(PARTS),flush=True)
    in_native_context(native,frame(MIXED),check)


def test_native_stale_and_raw_danger_frames_never_dispatch(native):
    def check(reco):
        image=frame(MIXED)
        row=scoped_attempt(reco,image,'left',stale=True)
        assert row['states']==['combat'] and row['readiness']==[True] and not row['calls'],row
        for danger in ('pve_navigation_pause_dialog','pve_navigation_unknown_dialog','pve_navigation_friend_overlay',
                       'pve_fast_death','narrow_fast_revive','pve_fast_card_shop','narrow_fast_relay_selector'):
            row=scoped_attempt(reco,image,'left',danger='玩法_'+danger)
            assert not row['calls'] and not row['readiness'] and not row['evidence'],(danger,row)
        print('arena-ring-stale-and-raw-dangers-zero-actions',8,flush=True)
    in_native_context(native,frame(MIXED),check)


def test_native_actual_stop_pages_never_authorize_weapon(native):
    def check(reco):
        for file in ('expanded_arena_fix9_paused.png','goal_arena_first_settlement.png',
                     'goal_arena_first_final_stable.png','expanded_fix10_arena_exit_dialog.png'):
            row=scoped_attempt(reco,frame(file),'left')
            assert not row['calls'] and not row['evidence'],(file,row)
        print('arena-ring-actual-stops-zero-actions',4,flush=True)
    in_native_context(native,frame(MIXED),check)
