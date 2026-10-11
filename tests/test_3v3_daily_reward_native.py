"""Observed two-item participation payout, not an assumed reward toast."""
import pytest
from test_duel_daily_objectives import native,base_native
from test_gameplay_visuals import frame,in_native_context


@pytest.mark.parametrize('file',['oct02_r132_claim_current.png','48e7fc93f05a49c09715b81ee188af94-ce35ac92608742738cf9b30cc155c62d.png'])
def test_complete_actual_reward_and_confirmation(native,file):
    img=frame(file)
    def check(reco):
        for name in ('participation_reward','participation_reward_confirm'):
            r=reco('玩法_3v3_daily_'+name,img)
            assert r.hit,(name,r.raw_detail)
            assert 601<=r.box[0]<683 and 621<=r.box[1]<665
    in_native_context(native,img,check)


@pytest.mark.parametrize('roi',[(550,85,178,58),(450,418,138,42),(694,418,138,42),
    (515,348,69,43),(759,348,69,43),(713,201,101,33),(601,621,82,44),(548,625,23,27),(95,8,220,70)])
def test_each_reward_identity_amount_and_confirm_proof_is_required(native,roi):
    img=frame('oct02_r132_claim_current.png');x,y,w,h=roi;img[y:y+h,x:x+w]=0
    assert not in_native_context(native,img,lambda r:r('玩法_3v3_daily_participation_reward_confirm',img).hit)


@pytest.mark.parametrize('file',['oct02_r130_daily_probe.png','shop_d_dialog.png','oct02_manual_3v3_result_stable3.png'])
def test_unrelated_claim_or_result_page_does_not_authorize_reward_confirm(native,file):
    img=frame(file)
    assert not in_native_context(native,img,lambda r:r('玩法_3v3_daily_participation_reward_confirm',img).hit)
