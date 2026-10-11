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
    assert used=={'Count','ResetCount','DisableNode','OfflineQuizAnswer','NarrowBloodCutIn','NarrowDepletedRightBar','BudgetedResourceFlow','DailyTrialFlow','GameplayFlow','ShopFlow','ShopNoSoldout','QuizWeeklyFlow','QuizNavigation','FamilyBlessingFlow','ArenaPreviousReward'}


def test_quiz_navigation_callback_is_limited_to_the_three_proved_entry_steps():
    expected={'离线问答进入决斗场':'home_duel','离线问答进入竞技场':'arena_entry','离线问答入口':'quiz_entry'}
    actual={}
    for name,node in graph().items():
        action=node.get('action',{})
        if action.get('param',{}).get('custom_action')=='QuizNavigation':
            assert action['type']=='Custom' and node['recognition']['type']=='And'
            assert set(action['param'])=={'custom_action','custom_action_param'}
            params=action['param']['custom_action_param']
            assert set(params)=={'target'}
            actual[name]=params['target']
    assert actual==expected

def test_reward_aggregate_and_rice_paths_do_not_reach_gift_or_purchase():
    nodes=graph()
    assert nodes['领取奖励entry']['next']==['[JumpBack]领取奖励_领取邮件','[JumpBack]领取奖励_忍阶任务','[JumpBack]领取奖励_领取战令','领取奖励结束']
    assert '全部回赠' not in nodes['确定']['next']
    assert '全部回赠' not in nodes['全部收取']['on_error']
    assert nodes['免费召唤不使用钥匙召唤']['enabled']

def test_reachable_recovery_never_clicks_generic_affirmative_dialog_text():
    nodes=graph(); pending=['back']; seen=set()
    while pending:
        name=pending.pop()
        if name in seen or not nodes[name].get('enabled',True): continue
        seen.add(name); node=nodes[name]
        if node.get('action',{}).get('type')=='Click':
            reco=node['recognition']
            assert reco['type']=='TemplateMatch' or (name=='关闭地区聊天' and reco['param']['expected']==['私聊']) or (
                name=='收起悬赏邀请' and reco['type']=='And' and reco['param']['box_index']==2
                and reco['param']['all_of']==['悬赏邀请标题','悬赏邀请来自好友','悬赏邀请白色收起标签','悬赏邀请黑色上箭头']),name
        pending.extend(x.replace('[JumpBack]','') for x in node.get('next',[]))
    assert '点击一些返回按钮' not in seen

def test_house_continue_cancellation_requires_exact_prompt_and_cancel_together():
    nodes=graph()
    assert nodes['确定碎片']['next']==['小屋取消继续修炼','小屋返回']
    node=nodes['小屋取消继续修炼']
    assert node['recognition']['type']=='And'
    params=node['recognition']['param']
    assert params['box_index']==1
    prompt,cancel=[nodes[name]['recognition']['param'] for name in params['all_of']]
    assert prompt['expected']==['^是否消耗5饭团继续进行修炼[?？]?$']
    assert cancel['expected']==['^取消$']
    assert node['next']==['小屋返回']
    assert nodes['确定继续修炼']['enabled'] is False

def test_empty_rice_return_uses_guarded_home_recovery_without_gifting():
    nodes=graph()
    assert nodes['没有好友红点']['next']==['领取饭团回到了主页面','[JumpBack]back']
    assert nodes['饭团点击返回']['next']==['领取饭团回到了主页面','[JumpBack]back']
    assert nodes['领取饭团回到了主页面']['recognition']['type']=='TemplateMatch'
    assert nodes['识别收取饭团']['next']==['检测收取饭团红点','没有收取饭团红点']
    assert nodes['识别收取饭团']['on_error']==[]
    assert nodes['没有收取饭团红点']['recognition']['param']['all_of']==['check好友页面','识别收取饭团']
    assert nodes['全部回赠']['enabled'] is False

def test_empty_rank_reward_is_a_recognized_normal_branch():
    nodes=graph()
    assert nodes['点击下一忍阶_忍阶任务']['next']==['领取每周随机道具','没有每周随机道具']
    assert nodes['点击下一忍阶_忍阶任务']['on_error']==[]
    assert nodes['没有每周随机道具']['recognition']['param']['expected']==['下一忍阶']
    assert nodes['没有每周随机道具']['action']=={'type':'Click'}

def test_empty_battle_pass_is_a_recognized_normal_branch():
    nodes=graph()
    assert nodes['识别战令']['next']==['战令有红点','战令没红点']
    assert nodes['识别战令']['on_error']==[]
    assert nodes['战令没红点']['recognition']['param']['all_of']==['识别战令','领取战令回到了主页面']
