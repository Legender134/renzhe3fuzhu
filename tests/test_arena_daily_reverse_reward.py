"""Reversed physical slots preserve canonical receipt and recovery identity."""
import json
import pytest
from ninja_daily import arena_daily
from ninja_daily.visual_flow import FlowStopped
from test_arena_daily_objectives import make,claim
ITEMS=[{'name':'忍币','quantity':11000},{'name':'铁锤','quantity':29}]

def setup(tmp_path):
    s,f,j=make(tmp_path)
    for ident in ('coins','hammer'):
        for part in ('name','quantity'):s.scenes['reward'].pop('arena_daily_reward_'+ident+'_'+part)
    for ident,item in zip(('coins','hammer'),ITEMS):
        s.scenes['reward']['arena_daily_reward_reverse_'+ident+'_name']=item['name']
        s.scenes['reward']['arena_daily_reward_reverse_'+ident+'_quantity']='×'+str(item['quantity'])
    return s,f,j

def test_reverse_saved_receipt_recovers_without_reclaim(tmp_path,monkeypatch):
    s,f,j=setup(tmp_path);original=arena_daily._write
    def interrupt(flow,pending,status):
        if status=='confirm_attempted':raise RuntimeError('interrupt')
        return original(flow,pending,status)
    monkeypatch.setattr(arena_daily,'_write',interrupt)
    with pytest.raises(RuntimeError,match='interrupt'):claim(f)
    saved=json.loads((tmp_path/arena_daily.PENDING_FILE).read_text('utf8'))
    assert saved['items']==ITEMS and saved['status']=='reward_saved'
    assert s.calls==['claim'] and len(j.data['receipts'])==1
    monkeypatch.setattr(arena_daily,'_write',original)
    result=claim(f)
    assert result['success'] and result['items']==ITEMS
    assert s.calls==['claim','confirm'] and len(j.data['receipts'])==1

@pytest.mark.parametrize('field',['hammer_name','hammer_quantity','coins_name','coins_quantity'])
def test_partial_reverse_never_saves_or_confirms(tmp_path,field):
    s,f,j=setup(tmp_path);s.scenes['reward'].pop('arena_daily_reward_reverse_'+field)
    with pytest.raises(FlowStopped):claim(f)
    assert s.calls==['claim'] and not j.data['receipts']
