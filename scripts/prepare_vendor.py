"""Deterministically curate pinned MR3A, then prepare the APK's offline inputs.

Usage: python scripts/prepare_vendor.py --source .local/research/MR3A-<commit>
       python scripts/prepare_vendor.py  # regenerate using checked-in vendor only
No downloader, startup script, credentials, network client or desktop agent is copied.
"""
import argparse
import ast
import hashlib
import json
from pathlib import Path
import shutil
import sys
from copy import deepcopy
from resource_graphs import resource_graphs
from gameplay_graphs import gameplay_graphs
from pve_graphs import pve_graphs
from shop_graphs import shop_graphs
from duel_daily_graphs import duel_daily_graphs
from quiz_weekly_graphs import quiz_weekly_graphs
from family_blessing_graphs import family_blessing_graphs
from arena_daily_graphs import arena_daily_graphs
from arena_rank_graphs import arena_rank_graphs

ROOT = Path(__file__).resolve().parents[1]
COMMIT = 'e0c17b978aa350da823721f7cbdc8b0b65620d46'
PIPELINES = ['免费召唤','领取饭团','领取邮件','忍阶任务','领取战令','领取奖励',
             '小屋修炼','通灵巡逻','back','Default_on_error']

def write_json(path, value):
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(value,ensure_ascii=False,indent=2)+'\n',encoding='utf-8',newline='\n')

def copy(source,target):
    target.parent.mkdir(parents=True,exist_ok=True)
    shutil.copyfile(source,target)

def curated_callbacks(source):
    header='''# Curated from MR3A commit %s (MIT); see vendor/mr3a/LICENSE.
from __future__ import annotations
import json, sys, random
from typing import Optional, Union
from logging import getLogger
from maa.custom_action import CustomAction
from maa.custom_recognition import CustomRecognition
from mr3a_registry import Registry as AgentServer
logger = getLogger("mr3a")
''' % COMMIT
    # Preserve original class logic, excluding unused broad callback modules.
    for filename,names in [('reco/general.py',{'Count'}),('action/general.py',{'ResetCount'})]:
        text=(source/'agent/custom'/filename).read_text('utf-8')
        for node in ast.parse(text).body:
            if isinstance(node,ast.ClassDef) and node.name in names:
                kind='custom_recognition' if node.name=='Count' else 'custom_action'
                header+='\n@AgentServer.%s("%s")\n%s\n' % (kind,node.name,ast.get_source_segment(text,node))
    return header


