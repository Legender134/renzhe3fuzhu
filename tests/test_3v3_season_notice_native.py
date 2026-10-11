"""Current season notice and dim lobby replay; input remains simulated."""
import time
from test_duel_daily_objectives import native,base_native
from test_gameplay_visuals import frame,in_native_context


def test_current_season_notice_full_proof_and_fresh_dismiss(native):
    from ninja_daily.duel_modes import GameplayFlow
    from ninja_daily.daily_objectives import dismiss_3v3_season_notice
    notice=frame('sep22_3v3_notice_still.png')
    clear=frame('sep22_3v3_notice_manual_dismiss.png')
    def check(reco):
        node='玩法_3v3_daily_season_notice'
        result=reco(node,notice)
        assert result.hit,result.raw_detail
        assert not reco(node,clear).hit
        for x,y,w,h in ((95,8,220,70),(370,305,545,50),(350,248,575,165)):
            masked=notice.copy();masked[y:y+h,x:x+w]=(90,90,90)
            assert not reco(node,masked).hit
        class Session:
            deadline=time.monotonic()+12
            def __init__(self):self.done=False;self.calls=[];self.frames=0
            def ready(self,*args):
                if time.monotonic()>=self.deadline:raise RuntimeError('deadline')
            def capture(self):self.frames+=1;return clear if self.done else notice
            def click(self,x,y):
                assert 370<=x<915 and 305<=y<355
                self.calls.append((self.frames,x,y));self.done=True;return True
            def block_gestures(self,reason):raise RuntimeError(reason)
        s=Session();f=GameplayFlow(s,reco,pause=lambda:None)
        dismiss_3v3_season_notice(f)
        assert len(s.calls)==1 and s.frames>s.calls[0][0]
        assert not f.evidence and f.starts==f.completed==0
        print('season-notice-native',s.calls,s.frames,flush=True)
    in_native_context(native,notice,check)
