"""Family entry fades and recovery of an interrupted, already displayed result."""
from types import SimpleNamespace
import pytest
from ninja_daily.combat import BattleFlow
from ninja_daily.visual_flow import FlowStopped, BlankCapture
from ninja_daily.invite_settings import InvitationUI
from test_3v3_entry_blank import setup
from test_pve_modes import family
from test_gameplay_visuals import native, frame, in_native_context


def entry(blanks):
    s,f,j,calls=setup(blanks)
    s.scenes['score']={'weekly_prepare_settlement'}
    return s,f,j,calls


@pytest.mark.parametrize('blanks',[3,5,7])
def test_family_initial_black_recovers_then_requires_live_hud(blanks):
    s,f,j,calls=entry(blanks)
    BattleFlow(f).run('weekly_prepare',seconds=20)
    assert s.calls==[('run','jump')] and len(j.receipts)==1
    assert len(calls)>blanks and s.deadline==100


def test_family_persistent_black_cannot_start_or_complete():
    s,f,j,calls=entry(100)
    with pytest.raises(FlowStopped):BattleFlow(f).run('weekly_prepare',seconds=60)
    assert 15<=s.clock<15.5 and not s.calls and not j.receipts
    assert f.frame_consumed and not f.cache and s.deadline==100


def test_black_after_family_hud_retains_original_stop():
    import numpy as np
    s,f,j,calls=entry(0);capture=s.capture
    s.capture=lambda:np.zeros((720,1280,3),np.uint8) if s.calls else capture()
    with pytest.raises(BlankCapture):BattleFlow(f).run('weekly_prepare',seconds=20)
    assert s.calls==[('run','jump')] and not j.receipts


@pytest.mark.parametrize('limit',['battle','session','cancel','missing'])
def test_family_entry_retains_deadline_cancellation_and_capture_failures(limit):
    s,f,j,calls=entry(100)
    seconds=.5 if limit=='battle' else 20
    if limit=='session':s.deadline=.5
    elif limit=='cancel':
        pause=f.pause
        def cancel():pause();s.cancel=True
        f.pause=cancel
    elif limit=='missing':s.capture=lambda:None
    deadline=s.deadline
    with pytest.raises((FlowStopped,RuntimeError)):BattleFlow(f).run('weekly_prepare',seconds=seconds)
    assert s.clock<1 and not s.calls and not j.receipts and s.deadline==deadline


def recovery():
    s,f,p,j=family();s.scene='score0'
    j.record_diagnostic=lambda image:dict(image=image)
    return s,f,j


def test_existing_result_is_diagnostic_and_returns_home_without_new_run():
    s,f,j=recovery();f.recover_prepare_settlement()
    assert s.scene=='home' and not j.receipts and f.starts==f.completed==0
    assert s.calls==[('score0','prepare_continue'),('after0','back'),
                     ('main','back'),('adventure','family_return')]
    e=f.evidence[-1]
    assert e['kind']=='settlement_recovery' and e['success']
    assert e['new_receipts']==e['new_runs']==0 and e['contribution']==7


@pytest.mark.parametrize('defect',['missing','unstable','guard','fresh','arrival','journal'])
def test_result_recovery_retains_full_fresh_proof_and_destination(defect):
    s,f,j=recovery()
    if defect=='missing':s.scenes['score0'].remove('weekly_prepare_settlement')
    elif defect=='guard':s.scenes['score0'].add('unknown_dialog')
    elif defect=='journal':j.record_diagnostic=None
    elif defect=='arrival':s.transitions[('score0','prepare_continue')]='unknown';s.scenes['unknown']=set()
    else:
        capture=s.capture;count=[]
        def current():
            count.append(1)
            if len(count)==(2 if defect=='unstable' else 3):
                s.texts[('score0','prepare_contribution')]='8'
            return capture()
        s.capture=current
    with pytest.raises(FlowStopped):f.recover_prepare_settlement()
    assert len(s.calls)==(1 if defect=='arrival' else 0)
    assert not j.receipts and f.starts==f.completed==0


def test_invitation_first_recovers_result_and_then_opens_settings(monkeypatch):
    from ninja_daily import pve_modes
    calls=[]
    class Flow:
        session=object();journal=object();recognize=object();pause=object();now=object()
        page='result'
        def capture(self):calls.append('capture')
        def hit(self,n):return n=='weekly_prepare_settlement' and self.page=='result' or n=='home' and self.page=='home'
        def require(self,n):assert n=='home' and self.page=='home'
        def home(self,*a):pytest.fail('generic HOME cannot dismiss a result')
        def _preproof(self,a):calls.append('settings')
        def wait(self,*a,**kw):calls.append('arrived')
        def _arena_menu_call(self,operation):return operation()
    f=Flow();f.evidence=[]
    class Recovery:
        def __init__(self,*a,**kw):self.evidence=[dict(kind='settlement_recovery')]
        def capture(self):calls.append('recover_capture')
        def hit(self,n):return n=='weekly_prepare_settlement'
        def recover_prepare_settlement(self):calls.append('recover');f.page='home'
    monkeypatch.setattr(pve_modes,'PveFlow',Recovery)
    ui=InvitationUI(f);ui.enter()
    assert calls==['capture','recover_capture','recover','capture','settings','arrived']
    assert ui.opened and f.evidence==[dict(kind='settlement_recovery')]


def test_current_family_result_requires_title_label_contribution_and_continue(native):
    im=frame('oct02_r114_resume1.png')
    def check(reco):
        assert reco('玩法_weekly_prepare_settlement',im).hit
        result=reco('玩法_prepare_contribution',im)
        assert result.hit and [v.text for v in result.filtered_results]==['2']
        for x,y,w,h in ([465,145,345,105],[485,278,130,40],[505,613,258,46]):
            bad=im.copy();bad[y:y+h,x:x+w]=0
            assert not reco('玩法_weekly_prepare_settlement',bad).hit
        bad=im.copy();bad[278:313,660:705]=0
        assert not reco('玩法_prepare_contribution',bad).hit
    in_native_context(native,im,check)
