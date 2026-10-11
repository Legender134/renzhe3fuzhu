"""The recorded third challenge can count monsters instead of bosses."""
import pytest
from ninja_daily import arena_daily as daily
from ninja_daily.visual_flow import FlowStopped, GuardedVisualFlow
from test_arena_daily_objectives import make
from test_arena_daily_native import native, base_native, graph
from test_gameplay_visuals import frame, in_native_context


def monsters(page,progress='0/700'):
    for key in list(page):
        if key.startswith('arena_daily_boss_'):
            page[key.replace('_boss_','_monsters_')]=page.pop(key)
    page.update(arena_daily_monsters_title='击杀怪物',arena_daily_monsters_goal='消灭700只怪物',
                arena_daily_monsters_value=progress)


def test_monster_read_preserves_semantic_identity_and_progress(tmp_path):
    s,f,j=make(tmp_path);monsters(s.scenes['before'])
    row=daily.read(f)['objectives'][2]
    assert row==dict(id='monsters',title='击杀怪物',goal='消灭700只怪物',current=0,target=700,state='in_progress')
    assert not s.calls


@pytest.mark.parametrize('part',['title','goal','value','active'])
def test_incomplete_monster_row_never_authorizes_claim(tmp_path,part):
    s,f,j=make(tmp_path);monsters(s.scenes['before'])
    s.scenes['before'].pop('arena_daily_monsters_'+part)
    with pytest.raises(FlowStopped):daily.claim(f)
    assert not s.calls


def test_after_cannot_replace_boss_count_with_monster_count(tmp_path):
    s,f,j=make(tmp_path);before=daily.read(f)
    monsters(s.scenes['after'],'700/700');s.scene='after'
    after=daily.read(f)
    with pytest.raises(FlowStopped,match='类型改变'):daily._verify_after(before,after)


def test_recorded_monster_panel_complete_read(native,tmp_path):
    from ninja_daily.journal import Journal
    im=frame('sep26_r48_arena_last.png')
    def check(reco):
        journal=Journal(tmp_path/'native');journal.start_run({'tasks':['arena']})
        class Session:
            def ready(self,*args):pass
            def capture(self):return im
            def click(self,*args):pytest.fail('read only')
        flow=GuardedVisualFlow(Session(),reco,journal=journal,pause=lambda:None)
        result=daily.read(flow,historical=True)
        assert [(r['id'],r['current'],r['target']) for r in result['objectives']]==[
            ('coins',72,1200),('weapon',1,8),('monsters',0,700)]
        assert not result['claimable_ids'] and not result['all_terminal']
        for node,roi in [('title',[911,366,90,26]),('goal',[900,394,193,29]),('value',[962,421,123,25])]:
            masked=im.copy();x,y,w,h=roi;masked[y:y+h,x:x+w]=0
            assert not reco('玩法_arena_daily_monsters_'+node,masked).hit
    in_native_context(native,im,check)
