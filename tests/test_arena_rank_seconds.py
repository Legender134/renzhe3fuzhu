"""Natural countdown changes cannot look like a different ranking reward."""
import pytest
from ninja_daily import arena_rank
from ninja_daily.visual_flow import FlowStopped
from test_arena_rank import make


def two_frames(tmp_path,before,after,elapsed=1.2,amount='×1510'):
    s,f,j=make(tmp_path);s.scene='after'
    def capture(current):
        current.scenes['after']['arena_rank_cooldown_timer']=before if current.captures==1 else after
        if current.captures==2:current.scenes['after']['arena_rank_cooldown_amount']=amount
    s.frame_hook=capture
    f.pause=lambda:setattr(s,'clock',s.clock+elapsed)
    return s,f,j


@pytest.mark.parametrize('before,after,elapsed',[
    ('18小时37秒','18小时36秒',1.2),('18小时01分','18小时59秒',1.2),
    ('18小时01秒','17小时59分',1.2),('18小时05分','18小时04分',1.2),
    ('18小时37秒','18小时34秒',3.2)])
def test_realistic_countdown_is_readonly_and_records_latest_timer(tmp_path,before,after,elapsed):
    s,f,j=two_frames(tmp_path,before,after,elapsed)
    result=arena_rank.inspect(f)
    assert result['timer']==after and result['state']=='cooldown'
    assert not s.calls and not j.data['receipts']


@pytest.mark.parametrize('before,after,amount',[
    ('18小时37秒','18小时38秒','×1510'),('18小时37秒','18小时20秒','×1510'),
    ('18小时37秒','18小时36秒','×1500'),('18小时37秒','18小时99秒','×1510'),
    ('18小时37秒','00小时00秒','×1510'),('18小时37秒','18小时37','×1510'),
    ('18小时37秒','18小时37秒购买','×1510')])
def test_increase_jump_bad_text_or_reward_change_stops(tmp_path,before,after,amount):
    s,f,j=two_frames(tmp_path,before,after,amount=amount)
    with pytest.raises(FlowStopped):arena_rank.inspect(f)
    assert not s.calls and not j.data['receipts']


def test_after_claim_countdown_uses_same_consistency_without_new_receipt(tmp_path):
    s,f,j=two_frames(tmp_path,'18小时37秒','18小时36秒')
    result=arena_rank._await_cooldown(f,{'day':j.current_day()},{'name':'竞技币','quantity':1510})
    assert result['timer']=='18小时36秒' and result['success']
    assert not s.calls and not j.data['receipts']
