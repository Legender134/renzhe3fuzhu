"""Actual full option OCR spelling, never a global 于/干 replacement."""
import pytest
from ninja_daily.quiz import select_answer

QUESTION = '【御灵符】有什么作用？'
ANSWER = '可以用于咒印炼化'
OCR = '可以用干咒印炼化'
BOX = [760, 430, 299, 37]
BANK = [{'问题': QUESTION, '答案': ANSWER}]

@pytest.mark.parametrize('answer', [ANSWER, OCR])
def test_full_observed_pair_accepts_one_exact_bounded_option(answer):
    assert select_answer('第9/10问：'+QUESTION, [('B.'+answer, BOX)], BANK) == BOX

@pytest.mark.parametrize('question', ['御灵符有什么作用？', '【御灵符】没有什么作用？',
                                    '【御灵符】有什么作用', '其他道具有什么作用？'])
def test_other_question_does_not_inherit_ocr_spelling(question):
    assert select_answer(question, [('B.'+OCR, BOX)],
                         [{'问题': question, '答案': ANSWER}]) is None

@pytest.mark.parametrize('answer', ['不可以用干咒印炼化', '可以用干咒印炼化2',
                                 '可以用干咒印', '可以用干咒印练化'])
def test_changed_complete_option_is_rejected(answer):
    assert select_answer(QUESTION, [('B.'+answer, BOX)], BANK) is None

def test_ambiguity_and_invalid_box_remain_rejected():
    assert select_answer(QUESTION, [('B.'+OCR, BOX), ('C.'+ANSWER, [760,510,299,37])], BANK) is None
    assert select_answer(QUESTION, [('B.'+OCR, BOX)], BANK+[{'问题': QUESTION, '答案': '可以提升忍者命格'}]) is None
    assert select_answer(QUESTION, [('B.'+OCR, [20,20,299,37])], BANK) is None
