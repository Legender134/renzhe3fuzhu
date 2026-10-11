"""Keep complete HOME identity while clicking inside the observed duel card."""
import json
from test_quiz_return_home import SOURCE, graphs


def test_home_duel_selects_the_interior_point_after_both_original_proofs(monkeypatch):
    graph, _ = graphs(monkeypatch)
    target = graph['玩法_home_duel']
    assert target['recognition'] == {'type': 'And', 'param': {
        'all_of': ['玩法_home', '玩法_home_duel_box'], 'box_index': 1}}
    assert graph['玩法_home']['recognition']['param']['all_of'] == ['日常试炼_home_gathering', '玩法_duel_icon']
    assert graph['玩法_home_duel_box']['recognition'] == {
        'type': 'DirectHit', 'param': {'roi': [1124, 624, 2, 2]}}
    assert target['action'] == {'type': 'DoNothing'}
    assert target['next'] == target['on_error'] == []


def test_home_identity_and_duel_template_keep_their_full_original_requirements(monkeypatch):
    graph, _ = graphs(monkeypatch)
    assert graph['玩法_home']['recognition'] == {'type': 'And', 'param': {
        'all_of': ['日常试炼_home_gathering', '玩法_duel_icon'], 'box_index': 0}}
    upstream = json.loads((SOURCE / 'assets/resource/pipeline/竞技场.json').read_text('utf8'))
    assert graph['玩法_duel_icon']['recognition'] == upstream['点击决斗场_jjc']['recognition']