def free_graphs(source):
    """Explicit local graphs, deriving only reviewed visual definitions from MR3A.

    No upstream startup/arena edges or action callbacks are imported. Unknown
    dialogs have no edge; every local node overrides the broad default recovery.
    """
    pipeline=source/'assets/resource/pipeline'
    launch=json.loads((pipeline/'启动游戏.json').read_text('utf-8'))
    arena=json.loads((pipeline/'竞技场.json').read_text('utf-8'))
    def visual(nodes,name): return deepcopy(nodes[name]['recognition'])
    def node(reco=None,action=None,next_=None,**extra):
        value=dict(timeout=15000,on_error=[],pre_delay=0,post_delay=300)
        if reco: value['recognition']=reco
        if action: value['action']=action
        if next_ is not None: value['next']=next_
        return dict(value,**extra)
    def both(*names,box=0): return {'type':'And','param':{'all_of':list(names),'box_index':box}}
    def ocr(roi,text): return {'type':'OCR','param':{'roi':roi,'expected':[text],'threshold':.8}}
    click={'type':'Click'}; stop={'type':'StopTask'}
    home=visual(launch,'启动游戏到了主页面')
    s={
        # The login button is absent from the recorded in-game/sign-in modals.
        # Prove it first so unrelated reward OCR cannot age its click frame.
        # Home icons remain behind sign-in, so modal routes still precede HOME.
        '启动游戏entry':node(next_=['离线启动退出取消','离线启动退出提示任务出错','离线启动登录','离线启动签到页面','离线启动山海签到等待','离线启动山海签到关闭',
            '离线启动过期提示确认','离线启动3v3公告关闭','离线启动同庆公告关闭','离线启动皮肤赠送关闭','离线启动提示未完整',
            '离线启动签到奖励恢复','离线启动奖励阻挡','离线启动主页等待'],timeout=30000),
        # Login can expose HOME briefly before its sign-in modal arrives.
        # The next pipeline edge captures a new image after a bounded delay;
        # known modals must win again before HOME may complete the task.
        '离线启动主页等待':node(both('玩法_home'),next_=['离线启动退出取消','离线启动退出提示任务出错','离线启动签到页面','离线启动山海签到等待','离线启动山海签到关闭',
            '离线启动过期提示确认','离线启动3v3公告关闭','离线启动同庆公告关闭','离线启动皮肤赠送关闭','离线启动提示未完整',
            '离线启动签到奖励恢复','离线启动奖励阻挡',
            '启动游戏到了主页面'],post_delay=2000),
        # Reuse the existing foreground proof (gathering hall plus duel icon),
        # since seasonal modals also leave the old left-side home icon visible.
        '启动游戏到了主页面':node(both('玩法_home'),stop),
        '离线启动奖励阻挡':node(ocr([350,60,580,160],r'^(?:获得奖励|恭喜获得)$'),stop),
        '离线启动登录':node(visual(launch,'点击登录'),click,['启动游戏entry'],max_hit=1,post_delay=1500),
        # A recorded exit dialog leaves sign-in's title and first tick visible.
        # Cancel only its full three-text identity, then capture again. A partial
        # prompt stops before any underlying sign-in/reward or HOME route.
        '离线启动退出标题':node(ocr([560,285,160,50],r'^提示$')),
        '离线启动退出正文':node(ocr([480,365,330,55],r'^是否要退出游戏[?？]$')),
        '离线启动退出取消字样':node(ocr([405,492,150,65],r'^取消$')),
        '离线启动退出取消':node(both('离线启动退出标题','离线启动退出正文',
            '离线启动退出取消字样',box=2),click,['启动游戏entry'],max_hit=1,post_delay=600),
        '离线启动退出提示任务出错':node({'type':'Or','param':{'any_of':[
            '离线启动退出标题','离线启动退出正文']}},stop),
        '离线启动签到页面':node(visual(launch,'每日签到'),next_=['离线启动退出取消','离线启动退出提示任务出错',
            '离线启动签到没有右侧勾勾','离线启动签到关闭']),
        '离线启动签到上层勾勾':node(visual(launch,'识别上层勾勾')),
        # inverse is a pipeline decision, not part of a referenced recognition
        # inside And. Keep negative checks as actual sequential task nodes.
        '离线启动签到没有上层勾勾':node(visual(launch,'识别上层勾勾'),inverse=True,next_=[
            '离线启动退出取消','离线启动退出提示任务出错','离线启动签到首日领取']),
        '离线启动签到没有右侧勾勾':node(visual(launch,'最右侧有勾勾'),inverse=True,next_=[
            '离线启动退出取消','离线启动退出提示任务出错','离线启动签到领取','离线启动签到没有上层勾勾']),
        '离线启动签到领取':node(both('离线启动签到页面','离线启动签到上层勾勾',box=1),
            deepcopy(launch['识别上层勾勾']['action']),['离线启动签到奖励确认'],max_hit=1),
        '离线启动签到首日领取':node(visual(launch,'每日签到'),
            deepcopy(launch['上层没有勾勾则点左上角']['action']),['离线启动签到奖励确认'],max_hit=1),
        '离线启动奖励标题':node(ocr([350,60,580,160],r'^(?:获得奖励|恭喜获得)$')),
        '离线启动奖励确定字样':node(ocr([519,596,241,95],r'^确定$')),
        '离线启动签到奖励确认':node(both('离线启动奖励标题','离线启动奖励确定字样',box=1),click,
            ['启动游戏entry']),
        '离线启动签到恢复物品':node(ocr([475,417,340,45],r'^结神符\s*[（(]\s*缘结神宫专属\s*[）)]$')),
        '离线启动签到奖励恢复':node(both('离线启动奖励标题','离线启动签到恢复物品','离线启动奖励确定字样',box=2),click,
            ['启动游戏entry'],max_hit=1),
        '离线启动签到等待关闭':node(visual(launch,'每日签到'),next_=[
            '离线启动退出取消','离线启动退出提示任务出错','离线启动签到关闭']),
        '离线启动签到叉叉':node({'type':'TemplateMatch','param':{'roi':[833,5,440,441],
            'template':['叉叉0.png','叉叉1.png','叉叉2.png','叉叉3.png'],'green_mask':True}}),
        '离线启动签到关闭':node(both('离线启动签到页面','离线启动签到叉叉',box=1),click,['启动游戏entry'],max_hit=1),
        # Only the recorded event panel may be dismissed by its outside margin.
        # This does not collect an event reward or claim event completion.
        '离线启动山海签到标题':node({'type':'TemplateMatch','param':{
            'roi':[188,30,558,125],'template':['local-launch-shanhai-signin.png'],'threshold':.94}}),
        '离线启动山海签到首日':node(dict(type='OCR',param=dict(
            roi=[190,294,107,46],expected=[r'^第1天$'],threshold=.8,only_rec=True))),
        '离线启动山海签到次日':node(dict(type='OCR',param=dict(
            roi=[392,294,104,46],expected=[r'^第2天$'],threshold=.8,only_rec=True))),
        # The title can arrive before the glowing second-day word has rendered.
        # This stage only waits; the original three-part proof still authorizes
        # the one outside-margin dismissal. A permanently partial panel fails.
        '离线启动山海签到等待':node(both('离线启动山海签到标题'),
            next_=['离线启动山海签到关闭'],timeout=6000,post_delay=1800,max_hit=1),
        '离线启动山海签到关闭':node(both('离线启动山海签到标题','离线启动山海签到首日',
            '离线启动山海签到次日'),{'type':'Click','param':{'target':[40,45,1,1]}},
            ['启动游戏entry'],max_hit=1,post_delay=600),
        # An observed information-only expired-item notice. No generic confirm
        # target or purchase/revival message shares this three-text identity.
        '离线启动过期提示标题':node(ocr([565,175,150,47],r'^物品过期$')),
        '离线启动过期提示正文':node(ocr([559,278,168,37],r'^以下物品已过期$')),
        '离线启动过期提示按钮':node(ocr([603,502,74,36],r'^确认$')),
        '离线启动过期提示确认':node(both('离线启动过期提示标题','离线启动过期提示正文',
            '离线启动过期提示按钮',box=2),click,['启动游戏entry'],max_hit=1),
        '离线启动3v3公告标题':node({'type':'TemplateMatch','param':{
            'roi':[547,147,322,112],'template':['local-launch-3v3-notice-title.png'],'threshold':.94}}),
        '离线启动3v3公告文字':node(ocr([710,413,238,36],r'^3v3限时任务出现中$')),
        '离线启动3v3公告叉叉':node({'type':'TemplateMatch','param':{
            'roi':[1180,147,88,75],'template':['local-launch-3v3-notice-close.png'],'threshold':.94}}),
        '离线启动3v3公告关闭':node(both('离线启动3v3公告标题','离线启动3v3公告文字',
            '离线启动3v3公告叉叉',box=2),
            # Maa samples within the target rectangle. The title-sized X
            # template includes transparent corners outside its touch area.
            # Keep the complete template proof, but tap its central 8x8 area.
            {'type':'Click','param':{'target_offset':[31,23,-62,-53]}},
            ['启动游戏entry'],max_hit=1,post_delay=600),
        '离线启动同庆公告标题':node({'type':'TemplateMatch','param':{
            'roi':[280,62,525,110],'template':['local-launch-tongqing-title.png'],'threshold':.94}}),
        '离线启动同庆公告文字':node(ocr([422,385,245,44],r'^同庆[·・•]?月明之礼$')),
        '离线启动同庆公告叉叉':node({'type':'TemplateMatch','param':{
            'roi':[1134,79,78,70],'template':['local-launch-tongqing-close.png'],'threshold':.94}}),
        '离线启动同庆公告关闭':node(both('离线启动同庆公告标题','离线启动同庆公告文字',
            '离线启动同庆公告叉叉',box=2),
            {'type':'Click','param':{'target_offset':[29,25,-58,-50]}},
            ['启动游戏entry'],max_hit=1,post_delay=600),
        # Dismiss only this observed anniversary page. Friend/request rows
        # are never targets: the full title, both tabs, footer and X are required.
        '离线启动皮肤赠送标题':node(dict(type='OCR',param=dict(
            roi=[555,65,510,88],expected=[r'^八周年皮肤免费送$'],threshold=.8,only_rec=True))),
        '离线启动皮肤赠送好友':node(ocr([530,163,110,40],r'^好友$')),
        '离线启动皮肤赠送推荐':node(ocr([735,163,145,40],r'^推荐玩家$')),
        '离线启动皮肤赠送说明':node(ocr([145,577,300,40],r'^每次赠送可增加10点人气值$')),
        '离线启动皮肤赠送叉叉':node(dict(type='TemplateMatch',param=dict(
            roi=[1190,0,90,90],template=['叉叉0.png','叉叉1.png','叉叉2.png','叉叉3.png'],green_mask=True))),
        '离线启动皮肤赠送关闭':node(both('离线启动皮肤赠送标题','离线启动皮肤赠送好友',
            '离线启动皮肤赠送推荐','离线启动皮肤赠送说明','离线启动皮肤赠送叉叉',box=4),
            {'type':'Click','param':{'target':[1232,43,4,4]}},
            ['启动游戏entry'],max_hit=1,post_delay=600),
        '离线启动提示未完整':node({'type':'Or','param':{'any_of':[
            '离线启动山海签到标题','离线启动过期提示标题','离线启动过期提示正文',
            '离线启动3v3公告标题','离线启动3v3公告文字',
            '离线启动同庆公告标题','离线启动同庆公告文字',
            '离线启动皮肤赠送标题','离线启动皮肤赠送说明']}},stop),
    }
    # Startup may receive the same expanded bounty invitation as arena menus.
    # Reuse all four existing proofs and its white-tab click box, then recapture
    # before any underlying sign-in action. Partial/unknown invitations stop.
    invitation=gameplay_graphs(source)['扩展玩法']
    invite_parts=['离线启动邀请部分_'+str(i) for i in range(4)]
    for i,name in enumerate(invite_parts):
        s[name]=node(deepcopy(invitation['玩法_arena_invite_part_'+str(i)]['recognition']))
    s['离线启动收起悬赏邀请']=node(both(*invite_parts,box=2),click,
        ['启动游戏entry'],max_hit=1,post_delay=600)
    s['离线启动邀请任务出错']=node({'type':'Or','param':{'any_of':invite_parts[:3]}},stop)
    for name in ('启动游戏entry','离线启动主页等待','离线启动签到页面',
                 '离线启动签到没有上层勾勾','离线启动签到没有右侧勾勾','离线启动签到等待关闭'):
        s[name]['next'][2:2]=['离线启动收起悬赏邀请','离线启动邀请任务出错']
    q={
        '老板娘问答entry':node(next_=['离线问答上次成绩确认','离线问答上次成绩未完整',
            '离线问答奖杯结算继续','离线问答奖杯结算未完整',
            '离线问答降级确认','离线问答降级未完整',
            '离线问答遗留竞技币确认','离线问答遗留竞技币未完整',
            '离线问答页面','离线问答入口','离线问答进入竞技场','离线问答进入决斗场']),
        '离线问答上次成绩确认':node(both('玩法_arena_previous_result'),click,
            ['离线问答奖杯结算继续','离线问答奖杯结算未完整','离线问答入口'],max_hit=1,post_delay=600),
        '离线问答上次成绩未完整':node(both('玩法_arena_previous_badge'),stop),
        '离线问答奖杯结算继续':node(both('玩法_arena_trophy_summary'),click,
            ['离线问答降级确认','离线问答降级未完整','离线问答入口'],max_hit=1,post_delay=600),
        '离线问答奖杯结算未完整':node(both('玩法_arena_trophy_title'),stop),
        '离线问答降级确认':node(both('玩法_arena_downgrade_summary'),click,
            ['离线问答遗留竞技币确认','离线问答遗留竞技币未完整','离线问答入口'],max_hit=1,post_delay=600),
        '离线问答降级未完整':node(both('玩法_arena_downgrade_title'),stop),
        '离线问答遗留竞技币确认':node(both('玩法_arena_previous_coins'),
            {'type':'Custom','param':{'custom_action':'ArenaPreviousReward'}},
            ['离线问答入口'],max_hit=1,post_delay=600),
        '离线问答遗留竞技币未完整':node(both('玩法_arena_previous_coins_title'),stop),
        '离线问答主页':node(home),
        '离线问答决斗场图标':node(visual(arena,'点击决斗场_jjc')),
        '离线问答进入决斗场':node(both('离线问答主页','离线问答决斗场图标',box=1),
            {'type':'Custom','param':{'custom_action':'QuizNavigation','custom_action_param':{'target':'home_duel'}}},
            ['离线问答进入竞技场']),
        '离线问答决斗场页面':node(visual(arena,'进入了决斗场_jjc')),
        '离线问答竞技场图标':node(visual(arena,'点击竞技场')),
        '离线问答进入竞技场':node(both('离线问答决斗场页面','离线问答竞技场图标',box=1),
            {'type':'Custom','param':{'custom_action':'QuizNavigation','custom_action_param':{'target':'arena_entry'}}},
            ['离线问答上次成绩确认','离线问答上次成绩未完整',
             '离线问答奖杯结算继续','离线问答奖杯结算未完整',
             '离线问答降级确认','离线问答降级未完整',
             '离线问答遗留竞技币确认','离线问答遗留竞技币未完整','离线问答入口'],post_delay=1500),
        '离线问答竞技场页面':node(visual(arena,'回到了竞技场主页')),
        '离线问答入口字样':node(ocr([1011,47,154,70],r'^老板娘问答$')),
        '离线问答入口图标内点':node({'type':'DirectHit','param':{'roi':[1077,35,2,1]}}),
        '离线问答入口':node(both('离线问答竞技场页面','离线问答入口字样','离线问答入口图标内点',box=2),
            {'type':'Custom','param':{'custom_action':'QuizNavigation','custom_action_param':{'target':'quiz_entry'}}},
            ['离线问答页面'],max_hit=1),
        '玩法_quiz_entry':node(both('离线问答竞技场页面','离线问答入口字样','离线问答入口图标内点',box=2)),
        '离线问答页面':node(visual(arena,'老板娘问答页面'),next_=[
            '离线问答累计奖励恢复','离线问答奖励确认','离线问答全部答完',
            '离线问答领取奖励','离线问答准备好了','离线问答题目就绪']),
        '离线问答准备字样':node(ocr([849,406,270,94],r'^准备好了$')),
        '离线问答准备好了':node(both('离线问答页面','离线问答准备字样',box=1),click,['离线问答题目就绪'],max_hit=1),
        '离线问答题号':node(ocr([404,87,831,213],r'第\s*(?:10|[1-9])\s*/\s*10\s*问')),
        # The number appears before the two-line question finishes typing.
        # Wait for the next fresh frame; never complete a partial bank key.
        '离线问答题目就绪':node(both('离线问答页面','离线问答题号'),next_=['离线问答选择答案'],post_delay=1800),
        '离线问答题目OCR':node(visual(arena,'问答_题目OCR')),
        # Only called for the one verified split question, on that same frame
        # and the detector's complete glyph box; quiz.py never drops low text.
        '离线问答孤立问号OCR':node({'type':'OCR','param':{'roi':[454,209,20,31],
            'only_rec':True,'expected':[r'^\?$'],'threshold':.8}}),
        '离线问答选项OCR':node(visual(arena,'问答_选项OCR')),
        '离线问答选择答案':node({'type':'Custom','param':{'custom_recognition':'OfflineQuizAnswer'}},click,
            ['离线问答任务出错','离线问答回答正确'],post_delay=1000),
        '离线问答任务出错':node(visual(arena,'老板娘问答回答错误'),stop),
        '离线问答回答正确':node(visual(arena,'老板娘问答回答正确'),next_=['离线问答页面'],post_delay=1000),
        '离线问答完成字样':node(ocr([590,225,450,65],r'.*全部答完了.*')),
        '离线问答全部答完':node(both('离线问答页面','离线问答完成字样'),next_=['离线问答累计蓝箱']),
        # A pending weekly reward needs the full currency/amount proof before
        # the same callback's recovery-only path. Daily coins have their own
        # confirmation below even when "全部答完" is visible behind the modal.
        '离线问答累计奖励恢复':node(both('玩法_quiz_weekly_reward'),
            {'type':'Custom','param':{'custom_action':'QuizWeeklyFlow','custom_action_param':{'task':'quiz'}}},
            ['离线问答退出完成'],max_hit=1),
        '离线问答累计蓝箱':node(both('离线问答页面','离线问答完成字样'),
            {'type':'Custom','param':{'custom_action':'QuizWeeklyFlow','custom_action_param':{'task':'quiz'}}},
            ['离线问答退出完成'],max_hit=1),
        '离线问答返回图标':node(visual(arena,'问答退出')),
        '离线问答退出':node(both('离线问答页面','离线问答返回图标',box=1),click,['离线问答退出完成']),
        '离线问答退出完成':node(home,stop),
        '离线问答领取字样':node(ocr([877,401,232,105],r'^领取奖励$')),
        '离线问答领取奖励':node(both('离线问答页面','离线问答领取字样',box=1),click,['离线问答奖励确认'],max_hit=1),
        '离线问答奖励标题':node(ocr([350,65,580,150],r'^(?:获得奖励|恭喜获得)$')),
        '离线问答确定字样':node(ocr([533,604,211,79],r'^确定$')),
        '离线问答日奖忍币':node(ocr([580,420,130,48],r'^忍币$')),
        '离线问答奖励确认':node(both('离线问答页面','离线问答奖励标题','离线问答确定字样',
            '离线问答日奖忍币','玩法_quiz_weekly_reward_amount',box=2),click,['离线问答页面']),
    }
    q.update(quiz_weekly_graphs())
    return {'启动游戏':s,'老板娘问答':q}

