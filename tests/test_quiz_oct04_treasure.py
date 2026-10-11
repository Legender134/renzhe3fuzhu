"""Only the observed complete sentence has the missing-final-mark alias."""
import pytest
from ninja_daily.quiz import select_answer,load_bank
from test_shop_flow import ROOT

@pytest.mark.parametrize('question,found',[
    ('【朔雪琼冠】是哪位忍者的专属宝物',True),
    ('【朔雪琼冠】是哪位忍者的专属宝物?',True),
    ('【朔雪琼冠】是哪位忍者的专属宝',False),
    ('【朔雪琼冠】不是哪位忍者的专属宝物',False),
    ('【胡雪琼冠】是哪位忍者的专属宝物',False)])
def test_only_observed_complete_sentence_matches_unique_upstream_answer(question,found):
    options=[('A.雪舞·琳',[828,351,165,35]),('B.超威·阿力',[812,431,194,36]),('C.星闪·小椒',[811,509,198,38])]
    box=select_answer('第3/10问：'+question,options,load_bank(ROOT/'vendor/mr3a'))
    assert box==([828,351,165,35] if found else None)
