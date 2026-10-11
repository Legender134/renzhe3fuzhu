"""Actual 42-hammer pixels select the challenge route; gestures are fake."""
import numpy as np
import pytest
from ninja_daily.invite_settings import InvitationUI
from ninja_daily.visual_flow import FlowStopped
from test_arena_reward_same_region_native import native,base_native,graph,daily_graph,FILES,image
from test_gameplay_visuals import in_native_context
from test_invitation_arena_challenge_recovery import pending_coin
from test_invitation_arena_rank_recovery import settings_route
from test_invitation_challenge_before_loot import retained_loot


@pytest.mark.parametrize('name',FILES)
@pytest.mark.parametrize('masked',[None,'reward_single_quantity','reward_source'])
def test_actual_modal_routes_before_old_loot_and_requires_complete_reward(native,graph,tmp_path,monkeypatch,name,masked):
    im=image(name).copy()
    if masked:
        if masked=='reward_source':
            for node in ('title','arena_shop','arena_quiz'):
                x,y,w,h=graph['玩法_arena_daily_'+node]['recognition']['param']['roi'];im[y:y+h,x:x+w]=0
        else:
            x,y,w,h=graph['玩法_arena_daily_'+masked]['recognition']['param']['roi'];im[y:y+h,x:x+w]=0
    s,f,j=pending_coin(tmp_path,monkeypatch)
    path,raw,old=retained_loot(monkeypatch,f);route=settings_route(f,s)
    original_capture=s.capture;original_click=s.click;fake_reco=s.recognize
    s.capture=lambda:im.copy() if s.scene=='reward' else original_capture()
    def click(x,y):
        if s.scene=='reward':
            assert 580<x<700 and 610<y<680
            s.calls.append('confirm');s.scene='after';return True
        return original_click(x,y)
    s.click=click
    def run(reco):
        f.recognize=lambda node,frame:reco(node,frame) if isinstance(frame,np.ndarray) else fake_reco(node,frame)
        if masked:
            with pytest.raises(FlowStopped):InvitationUI(f).enter()
            assert s.calls==['claim'] and not route and not j.data['receipts']
        else:
            InvitationUI(f).enter()
            assert s.calls==['claim','confirm'] and route==['home','settings']
            assert len(j.data['receipts'])==1
        assert not old and path.read_bytes()==raw
    in_native_context(native,im,run)
