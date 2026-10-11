"""Actual scrolled ranking row; no real cooldown frame implied by this test."""
import time
from types import SimpleNamespace
from test_arena_rank_native import native,base_native,graph
from test_gameplay_visuals import frame,in_native_context


def test_current_scrolled_claimable_and_masked_source(native):
    im=frame('sep26_r50_last-3.png')
    def check(r):
        assert r('玩法_arena_rank_claimable_scrolled',im).hit
        assert not r('玩法_arena_rank_claimable',im).hit
        for x,y,w,h in ([164,578,165,40],[718,578,156,40],[1038,68,110,33]):
            masked=im.copy();masked[y:y+h,x:x+w]=0
            assert not r('玩法_arena_rank_claimable_scrolled',masked).hit
    in_native_context(native,im,check)


def test_actual_scrolled_frame_double_read(native,tmp_path):
    from ninja_daily.arena_rank import inspect
    from ninja_daily.callbacks import GuardedContext
    from ninja_daily.journal import Journal
    from ninja_daily.visual_flow import GuardedVisualFlow
    im=frame('sep26_r50_last-3.png')
    def check(r):
        class Session:
            def ready(self,*args):pass
            def capture(self):return im
            def click(self,*args):raise AssertionError('read-only')
        session=Session();j=Journal(tmp_path);j.start_run({'tasks':['arena']})
        f=GuardedVisualFlow(session,GuardedContext(SimpleNamespace(run_recognition=r),session).run_recognition,
                           journal=j,pause=lambda:None)
        result=inspect(f)
        assert result['state']=='claimable' and len(result['diagnostics'])==2
    in_native_context(native,im,check)