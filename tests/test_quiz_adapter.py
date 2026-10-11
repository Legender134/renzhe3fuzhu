"""Registered quiz wrapper permits only the recorded glyph ROI recheck."""
from copy import deepcopy
import sys
from types import SimpleNamespace

import pytest

from test_quiz import Context, RECHECK, TARGET, VENDOR, pure_callback_types


@pytest.fixture
def registered_quiz(monkeypatch, pure_callback_types):
    import ninja_daily
    from ninja_daily.callbacks import register_callbacks
    class Action:
        RunResult = SimpleNamespace
    class Count:
        @staticmethod
        def reset_count(): pass
    registry = SimpleNamespace(recognitions={'Count': Count}, actions={'ResetCount': Action})
    monkeypatch.setitem(sys.modules, 'maa.custom_action', SimpleNamespace(CustomAction=Action))
    monkeypatch.setitem(sys.modules, 'mr3a_registry', SimpleNamespace(Registry=registry))
    upstream = SimpleNamespace(Count=Count)
    monkeypatch.setitem(sys.modules, 'ninja_daily.upstream_callbacks', upstream)
    monkeypatch.setattr(ninja_daily, 'upstream_callbacks', upstream, raising=False)
    class Session:
        def __init__(self): self.failure=''; self.cancel=False; self.ready_calls=0
        def ready(self):
            self.ready_calls+=1
            if self.cancel or self.failure: raise RuntimeError('stopped')
    class Resource:
        def __init__(self): self.recognitions={}
        def register_custom_action(self, *args): return True
        def register_custom_recognition(self, name, instance):
            self.recognitions[name]=instance; return True
    resource=Resource();session=Session()
    register_callbacks(resource, session, VENDOR)
    return resource.recognitions['OfflineQuizAnswer'],session


def test_registered_wrapper_rechecks_dynamic_glyph_roi_and_returns_exact_answer(registered_quiz):
    callback,session=registered_quiz;context=Context();image=object()
    # Shift the observed complete glyph so the fixed generator ROI alone
    # cannot explain success; the actual adapter must forward this override.
    roi=[477,211,22,33]
    context.questions[1].box=roi
    context.recheck.all_results[0].box=roi
    result=callback.analyze(context,SimpleNamespace(image=image))
    assert result is not None and list(result.box)==TARGET
    assert callback.wrapped.answered_rounds=={5} and not session.failure
    assert [c[0] for c in context.calls]==['离线问答题目OCR',RECHECK,'离线问答选项OCR']
    assert all(c[1] is image for c in context.calls)
    assert context.calls[1][2]=={RECHECK:{'recognition':{'param':{'roi':roi}}}}
    assert session.ready_calls==5


def invoke_override(callback, context, image, entry, override):
    def analyze(guarded, argv):
        return guarded.run_recognition(entry, argv.image, override)
    callback.wrapped.analyze=analyze
    return callback.analyze(context,SimpleNamespace(image=image))


@pytest.mark.parametrize('entry,override',[
    ('离线问答题目OCR', {'离线问答题目OCR':{'recognition':{'param':{'roi':[477,211,22,33]}}}}),
    (RECHECK, {}),
    (RECHECK, {'other':{}}),
    (RECHECK, {RECHECK:{'recognition':{'param':{'roi':[477,211,22,33]}},'action':{'type':'Click'}}}),
    (RECHECK, {RECHECK:{'recognition':{'type':'DirectHit','param':{'roi':[477,211,22,33]}}}}),
    (RECHECK, {RECHECK:{'recognition':{'param':{'roi':[477,211,22,33],'expected':['.*']}}}}),
    (RECHECK, {RECHECK:{'recognition':{'param':{'roi':[477,211,22,33],'threshold':0}}}}),
    (RECHECK, {RECHECK:{'recognition':{'param':{'roi':[477,211,22,33],'only_rec':False}}}}),
    (RECHECK, {RECHECK:{'recognition':{'param':{'roi':[477,211,22,33]}}},'other':{}}),
    (RECHECK, {RECHECK:{'recognition':{'param':None}}}),
    (RECHECK, {RECHECK:None}),
    (RECHECK, []),
    (RECHECK, False),
])
def test_registered_wrapper_rejects_every_non_roi_override_without_underlying_call(registered_quiz,entry,override):
    callback,session=registered_quiz;context=Context();before=deepcopy(override)
    result=invoke_override(callback,context,object(),entry,override)
    assert result is None and session.failure
    assert context.calls==[] and override==before


@pytest.mark.parametrize('roi',[
    [399,211,22,33], [477,79,22,33], [1230,211,22,33], [477,290,22,33],
    [477,211,0,33], [477,211,22,0], [477,211,-1,33], [477,211,41,33],
    [477,211,22,51], [477.0,211,22,33], [477,211,True,33],
    [477,211,22], [477,211,22,33,1], None, '477,211,22,33'])
def test_registered_wrapper_rejects_incomplete_outside_or_oversize_tail_before_native(registered_quiz,roi):
    callback,session=registered_quiz;context=Context()
    result=invoke_override(callback,context,object(),RECHECK,{RECHECK:{'recognition':{'param':{'roi':roi}}}})
    assert result is None and session.failure and not context.calls


def test_original_two_argument_recognition_keeps_its_signature_and_readiness(registered_quiz):
    callback,session=registered_quiz;image=object();calls=[];expected=object()
    def recognize(entry, value):
        calls.append((entry,value));return expected
    callback.wrapped.analyze=lambda context,argv:context.run_recognition('离线问答题目OCR',argv.image)
    assert callback.analyze(SimpleNamespace(run_recognition=recognize),SimpleNamespace(image=image)) is expected
    assert calls==[('离线问答题目OCR',image)] and session.ready_calls==3


def test_cancel_at_recheck_adapter_ready_does_not_forward_override(registered_quiz):
    callback,session=registered_quiz;context=Context();original=session.ready
    def ready():
        if session.ready_calls==1:session.cancel=True
        original()
    session.ready=ready
    result=invoke_override(callback,context,object(),RECHECK,{RECHECK:{'recognition':{'param':{'roi':[477,211,22,33]}}}})
    assert result is None and session.failure=='stopped' and not context.calls
