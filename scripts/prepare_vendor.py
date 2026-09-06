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

ROOT = Path(__file__).resolve().parents[1]
COMMIT = 'e0c17b978aa350da823721f7cbdc8b0b65620d46'
PIPELINES = ['免费召唤','领取饭团','领取邮件','忍阶任务','领取战令','领取奖励',
             '小屋修炼','通灵巡逻','back','Default_on_error']

def write_json(path, value):
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(value,ensure_ascii=False,indent=2)+'\n',encoding='utf-8')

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
        '启动游戏entry':node(next_=['启动游戏到了主页面','离线启动登录','离线启动签到领取','离线启动签到首日领取','离线启动签到关闭'],timeout=30000),
        '启动游戏到了主页面':node(home,stop),
        '离线启动登录':node(visual(launch,'点击登录'),click,['启动游戏entry'],max_hit=1,post_delay=1500),
        '离线启动签到页面':node(visual(launch,'每日签到')),
        '离线启动签到上层勾勾':node(visual(launch,'识别上层勾勾')),
        '离线启动签到没有上层勾勾':node(visual(launch,'识别上层勾勾'),inverse=True),
        '离线启动签到没有右侧勾勾':node(visual(launch,'最右侧有勾勾'),inverse=True),
        '离线启动签到领取':node(both('离线启动签到页面','离线启动签到上层勾勾','离线启动签到没有右侧勾勾',box=1),
            deepcopy(launch['识别上层勾勾']['action']),['离线启动签到奖励确认'],max_hit=1),
        '离线启动签到首日领取':node(both('离线启动签到页面','离线启动签到没有上层勾勾','离线启动签到没有右侧勾勾'),
            deepcopy(launch['上层没有勾勾则点左上角']['action']),['离线启动签到奖励确认'],max_hit=1),
        '离线启动奖励标题':node(ocr([350,120,580,210],r'^(?:获得奖励|恭喜获得)$')),
        '离线启动奖励确定字样':node(ocr([519,596,241,95],r'^确定$')),
        '离线启动签到奖励确认':node(both('离线启动奖励标题','离线启动奖励确定字样',box=1),click,
            ['离线启动签到关闭','启动游戏到了主页面']),
        '离线启动签到叉叉':node({'type':'TemplateMatch','param':{'roi':[833,5,440,441],
            'template':['叉叉0.png','叉叉1.png','叉叉2.png','叉叉3.png'],'green_mask':True}}),
        '离线启动签到关闭':node(both('离线启动签到页面','离线启动签到叉叉',box=1),click,['启动游戏到了主页面'],max_hit=1),
    }
    q={
        '老板娘问答entry':node(next_=['离线问答页面','离线问答入口','离线问答进入竞技场','离线问答进入决斗场']),
        '离线问答主页':node(home),
        '离线问答决斗场图标':node(visual(arena,'点击决斗场_jjc')),
        '离线问答进入决斗场':node(both('离线问答主页','离线问答决斗场图标',box=1),
            deepcopy(arena['点击决斗场_jjc']['action']),['离线问答进入竞技场']),
        '离线问答决斗场页面':node(visual(arena,'进入了决斗场_jjc')),
        '离线问答竞技场图标':node(visual(arena,'点击竞技场')),
        '离线问答进入竞技场':node(both('离线问答决斗场页面','离线问答竞技场图标',box=1),click,['离线问答入口']),
        '离线问答入口':node(ocr([1011,47,154,70],r'^老板娘问答$'),click,['离线问答页面'],max_hit=1),
        '离线问答页面':node(visual(arena,'老板娘问答页面'),next_=[
            '离线问答奖励确认','离线问答领取奖励','离线问答全部答完','离线问答准备好了','离线问答题目就绪']),
        '离线问答准备字样':node(ocr([849,406,270,94],r'^准备好了$')),
        '离线问答准备好了':node(both('离线问答页面','离线问答准备字样',box=1),click,['离线问答题目就绪'],max_hit=1),
        '离线问答题号':node(ocr([404,87,831,213],r'第\s*(?:10|[1-9])\s*/\s*10\s*问')),
        '离线问答题目就绪':node(both('离线问答页面','离线问答题号'),next_=['离线问答选择答案'],post_delay=500),
        '离线问答题目OCR':node(visual(arena,'问答_题目OCR')),
        '离线问答选项OCR':node(visual(arena,'问答_选项OCR')),
        '离线问答选择答案':node({'type':'Custom','param':{'custom_recognition':'OfflineQuizAnswer'}},click,
            ['离线问答任务出错','离线问答回答正确'],post_delay=1000),
        '离线问答任务出错':node(visual(arena,'老板娘问答回答错误'),stop),
        '离线问答回答正确':node(visual(arena,'老板娘问答回答正确'),next_=['离线问答页面'],post_delay=1000),
        '离线问答完成字样':node(ocr([590,225,450,65],r'.*全部答完了.*')),
        '离线问答全部答完':node(both('离线问答页面','离线问答完成字样'),next_=['离线问答退出']),
        '离线问答返回图标':node(visual(arena,'问答退出')),
        '离线问答退出':node(both('离线问答页面','离线问答返回图标',box=1),click,['离线问答退出完成']),
        '离线问答退出完成':node(visual(arena,'老板娘问答图标'),stop),
        '离线问答领取字样':node(ocr([877,401,232,105],r'^领取奖励$')),
        '离线问答领取奖励':node(both('离线问答页面','离线问答领取字样',box=1),click,['离线问答奖励确认'],max_hit=1),
        '离线问答奖励标题':node(ocr([350,65,580,150],r'^(?:获得奖励|恭喜获得)$')),
        '离线问答确定字样':node(ocr([533,604,211,79],r'^确定$')),
        '离线问答奖励确认':node(both('离线问答页面','离线问答奖励标题','离线问答确定字样',box=2),click,['离线问答页面']),
    }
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
    for name,graph in dict(free_graphs(source),**resource_graphs(source)).items():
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
    (vendor/'callbacks.py').write_text(curated_callbacks(source),encoding='utf-8')
    write_json(vendor/'provenance.json',dict(project='MR3A',
        source='https://github.com/originalsage/MR3A',commit=COMMIT,license='MIT',
        changes=['Curated 10 original pipeline files plus two explicit local free startup/quiz graphs and referenced images',
                 'Startup/quiz recognizers derive from upstream startup/arena definitions; no original edges or learning modules imported',
                 '409-row resource/data/老板娘问答.json copied byte-for-byte; runtime matching is local exact-only and read-only',
                 'Only Count and ResetCount callbacks retained; decorators use in-process registry',
                 'Runtime policy removes broad paid, gift, consumption and unsafe branch execution',
                 'Three closed budget custom-action entries use exact current-frame price/currency/target checks and shared run reservations',
                 'Local neutral resource UI crops and normalized coordinates documented in local-ui-origin.json; full account frames excluded',
                 'Post-consumption receipt predicates are conservative candidates without recorded positive device validation'],
        files={str(p.relative_to(vendor)).replace('\\','/'):hashlib.sha256(p.read_bytes()).hexdigest()
               for p in sorted(vendor.rglob('*')) if p.is_file() and p.name!='provenance.json'}))

