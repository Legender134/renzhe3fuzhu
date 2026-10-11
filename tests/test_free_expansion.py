"""Offline free expansion: fail closed on ambiguous screens and answers."""
import importlib
import json
import os
from pathlib import Path
from types import SimpleNamespace

import pytest

from ninja_daily.catalog import load_catalog
from ninja_daily.evidence import classify
from ninja_daily.policy import prepare_task, guard_overrides, DENIED

ROOT = Path(__file__).resolve().parents[1]
VENDOR = ROOT / 'vendor/mr3a'


def quiz_module():
    from ninja_daily import quiz
    return quiz


def test_quiz_has_a_local_matcher():
    import ninja_daily
    assert importlib.util.find_spec('ninja_daily.quiz') is not None


def test_numeric_answers_and_question_headers_match_exactly():
    quiz = quiz_module()
    bank = [{'问题':'每日最多送15个饭团？', '答案':'15个'}]
    options = [('A. 5个', [650,350,80,30]), ('Ｂ．１５个', [650,420,80,30])]
    assert quiz.select_answer('第１/１０问：每日最多送１５个饭团？', options, bank) == [650,420,80,30]


@pytest.mark.parametrize('question,bank,options', [
    ('未知的问题', [{'问题':'已有的问题', '答案':'琳'}], [('琳',[650,350,80,30])]),
    ('每日最多送5个饭团', [{'问题':'每日最多送15个饭团', '答案':'琳'}], [('琳',[650,350,80,30])]),
    ('以下属于武器的是', [{'问题':'以下不属于武器的是', '答案':'琳'}], [('琳',[650,350,80,30])]),
    ('谁的武器是风属性', [{'问题':'谁的武器是火属性', '答案':'琳'}, {'问题':'谁的武器是水属性','答案':'小黑'}], [('琳',[650,350,80,30])]),
    ('谁', [{'问题':'谁', '答案':'琳'}, {'问题':'谁', '答案':'小黑'}], [('琳',[650,350,80,30])]),
    ('谁', [{'问题':'谁', '答案':'琳'}], [('A.琳',[650,350,80,30]),('B.琳',[650,420,80,30])]),
    ('数量', [{'问题':'数量', '答案':'15'}], [('5',[650,350,80,30]),('150',[650,420,80,30])]),
    ('谁', [{'问题':'谁', '答案':'琳'}], [('琳',[0,0,80,30])]),
])
def test_unknown_ambiguous_conflicting_or_outside_answer_returns_no_target(question, bank, options):
    assert quiz_module().select_answer(question, options, bank) is None


SEMANTIC_PAIRS = [('23','(2,3)'), ('23','2,3'), ('琳','《琳》'), ('琳','"琳"'),
                  ('琳','[琳]'), ('23','2 3'), ('x2','x²'), ('A','a')]


@pytest.mark.parametrize('stored,visible', SEMANTIC_PAIRS)
def test_question_semantic_delimiters_cannot_match_another_question(stored,visible):
    bank=[{'问题':f'{stored}代表什么？','答案':'琳'}]
    assert quiz_module().select_answer(f'{visible}代表什么？',[('琳',[650,350,80,30])],bank) is None


@pytest.mark.parametrize('stored,visible', SEMANTIC_PAIRS)
def test_answer_semantic_delimiters_cannot_select_wrong_visible_form(stored,visible):
    quiz=quiz_module(); bank=[{'问题':'选哪项？','答案':stored}]
    wrong=(visible,[650,350,80,30]); correct=(stored,[650,420,80,30])
    assert quiz.select_answer('选哪项？',[wrong],bank) is None
    assert quiz.select_answer('选哪项？',[wrong,correct],bank) == [650,420,80,30]


def test_fullwidth_delimiters_match_without_erasing_grouping_or_separators():
    bank=[{'问题':'坐标(2,3)代表什么？','答案':'(2,3)'}]
    assert quiz_module().select_answer('第１/１０问：坐标（２，３）代表什么？',
        [('Ａ．（２，３）',[650,350,80,30])],bank) == [650,350,80,30]


def test_full_pinned_question_bank_is_read_only_and_has_409_rows():
    quiz = quiz_module()
    bank = quiz.load_bank(VENDOR)
    assert len(bank) == 409
    assert bank[0] == {'问题':'武器升二星需要消耗多少把一星武器？', '答案':'3把'}
    assert quiz.select_answer('第1/10问：'+bank[0]['问题'], [('A.3把',[650,350,80,30])], bank) == [650,350,80,30]


