import pytest
from ninja_daily.visual_flow import StalePreAction
from test_duel_modes import make


def test_slow_frame_diagnostic_keeps_gate_and_does_not_repeat_cached_cost():
    s,f,*_=make();s.scene='run';f.battle_active=True;original=f.recognize
    def slow(name,image):
        s.clock+=2
        return original(name,image)
    f.recognize=slow
    f.capture();f.hit('jump');f.hit('jump')
    for _ in range(2):
        with pytest.raises(StalePreAction):f.fresh_ready(pre_action=True)
    assert not s.calls
    assert len(f.evidence)==1
    row=f.evidence[0]
    assert row['recognition_ms']=={'jump':2000}
    assert row['age_ms']==2000 and row['capture_ms']==0
    assert row['success'] is False


def test_frame_timing_resets_and_report_is_bounded():
    s,f,*_=make();s.scene='run';f.battle_active=True
    for _ in range(5):
        f.capture();assert f.frame_timings=={}
        f.hit('jump');s.clock+=2
        with pytest.raises(StalePreAction):f.fresh_ready(pre_action=True)
    assert len(f.evidence)==3
    assert [e['epoch'] for e in f.evidence]==[1,2,3]
    assert not s.calls
