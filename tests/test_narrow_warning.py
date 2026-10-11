"""Recorded WARNING transition is narrow-only, read-only, and fully proved."""
import re
import pytest
from test_narrow_hud import narrow,SOURCE
from gameplay_graphs import gameplay_graphs
from ninja_daily.combat import BattleFlow
from ninja_daily.visual_flow import FlowStopped


def test_warning_keeps_legacy_intro_and_requires_red_word_and_both_original_bars():
    graph=gameplay_graphs(SOURCE)['扩展玩法']
    assert graph['玩法_narrow_intro']['recognition']['param']['any_of']==[
        '玩法_narrow_intro_legacy','玩法_narrow_warning']
    assert graph['玩法_narrow_intro_legacy']['recognition']['type']=='TemplateMatch'
    assert graph['玩法_narrow_warning']['recognition']['param']==dict(all_of=[
        '玩法_narrow_left_identity','玩法_narrow_right_bar','玩法_narrow_warning_red','玩法_narrow_warning_text'],box_index=3)
    word=graph['玩法_narrow_warning_text']['recognition']
    assert word['type']=='OCR'
    assert word['param']==dict(roi=[150,100,1070,350],expected=[r'^[Ww][Aa][RrEe][Nn][Ii][Nn][Gg][!！]{0,2}$'],
                               threshold=.8,model='pve_navigation',only_rec=True)
    assert re.fullmatch(word['param']['expected'][0],'WARNING!!')
    assert re.fullmatch(word['param']['expected'][0],'WAENING!!')
    assert not re.fullmatch(word['param']['expected'][0],'WAXNING!!')
    for name in ('narrow_intro','narrow_intro_legacy','narrow_warning','narrow_warning_text','narrow_warning_red'):
        assert graph['玩法_'+name]['action']=={'type':'DoNothing'}
        assert graph['玩法_'+name]['next']==graph['玩法_'+name]['on_error']==[]


def test_narrow_warning_waits_without_gesture_then_uses_new_hud_and_real_result():
    s,f,receipts,seen,original=narrow();s.scene='warning';s.scenes['warning']={'narrow_intro'}
    pause=f.pause
    def advance():
        pause()
        if s.scene=='warning':s.scene='combat'
    f.pause=advance
    BattleFlow(f).run('narrow',seconds=60,intro=('narrow_intro',))
    assert s.calls[0]==('combat','jump') and len(receipts)==1
    assert not any(scene=='warning' for scene,_ in s.calls)


@pytest.mark.parametrize('task',['arena','3v3','weekly_prepare','bounty'])
def test_other_modes_do_not_classify_narrow_warning_as_their_intro(task):
    s,f,receipts,seen,original=narrow();s.scene='warning';s.scenes['warning']={'narrow_intro'}
    f.capture()
    assert BattleFlow(f).priority(task,(task+'_intro',))=='unknown'
    assert not s.calls and not receipts


@pytest.mark.parametrize('danger',['pause_dialog','unknown_dialog','friend_overlay','revive','death','relay_selector','card_shop'])
def test_warning_does_not_override_danger_priority(danger):
    s,f,receipts,seen,original=narrow();s.scene='warning';s.scenes['warning']={'narrow_intro',danger}
    with pytest.raises(FlowStopped):BattleFlow(f).run('narrow',seconds=20,intro=('narrow_intro',))
    assert not s.calls and not receipts
