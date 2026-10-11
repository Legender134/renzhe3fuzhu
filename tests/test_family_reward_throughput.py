"""Keep the family receipt proof once on the fresh dismissal frame."""
from types import SimpleNamespace
from ninja_daily.pve_modes import PveFlow
import pytest


def test_reward_dismiss_reuses_its_complete_positive_target_proof():
    names=[];calls=[]
    class Session:
        def ready(self,*args):pass
        def capture(self):return 'reward'
        def click(self,*args):calls.append(args);return True
    def recognize(name,image):
        names.append(name)
        if name=='玩法_pve_navigation_guard':return SimpleNamespace(hit=False)
        assert name=='玩法_prepare_reward_dismiss', 'receipt was independently decoded twice'
        return SimpleNamespace(hit=True,box=[570,620,140,50])
    PveFlow(Session(),recognize,pause=lambda:None).act('prepare_reward_dismiss',('prepare_reward',))
    assert len(calls)==1 and names==['玩法_pve_navigation_guard','玩法_prepare_reward_dismiss']


@pytest.mark.parametrize('start',['old_reward','panel0'])
def test_family_retry_closes_known_earned_popup_without_claiming_again(start):
    from test_pve_modes import family
    s,f,p,j=family(earned=True)
    s.scenes['old_reward']={'prepare_reward','prepare_reward_dismiss'}
    s.transitions[('old_reward','prepare_reward_dismiss')]='panel0'
    s.scene=start
    f.family()
    assert s.scene=='main' and not j.receipts
    assert s.calls[0]==(start,'prepare_reward_dismiss' if start=='old_reward' else 'prepare_reward_close')
    assert not any('claim_' in target or target=='prepare_challenge' for _,target in s.calls)


def test_family_reward_retry_does_not_dismiss_an_invitation():
    from test_pve_modes import family
    from ninja_daily.visual_flow import FlowStopped
    s,f,p,j=family(earned=True);s.scene='old_reward'
    s.scenes['old_reward']={'prepare_reward','prepare_reward_dismiss','friend_overlay'}
    with pytest.raises(FlowStopped):f.family()
    assert not s.calls and not j.receipts
