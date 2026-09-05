import json
from pathlib import Path
from ninja_daily.policy import DENIED

ROOT=Path(__file__).resolve().parents[1]

def graph():
    nodes={}
    for p in (ROOT/'app/src/main/assets/mr3a/resource/pipeline').glob('*.json'):
        nodes.update(json.loads(p.read_text('utf-8')))
    return nodes

def test_prepared_real_graph_has_no_missing_edges_and_denied_nodes_are_disabled():
    nodes=graph()
    for name,node in nodes.items():
        for field in ('next','on_error'):
            edges=node.get(field,[])
            if isinstance(edges,str): edges=[edges]
            for edge in edges:
                assert edge.replace('[JumpBack]','').replace('[Anchor]','') in nodes,(name,edge)
    assert all(not nodes[name].get('enabled',True) for name in DENIED if name in nodes)

def test_only_audited_callbacks_exist_in_prepared_graph():
    used=set()
    def walk(value):
        if isinstance(value,dict):
            for k,v in value.items():
                if k in ('custom_action','custom_recognition'): used.add(v)
                else: walk(v)
        if isinstance(value,list):
            for v in value: walk(v)
    walk(graph())
    assert used=={'Count','ResetCount','DisableNode'}

def test_reward_aggregate_and_rice_paths_do_not_reach_gift_or_purchase():
    nodes=graph()
    assert nodes['领取奖励entry']['next']==['[JumpBack]领取奖励_领取邮件','[JumpBack]领取奖励_忍阶任务','[JumpBack]领取奖励_领取战令','领取奖励结束']
    assert '全部回赠' not in nodes['确定']['next']
    assert '全部回赠' not in nodes['全部收取']['on_error']
    assert nodes['免费召唤不使用钥匙召唤']['enabled']