def curate(source,vendor):
    if source.name!='MR3A-'+COMMIT: raise ValueError('Only the fixed MR3A source directory is accepted')
    copy(source/'LICENSE',vendor/'LICENSE')
    copy(source/'assets/resource/tasks/日常任务.json',vendor/'daily.json')
    copy(source/'assets/resource/default_pipeline.json',vendor/'resource/default_pipeline.json')
    templates=set()
    def walk(value):
        if isinstance(value,dict):
            for k,v in value.items():
                if k=='template': templates.update([v] if isinstance(v,str) else v)
                else: walk(v)
        elif isinstance(value,list):
            for v in value: walk(v)
    for name in PIPELINES:
        path=source/'assets/resource/pipeline'/(name+'.json')
        walk(json.loads(path.read_text('utf-8')))
        copy(path,vendor/'resource/pipeline'/(name+'.json'))
    for name,graph in dict(free_graphs(source),**resource_graphs(source),**gameplay_graphs(source),
                           **pve_graphs(source),**shop_graphs(source),**duel_daily_graphs(),**family_blessing_graphs(),
                           **arena_daily_graphs(),**arena_rank_graphs()).items():
        walk(graph)
        write_json(vendor/'resource/pipeline'/(name+'.json'),graph)
    copy(source/'assets/resource/data/老板娘问答.json',vendor/'resource/data/老板娘问答.json')
    images=source/'assets/resource/image'
    for name in sorted(templates):
        if name.startswith('local-'):
            origin=json.loads((vendor/'local-ui-origin.json').read_text('utf-8'))[name]
            if hashlib.sha256((vendor/'resource/image'/name).read_bytes()).hexdigest()!=origin['sha256']:
                raise ValueError('Local UI template hash mismatch: '+name)
            continue
        matches=list(images.rglob(name))
        if len(matches)!=1: raise ValueError('Missing/ambiguous template: '+name)
        copy(matches[0],vendor/'resource/image'/name)
    for path in sorted((source/'assets/MaaCommonAssets/OCR/ppocr_v5/zh_cn').iterdir()):
        if path.is_file(): copy(path,vendor/'resource/model/ocr'/path.name)
    (vendor/'callbacks.py').write_text(curated_callbacks(source),encoding='utf-8',newline='\n')
    write_json(vendor/'provenance.json',dict(project='MR3A',
        source='https://github.com/originalsage/MR3A',commit=COMMIT,license='MIT',
        changes=['Curated 10 original pipeline files plus explicit local closed graphs and referenced images',
                 'Startup/quiz recognizers derive from upstream startup/arena definitions; no original edges or learning modules imported',
                 '409-row resource/data/老板娘问答.json copied byte-for-byte; runtime matching is local exact-only and read-only',
                 'Only Count and ResetCount callbacks retained; decorators use in-process registry',
                 'Runtime policy removes broad paid, gift, consumption and unsafe branch execution',
                 'Three closed budget custom-action entries use exact current-frame price/currency/target checks and shared run reservations',
                 'Local neutral resource UI crops and normalized coordinates documented in local-ui-origin.json; full account frames excluded',
                 'Post-consumption receipt predicates are conservative candidates without recorded positive device validation',
                 'Local expanded gameplay graph derives reviewed duel navigation and generic HUD visual closure; only local GameplayFlow executes gestures; no upstream fight or 3v3 action callbacks imported',
                 'Closed D-book shop graph scans all eight slots, proves exact single-pack 3000-coin dialog fields, and exposes only the local journal-required ShopFlow action'],
        files={str(p.relative_to(vendor)).replace('\\','/'):hashlib.sha256(p.read_bytes()).hexdigest()
               for p in sorted(vendor.rglob('*')) if p.is_file() and p.name!='provenance.json'}))