def prepare(vendor):
    manifest=json.loads((vendor/'provenance.json').read_text('utf-8'))
    for name,digest in manifest['files'].items():
        if hashlib.sha256((vendor/name).read_bytes()).hexdigest()!=digest: raise ValueError('Vendor hash mismatch: '+name)
    target=ROOT/'app/src/main/assets/mr3a'
    for path in sorted(vendor.rglob('*')):
        if path.is_file() and path.name!='callbacks.py': copy(path,target/path.relative_to(vendor))
    # Maa validates the entire imported graph before per-task overrides. Remove the
    # aggregate's unavailable branches at preparation, preserving originals in vendor.
    sys.path.insert(0,str(ROOT/'app/src/main/python'))
    from ninja_daily.policy import guard_overrides
    for path in sorted((target/'resource/pipeline').glob('*.json')):
        graph=json.loads(path.read_text('utf-8'))
        protected=guard_overrides({})
        for name in list(graph):
            if name in protected: graph[name].update(protected[name])
            if name.startswith('领取奖励_') and name not in {'领取奖励_领取邮件','领取奖励_忍阶任务','领取奖励_领取战令'}:
                graph[name].update(enabled=False,next=[])
        if '确定碎片' in graph:
            for name in ('小屋取消继续修炼','小屋继续修炼提示','小屋继续修炼取消字样'):
                graph[name]=protected[name]
        if 'back' in graph:
            for name in ('收起悬赏邀请','悬赏邀请标题','悬赏邀请来自好友','悬赏邀请白色收起标签','悬赏邀请黑色上箭头'):
                graph[name]=protected[name]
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
        for path in bindings.glob('*.md'): copy(path,target/'licenses'/path.name)
    # Bind Android's private extraction cache to the exact shipped resource tree.
    digest=hashlib.sha256()
    for path in sorted(target.rglob('*'),key=lambda p:p.relative_to(target).as_posix()):
        if path.is_file() and 'logs' not in path.relative_to(target).parts:
            digest.update(path.relative_to(target).as_posix().encode('utf-8')+b'\0')
            digest.update(hashlib.sha256(path.read_bytes()).digest())
    (target.parent/'mr3a-payload.sha256').write_text(digest.hexdigest()+'\n',encoding='ascii')
    print('Prepared',len(manifest['files']),'verified MR3A files')

if __name__=='__main__':
    parser=argparse.ArgumentParser(); parser.add_argument('--source',type=Path)
    parser.add_argument('--maa',type=Path); args=parser.parse_args()
    vendor=ROOT/'vendor/mr3a'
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
