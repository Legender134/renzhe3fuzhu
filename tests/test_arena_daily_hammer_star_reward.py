"""Owned hammer/competitive-coin claim recovers without a second claim."""
import json
import pytest
from ninja_daily import arena_daily
from ninja_daily.visual_flow import FlowStopped
from test_arena_daily_reverse_reward import setup
from test_arena_daily_objectives import claim

ITEMS=[{'name':'铁锤','quantity':44},{'name':'竞技币','quantity':425}]

def prepare(tmp_path):
    s,f,j=setup(tmp_path)
    for part in ('name','quantity'):
        s.scenes['reward'].pop('arena_daily_reward_reverse_coins_'+part)
    s.scenes['reward'].update(arena_daily_reward_reverse_hammer_quantity='×44',
        arena_daily_reward_hammer_star_name='竞技币', arena_daily_reward_hammer_star_quantity='×425')
    return s,f,j

def test_owned_hammer_star_recovers_once(tmp_path,monkeypatch):
    s,f,j=prepare(tmp_path);original=arena_daily._write
    def interrupt(flow,pending,status):
        if status=='confirm_attempted':raise RuntimeError('interrupt')
        return original(flow,pending,status)
    monkeypatch.setattr(arena_daily,'_write',interrupt)
    with pytest.raises(RuntimeError,match='interrupt'):claim(f)
    saved=json.loads((tmp_path/arena_daily.PENDING_FILE).read_text('utf8'))
    assert saved['items']==ITEMS and saved['status']=='reward_saved'
    monkeypatch.setattr(arena_daily,'_write',original)
    assert claim(f)['items']==ITEMS
    assert s.calls==['claim','confirm'] and len(j.data['receipts'])==1

@pytest.mark.parametrize('field',['reverse_hammer_name','reverse_hammer_quantity','hammer_star_name','hammer_star_quantity'])
def test_partial_hammer_star_never_saves_or_confirms(tmp_path,field):
    s,f,j=prepare(tmp_path);s.scenes['reward'].pop('arena_daily_reward_'+field)
    with pytest.raises(FlowStopped):claim(f)
    assert s.calls==['claim'] and not j.data['receipts']