def _generated_local_graphs(source):
    return dict(
        free_graphs(source),
        **resource_graphs(source),
        **gameplay_graphs(source),
        **pve_graphs(source),
        **shop_graphs(source),
        **duel_daily_graphs(),
        **family_blessing_graphs(),
        **arena_daily_graphs(),
        **arena_rank_graphs(),
    )


def _json_bytes(value):
    return (json.dumps(value, ensure_ascii=False, indent=2) + '\n').encode('utf-8')


def transform_pipeline_graph(graph, protected):
    out = deepcopy(graph)
    for name in list(out):
        if name in protected:
            out[name].update(deepcopy(protected[name]))
        if name.startswith('领取奖励_') and name not in {'领取奖励_领取邮件', '领取奖励_忍阶任务', '领取奖励_领取战令'}:
            out[name].update(enabled=False, next=[])
    if '确定碎片' in out:
        for name in ('小屋取消继续修炼', '小屋继续修炼提示', '小屋继续修炼取消字样'):
            out[name] = deepcopy(protected[name])
    if 'back' in out:
        for name in ('收起悬赏邀请', '悬赏邀请标题', '悬赏邀请来自好友', '悬赏邀请白色收起标签', '悬赏邀请黑色上箭头'):
            out[name] = deepcopy(protected[name])
    return out


