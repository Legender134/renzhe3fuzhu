"""A past-day marker permits fresh observation, never replay of its reward."""
import json
import pytest
from ninja_daily import arena_daily as daily
from ninja_daily.visual_flow import FlowStopped
from test_arena_daily_objectives import make


def historical(tmp_path,status='confirm_attempted'):
    s,f,j=make(tmp_path);daily.claim(f)
    path=tmp_path/daily.PENDING_FILE
    value=json.loads(path.read_text('utf8'));value['status']=status
    path.write_text(json.dumps(value,ensure_ascii=False),'utf8')
    raw=path.read_bytes();s.calls.clear();j.data['active_run']['day']='2026-09-26'
    j.current_day=lambda:'2026-09-26'
    return s,f,j,path,raw


@pytest.mark.parametrize('status',['attempted','acknowledged','reward_observed','reward_saved','confirm_attempted','completed'])
def test_old_valid_marker_allows_observation_preserves_exact_bytes(tmp_path,status):
    s,f,j,path,raw=historical(tmp_path,status);count=len(j.data['receipts'])
    captures=s.captures
    assert daily.has_pending(f) is False and s.captures==captures
    daily.guard_historical_navigation(f)
    result=daily.claim(f)
    assert result['after']['day']=='2026-09-26' and not result['claim_attempted']
    assert not s.calls and len(j.data['receipts'])==count and path.read_bytes()==raw
    archived=list((tmp_path/'arena-daily-history').glob('*.json'))
    assert len(archived)==1 and archived[0].read_bytes()==raw
    daily.claim(f)
    assert list((tmp_path/'arena-daily-history').glob('*.json'))==archived


def test_old_same_tier_claimable_cannot_be_replayed(tmp_path):
    s,f,j,path,raw=historical(tmp_path);s.scene='before'
    with pytest.raises(FlowStopped,match='档位'):
        daily.claim(f)
    assert not s.calls and path.read_bytes()==raw


def test_progress_only_can_continue_without_archiving_unresolved_claim(tmp_path):
    s,f,j,path,raw=historical(tmp_path);s.scene='before'
    s.scenes['before']['arena_daily_coins_value']='900/1000'
    s.scenes['before']['arena_daily_boss_value']='1/2'
    result=daily.claim(f)
    assert not result['after']['claimable_ids'] and not result['after']['all_terminal']
    assert not s.calls and path.read_bytes()==raw
    assert not (tmp_path/'arena-daily-history').exists()


@pytest.mark.parametrize('day',['2026-09-27','2026-02-30','20260909'])
def test_future_or_malformed_day_stops_before_navigation(tmp_path,day):
    s,f,j,path,_=historical(tmp_path);value=json.loads(path.read_text('utf8'))
    value['day']=value['before']['day']=day;path.write_text(json.dumps(value),'utf8')
    with pytest.raises(FlowStopped):daily.has_pending(f)
    assert not s.calls


def test_old_reward_popup_cannot_navigate_or_confirm(tmp_path):
    s,f,j,path,raw=historical(tmp_path);s.scene='reward'
    for action in (daily.guard_historical_navigation,daily.claim):
        with pytest.raises(FlowStopped,match='奖励弹窗'):action(f)
    assert not s.calls and path.read_bytes()==raw


def test_archive_failure_cannot_dispatch_new_tier(tmp_path,monkeypatch):
    s,f,j,path,raw=historical(tmp_path);s.scene='before'
    for field,value in [('coins_goal','拾取8000个忍币'),('coins_value','8000/8000'),
                        ('boss_goal','消灭6个BOSS'),('boss_value','6/6')]:
        s.scenes['before']['arena_daily_'+field]=value
    def fail(*args):raise OSError('archive unavailable')
    monkeypatch.setattr(daily,'_archive_historical',fail)
    with pytest.raises(OSError,match='archive unavailable'):daily.claim(f)
    assert not s.calls and path.read_bytes()==raw


def test_new_tier_claim_archives_old_bytes_before_dispatch(tmp_path):
    s,f,j,path,raw=historical(tmp_path);s.scene='before'
    for field,value in [('coins_goal','拾取8000个忍币'),('coins_value','8000/8000'),
                        ('boss_goal','消灭6个BOSS'),('boss_value','6/6')]:
        s.scenes['before']['arena_daily_'+field]=value
    s.scenes['after']['arena_daily_coins_goal']='拾取16000个忍币'
    s.scenes['after']['arena_daily_coins_value']='16000/16000'
    original=s.click
    def click(*args):
        archives=list((tmp_path/'arena-daily-history').glob('*.json'))
        assert len(archives)==1 and archives[0].read_bytes()==raw
        return original(*args)
    s.click=click
    result=daily.claim(f)
    assert result['success'] and s.calls==['claim','confirm']
    assert json.loads(path.read_text('utf8'))['day']=='2026-09-26'


