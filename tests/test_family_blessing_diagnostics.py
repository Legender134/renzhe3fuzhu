"""Registered blessing failure keeps one terminal diagnostic and its reason."""
import json
from pathlib import Path
from types import SimpleNamespace

import pytest
from test_flow_diagnostics import callback_resource


@pytest.mark.parametrize('failure',['unknown_reward','recognizer_error'])
def test_registered_blessing_failure_saves_exactly_one_last_image(monkeypatch,callback_resource,failure):
    from ninja_daily import family_blessing
    from ninja_daily.callbacks import register_callbacks
    from test_family_blessing import make
    s,_,j=make();s.day=None;s.day_provider=None;s.stopped=lambda:False
    original=family_blessing.FamilyBlessingFlow
    monkeypatch.setattr(family_blessing,'FamilyBlessingFlow',
        lambda *args,**kwargs:original(*args,**kwargs,pause=s.pause,now=lambda:s.clock))
    def recognize(name,image):
        if failure=='recognizer_error':raise RuntimeError('native recognition failed')
        return s.recognize(name,image)
    register_callbacks(callback_resource,s,Path(__file__).resolve().parents[1]/'vendor/mr3a',journal=j)
    result=callback_resource.actions['FamilyBlessingFlow'].run(SimpleNamespace(run_recognition=recognize),
        SimpleNamespace(custom_action_param=json.dumps({'task':'family_blessing'})))
    assert not result.success
    last=[e for e in s.gameplay_failure['evidence'] if e.get('kind')=='diagnostic']
    assert len(last)==1 and last[0]['name']=='家族祈福最后画面'
    if failure=='unknown_reward':
        assert '奖励界面' in s.failure and j.images==['panel','unknown']
        assert s.calls==[('panel','family_blessing_button')]
    else:
        assert s.failure=='native recognition failed' and j.images==['panel'] and not s.calls
