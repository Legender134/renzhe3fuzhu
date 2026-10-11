"""Three-row aggregate receipt and interrupted confirmation use one claim."""
import json
import pytest
from ninja_daily import arena_daily
from ninja_daily.visual_flow import FlowStopped
from test_arena_daily_objectives import make,claim

ITEMS=[{'name':'铁锤','quantity':44},{'name':'忍币','quantity':8500},{'name':'竞技币','quantity':425}]
FIELDS=('triple_hammer','triple_coins','triple_star')

def setup(tmp_path):
    s,f,j=make(tmp_path)
    for node in ('coins','hammer'):
        for part in ('name','quantity'):s.scenes['reward'].pop('arena_daily_reward_'+node+'_'+part)
    for ident,item in zip(FIELDS,ITEMS):
        s.scenes['reward']['arena_daily_reward_'+ident+'_name']=item['name']
        s.scenes['reward']['arena_daily_reward_'+ident+'_quantity']='×'+str(item['quantity'])
    return s,f,j

def test_triple_claim_saves_exact_items_once_and_recovers_saved_receipt(tmp_path,monkeypatch):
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
    assert result['success'] and result['items']==ITEMS and s.calls==['claim','confirm']
    assert len(j.data['receipts'])==1

@pytest.mark.parametrize('field',[i+'_'+p for i in FIELDS for p in ('name','quantity')])
def test_missing_triple_field_never_saves_or_confirms(tmp_path,field):
    s,f,j=setup(tmp_path);s.scenes['reward'].pop('arena_daily_reward_'+field)
    with pytest.raises(FlowStopped):claim(f)
    assert s.calls==['claim'] and not j.data['receipts']

def test_mixed_layout_never_saves_or_confirms(tmp_path):
    s,f,j=setup(tmp_path);s.scenes['reward']['arena_daily_reward_single_name']='竞技币'
    with pytest.raises(FlowStopped):claim(f)
    assert s.calls==['claim'] and not j.data['receipts']
