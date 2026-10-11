"""One observed free victory draft, never a lobby underlay or retry."""
from types import SimpleNamespace
import pytest
from ninja_daily.combat import BattleFlow
from ninja_daily.visual_flow import FlowStopped
from test_narrow_result_flow import make

def draft(victory=True, linger=False):
    s,f,receipts=make()
    s.scenes['draft']={'narrow_lobby','narrow_won_talent_page','narrow_won_talent_select'}
    if victory:
        s.scenes['notice'].remove('narrow_defeat_notice');s.scenes['notice'].add('narrow_victory_notice')
        s.scenes['final'].remove('narrow_defeat_settlement');s.scenes['final'].add('narrow_victory_settlement')
    battle=BattleFlow(f);battle.run('narrow',seconds=60)
    click=s.click;recognize=f.recognize
    def reco(name,image):
        value=recognize(name,image)
        if name=='玩法_narrow_won_talent_select' and value.hit:
            return SimpleNamespace(hit=True,box=[400,500,20,20])
        return value
    f.recognize=reco
    def choose(x,y):
        if s.scene=='draft':
            assert (x,y)==(410,510)
            s.calls.append(('draft','select'))
            if not linger:s.scene='lobby'
            return True
        before=s.scene;value=click(x,y)
        if before=='final':s.scene='draft'
        return value
    s.click=choose
    return s,f,receipts,battle

def test_victory_draft_is_selected_once_before_lobby_and_never_an_extra_receipt():
    s,f,receipts,battle=draft();battle.finish_narrow_result()
    assert s.scene=='lobby' and s.calls[-2:]==[('final','narrow_dismiss'),('draft','select')]
    assert len(receipts)==1 and s.deadline==100.
    assert next(e for e in f.evidence if e.get('kind')=='free_victory_talent')['returned_lobby']

def test_acknowledged_draft_does_not_repeat_or_accept_lobby_underlay():
    s,f,receipts,battle=draft(linger=True)
    with pytest.raises(FlowStopped):battle.finish_narrow_result()
    assert s.calls.count(('draft','select'))==1 and len(receipts)==1 and s.deadline==100.

def test_defeat_does_not_authorize_victory_draft():
    s,f,receipts,battle=draft(victory=False)
    with pytest.raises(FlowStopped,match='本次已确认胜利'):battle.finish_narrow_result()
    assert ('draft','select') not in s.calls

def test_partial_draft_cannot_authorize_selection_or_return_to_lobby_underlay():
    s,f,receipts,battle=draft()
    s.scenes['draft']={'narrow_lobby','narrow_won_talent_title'}
    with pytest.raises(FlowStopped):battle.finish_narrow_result()
    assert ('draft','select') not in s.calls and s.scene=='draft'

@pytest.mark.parametrize('danger',['unknown_dialog','friend_overlay','pause_dialog','revive','card_shop'])
def test_hazards_cannot_authorize_free_choice(danger):
    s,f,receipts,battle=draft();s.scenes['draft'].add(danger)
    with pytest.raises(FlowStopped):battle.finish_narrow_result()
    assert ('draft','select') not in s.calls and len(receipts)==1