def test_production_q6_uses_verified_dotted_answer_without_changing_raw_bank():
    import hashlib
    quiz=quiz_module(); path=VENDOR/'resource/data/老板娘问答.json'
    raw=path.read_bytes()
    question='恶达摩可以和下列哪个宝物组成套装?'
    options=[('A.善·达摩',[827,350,166,36]),('B.姬·达摩',[827,420,166,36]),('C.鬼·达摩',[827,490,166,36])]
    assert quiz.select_answer('第6/10问:'+question,options,quiz.load_bank(VENDOR)) == [827,350,166,36]
    # Loading an in-memory correction cannot rewrite the pinned source or turn
    # its genuinely conflicting raw rows into a general match override.
    assert quiz.select_answer(question,options,json.loads(raw)) is None
    assert path.read_bytes() == raw
    assert hashlib.sha256(raw).hexdigest() == '59126a459d445a8cb0b8598323ccffc7210479e9274d2a53aba9f4ccaf64b3fa'


def test_q6_correction_does_not_resolve_unreviewed_conflicting_answers(tmp_path):
    quiz=quiz_module(); question='恶达摩可以和下列哪个宝物组成套装?'
    path=tmp_path/'resource/data/老板娘问答.json'; path.parent.mkdir(parents=True)
    path.write_text(json.dumps([{'问题':question,'答案':'善·达摩'}, {'问题':question,'答案':'姬·达摩'}]),encoding='utf-8')
    assert quiz.select_answer(question,[('善·达摩',[827,350,166,36])],quiz.load_bank(tmp_path)) is None


def test_q7_observed_full_question_ocr_alias_matches_canonical_production_answer():
    quiz=quiz_module(); bank=quiz.load_bank(VENDOR)
    assert quiz.select_answer('第7/10问:以下哪个忍术是属干神乐·琳的?',
        [('A.火龙炎弹',[827,350,166,36]),('B.魔风鬼轮',[827,420,166,36]),('C.冰天雪葬',[827,490,166,36])],bank) == [827,490,166,36]


@pytest.mark.parametrize('question', ['以下哪个忍术不是属干神乐·琳的?', '以下哪个忍术是属干神乐琳的?',
                                     '以下哪个忍术是属干神乐·琳的', '以下哪个忍术是属干神乐·苍牙的?'])
def test_q7_alias_does_not_generalize_to_near_unknown_questions(question):
    quiz=quiz_module()
    assert quiz.select_answer(question,[('冰天雪葬',[827,490,166,36])],quiz.load_bank(VENDOR)) is None


def test_q7_alias_cannot_hide_a_conflicting_exact_bank_row():
    quiz=quiz_module(); observed='以下哪个忍术是属干神乐·琳的?'
    bank=[{'问题':observed,'答案':'火龙炎弹'}, {'问题':'以下哪个忍术是属于神乐·琳的?','答案':'冰天雪葬'}]
    assert quiz.select_answer(observed,[('冰天雪葬',[827,490,166,36])],bank) is None


def test_launch_and_quiz_stay_free_with_arena_behind_budget_gate():
    items = {x['id']:x for x in load_catalog(VENDOR)}
    assert items['launch']['supported']
    assert items['quiz']['entry'] == '老板娘问答entry'
    assert items['quiz']['name'] == '老板娘问答'
    assert prepare_task(VENDOR, 'quiz', {}, {})['state'] == 'ready'
    for name in ('launch','quiz'):
        assert not items[name]['emulator_verified'] and not items[name]['phone_verified']
    assert items['arena']['supported'] and items['arena']['experimental']
    assert prepare_task(VENDOR,'arena',{}, {})['state']=='skipped'
    assert all(guard_overrides({n:{'enabled':True}})[n]['enabled'] is False for n in DENIED)


def test_launch_home_and_quiz_terminal_are_distinct_from_reward_receipt():
    node = lambda name,success=True: {'name':name,'success':success}
    home = classify('launch',[node('启动游戏到了主页面')],True,False)
    assert home['state'] == 'completed' and '签到奖励' in home['reason'] and '未确认' in home['reason']
    terminal = classify('quiz',[node('离线问答全部答完'),node('离线问答退出完成')],True,False)
    assert terminal['state'] == 'completed' and '未确认' in terminal['reason']
    assert classify('quiz',[node('离线问答退出完成')],True,False)['state'] == 'checked_unverified'
    receipt = classify('quiz',[node('离线问答领取奖励'),node('离线问答奖励确认')],True,False)
    assert receipt['state'] == 'completed' and '奖励确认' in receipt['reason']
    assert classify('quiz',[node('离线问答全部答完',False)],True,False)['state'] == 'failed'


