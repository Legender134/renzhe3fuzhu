"""Matchmaking must only query nodes the shipped recognition graph defines."""
import json
from pathlib import Path
import pytest
from test_duel_modes import make
from ninja_daily.visual_flow import FlowStopped

ROOT = Path(__file__).resolve().parents[1]


@pytest.mark.parametrize('task', ['narrow', '3v3'])
@pytest.mark.parametrize('destination', ['queue', 'hud', 'intro'])
def test_queue_uses_declared_mode_specific_nodes(task, destination):
    s, flow, params, journal, _ = make(task)
    if task=='3v3':flow._three_v_three_queue_mode=params['mode']
    graph = {}
    for filename in ('扩展玩法.json', '公共周常.json'):
        graph.update(json.loads((ROOT / 'vendor/mr3a/resource/pipeline' / filename).read_text('utf8')))
    original = s.recognize
    queried = []
    def recognize(name, image):
        assert name in graph, 'undefined recognition: ' + name
        queried.append(name)
        return original(name, image)
    flow.recognize = recognize
    s.scene = 'queue'
    s.scenes['queue'] = {task + '_queue'} if task=='narrow' else {'3v3_queue_difficult'}
    s.scenes['destination'] = {'hud'} if destination == 'hud' else {task + '_intro'}
    def pause():
        s.pause()
        if destination != 'queue': s.scene = 'destination'
    flow.pause = pause
    if destination == 'queue':
        with pytest.raises(FlowStopped, match='匹配等待超时'):
            flow.queue(task, 2)
    else:
        flow.queue(task, 2)
    assert queried and not s.calls and not journal.receipts


def test_narrow_queue_waits_through_recorded_text_free_match_transition():
    s, flow, _, journal, _ = make('narrow')
    s.scene='transition';s.scenes['transition']=set()
    s.scenes['destination']={'narrow_intro'}
    def pause():
        s.pause()
        if s.clock>=.8:s.scene='destination'
    flow.pause=pause
    flow.queue('narrow',20)
    assert .8<=s.clock<3 and not s.calls and not journal.receipts


@pytest.mark.parametrize('hazard',['friend_overlay','pause_dialog','unknown_dialog','navigation_revive'])
def test_narrow_queue_transition_hazards_win_over_destination(hazard):
    s, flow, _, journal, _ = make('narrow')
    s.scene='transition';s.scenes['transition']={'narrow_intro',hazard}
    with pytest.raises(FlowStopped,match='弹窗'):
        flow.queue('narrow',20)
    assert not s.calls and not journal.receipts


@pytest.mark.parametrize('scene,limit,expected',[('unknown',20,3),('loading',20,15),('unknown',1,1)])
def test_narrow_queue_transition_stops_with_fixed_bounds(scene,limit,expected):
    s, flow, _, journal, _ = make('narrow')
    s.scene='transition';s.scenes['transition']={'loading'} if scene=='loading' else set()
    with pytest.raises(FlowStopped):flow.queue('narrow',limit)
    assert expected<=s.clock<=expected+.41
    assert not s.calls and not journal.receipts
