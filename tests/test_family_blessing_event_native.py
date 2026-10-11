"""Recorded two-drop blessing: preserve the old one-drop recognizer."""
from test_family_blessing_native import native,base_native
from test_gameplay_visuals import frame,in_native_context
from ninja_daily.family_blessing import FamilyBlessingFlow
from types import SimpleNamespace
import pytest


def test_event_reward_has_named_coin_amount_and_every_required_proof(native):
    im=frame('sep26_r32_blessing.png')
    def check(reco):
        f=FamilyBlessingFlow(SimpleNamespace(ready=lambda *a:None),reco);f.image=im
        for part in ('reward_family_title','count_one','reward_title','event_currency',
                     'event_amount','event_extra','reward_confirm_text','event_reward'):
            detail=reco('玩法_family_blessing_'+part,im)
            assert detail.hit,(part,detail.raw_detail)
        assert f.text('family_blessing_event_amount')=='×20'
        assert not f.hit('family_blessing_reward')
        for roi in ([100,5,270,90],[210,580,230,36],[550,85,190,65],
                    [450,415,135,50],[510,348,75,43],[675,415,175,50],[590,620,110,50]):
            masked=im.copy();x,y,w,h=roi;masked[y:y+h,x:x+w]=0
            assert not reco('玩法_family_blessing_event_reward',masked).hit,roi
    in_native_context(native,im,check)


@pytest.mark.parametrize('recovering',[False,True])
def test_event_confirmation_uses_fresh_proof_and_preserves_receipt_scope(native,tmp_path,recovering):
    from ninja_daily.journal import Journal
    im=frame('sep26_r32_blessing.png')
    class Session:
        clicked=False
        def ready(self,*a):pass
        def capture(self):
            if self.clicked:raise RuntimeError('await actual post-confirm device frame')
            return im
        def click(self,x,y):
            assert not self.clicked and 590<=x<=700 and 620<=y<=670
            self.clicked=True
            return True
    session=Session();journal=Journal(tmp_path/'journal')
    journal.start_run({'tasks':['family_blessing']})
    def check(reco):
        f=FamilyBlessingFlow(session,reco,journal=journal,pause=lambda:None)
        with pytest.raises(RuntimeError,match='await actual post-confirm'):
            f.finish_reward(recovering)
        proof=f.evidence[-1]
        assert proof['amount']==20 and proof['confirmed'] is False
        assert proof['kind']==('reward_recovery' if recovering else 'reward')
        assert not f.attempted
    in_native_context(native,im,check)
    assert session.clicked and len(journal.data['receipts'])==(0 if recovering else 1)