def compute_payload_digest(target):
    digest = hashlib.sha256()
    for path in sorted(target.rglob('*'), key=lambda p: p.relative_to(target).as_posix()):
        if path.is_file() and 'logs' not in path.relative_to(target).parts:
            digest.update(path.relative_to(target).as_posix().encode('utf-8') + b'\0')
            digest.update(hashlib.sha256(path.read_bytes()).digest())
    return digest.hexdigest()


def _registered_callbacks(vendor):
    actions = set()
    recos = set()
    cb_path = ROOT / 'app/src/main/python/ninja_daily/callbacks.py'
    if cb_path.is_file():
        tree = ast.parse(cb_path.read_text('utf-8'))
        for node in ast.walk(tree):
            if isinstance(node, ast.Call) and isinstance(node.func, ast.Attribute):
                if node.func.attr == 'register_custom_action' and node.args and isinstance(node.args[0], ast.Constant) and isinstance(node.args[0].value, str):
                    actions.add(node.args[0].value)
                elif node.func.attr == 'register_custom_recognition' and node.args and isinstance(node.args[0], ast.Constant) and isinstance(node.args[0].value, str):
                    recos.add(node.args[0].value)
    upstream_cb = vendor / 'callbacks.py'
    if upstream_cb.is_file():
        tree = ast.parse(upstream_cb.read_text('utf-8'))
        for node in ast.walk(tree):
            if isinstance(node, ast.Call) and isinstance(node.func, ast.Attribute):
                if node.func.attr == 'custom_action' and node.args and isinstance(node.args[0], ast.Constant) and isinstance(node.args[0].value, str):
                    actions.add(node.args[0].value)
                elif node.func.attr == 'custom_recognition' and node.args and isinstance(node.args[0], ast.Constant) and isinstance(node.args[0].value, str):
                    recos.add(node.args[0].value)
    return actions, recos


