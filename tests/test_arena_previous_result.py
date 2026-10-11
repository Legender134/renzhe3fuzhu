"""Weekly information dismissal requires a fresh, complete recorded identity."""
from types import SimpleNamespace
import pytest
from test_gameplay_visuals import native,frame,in_native_context


def test_previous_result_full_proof_and_independent_missing_parts(native):
    im=frame('oct02_r98_progress3.png')
    def check(reco):
        assert reco('玩法_arena_previous_result',im).hit
        for roi in ((489,28,225,79),(218,60,125,42),(594,648,96,52)):
            missing=im.copy();x,y,w,h=roi;missing[y:y+h,x:x+w]=0
            assert not reco('玩法_arena_previous_result',missing).hit
        for name in ('arena_stable.png','expanded_arena_fix9_paused.png','shop_d_dialog.png','oct02_r95_stable.png'):
            assert not reco('玩法_arena_previous_result',frame(name)).hit
    in_native_context(native,im,check)


@pytest.mark.parametrize('scene',['closed','stayed','changed_before_click','combat'])
def test_menu_confirmation_reproof_postcondition_and_once_only(native,scene):
    from ninja_daily.duel_modes import GameplayFlow
    from ninja_daily.visual_flow import FlowStopped
    im=frame('oct02_r98_progress3.png');home=frame('arena_stable.png')
    broken=im.copy();broken[60:102,218:343]=0
    s=SimpleNamespace(clock=0.,captures=0,calls=[],deadline=None)
    def capture():
        s.captures+=1
        if scene=='changed_before_click' and s.captures>=2:return broken
        return home if s.calls and scene=='closed' else im
    def click(x,y):
        assert 594<=x<690 and 648<=y<700
        s.calls.append((x,y));return True
    s.capture=capture;s.click=click;s.ready=lambda *a:None
    s.pause=lambda:setattr(s,'clock',s.clock+.4)
    def check(reco):
        f=GameplayFlow(s,reco,pause=s.pause,now=lambda:s.clock)
        if scene=='combat':
            f.starts=1
            f._arena_capture(f.capture,reco)
            assert not s.calls
        elif scene=='closed':
            f._arena_capture(f.capture,reco)
            assert f.hit('arena') and len(s.calls)==1
            assert f.evidence[-1]['kind']=='navigation'
            s.calls.clear()
            with pytest.raises(FlowStopped,match='已经尝试'):f._arena_capture(f.capture,reco)
            assert not s.calls
        else:
            with pytest.raises(FlowStopped):f._arena_capture(f.capture,reco)
            assert len(s.calls)==(1 if scene=='stayed' else 0)
            assert not any(e.get('success') for e in f.evidence)
        assert s.deadline is None
    in_native_context(native,im,check)


def test_quiz_incomplete_previous_result_stops_without_completion():
    from ninja_daily.evidence import classify
    result=classify('quiz',[dict(name='离线问答上次成绩未完整',success=True)],True,False)
    assert result['state']=='failed'


def test_recorded_trophy_summary_requires_full_identity(native):
    im=frame('oct02_r100_progress1.png')
    def check(reco):
        for n in ('title','icon','group','rank','continue','summary'):
            assert reco('玩法_arena_trophy_'+n,im).hit,n
        for roi in ((595,218,148,47),(548,412,94,39),(709,412,110,45),
                    (532,607,244,45),(575,302,96,82)):
            missing=im.copy();x,y,w,h=roi;missing[y:y+h,x:x+w]=0
            assert not reco('玩法_arena_trophy_summary',missing).hit
        for other in ('oct02_r98_progress3.png','arena_stable.png','shop_d_dialog.png'):
            assert not reco('玩法_arena_trophy_summary',frame(other)).hit
    in_native_context(native,im,check)


@pytest.mark.parametrize('start',['previous','trophy'])
def test_recorded_two_step_information_chain_or_resume_from_trophy(native,start):
    from ninja_daily.duel_modes import GameplayFlow
    images={n:frame(file) for n,file in [('previous','oct02_r98_progress3.png'),
        ('trophy','oct02_r100_progress1.png'),('arena','arena_stable.png')]}
    s=SimpleNamespace(scene=start,calls=[],clock=0.,deadline=None)
    s.ready=lambda *a:None;s.capture=lambda:images[s.scene]
    s.pause=lambda:setattr(s,'clock',s.clock+.4)
    def click(x,y):
        s.calls.append((s.scene,x,y))
        if s.scene=='previous':
            assert 594<=x<690 and 648<=y<700;s.scene='trophy'
        else:
            assert s.scene=='trophy' and 532<=x<776 and 607<=y<652;s.scene='arena'
        return True
    s.click=click
    def check(reco):
        f=GameplayFlow(s,reco,pause=s.pause,now=lambda:s.clock)
        f._arena_capture(f.capture,reco)
        assert f.hit('arena') and s.scene=='arena'
    in_native_context(native,images[start],check)
    assert len(s.calls)==(2 if start=='previous' else 1) and s.deadline is None


def test_recorded_downgrade_complete_fields(native):
    im=frame('oct02_r101_progress1.png')
    def check(reco):
        assert reco('玩法_arena_downgrade_summary',im).hit
        for roi in ((599,177,88,43),(549,377,184,63),(607,448,66,35),
                    (485,490,312,37),(600,598,90,50)):
            missing=im.copy();x,y,w,h=roi;missing[y:y+h,x:x+w]=0
            assert not reco('玩法_arena_downgrade_summary',missing).hit
        for other in ('oct02_r98_progress3.png','oct02_r100_progress1.png','arena_stable.png','shop_d_dialog.png'):
            assert not reco('玩法_arena_downgrade_summary',frame(other)).hit
    in_native_context(native,im,check)


@pytest.mark.parametrize('start',['previous','trophy','downgrade'])
def test_three_step_information_or_resume_from_downgrade(native,start):
    from ninja_daily.duel_modes import GameplayFlow
    order=['previous','trophy','downgrade','arena']
    images={n:frame(file) for n,file in zip(order,['oct02_r98_progress3.png',
        'oct02_r100_progress1.png','oct02_r101_progress1.png','arena_stable.png'])}
    s=SimpleNamespace(scene=start,calls=[],clock=0.,deadline=None)
    s.ready=lambda *a:None;s.capture=lambda:images[s.scene]
    s.pause=lambda:setattr(s,'clock',s.clock+.4)
    def click(x,y):
        s.calls.append(s.scene)
        if s.scene=='downgrade':assert 600<=x<690 and 598<=y<648
        assert s.scene!='arena'
        s.scene=order[order.index(s.scene)+1];return True
    s.click=click
    def check(reco):
        f=GameplayFlow(s,reco,pause=s.pause,now=lambda:s.clock)
        f._arena_capture(f.capture,reco)
        assert f.hit('arena')
    in_native_context(native,images[start],check)
    assert s.calls==order[order.index(start):-1] and s.deadline is None
