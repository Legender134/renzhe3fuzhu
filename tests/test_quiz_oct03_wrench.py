"""Observed exact wrench answer variant; no general bracket deletion."""
import pytest
from ninja_daily.quiz import select_answer

QUESTION = '武器【扳手】的用处是？'
CANONICAL = '提供武器技能经验'
VISIBLE = '提供【武器技能经验】'
BOX = [728, 351, 360, 38]
BANK = [{'问题': QUESTION, '答案': CANONICAL}]

@pytest.mark.parametrize('answer', [CANONICAL, VISIBLE])
def test_observed_variant_requires_exact_full_question_and_bank_answer(answer):
    assert select_answer('第5/10问:'+QUESTION, [('A.'+answer, BOX)], BANK) == BOX

@pytest.mark.parametrize('question', ['武器扳手的用处是？', '武器【扳手】的用处不是？',
                                    '武器【扳手】的用处是', '其他武器的用处是？'])
def test_other_complete_question_does_not_inherit_bracket_variant(question):
    bank = [{'问题': question, '答案': CANONICAL}]
    assert select_answer(question, [('A.'+VISIBLE, BOX)], bank) is None

@pytest.mark.parametrize('answer', ['提供【武器等级经验】', '不提供【武器技能经验】',
                                 '提供(武器技能经验)', '提供【武器技能经验',
                                 '提供【武器技能经验】2'])
def test_altered_option_is_not_an_observed_variant(answer):
    assert select_answer(QUESTION, [('A.'+answer, BOX)], BANK) is None

def test_two_supported_options_or_conflicting_bank_answers_are_ambiguous():
    options = [('A.'+VISIBLE, BOX), ('B.'+CANONICAL, [728, 431, 360, 38])]
    assert select_answer(QUESTION, options, BANK) is None
    conflict = BANK+[{'问题': QUESTION, '答案': '修理机械蜂'}]
    assert select_answer(QUESTION, [('A.'+VISIBLE, BOX)], conflict) is None

def test_exact_variant_still_requires_authorized_option_box():
    assert select_answer(QUESTION, [('A.'+VISIBLE, [20, 20, 360, 38])], BANK) is None