def _check_provenance(root_dir, label, errors):
    manifest_path = root_dir / 'provenance.json'
    if not manifest_path.is_file():
        errors.append(f'{label}: missing provenance.json')
        return None
    manifest = json.loads(manifest_path.read_text('utf-8'))
    files = manifest.get('files', {})
    actual = {
        str(p.relative_to(root_dir)).replace('\\', '/'): p
        for p in sorted(root_dir.rglob('*'))
        if p.is_file() and p.name != 'provenance.json' and '__pycache__' not in p.parts and p.suffix != '.pyc'
    }
    for rel, expected_digest in sorted(files.items()):
        path = root_dir / rel
        if not path.is_file():
            errors.append(f'{label}: missing manifested file {rel}')
        elif hashlib.sha256(path.read_bytes()).hexdigest() != expected_digest:
            errors.append(f'{label}: hash mismatch for {rel}')
    for extra in sorted(set(actual) - set(files)):
        errors.append(f'{label}: unmanifested extra file {extra}')
    return manifest


def check_vendor(vendor, *, source=None, check_staging=True):
    """Read-only two-stage drift and integrity checker. Writes nothing to disk."""
    errors = []
    _check_provenance(vendor, 'vendor/mr3a', errors)
    bindings = ROOT / 'vendor/maafw'
    if not bindings.is_dir():
        errors.append('vendor/maafw: missing checked-in MaaFramework bindings directory')
    else:
        _check_provenance(bindings, 'vendor/maafw', errors)

    # Stage 1A: standalone source-free generators (ALWAYS verified even without --source)
    standalone = dict(
        duel_daily_graphs(),
        **family_blessing_graphs(),
        **arena_daily_graphs(),
        **arena_rank_graphs(),
    )
    for name, expected_graph in sorted(standalone.items()):
        disk_path = vendor / 'resource/pipeline' / (name + '.json')
        if not disk_path.is_file():
            errors.append(f'generator drift: missing checked-in standalone pipeline {name}.json')
            continue
        actual_graph = json.loads(disk_path.read_text('utf-8'))
        if actual_graph != expected_graph:
            errors.append(f'generator drift: vendor/mr3a/resource/pipeline/{name}.json differs from standalone generator')

    # Stage 1B: upstream-derived generators vs checked-in vendor/mr3a (when --source provided)
    if source is not None:
        if source.name != 'MR3A-' + COMMIT:
            errors.append(f'source: unexpected directory name {source.name} (expected MR3A-{COMMIT})')
        elif not source.is_dir():
            errors.append(f'source: directory does not exist: {source}')
        else:
            generated = _generated_local_graphs(source)
            for name, expected_graph in sorted(generated.items()):
                disk_path = vendor / 'resource/pipeline' / (name + '.json')
                if not disk_path.is_file():
                    errors.append(f'generator drift: missing checked-in pipeline {name}.json')
                    continue
                actual_graph = json.loads(disk_path.read_text('utf-8'))
                if actual_graph != expected_graph:
                    errors.append(f'generator drift: vendor/mr3a/resource/pipeline/{name}.json differs from generator')
            expected_cb = curated_callbacks(source)
            cb_disk = vendor / 'callbacks.py'
            if not cb_disk.is_file() or cb_disk.read_text('utf-8') != expected_cb:
                errors.append('generator drift: vendor/mr3a/callbacks.py differs from curated_callbacks(source)')

    # Graph structural integrity on the exact post-guard_overrides merged graph
    python_src = str(ROOT / 'app/src/main/python')
    if python_src not in sys.path:
        sys.path.insert(0, python_src)
    from ninja_daily.policy import guard_overrides, prepare_task

    protected = guard_overrides({})
    merged = {}
    node_origin = {}
    staged_pipelines = {}
    local_pipeline_names = {
        '启动游戏', '老板娘问答', '预算资源', '日常试炼', '扩展玩法', '公共周常',
        '预算商店', '决斗每日目标', '家族免费祈福', '竞技场挑战目标', '竞技场排名奖励',
    }
    pipeline_dir = vendor / 'resource/pipeline'
    for path in sorted(pipeline_dir.glob('*.json')):
        raw_graph = json.loads(path.read_text('utf-8'))
        graph = transform_pipeline_graph(raw_graph, protected)
        staged_pipelines[path.name] = graph
        for node_name, node_val in graph.items():
            if node_name in node_origin:
                errors.append(f'duplicate node across pipelines: {node_name} in {node_origin[node_name]} and {path.name}')
            else:
                node_origin[node_name] = path.name
                merged[node_name] = node_val

    image_dir = vendor / 'resource/image'
    reg_actions, reg_recos = _registered_callbacks(vendor)
    for fname, graph in sorted(staged_pipelines.items()):
        is_local = fname.removesuffix('.json') in local_pipeline_names
        for node_name, node_val in graph.items():
            if not isinstance(node_val, dict):
                continue
            reco = node_val.get('recognition')
            if isinstance(reco, dict):
                param = reco.get('param', {}) if isinstance(reco.get('param'), dict) else {}
                for list_key in ('all_of', 'any_of'):
                    refs = param.get(list_key)
                    if isinstance(refs, list):
                        for ref in refs:
                            if isinstance(ref, str) and ref not in merged:
                                errors.append(f'dangling {list_key} reference: {fname}:{node_name} -> {ref}')
                tpl = param.get('template')
                tpl_list = [tpl] if isinstance(tpl, str) else (tpl if isinstance(tpl, list) else [])
                for item in tpl_list:
                    if isinstance(item, str) and not (image_dir / item).is_file():
                        errors.append(f'missing template image: {fname}:{node_name} -> {item}')
                if is_local and reco.get('type') == 'Custom':
                    cr = param.get('custom_recognition')
                    if cr not in reg_recos:
                        errors.append(f'unregistered custom_recognition: {fname}:{node_name} -> {cr}')
            act = node_val.get('action')
            if is_local and isinstance(act, dict) and act.get('type') == 'Custom':
                param = act.get('param', {}) if isinstance(act.get('param'), dict) else {}
                ca = param.get('custom_action')
                if ca not in reg_actions:
                    errors.append(f'unregistered custom_action: {fname}:{node_name} -> {ca}')
            if node_val.get('enabled') is not False:
                for edge_key in ('next', 'on_error'):
                    edges = node_val.get(edge_key, [])
                    if isinstance(edges, str):
                        edges = [edges]
                    if isinstance(edges, list):
                        for edge in edges:
                            raw_ref = edge.get('name') if isinstance(edge, dict) else edge
                            if not isinstance(raw_ref, str):
                                continue
                            clean_ref = raw_ref
                            while clean_ref.startswith('[') and ']' in clean_ref:
                                clean_ref = clean_ref.split(']', 1)[1]
                            if clean_ref not in merged:
                                errors.append(f'dangling {edge_key} edge: {fname}:{node_name} -> {raw_ref}')

    # Verify runtime WindHammerShopFlow overrides target real entry nodes and registered callback
    for option_val in ('风锤 ×3（6000忍币）', '雷锤 ×3（6000忍币）'):
        try:
            item = prepare_task(vendor, 'shop', {'购买方式': option_val}, {'coins': 6000})
            entry = item['entry']
            if entry not in merged:
                errors.append(f'runtime shop override entry missing from merged graph: {entry}')
            ca = item['overrides'].get(entry, {}).get('action', {}).get('param', {}).get('custom_action')
            if ca != 'WindHammerShopFlow' or ca not in reg_actions:
                errors.append(f'runtime shop override callback invalid for {option_val}: {ca}')
        except Exception as exc:
            errors.append(f'runtime shop override check failed for {option_val}: {exc}')

    # Stage 2: checked-in vendor vs staging app/src/main/assets/mr3a and bindings
    if check_staging:
        target = ROOT / 'app/src/main/assets/mr3a'
        if not target.is_dir():
            errors.append('staging missing: app/src/main/assets/mr3a (run scripts/prepare_vendor.py)')
        else:
            expected_staged = {}
            for path in sorted(vendor.rglob('*')):
                if path.is_file() and path.name != 'callbacks.py':
                    rel = path.relative_to(vendor).as_posix()
                    if rel.startswith('resource/pipeline/') and path.name in staged_pipelines:
                        expected_staged[rel] = hashlib.sha256(_json_bytes(staged_pipelines[path.name])).hexdigest()
                    else:
                        expected_staged[rel] = hashlib.sha256(path.read_bytes()).hexdigest()
            if bindings.exists():
                for path in bindings.glob('*.md'):
                    expected_staged['licenses/' + path.name] = hashlib.sha256(path.read_bytes()).hexdigest()
            actual_staged = {
                p.relative_to(target).as_posix(): p
                for p in sorted(target.rglob('*'))
                if p.is_file() and 'logs' not in p.relative_to(target).parts
            }
            for rel, exp_hash in sorted(expected_staged.items()):
                if rel not in actual_staged:
                    errors.append(f'staging drift: missing {rel}')
                elif hashlib.sha256(actual_staged[rel].read_bytes()).hexdigest() != exp_hash:
                    errors.append(f'staging drift: content mismatch {rel}')
            for extra in sorted(set(actual_staged) - set(expected_staged)):
                errors.append(f'staging drift: stale extra file {extra}')
            sha_file = target.parent / 'mr3a-payload.sha256'
            expected_payload_sha = compute_payload_digest(target)
            if not sha_file.is_file() or sha_file.read_text('ascii').strip() != expected_payload_sha:
                errors.append('staging drift: app/src/main/assets/mr3a-payload.sha256 mismatch')

        upstream_dst = ROOT / 'app/src/main/python/ninja_daily/upstream_callbacks.py'
        if not upstream_dst.is_file() or upstream_dst.read_bytes() != (vendor / 'callbacks.py').read_bytes():
            errors.append('staging drift: app/src/main/python/ninja_daily/upstream_callbacks.py mismatch')

        if bindings.is_dir():
            maa_dst_root = ROOT / 'app/src/main/python/maa'
            expected_maa = {
                p.relative_to(bindings / 'maa').as_posix(): hashlib.sha256(p.read_bytes()).hexdigest()
                for p in sorted((bindings / 'maa').rglob('*.py'))
            }
            actual_maa = (
                {p.relative_to(maa_dst_root).as_posix(): p for p in sorted(maa_dst_root.rglob('*.py'))}
                if maa_dst_root.is_dir() else {}
            )
            for rel, exp_hash in sorted(expected_maa.items()):
                if rel not in actual_maa:
                    errors.append(f'staging drift: missing maa/{rel}')
                elif hashlib.sha256(actual_maa[rel].read_bytes()).hexdigest() != exp_hash:
                    errors.append(f'staging drift: content mismatch maa/{rel}')
            for extra in sorted(set(actual_maa) - set(expected_maa)):
                errors.append(f'staging drift: stale extra maa/{extra}')

    return errors


