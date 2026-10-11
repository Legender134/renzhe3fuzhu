"""Full badge ROI recognition: real S rooms, explicit other-page negatives."""
import pytest
from test_gameplay_visuals import native as base_native,frame,in_native_context,REPO


@pytest.fixture(scope='module')
def native(base_native):
    with pytest.MonkeyPatch.context() as patch:
        patch.syspath_prepend(str(REPO/'scripts'))
        from pve_graphs import pve_graphs
        graph=pve_graphs(REPO/'.local/research/MR3A-e0c17b978aa350da823721f7cbdc8b0b65620d46')['公共周常']
    assert base_native.resource.override_pipeline(graph)
    return base_native


@pytest.mark.parametrize('file',['sep26_r47_summon_last.png','sep26_r47_summon_last-2.png','sep26_r47_summon_last-3.png'])
def test_actual_s_room_full_badge_and_room_source(native,file):
    im=frame(file)
    def check(r):
        assert r('玩法_summon_room',im).hit
        assert r('玩法_summon_room_summon_S',im).hit
        assert not r('玩法_summon_room_summon_SS+',im).hit
        masked=im.copy();masked[5:105,260:360]=0
        assert not r('玩法_summon_room_summon_S',masked).hit
    in_native_context(native,im,check)


@pytest.mark.parametrize('file',['summon_stable_live.png','goal_weekly_summon_night_failure.png',
                                 'sep26_r48_arena_last.png'])
def test_lobby_or_other_page_is_not_s_room(native,file):
    im=frame(file)
    assert not in_native_context(native,im,lambda r:r('玩法_summon_room_summon_S',im).hit)


def test_s_room_keeps_entire_badge_crop_and_exact_grade(native):
    p=native.resource.get_node_data('玩法_summon_room_grade_S')['recognition']['param']
    assert p['roi']==[260,5,100,100] and p['expected']==['^S$'] and p['threshold']==.8
    assert p['only_rec'] is False and p['model']=='pve_navigation'
