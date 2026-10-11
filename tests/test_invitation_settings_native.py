"""Recorded settings frames prove the label and its adjacent checkbox."""
import pytest
from ninja_daily.invite_settings import checkbox,InvitationUI
from ninja_daily.duel_modes import GameplayFlow
from ninja_daily.visual_flow import FlowStopped
from test_narrow_result_visuals import graph,native as settings_base,base_native,SOURCE,ROOT
from test_gameplay_visuals import frame,in_native_context

@pytest.fixture(scope='module')
def native(settings_base,tmp_path_factory):
    import shutil
    from ninja_daily.runtime import bounded
    bundle=tmp_path_factory.mktemp('settings-template');(bundle/'image').mkdir()
    for name in ('设置1.png','设置.png'):
        shutil.copyfile(SOURCE/'assets/resource/image'/name,bundle/'image'/name)
    shutil.copyfile(ROOT/'vendor/mr3a/resource/image/local-settings-gear.png',bundle/'image/local-settings-gear.png')
    bounded(settings_base.resource.post_bundle(bundle),15)
    return settings_base

@pytest.mark.parametrize('file,blocked',[
    ('sep26_dnd_enabled.png',False),('sep26_dnd_checked.png',True),
    ('sep26_dnd_restored.png',False),('sep26_dnd_middle.png',False),
    ('sep26_r84_dnd_last.png',True),
    ('oct02_r107_invite_diagnostic.png',False),('oct02_r107_progress2.png',False)])
def test_recorded_setting(native,file,blocked):
    image=frame(file)
    def check(reco):
        assert reco('玩法_dnd_page',image).hit
        label=reco('玩法_dnd_label',image)
        assert label.hit,label.raw_detail
        state,point=checkbox(image,list(label.box))
        assert state is blocked and 875<point[0]<895
        class Session:
            def capture(self):return image
            def ready(self,*args):pass
        ui=InvitationUI(GameplayFlow(Session(),reco,pause=lambda:None))
        assert ui.read() is blocked
        masked=image.copy();masked[120:475,864:905]=0
        with pytest.raises(FlowStopped):checkbox(masked,list(label.box))
    in_native_context(native,image,check)

@pytest.mark.parametrize('file',['sep26_dnd_settings.png','sep26_dnd_scrolled.png','sep26_dnd_arena.png'])
def test_other_scroll_positions_do_not_authorize_checkbox(native,file):
    image=frame(file)
    in_native_context(native,image,lambda reco:assert_absent(reco,image))

def assert_absent(reco,image):
    assert not reco('玩法_dnd_label',image).hit

def test_actual_pages_full_toggle_restore_and_stop_after_toggle(native,tmp_path):
    from ninja_daily.invite_settings import InvitationLease
    home=frame('sep26_r84_started.png')
    unchecked=frame('sep26_dnd_restored.png');checked=frame('sep26_dnd_checked.png')
    def check(reco):
        class Session:
            def __init__(self):self.page='home';self.blocked=False;self.stopped=False;self.stop_on_toggle=False;self.calls=[]
            def ready(self,*args):
                if self.stopped:raise RuntimeError('stopped')
            def capture(self):return home if self.page=='home' else checked if self.blocked else unchecked
            def click(self,x,y):
                self.ready();self.calls.append((x,y))
                if self.page=='home':
                    assert x>1200 and y<80;self.page='settings'
                elif x>1100 and y<100:self.page='home'
                else:
                    assert 875<x<895 and 400<y<425;self.blocked=not self.blocked
                    if self.stop_on_toggle:self.stopped=True
                return True
        session=Session();flow=GameplayFlow(session,reco,pause=lambda:None)
        lease=InvitationLease(tmp_path/'lease');ui=InvitationUI(flow)
        lease.begin(ui);assert session.blocked and session.page=='home'
        lease.restore(ui);assert not session.blocked and session.page=='home'
        assert len(session.calls)==6 and lease.pending() is None
        session.stop_on_toggle=True
        with pytest.raises(RuntimeError,match='stopped'):lease.begin(ui)
        assert session.blocked and len(session.calls)==8 and lease.pending()['original'] is False
        session.stopped=False;session.stop_on_toggle=False
        InvitationLease(tmp_path/'lease').restore(InvitationUI(flow))
        assert not session.blocked and len(session.calls)==10 and lease.pending() is None
    in_native_context(native,home,check)

def test_recorded_current_gear(native):
    for file in ('sep26_dnd_home_r84.png','sep26_r86_dnd_last.png','sep26_r84_started.png'):
        image=frame(file)
        def check(reco):
            assert reco('玩法_dnd_open',image).hit,file
            masked=image.copy();masked[:90,1200:]=0
            assert not reco('玩法_dnd_open',masked).hit
        in_native_context(native,image,check)