def prepare(vendor):
    manifest=json.loads((vendor/'provenance.json').read_text('utf-8'))
    for name,digest in manifest['files'].items():
        if hashlib.sha256((vendor/name).read_bytes()).hexdigest()!=digest: raise ValueError('Vendor hash mismatch: '+name)
    target=ROOT/'app/src/main/assets/mr3a'
    expected_paths=set()
    for path in sorted(vendor.rglob('*')):
        if path.is_file() and path.name!='callbacks.py':
            rel=path.relative_to(vendor)
            expected_paths.add(rel.as_posix())
            copy(path,target/rel)
    # Maa validates the entire imported graph before per-task overrides. Remove the
    # aggregate's unavailable branches at preparation, preserving originals in vendor.
    python_src=str(ROOT/'app/src/main/python')
    if python_src not in sys.path:
        sys.path.insert(0,python_src)
    from ninja_daily.policy import guard_overrides
    protected=guard_overrides({})
    for path in sorted((target/'resource/pipeline').glob('*.json')):
        graph=transform_pipeline_graph(json.loads(path.read_text('utf-8')),protected)
        write_json(path,graph)
    copy(vendor/'callbacks.py', ROOT/'app/src/main/python/ninja_daily/upstream_callbacks.py')
    bindings=ROOT/'vendor/maafw'
    if bindings.exists():
        binding_manifest=json.loads((bindings/'provenance.json').read_text('utf-8'))
        for name,digest in binding_manifest['files'].items():
            if hashlib.sha256((bindings/name).read_bytes()).hexdigest()!=digest:
                raise ValueError('Maa binding hash mismatch: '+name)
        for path in sorted((bindings/'maa').rglob('*.py')):
            copy(path,ROOT/'app/src/main/python/maa'/path.relative_to(bindings/'maa'))
        for path in bindings.glob('*.md'):
            expected_paths.add('licenses/'+path.name)
            copy(path,target/'licenses'/path.name)
    # Remove any stale staged files (preserving logs/) so payload identity never drifts.
    if target.is_dir():
        for path in sorted(target.rglob('*')):
            if path.is_file() and 'logs' not in path.relative_to(target).parts:
                if path.relative_to(target).as_posix() not in expected_paths:
                    path.unlink()
    # Bind Android's private extraction cache to the exact shipped resource tree.
    (target.parent/'mr3a-payload.sha256').write_text(compute_payload_digest(target)+'\n',encoding='ascii',newline='\n')
    print('Prepared',len(manifest['files']),'verified MR3A files')