def test_cross_day_during_new_read_still_stops(tmp_path):
    s,f,j,path,raw=historical(tmp_path)
    s.frame_hook=lambda session:setattr(j,'current_day',lambda:'2026-09-27')
    with pytest.raises(FlowStopped):daily.claim(f)
    assert not s.calls and path.read_bytes()==raw


def test_interrupted_archive_can_retry_without_overwriting_original(tmp_path,monkeypatch):
    s,f,j,path,raw=historical(tmp_path)
    original=daily.os.fsync
    def fail(_):raise OSError('disk interrupted')
    with monkeypatch.context() as patch:
        patch.setattr(daily.os,'fsync',fail)
        with pytest.raises(OSError,match='disk interrupted'):daily.claim(f)
    assert not s.calls and path.read_bytes()==raw
    assert not list((tmp_path/'arena-daily-history').glob('*.json'))
    assert daily.claim(f)['success']
    assert list((tmp_path/'arena-daily-history').glob('*.json'))[0].read_bytes()==raw
    assert path.read_bytes()==raw and not s.calls


def weapon_reset(tmp_path):
    s,f,j,path,_=historical(tmp_path)
    value=json.loads(path.read_text('utf8'))
    old=value['before']
    for row in old['objectives']:
        if row['id']=='weapon':row.update(current=8,state='tier_claimable')
        else:row['state']='terminal'
    old['claimable_ids']=['weapon']
    path.write_text(json.dumps(value,ensure_ascii=False),'utf8');raw=path.read_bytes()
    s.scene='before'
    s.scenes['before']['arena_daily_weapon_value']='1/8'
    s.scenes['before']['arena_daily_boss_value']='1/2'
    for ident in ('weapon','boss'):
        for key in list(s.scenes['after']):
            if key.startswith('arena_daily_'+ident+'_'):s.scenes['after'].pop(key)
        s.scenes['after'].update({key:val for key,val in s.scenes['before'].items()
                                  if key.startswith('arena_daily_'+ident+'_')})
    return s,f,j,path,raw


def test_previous_full_weapon_now_in_progress_allows_new_coin_reward(tmp_path):
    s,f,j,path,raw=weapon_reset(tmp_path);original=s.click
    def click(*args):
        archive=list((tmp_path/'arena-daily-history').glob('*.json'))
        assert len(archive)==1 and archive[0].read_bytes()==raw
        return original(*args)
    s.click=click
    result=daily.claim(f)
    assert result['success'] and result['claimed_ids']==['coins']
    assert s.calls==['claim','confirm']
    assert json.loads(path.read_text('utf8'))['day']=='2026-09-26'
    assert any(e.get('counter_reset') is True for e in f.evidence)


def test_lower_claimable_tiers_prove_new_cycle_before_new_attempt(tmp_path):
    s,f,j,path,raw=historical(tmp_path);s.scene='before'
    for field,value in [('coins_goal','拾取500个忍币'),('coins_value','500/500'),
                        ('boss_goal','消灭1个BOSS'),('boss_value','1/1')]:
        s.scenes['before']['arena_daily_'+field]=value
    assert daily.claim(f)['success'] and s.calls==['claim','confirm']
    assert list((tmp_path/'arena-daily-history').glob('*.json'))[0].read_bytes()==raw


def test_reset_of_only_one_old_claimable_row_does_not_replay_other_row(tmp_path):
    s,f,j,path,raw=historical(tmp_path);s.scene='before'
    s.scenes['before']['arena_daily_coins_value']='900/1000'
    with pytest.raises(FlowStopped,match='档位'):daily.claim(f)
    assert not s.calls and path.read_bytes()==raw
    assert not (tmp_path/'arena-daily-history').exists()


def test_reset_archive_failure_leaves_old_record_and_never_claims(tmp_path,monkeypatch):
    s,f,j,path,raw=weapon_reset(tmp_path)
    def fail(*args):raise OSError('archive unavailable')
    monkeypatch.setattr(daily,'_archive_historical',fail)
    with pytest.raises(OSError,match='archive unavailable'):daily.claim(f)
    assert not s.calls and path.read_bytes()==raw


def test_transient_reset_frame_does_not_archive_or_claim(tmp_path):
    s,f,j,path,raw=weapon_reset(tmp_path)
    count=[0]
    def change(session):
        count[0]+=1
        session.scenes['before']['arena_daily_weapon_value']='1/8' if count[0]%2 else '8/8'
    s.frame_hook=change
    with pytest.raises(FlowStopped):daily.claim(f)
    assert not s.calls and path.read_bytes()==raw
    assert not (tmp_path/'arena-daily-history').exists()


def test_old_full_progress_returning_before_click_stops_new_claim(tmp_path):
    s,f,j,path,raw=weapon_reset(tmp_path);count=[0]
    def change(session):
        count[0]+=1
        if count[0]>=3:session.scenes['before']['arena_daily_weapon_value']='8/8'
    s.frame_hook=change
    with pytest.raises(FlowStopped,match='三行发生变化'):daily.claim(f)
    assert not s.calls and path.read_bytes()==raw
    assert list((tmp_path/'arena-daily-history').glob('*.json'))[0].read_bytes()==raw
