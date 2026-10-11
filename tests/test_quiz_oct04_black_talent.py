"""Full observed OCR name variant, no global middle-dot replacement."""
import pytest
from ninja_daily.quiz import select_answer,load_bank
from test_shop_flow import ROOT

@pytest.mark.parametrize('question,accepted',[
    ('以下哪个天赋能力是属于炎魂・小黑的?',True),
    ('以下哪个天赋能力是属于炎魂·小黑的?',True),
    ('以下哪个天赋能力是属于炎魂・小黑的',False),
    ('以下哪个天赋能力不是属于炎魂・小黑的?',False),
    ('以下哪个天赋能力是属于炎魄・小黑的?',False)])
def test_complete_verified_dot_variant_matches_only_unique_upstream_answer(question,accepted):
    options=[('A.踏风',[858,348,106,41]),('B.替身大师',[828,428,165,39]),('C.雷之庇护',[826,508,168,41])]
    assert select_answer('第9/10问:'+question,options,load_bank(ROOT/'vendor/mr3a'))==([828,428,165,39] if accepted else None)

def test_dot_variant_does_not_guess_a_missing_or_duplicate_option():
    q='以下哪个天赋能力是属于炎魂・小黑的?';b=load_bank(ROOT/'vendor/mr3a')
    assert select_answer(q,[('B.替身大',[828,428,165,39])],b) is None
    assert select_answer(q,[('A.替身大师',[858,348,165,41]),('B.替身大师',[828,428,165,39])],b) is None
