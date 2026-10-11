"""Recorded split-question recovery preserves exact words and confidence."""
import hashlib
import json
from dataclasses import dataclass
from pathlib import Path
from types import ModuleType, SimpleNamespace

import pytest

from ninja_daily.quiz import load_bank, make_recognition, select_answer


@dataclass
class OCRResult:
    text: str
    box: list
    score: float


def Rect(*args):
    return list(args)


@pytest.fixture(autouse=True)
def pure_callback_types(monkeypatch):
    # Protocol tests do not initialize Maa or contend with device/native runs.
    import sys
    class CustomRecognition:
        AnalyzeResult = SimpleNamespace
    package = ModuleType('maa')
    package.__path__ = []
    definitions = ModuleType('maa.define')
    definitions.OCRResult = OCRResult
    custom = ModuleType('maa.custom_recognition')
    custom.CustomRecognition = CustomRecognition
    monkeypatch.setitem(sys.modules, 'maa', package)
    monkeypatch.setitem(sys.modules, 'maa.define', definitions)
    monkeypatch.setitem(sys.modules, 'maa.custom_recognition', custom)

ROOT = Path(__file__).resolve().parents[1]
VENDOR = ROOT / 'vendor/mr3a'
VISIBLE = '在3V3组队中,匹配到新手应该怎么做?'
LEGACY = VISIBLE + '~'
MAIN = '第5/10问:在3V3组队中，匹配到新手应该怎么做'
RECHECK = '离线问答孤立问号OCR'
TARGET = [828, 509, 165, 39]
ONE_V_ONE = '关于1V1切磋,哪一种说法是【正确】的?'
ONE_V_ONE_MAIN = '第9/10问:关于1V1切磋，哪一种说法是【正确】的'
ONE_V_ONE_TARGET = [829, 509, 254, 39]


def value(text, box, score=.99):
    return OCRResult(text=text, box=Rect(*box), score=score)


def detail(values, hit=True):
    return SimpleNamespace(hit=hit, all_results=values, filtered_results=values)


class Context:
    def __init__(self):
        self.questions = [value(MAIN, [457, 145, 698, 37], .979024),
                          value('~', [454, 209, 20, 31], .32969)]
        self.options = [value('A.嘲讽新人', [828, 351, 165, 36]),
                        value('B.立刻退出', [829, 430, 161, 36]),
                        value('C.保持耐心', TARGET)]
        self.recheck = detail([value('?', [454, 209, 20, 31], .990858)])
        self.question_hit = True
        self.calls = []
    def run_recognition(self, name, image, override=None):
        self.calls.append((name, image, override))
        if name == '离线问答题目OCR': return detail(self.questions, self.question_hit)
        if name == '离线问答选项OCR': return detail(self.options)
        assert name == RECHECK
        return self.recheck


class OneVOneContext(Context):
    def __init__(self):
        super().__init__()
        self.questions = [value(ONE_V_ONE_MAIN, [456, 144, 718, 40], .965931),
                          value('~', [454, 209, 20, 31], .331925)]
        self.options = [value('A.获胜可以获得奖励', [828, 351, 302, 36]),
                        value('B.指定时间才会开启', [829, 430, 302, 36]),
                        value('C.任何时间都会开启', ONE_V_ONE_TARGET)]


def test_recorded_question5_rechecks_same_complete_low_box_once_without_a_click():
    context = Context()
    image = object()
    answer = make_recognition(VENDOR)
    result = answer.analyze(context, SimpleNamespace(image=image))
    assert list(result.box) == TARGET and answer.answered_rounds == {5}
    assert [c[0] for c in context.calls] == ['离线问答题目OCR', RECHECK, '离线问答选项OCR']
    assert all(c[1] is image for c in context.calls)
    assert context.calls[1][2][RECHECK]['recognition']['param']['roi'] == [454, 209, 20, 31]


def test_recorded_question9_1v1_rechecks_only_wrapped_question_mark_and_matches_exact_c():
    context = OneVOneContext()
    image = object()
    answer = make_recognition(VENDOR)
    result = answer.analyze(context, SimpleNamespace(image=image))
    assert list(result.box) == ONE_V_ONE_TARGET and answer.answered_rounds == {9}
    assert [c[0] for c in context.calls] == ['离线问答题目OCR', RECHECK, '离线问答选项OCR']
    assert context.calls[1][2] == {RECHECK:{'recognition':{'param':{'roi':[454,209,20,31]}}}}


@pytest.mark.parametrize('text,score,hit,count', [('?', .799, True, 1), ('~', .99, True, 1),
    ('不是', .99, True, 1), ('5', .99, True, 1), ('', .99, True, 1),
    ('?', .99, False, 1), ('?', .99, True, 2)])
def test_failed_or_ambiguous_recheck_is_not_retried_or_marked_answered(text, score, hit, count):
    context = Context()
    context.recheck = detail([value(text, [454, 209, 20, 31], score)] * count, hit)
    answer = make_recognition(VENDOR)
    with pytest.raises(ValueError):
        answer.analyze(context, SimpleNamespace(image=object()))
    assert sum(c[0] == RECHECK for c in context.calls) == 1
    assert not any(c[0] == '离线问答选项OCR' for c in context.calls)
    assert not answer.answered_rounds


@pytest.mark.parametrize('defect', ['digit', 'negation', 'two_low', 'body_low',
    'outside_question', 'missing_header', 'high_tilde'])