def graph():
    result = {}
    for path in (ROOT/'app/src/main/assets/mr3a/resource/pipeline').glob('*.json'):
        result.update(json.loads(path.read_text('utf-8')))
    return result


def test_curated_new_graphs_are_closed_and_cannot_reach_running_or_terms():
    nodes = graph()
    for entry in ('启动游戏entry','老板娘问答entry'):
        assert entry in nodes
        pending=[entry]; seen=set()
        while pending:
            name=pending.pop()
            if name in seen: continue
            seen.add(name); node=nodes[name]
            assert node.get('on_error') == [], name
            action=node.get('action',{})
            assert action.get('type') not in ('StartApp','StopApp','InputText','Key'), name
            assert not any(s in name for s in ('跑酷','切换','同意','复活','勾玉','开始游戏'))
            if action.get('type') in ('Click','Swipe'):
                reco=node.get('recognition',{})
                assert reco.get('type') in ('And','TemplateMatch','Custom') or (
                    name=='离线问答入口' and reco['param']['expected']==['^老板娘问答$']),name
            for edge in node.get('next',[]):
                target=edge.replace('[JumpBack]','')
                assert target in nodes
                pending.append(target)


class Session:
    def __init__(self): self.failure=''; self.blocked=False
    def ready(self):
        if self.blocked: raise RuntimeError('已停止')


class Resource:
    def __init__(self): self.recognitions={}
    def register_custom_recognition(self,name,instance): self.recognitions[name]=instance; return True
    def register_custom_action(self,name,instance): return True


def ocr(text,box):
    from maa.define import OCRResult,Rect
    return OCRResult(text=text,box=Rect(*box),score=.99)


@pytest.mark.skipif(not os.environ.get('MAA_NATIVE_DIR'),reason='Native Maa directory required')
def test_registered_quiz_callback_uses_same_frame_and_stops_unknown_question(monkeypatch):
    monkeypatch.setenv('MAAFW_BINARY_PATH',os.environ['MAA_NATIVE_DIR'])
    from ninja_daily.callbacks import register_callbacks
    resource=Resource(); session=Session()
    retained=register_callbacks(resource,session,VENDOR)
    answer=resource.recognitions['OfflineQuizAnswer']
    frame=object(); images=[]
    class Context:
        question='第1/10问：武器升二星需要消耗多少把一星武器？'
        def run_recognition(self,name,image):
            images.append(image)
            values=[ocr(self.question,[410,100,700,100])] if name=='离线问答题目OCR' else [ocr('3把',[650,350,80,30])]
            return SimpleNamespace(hit=True,filtered_results=values)
    context=Context(); argv=SimpleNamespace(image=frame)
    assert list(answer.analyze(context,argv).box) == [650,350,80,30]
    assert images == [frame,frame]
    # A still-visible answered round must not be clicked a second time.
    assert answer.analyze(context,argv) is None and not session.failure
    count=len(images)
    session.blocked=True
    assert answer.analyze(context,argv) is None and session.failure == '已停止'
    assert len(images) == count
    session.blocked=False; session.failure=''; context.question='第2/10问：未收录问题'
    assert answer.analyze(context,argv) is None and '匹配' in session.failure
    assert retained


@pytest.mark.skipif(not os.environ.get('MAA_NATIVE_DIR'),reason='Native Maa directory required')
def test_callback_rejects_partial_low_confidence_question(monkeypatch):
    monkeypatch.setenv('MAAFW_BINARY_PATH',os.environ['MAA_NATIVE_DIR'])
    from ninja_daily.callbacks import register_callbacks
    resource=Resource(); session=Session(); register_callbacks(resource,session,VENDOR)
    class Context:
        def run_recognition(self,name,image):
            if name=='离线问答题目OCR':
                low=ocr('不是',[500,200,100,30]); low.score=.2
                values=[ocr('第1/10问：武器升二星需要消耗多少把一星武器？',[410,100,700,70]),low]
            else: values=[ocr('3把',[650,350,80,30])]
            return SimpleNamespace(hit=True,filtered_results=values)
    assert resource.recognitions['OfflineQuizAnswer'].analyze(Context(),SimpleNamespace(image=object())) is None
    assert '置信' in session.failure


