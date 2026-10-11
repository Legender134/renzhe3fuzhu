"""Only pre-dispatch stale frames may retry daily navigation."""
import pytest
from ninja_daily.daily_objectives import read_3v3_daily
from ninja_daily.visual_flow import StalePreAction
from test_duel_daily_objectives import make_daily


def test_stale_scroll_recaptures_without_double_gesture():
    s,f,j=make_daily();original=f.act;tries=[]
    def act(target,*a,**k):
        if target=='3v3_daily_scroll_down':
            tries.append(target)
            if len(tries)<3:raise StalePreAction('stale')
        return original(target,*a,**k)
    f.act=act;read_3v3_daily(f)
    assert len(tries)==3
    assert [t for _,t in s.calls]==['3v3_daily_open','3v3_daily_scroll_down','3v3_daily_close']


@pytest.mark.parametrize('failure',[StalePreAction('stale'),RuntimeError('gesture result unknown')])
def test_repeated_stale_is_bounded_and_bridge_error_is_never_retried(failure):
    s,f,j=make_daily();tries=[]
    def act(*a,**k):tries.append(a);raise failure
    f.act=act
    with pytest.raises(type(failure)):read_3v3_daily(f)
    assert len(tries)==(3 if isinstance(failure,StalePreAction) else 1)
    assert not s.calls and not j.receipts
