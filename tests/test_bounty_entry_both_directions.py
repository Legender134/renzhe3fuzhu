"""Remembered hall position must not restrict bounty to one swipe direction."""
from types import SimpleNamespace
import pytest
from ninja_daily.pve_modes import PveFlow
from ninja_daily.visual_flow import FlowStopped
from test_gameplay_visuals import native,frame,in_native_context


@pytest.mark.parametrize('position',['initial','left','right','absent','blocked','unknown','cancelled'])
def test_bounded_search_has_no_join_consumption_or_unknown_page_gesture(position):
    s=SimpleNamespace(index=0,calls=[],cancel=False,clock=0.)
    def ready(*a):
        if s.cancel:raise RuntimeError('cancelled')
    s.ready=ready;s.capture=lambda:s.index
    def recognize(name,image):
        name=name.removeprefix('玩法_')
        entry=(position=='initial' or position=='left' and s.index==1 or
               position=='right' and s.index==10)
        hit=(name=='gathering' and position!='unknown' or
             name=='gathering_bounty' and entry or
             name=='pve_navigation_guard' and position=='blocked' or
             name in ('gathering_scan_left','gathering_scan_right'))
        return SimpleNamespace(hit=bool(hit),box=[1000 if name.endswith('left') else 230,350,25,25] if hit else None)
    def swipe(x,y,x2,y2,duration):
        ready();s.calls.append((x2-x,duration));s.index+=1
        if position=='cancelled':s.cancel=True
        return True
    s.swipe=swipe;s.click=lambda *a:pytest.fail('scan cannot tap');s.block_gestures=lambda reason:None
    def pause():s.clock+=.4
    f=PveFlow(s,recognize,pause=pause,now=lambda:s.clock)
    if position in ('blocked','unknown','cancelled'):
        with pytest.raises((FlowStopped,RuntimeError)):f._find_bounty_entry()
        assert len(s.calls)==(1 if position=='cancelled' else 0)
    else:
        assert f._find_bounty_entry() is (position!='absent')
        expected={'initial':[],'left':[-350],'right':[-350]*8+[350]*2,'absent':[-350]*8+[350]*8}[position]
        assert [c[0] for c in s.calls]==expected
        assert all(c[1]==600 for c in s.calls)
    assert f.starts==f.completed==0 and not f.evidence


def test_actual_october_cards_need_one_left_swipe_and_original_entry(native):
    before=frame('oct02_r113_progress3.png');after=frame('oct02_gathering_short_scan_probe1.png')
    s=SimpleNamespace(calls=[],clock=0.)
    s.ready=lambda *a:None;s.capture=lambda:after if s.calls else before
    def pause():s.clock+=.4
    def swipe(x,y,x2,y2,duration):
        assert 1030<=x<=1055 and x2-x==-350 and y2==y and duration==600
        s.calls.append((x,y,x2,y2));return True
    s.swipe=swipe;s.click=lambda *a:pytest.fail('read-only entry scan cannot tap')
    def check(reco):
        assert not reco('玩法_gathering_bounty',before).hit
        assert reco('玩法_gathering_bounty',after).hit
        f=PveFlow(s,reco,pause=pause,now=lambda:s.clock)
        assert f._find_bounty_entry() is True and f.starts==f.completed==0
    in_native_context(native,before,check)
    assert len(s.calls)==1
