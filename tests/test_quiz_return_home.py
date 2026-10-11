from pathlib import Path


ROOT = Path(__file__).resolve().parents[1]
SOURCE = ROOT / ".local/research/MR3A-e0c17b978aa350da823721f7cbdc8b0b65620d46"


def graphs(monkeypatch):
    monkeypatch.syspath_prepend(str(ROOT / "scripts"))
    from gameplay_graphs import gameplay_graphs
    from pve_graphs import pve_graphs
    return gameplay_graphs(SOURCE)["扩展玩法"], pve_graphs(SOURCE)["公共周常"]


def test_shared_home_requires_existing_complete_gathering_context_and_duel_anchor(monkeypatch):
    gameplay, _ = graphs(monkeypatch)
    assert gameplay["玩法_home"]["recognition"] == {
        "type": "And",
        "param": {
            "all_of": ["日常试炼_home_gathering", "玩法_duel_icon"],
            "box_index": 0,
        },
    }
    assert gameplay["玩法_home"]["action"]["type"] == "DoNothing"


def test_shared_home_dependency_is_closed_without_a_reference_cycle(monkeypatch):
    gameplay, _ = graphs(monkeypatch)
    from resource_graphs import daily_trial_nodes
    daily = daily_trial_nodes(SOURCE)
    combined = gameplay | daily
    seen = set()
    active = set()

    def visit(name):
        assert name in combined
        if name in seen:
            return
        assert name not in active, f"recognition dependency cycle at {name}"
        active.add(name)
        recognition = combined[name].get("recognition", {})
        params = recognition.get("param", {})
        for child in params.get("all_of", []) + params.get("any_of", []):
            visit(child)
        active.remove(name)
        seen.add(name)

    visit("玩法_home")
    assert {
        "玩法_home",
        "玩法_duel_icon",
        "日常试炼_home_gathering",
        "日常试炼_home",
        "日常试炼_home_gathering_visual",
        "日常试炼_home_gathering_target",
    } <= seen


def test_home_action_targets_keep_strict_proofs_and_their_independent_boxes(monkeypatch):
    gameplay, public = graphs(monkeypatch)
    assert gameplay["玩法_home_duel"]["recognition"]["param"] == {
        "all_of": ["玩法_home", "玩法_home_duel_box"],
        "box_index": 1,
    }
    assert public["玩法_home_family"]["recognition"]["param"] == {
        "all_of": ["玩法_home", "玩法_family_icon"],
        "box_index": 1,
    }
