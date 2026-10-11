import pytest
from ninja_daily import arena_daily as daily
from ninja_daily.visual_flow import FlowStopped
from test_arena_daily_objectives import make
from test_arena_daily_native import native,base_native,graph
from test_gameplay_visuals import frame,in_native_context


def loading(tmp_path):
    s,f,j=make(tmp_path)
    s.scenes['loading']={'arena_daily_arena_quiz':True,'arena_daily_arena_shop':'竞技商店'}
    s.scene='loading'
    return s,f,j


def test_blank_arena_waits_readonly_then_reads_full_rows(tmp_path):
    s,f,j=loading(tmp_path)
    s.frame_hook=lambda session:setattr(session,'scene','before') if session.captures>=3 else None
    daily.wait_page(f)
    result=daily.read(f)
    assert len(result['objectives'])==3 and not s.calls and s.captures==5


def test_never_loaded_panel_has_bounded_wait_and_no_claim(tmp_path):
    s,f,j=loading(tmp_path)
    with pytest.raises(FlowStopped,match='加载'):daily.wait_page(f)
    assert s.captures<=16 and not s.calls


@pytest.mark.parametrize('defect',['source','reward','stop'])
def test_loading_requires_source_without_overlay(tmp_path,defect):
    s,f,j=loading(tmp_path)
    if defect=='source':s.scenes['loading'].pop('arena_daily_arena_quiz')
    elif defect=='reward':s.scenes['loading']['arena_daily_reward_title']='恭喜获得'
    else:s.cancelled=True
    with pytest.raises((FlowStopped,RuntimeError)):daily.wait_page(f)
    assert not s.calls


def test_actual_empty_shell_then_loaded_monster_panel(native,tmp_path):
    from ninja_daily.journal import Journal
    from ninja_daily.visual_flow import GuardedVisualFlow
    empty=frame('sep26_r49_arena_last.png');loaded=frame('sep26_r48_arena_last.png')
    def check(reco):
        journal=Journal(tmp_path/'native');journal.start_run({'tasks':['arena']})
        class Session:
            captures=0
            def ready(self,*args):pass
            def capture(self):
                self.captures+=1
                return empty if self.captures<3 else loaded
            def click(self,*args):pytest.fail('loading is read only')
        s=Session();f=GuardedVisualFlow(s,reco,journal=journal,pause=lambda:None)
        daily.wait_page(f)
        assert daily.read(f)['objectives'][2]['id']=='monsters'
        assert s.captures==5
    in_native_context(native,empty,check)
