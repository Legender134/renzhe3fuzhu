"""Recovered old coins require a persisted exact source and fresh confirmation."""
from types import SimpleNamespace
import pytest
from test_gameplay_visuals import native, frame, in_native_context


def test_old_coins_complete_identity_and_missing_fields(native):
    im=frame('oct02_resume_r103_current.png')
    def check(reco):
        assert reco('玩法_arena_previous_coins',im).hit
        for roi in ((475,82,330,53),(587,421,107,41),(607,351,99,38),
                    (572,257,135,92),(598,623,92,45)):
            missing=im.copy();x,y,w,h=roi;missing[y:y+h,x:x+w]=0
            assert not reco('玩法_arena_previous_coins',missing).hit
        for file in ('arena_stable.png','shop_d_dialog.png','oct02_r101_progress1.png'):
            assert not reco('玩法_arena_previous_coins',frame(file)).hit
    in_native_context(native,im,check)


@pytest.mark.parametrize('scene',['closed','changed','stayed','save_failed','no_journal','combat'])
def test_recovered_coins_not_new_combat_and_save_before_single_input(native,scene):
    from ninja_daily.duel_modes import GameplayFlow
    from ninja_daily.visual_flow import FlowStopped
    im=frame('oct02_resume_r103_current.png');arena=frame('arena_stable.png')
    broken=im.copy();broken[82:135,475:805]=0
    s=SimpleNamespace(clock=0.,deadline=None,captures=0,calls=[],saved=[])
    def capture():
        s.captures+=1
        if scene=='changed' and s.captures>=2:return broken
        return arena if s.calls and scene=='closed' else im
    s.capture=capture;s.ready=lambda *a:None
    s.pause=lambda:setattr(s,'clock',s.clock+.4)
    def save(task,image,label):
        assert not s.calls
        if scene=='save_failed':raise FlowStopped('save failed')
        receipt=dict(task_id=task,label=label,path='private.png');s.saved.append(receipt)
        return receipt
    journal=SimpleNamespace(data={'active_run':{'request':{'tasks':['quiz','arena']}}},record_receipt=save)
    def click(x,y):
        assert s.saved and 598<=x<690 and 623<=y<668
        s.calls.append((x,y));return True
    s.click=click
    def check(reco):
        f=GameplayFlow(s,reco,journal=None if scene=='no_journal' else journal,pause=s.pause,now=lambda:s.clock)
        if scene=='combat':
            f.starts=1;f._arena_capture(f.capture,reco);assert not s.calls and not s.saved;return
        if scene=='closed':
            f._arena_capture(f.capture,reco)
            assert f.hit('arena') and f.starts==f.completed==0
            e=next(e for e in f.evidence if e['kind']=='previous_reward')
            assert e['success'] and e['items']==[{'name':'竞技币','quantity':1510}]
            assert len(s.calls)==len(s.saved)==1
            s.calls.clear()
            with pytest.raises(FlowStopped,match='已经尝试'):f._arena_capture(f.capture,reco)
            assert not s.calls
        else:
            with pytest.raises(FlowStopped):f._arena_capture(f.capture,reco)
            assert len(s.calls)==(1 if scene=='stayed' else 0)
            assert not any(e.get('success') for e in f.evidence)
        assert s.deadline is None
    in_native_context(native,im,check)


@pytest.mark.parametrize('start',['previous','trophy','downgrade','coins'])
def test_four_page_sequence_with_persisted_recovery(native,start):
    from ninja_daily.duel_modes import GameplayFlow
    order=['previous','trophy','downgrade','coins','arena']
    images={n:frame(file) for n,file in zip(order,['oct02_r98_progress3.png',
        'oct02_r100_progress1.png','oct02_r101_progress1.png','oct02_resume_r103_current.png','arena_stable.png'])}
    s=SimpleNamespace(scene=start,calls=[],clock=0.,deadline=None)
    s.ready=lambda *a:None;s.capture=lambda:images[s.scene]
    s.pause=lambda:setattr(s,'clock',s.clock+.4)
    def click(x,y):
        s.calls.append(s.scene);s.scene=order[order.index(s.scene)+1];return True
    s.click=click
    journal=SimpleNamespace(data={'active_run':{'request':{'tasks':['quiz']}}},
        record_receipt=lambda task,im,label:dict(task_id=task,label=label,path='private.png'))
    def check(reco):
        f=GameplayFlow(s,reco,journal=journal,pause=s.pause,now=lambda:s.clock)
        f._arena_capture(f.capture,reco);assert f.hit('arena')
    in_native_context(native,images[start],check)
    assert s.calls==order[order.index(start):-1] and s.deadline is None
