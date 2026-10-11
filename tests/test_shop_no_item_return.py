"""An absent configured product must not strand the next daily in the shop."""
from types import SimpleNamespace
import pytest
from ninja_daily.duel_modes import GameplayFlow
from test_shop_flow import make_flow
from test_gameplay_visuals import native,frame,in_native_context


@pytest.mark.parametrize('changed',['home','loading','unknown','guard','cancelled'])
def test_no_match_returns_only_from_fresh_shop_proof_without_purchase(changed):
    pictures=[{'shop_home','shop_enter'},{'shop_page','shop_mystery_tab'},
              {'shop_mystery_page','shop_wrong_card','shop_back'},{'shop_home'}]
    changes={}
    if changed in ('unknown','guard'):
        changes[(2,4)]=({'unknown'} if changed=='unknown' else
                       {'shop_mystery_page','shop_back','pve_navigation_guard'})
    if changed=='loading':changes[(3,1)]={'loading'}
    value,s,ledger,events=make_flow(pictures,capture_changes=changes)
    if changed=='cancelled':
        original=s.capture
        def capture():
            result=original()
            if s.index==2 and s.capture_counts[s.index]==3:s.failure='cancelled'
            return result
        s.capture=capture
        with pytest.raises(RuntimeError,match='cancelled'):value.run()
    else:
        result=value.run()
        assert result['state']=='checked_unverified'
        assert ('已返回主页' in result['reason']) is (changed in ('home','loading'))
    assert [c[1] for c in s.calls]==([0,1,2] if changed in ('home','loading') else [0,1])
    assert not ledger.snapshot()['actions'] and not events


def test_recorded_shop_menu_can_recover_invitation_before_next_task(native):
    current=frame('oct02_r111_progress3.png');home=frame('duel_back_home.png')
    s=SimpleNamespace(calls=[],deadline=None,clock=0.)
    s.ready=lambda *a:None;s.capture=lambda:home if s.calls else current
    s.pause=lambda:setattr(s,'clock',s.clock+.4)
    def click(x,y):
        assert x<125 and y<100;s.calls.append((x,y));return True
    s.click=click
    def check(reco):
        assert reco('玩法_shop_mystery_page',current).hit
        assert not any(reco('玩法_shop_card_'+str(i),current).hit for i in range(8))
        f=GameplayFlow(s,reco,pause=s.pause,now=lambda:s.clock)
        f.home('arena');assert f.hit('home') and f.starts==f.completed==0
    in_native_context(native,current,check)
    assert len(s.calls)==1 and s.deadline is None
