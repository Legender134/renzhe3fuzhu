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
    images=source/'assets/resource/image'
    for name in sorted(templates):
        matches=list(images.rglob(name))
        if len(matches)!=1: raise ValueError('Missing/ambiguous template: '+name)
        copy(matches[0],vendor/'resource/image'/name)
    for path in sorted((source/'assets/MaaCommonAssets/OCR/ppocr_v5/zh_cn').iterdir()):
        if path.is_file(): copy(path,vendor/'resource/model/ocr'/path.name)
    (vendor/'callbacks.py').write_text(curated_callbacks(source),encoding='utf-8')
    write_json(vendor/'provenance.json',dict(project='MR3A',
        source='https://github.com/originalsage/MR3A',commit=COMMIT,license='MIT',
        changes=['Curated 10 pipeline files and their referenced images',
                 'Only Count and ResetCount callbacks retained; decorators use in-process registry',
                 'Runtime policy removes paid, gift, consumption and unsafe branch execution'],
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
