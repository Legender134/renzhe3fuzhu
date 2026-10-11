"""Actual invitation pixels, host fake inputs; not device acceptance."""
import time
from test_gameplay_visuals import frame, in_native_context
from test_narrow_result_visuals import native, base_native, graph


def test_current_invitation_collapse_proof_and_recovery(native):
    from ninja_daily.duel_modes import GameplayFlow
    invite=frame('sep22_continue_current.png')
    clear=frame('sep22_invite_manual_collapse.png')
    def check(reco):
        result=reco('玩法_arena_invite_collapse',invite)
        assert result.hit and 1125<=result.box[0]<1240
        for x,y,w,h in ((480,185,300,55),(60,200,170,45),(1125,145,115,35),(1160,155,45,22)):
            masked=invite.copy();masked[y:y+h,x:x+w]=(100,100,100)
            assert not reco('玩法_arena_invite_collapse',masked).hit
        assert not reco('玩法_arena_invite_collapse',clear).hit
        class Session:
            deadline=time.monotonic()+10
            def __init__(self):self.folded=False;self.calls=[];self.frames=0
            def ready(self,*args):
                if time.monotonic()>=self.deadline:raise RuntimeError('deadline')
            def capture(self):self.frames+=1;return clear if self.folded else invite
            def click(self,x,y):
                assert 1125<=x<1240 and 145<=y<180
                self.calls.append((self.frames,x,y));self.folded=True;return True
            def block_gestures(self,reason):raise RuntimeError(reason)
        s=Session();f=GameplayFlow(s,reco,pause=lambda:None)
        f._arena_menu_call(lambda:f._arena_wait('arena_prep',8))
        assert len(s.calls)==1 and s.frames>s.calls[0][0] and not f.frame_consumed
        assert not f.starts and not f.completed and not f.evidence
        print('invite-native',s.calls,'frames',s.frames,flush=True)
    in_native_context(native,invite,check)
