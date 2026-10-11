"""A missed home icon is an entry failure, never an active patrol state."""
from ninja_daily.policy import FIXED
from test_gameplay_visuals import frame, in_native_context
from test_patrol_active_native import native, base_native
import pytest


def test_entry_miss_has_no_inferred_patrol_status():
    assert FIXED['直接去巡逻']['on_error']==[]
    assert FIXED['点击通灵兽']['recognition']['param']['all_of']==['预算_enter_spirit']


def test_recorded_new_home_uses_existing_guarded_fast_spirit_entry(native):
    assert native.resource.override_pipeline(FIXED)
    im=frame('sep26_daily_r31_retry_progress2.png')
    def check(reco):
        result=reco('点击通灵兽',im)
        label=reco('预算_spirit_current_label',im)
        assert result.hit,[(r.text,r.score) for r in label.all_results]
        x,y,w,h=result.box
        assert 100<=x<x+w<=190 and 280<=y<y+h<=330
        masked=im.copy();masked[280:330,100:190]=0
        assert not reco('点击通灵兽',masked).hit
        assert not reco('点击通灵兽',frame('sep26_house_recovery_pending.png')).hit
    in_native_context(native,im,check)


@pytest.mark.parametrize('file',['sep26_r34_patrol_last.png','sep26_r45_progress.png'])
def test_active_home_timer_is_an_entry_only_not_dispatch_or_active_receipt(native,file):
    im=frame(file)
    def check(reco):
        assert reco('预算_enter_spirit',im).hit
        for name in ('patrol_active','patrol_start_2h','patrol_start_4h','patrol_start_8h'):
            assert not reco('预算_'+name,im).hit,name
        masked=im.copy();masked[298:320,109:186]=0
        assert not reco('预算_enter_spirit',masked).hit
    in_native_context(native,im,check)