@pytest.mark.skipif(not os.environ.get('MAA_NATIVE_DIR'),reason='Native Maa directory required')
def test_native_new_compound_recognizers_do_not_match_blank(tmp_path,monkeypatch):
    monkeypatch.setenv('MAAFW_BINARY_PATH',os.environ['MAA_NATIVE_DIR'])
    import numpy as np
    from ninja_daily.runtime import load_native,bounded
    from ninja_daily.callbacks import register_callbacks
    from maa.resource import Resource as NativeResource
    from maa.pipeline import JAnd
    from maa.tasker import Tasker
    load_native(os.environ['MAA_NATIVE_DIR'],tmp_path/'logs')
    resource=NativeResource(); retained=register_callbacks(resource,Session(),VENDOR)
    bounded(resource.post_bundle(ROOT/'app/src/main/assets/mr3a/resource'),60)
    from ninja_daily.bridge_controller import make_controller
    session=Session(); session.bridge=SimpleNamespace(isReady=lambda:True)
    controller=make_controller(session)
    tasker=Tasker(); assert tasker.bind(resource,controller)
    for name in ('离线启动签到领取','离线问答准备好了','离线问答全部答完','离线问答奖励确认'):
        node=resource.get_node_data(name)
        job=bounded(tasker.post_recognition('And',JAnd(**node['recognition']['param']),np.zeros((720,1280,3),np.uint8)),10,require_success=False)
        assert not any(n.recognition.hit for n in job.get().nodes),name
    assert retained


def test_pending_quiz_receipt_precedes_terminal_without_fabricating_a_claim():
    nodes=graph()
    choices=nodes['离线问答页面']['next']
    assert choices.index('离线问答奖励确认') < choices.index('离线问答全部答完')
    assert nodes['离线问答奖励确认']['next'] == ['离线问答页面']
    params=nodes['离线问答奖励确认']['recognition']['param']
    assert params['all_of'] == ['离线问答页面','离线问答奖励标题','离线问答确定字样',
                               '离线问答日奖忍币','玩法_quiz_weekly_reward_amount']
    assert params['box_index'] == 2
    resumed=[{'name':name,'success':True} for name in
             ('离线问答奖励确认','离线问答全部答完','离线问答退出完成')]
    result=classify('quiz',resumed,True,False)
    assert result['state']=='completed' and '未确认本次奖励' in result['reason']


@pytest.mark.skipif(not os.environ.get('MAA_NATIVE_DIR') or not os.environ.get('QUIZ_RECEIPT_FRAME'),
                    reason='Native Maa and private recorded quiz receipt frame required')
@pytest.mark.parametrize('missing', [None,'title','quiz_page'])
def test_native_recorded_quiz_receipt_requires_title_and_quiz_background(tmp_path,monkeypatch,missing):
    monkeypatch.setenv('MAAFW_BINARY_PATH',os.environ['MAA_NATIVE_DIR'])
    import cv2
    import numpy as np
    from ninja_daily.runtime import load_native,bounded
    from ninja_daily.callbacks import register_callbacks
    from ninja_daily.bridge_controller import make_controller
    from maa.resource import Resource as NativeResource
    from maa.tasker import Tasker
    from maa.pipeline import JAnd
    load_native(os.environ['MAA_NATIVE_DIR'],tmp_path/'logs')
    resource=NativeResource(); retained=register_callbacks(resource,Session(),VENDOR)
    bounded(resource.post_bundle(ROOT/'app/src/main/assets/mr3a/resource'),60)
    session=Session(); session.bridge=SimpleNamespace(isReady=lambda:True)
    controller=make_controller(session); tasker=Tasker(); assert tasker.bind(resource,controller)
    image=cv2.imdecode(np.frombuffer(Path(os.environ['QUIZ_RECEIPT_FRAME']).read_bytes(),dtype=np.uint8),1)
    image=cv2.resize(image,(1280,720))
    if missing=='title': image[65:215,350:930]=0
    if missing=='quiz_page': image[0:105,37:451]=0
    node=resource.get_node_data('离线问答奖励确认')
    result=bounded(tasker.post_recognition('And',JAnd(**node['recognition']['param']),image),10,require_success=False).get()
    hits=[n.recognition for n in result.nodes if n.recognition.hit]
    assert bool(hits) == (missing is None)
    if hits:
        x,y,w,h=list(hits[0].box)
        assert 590<=x<=680 and 600<=y<=670 and w>0 and h>0
    assert retained
