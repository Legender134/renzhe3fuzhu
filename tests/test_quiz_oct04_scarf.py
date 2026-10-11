"""The observed low-confidence '?' still needs the original strict recheck."""
import pytest
from types import SimpleNamespace
from ninja_daily.quiz import make_recognition
from test_quiz import pure_callback_types,Context,value,detail,VENDOR,RECHECK

def scarf_context():
    c=Context()
    c.questions=[value('第10/10问：小黑的衣柜里【没有】什么颜色的围巾',[458,147,714,34],.975084),
                 value('?', [454,209,20,31],.637614)]
    c.options=[value('A.红色',[860,348,95,41]),value('B.白色',[860,428,95,41]),
               value('C.绿色',[860,508,95,41])]
    return c

def test_low_detected_question_mark_is_reproved_once_then_exact_negated_question_matches():
    c=scarf_context();m=make_recognition(VENDOR);image=object()
    result=m.analyze(c,SimpleNamespace(image=image))
    assert list(result.box)==[860,508,95,41] and m.answered_rounds=={10}
    assert [x[0] for x in c.calls]==['离线问答题目OCR',RECHECK,'离线问答选项OCR']
    assert c.calls[1][2]=={RECHECK:{'recognition':{'param':{'roi':[454,209,20,31]}}}}

@pytest.mark.parametrize('defect',['low_recheck','wrong_mark','shifted','missing_negation','low_body','extra_low','low_option'])
def test_detected_mark_does_not_bypass_semantic_fields_or_recheck(defect):
    c=scarf_context()
    if defect=='low_recheck':c.recheck=detail([value('?', [454,209,20,31],.79)])
    elif defect=='wrong_mark':c.recheck=detail([value('5', [454,209,20,31],.99)])
    elif defect=='shifted':c.recheck=detail([value('?', [455,209,20,31],.99)])
    elif defect=='missing_negation':c.questions[0].text=c.questions[0].text.replace('【没有】','')
    elif defect=='low_body':c.questions[0].score=.79
    elif defect=='extra_low':c.questions.append(value('不是',[480,209,30,31],.3))
    else:c.options[0].score=.79
    m=make_recognition(VENDOR)
    with pytest.raises(ValueError):m.analyze(c,SimpleNamespace(image=object()))
    assert not m.answered_rounds