if __name__=='__main__':
    parser=argparse.ArgumentParser()
    parser.add_argument('--source',type=Path)
    parser.add_argument('--maa',type=Path)
    parser.add_argument('--check',action='store_true',help='Read-only drift and graph integrity verification')
    parser.add_argument('--vendor-only',action='store_true',help='With --check, skip ignored staging directory checks')
    args=parser.parse_args()
    vendor=ROOT/'vendor/mr3a'
    if args.check:
        issues=check_vendor(vendor,source=args.source,check_staging=not args.vendor_only)
        if issues:
            for issue in issues:
                print('ERROR:',issue,file=sys.stderr)
            sys.exit(1)
        print('OK: vendor manifests, graph integrity' + (' and staging payload' if not args.vendor_only else '') + ' verified')
        sys.exit(0)
    if args.source: curate(args.source,vendor)
    if args.maa:
        for path in sorted(args.maa.rglob('*.py')):
            if 'bin' not in path.relative_to(args.maa).parts:
                copy(path,ROOT/'vendor/maafw/maa'/path.relative_to(args.maa))
        copy(ROOT/'.local/deps/maa-aarch64/LICENSE.md',ROOT/'vendor/maafw/MaaFramework-LICENSE.md')
        for path in sorted((ROOT/'.local/deps/licenses').glob('*.LICENSE')):
            copy(path,vendor/'licenses'/path.name)
        # License addition updates the deterministic manifest without changing upstream files.
        manifest=json.loads((vendor/'provenance.json').read_text('utf-8'))
        manifest['files']={str(p.relative_to(vendor)).replace('\\','/'):hashlib.sha256(p.read_bytes()).hexdigest()
                           for p in sorted(vendor.rglob('*')) if p.is_file() and p.name!='provenance.json'}
        write_json(vendor/'provenance.json',manifest)
        write_json(ROOT/'vendor/maafw/provenance.json',dict(version='5.12.2',source='https://pypi.org/project/maafw/5.12.2/',
          files={str(p.relative_to(ROOT/'vendor/maafw')).replace('\\','/'):hashlib.sha256(p.read_bytes()).hexdigest()
                 for p in sorted((ROOT/'vendor/maafw').rglob('*')) if p.is_file() and p.name!='provenance.json'}))
    prepare(vendor)