def test_recheck_is_not_a_general_low_confidence_or_punctuation_bypass(defect):
    context = Context()
    if defect == 'digit': context.questions[1].text = '5'
    elif defect == 'negation': context.questions[1].text = '不是'
    elif defect == 'two_low': context.questions.append(value('~', [500, 210, 20, 31], .3))
    elif defect == 'body_low': context.questions[0].score = .7
    elif defect == 'outside_question': context.questions[1].box = Rect(600, 310, 20, 31)
    elif defect == 'missing_header': context.questions[0].text = MAIN.split(':', 1)[1]
    else: context.questions[1].score = .99
    answer = make_recognition(VENDOR)
    with pytest.raises(ValueError):
        answer.analyze(context, SimpleNamespace(image=object()))
    assert not any(c[0] == RECHECK for c in context.calls)
    assert not answer.answered_rounds


@pytest.mark.parametrize('question', [MAIN.replace('新手', '高手'), MAIN.replace('3V3', '3V2'),
    ONE_V_ONE_MAIN.replace('1V1', '1V2'), ONE_V_ONE_MAIN.replace('正确', '不正确'),
    ONE_V_ONE_MAIN.replace('【正确】', '正确')])
def test_unknown_split_question_may_recheck_punctuation_but_never_selects_an_answer(question):
    context = Context(); context.questions[0].text = question
    answer = make_recognition(VENDOR)
    with pytest.raises(ValueError, match='唯一精确匹配'):
        answer.analyze(context, SimpleNamespace(image=object()))
    assert [c[0] for c in context.calls] == ['离线问答题目OCR', RECHECK, '离线问答选项OCR']
    assert not answer.answered_rounds


def test_recovered_question_still_rejects_low_confidence_options():
    context = Context()
    context.options[0].score = .2
    answer = make_recognition(VENDOR)
    with pytest.raises(ValueError, match='置信'):
        answer.analyze(context, SimpleNamespace(image=object()))
    assert not answer.answered_rounds


@pytest.mark.parametrize('box', [[399,209,20,31], [454,79,20,31], [1230,209,20,31],
    [454,290,20,31], [454,209,0,31], [454,209,20,0], [454,209,41,31], [454,209,20,51], None])
def test_split_question_recheck_never_crops_outside_the_complete_glyph_and_question(box):
    context = Context()
    context.questions[1].box = box
    answer = make_recognition(VENDOR)
    with pytest.raises(ValueError):
        answer.analyze(context, SimpleNamespace(image=object()))
    assert not any(c[0] == RECHECK for c in context.calls)
    assert not answer.answered_rounds


@pytest.mark.parametrize('defect', ['wrong_page', 'extra_text_without_box', 'shifted_recheck'])
def test_missing_question_proof_or_dropped_text_cannot_be_hidden_by_recheck(defect):
    context = Context()
    if defect == 'wrong_page': context.question_hit = False
    elif defect == 'extra_text_without_box':
        context.questions.append(OCRResult(text='不是', box=None, score=.2))
    else: context.recheck.all_results[0].box = [600, 310, 20, 31]
    answer = make_recognition(VENDOR)
    with pytest.raises(ValueError):
        answer.analyze(context, SimpleNamespace(image=object()))
    assert not answer.answered_rounds


def test_only_the_exact_verified_question_alias_uses_existing_pinned_answer():
    path = VENDOR / 'resource/data/老板娘问答.json'
    raw = path.read_bytes()
    bank = load_bank(VENDOR)
    assert {'问题': LEGACY, '答案': '保持耐心'} in bank
    assert select_answer('第5/10问:' + VISIBLE, [('C.保持耐心', TARGET)], bank) == TARGET
    assert path.read_bytes() == raw and len(bank) == 409
    assert hashlib.sha256(raw).hexdigest() == '59126a459d445a8cb0b8598323ccffc7210479e9274d2a53aba9f4ccaf64b3fa'
    assert select_answer(VISIBLE, [('C.保持耐心', TARGET)],
                         [*bank, {'问题': VISIBLE, '答案': '立刻退出'}]) is None


@pytest.mark.parametrize('question', [VISIBLE.replace('3V3', '3V2'),
    VISIBLE.replace('应该', '不应该'), VISIBLE.replace('新手', '高手'),
    VISIBLE[:-1], VISIBLE[:-1] + '~', VISIBLE.replace(',', ''), VISIBLE.replace('V', 'v')])
def test_question_alias_never_deletes_digits_negation_or_other_punctuation(question):
    assert select_answer(question, [('C.保持耐心', TARGET)], load_bank(VENDOR)) is None


def test_only_rec_question_mark_graph_keeps_the_original_confidence_gate():
    import sys
    sys.path.insert(0, str(ROOT / 'scripts'))
    from prepare_vendor import free_graphs
    source = ROOT / '.local/research/MR3A-e0c17b978aa350da823721f7cbdc8b0b65620d46'
    node = free_graphs(source)['老板娘问答'][RECHECK]
    assert node['recognition'] == {'type': 'OCR', 'param': {
        'roi': [454, 209, 20, 31], 'only_rec': True, 'expected': [r'^\?$'], 'threshold': .8}}
    assert not node.get('next') and not node.get('on_error')
    assert node.get('action', {}).get('type', 'DoNothing') == 'DoNothing'
