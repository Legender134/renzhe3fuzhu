"""An entering team is not stable merely because its friends tab is visible."""
from types import SimpleNamespace
import pytest
from test_3v3_solo_team import solo,GUARD_NODES
from ninja_daily.visual_flow import FlowStopped


def entering(returning=False,unstable=2):
    s,f,p,j,l=solo(returning);capture=s.capture;seen=[];remaining=[unstable]
    s.scenes['sliding']={'3v3_matching_page','3v3_join_text'}
    def frames():
        if s.scene=='match' and remaining[0]:
            remaining[0]-=1;seen.append('sliding');s.frame_at=s.clock;return 'sliding'
        value=capture();seen.append(value);return value
    s.capture=frames
    return s,f,p,j,l,seen


@pytest.mark.parametrize('returning',[False,True])
def test_entry_waits_for_complete_solo_without_repeating_mode_or_return(returning):
    s,f,p,j,l,seen=entering(returning)
    assert f.team_prepare(p)=='樱之谷'
    entry='3v3_return_team' if returning else '3v3_mode'
    assert [call for call in s.calls if call[1]==entry]==[('3v3',entry)]
    assert seen.count('sliding')==2 and ('match','3v3_join') in s.calls
    assert f.starts==1 and not j.receipts and not l.snapshot()['actions']


def test_known_incomplete_team_stops_at_original_twelve_second_wait_limit():
    s,f,p,j,l,seen=entering(unstable=1000)
    with pytest.raises(FlowStopped):f.team_prepare(p)
    assert 12<=s.clock<=12.8 and s.calls==[('3v3','3v3_mode')]
    assert not f.starts and not f.three_v_three_team_known and not j.receipts


def test_unknown_arrival_is_only_three_seconds_and_cannot_match():
    s,f,p,j,l,seen=entering(unstable=1000);s.scenes['sliding']=set()
    with pytest.raises(FlowStopped):f.team_prepare(p)
    assert 3<=s.clock<=4 and s.calls==[('3v3','3v3_mode')]
    assert not f.starts and not l.snapshot()['actions']


@pytest.mark.parametrize('name',tuple(GUARD_NODES))
def test_arrival_danger_raw_hit_wins_over_complete_solo(name):
    s,f,p,j,l,seen=entering(unstable=0);reco=f.recognize
    def unsafe(node,image):
        if image=='match' and node=='玩法_'+GUARD_NODES[name]:return SimpleNamespace(hit=True,box=None)
        return reco(node,image)
    f.recognize=unsafe
    with pytest.raises(FlowStopped):f.team_prepare(p)
    assert s.calls==[('3v3','3v3_mode')] and not f.starts


def test_original_session_deadline_limits_wait_and_is_not_replaced():
    s,f,p,j,l,seen=entering(unstable=1000);s.deadline=2.
    with pytest.raises((FlowStopped,RuntimeError)):f.team_prepare(p)
    assert s.deadline==2. and s.clock<=2.4 and s.calls==[('3v3','3v3_mode')]


def test_complete_solo_finishing_after_wait_deadline_does_not_authorize_join():
    s,f,p,j,l,seen=entering(unstable=0);reco=f.recognize
    def late(node,image):
        value=reco(node,image)
        if image=='match' and node=='玩法_3v3_solo_team':s.clock+=12.1
        return value
    f.recognize=late
    with pytest.raises(FlowStopped):f.team_prepare(p)
    assert s.calls==[('3v3','3v3_mode')] and not f.starts and not f.three_v_three_team_known
