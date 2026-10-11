"""Source-bound navigation from a failed match; no new battle or reward claim."""
from datetime import datetime
from pathlib import PurePosixPath
import hashlib
import json
import os
import re

from .visual_flow import FlowStopped
from . import three_v_three_results

STEPS=('3v3_notice_continue','3v3_progress_continue','3v3_personal_continue','3v3_dismiss')


def _write(path, data):
    temp=path.with_suffix('.tmp')
    with temp.open('w',encoding='utf8') as stream:
        json.dump(data,stream,ensure_ascii=False);stream.flush();os.fsync(stream.fileno())
    os.replace(temp,path)


def _source(flow):
    journal=flow.journal;data=journal.data;active=data.get('active_run') or {}
    if '3v3' not in active.get('request',{}).get('tasks',[]):
        raise FlowStopped('3v3结果恢复未选择对应任务。')
    lease=json.loads((journal.root/'invitation-settings.json').read_text('utf8'))
    if (lease.get('version')!=1 or lease.get('pending') is not True
            or type(lease.get('original')) is not bool):
        raise FlowStopped('3v3结果恢复缺少未恢复的邀请记录。')
    source=None;row=None
    for run in reversed(data.get('recent_runs',[])):
        rows=[r for r in run.get('results',[]) if r.get('id')=='3v3']
        if len(rows)!=1:continue
        counts=[e for e in rows[0].get('evidence',[]) if e.get('kind')=='run_counts']
        if not counts or counts[-1].get('started_runs',0)==0:continue
        source=run;row=rows[0];break
    if (source is None or source.get('day')!=active.get('day')
            or source.get('state') not in ('failed','stopped')
            or row.get('state') not in ('failed','stopped')
            or type(counts[-1].get('started_runs')) is not int
            or counts[-1]['started_runs']!=1
            or type(counts[-1].get('completed_runs')) is not int
            or counts[-1]['completed_runs']!=0):
        raise FlowStopped('3v3结果恢复缺少唯一未完成来源，未继续。')
    run_id=source.get('run_id','')
    if not re.fullmatch(r'[a-f0-9]{32}',run_id):
        raise FlowStopped('3v3结果恢复来源身份无效。')
    evidence=row.get('evidence',[])
    controls=[e for e in evidence if e.get('kind')=='basic_attempts']
    if (len(controls)!=1 or controls[0].get('map') not in ('樱之谷','暗之狱','鸦之巢','雾隐湖','炎之窟')
            or not any(type(n) is int and n>0 for n in controls[0].get('attempts',{}).values())):
        raise FlowStopped('3v3结果恢复缺少来源战斗控制证明。')
    diagnostics=[e for e in evidence if e.get('kind')=='diagnostic' and e.get('name')=='玩法_last_frame']
    if len(diagnostics)!=1:
        raise FlowStopped('3v3结果恢复缺少唯一来源诊断帧。')
    diagnostic=diagnostics[0];rel=PurePosixPath(diagnostic.get('path',''))
    if (diagnostic.get('run_id')!=run_id or len(rel.parts)!=2 or rel.parts[0]!='diagnostics'
            or not re.fullmatch(run_id+r'-[a-f0-9]{32}\.png',rel.name)):
        raise FlowStopped('3v3结果恢复诊断身份或路径无效。')
    if not (datetime.fromisoformat(source['started_at'])<=datetime.fromisoformat(diagnostic['created_at'])
            <=datetime.fromisoformat(source['finished_at'])):
        raise FlowStopped('3v3结果恢复诊断时间不属于来源。')
    raw=(journal.root/str(rel)).read_bytes()
    sha=hashlib.sha256(raw).hexdigest()
    if sha!=diagnostic.get('sha256'):
        raise FlowStopped('3v3结果恢复诊断内容已变化。')
    import cv2
    import numpy as np
    image=cv2.imdecode(np.frombuffer(raw,np.uint8),cv2.IMREAD_COLOR)
    if image is None or image.shape[:2]!=(720,1280):
        raise FlowStopped('3v3结果恢复诊断不是原始规范帧。')
    # A source file never authorizes a gesture. Only its full six-part
    # spectator identity establishes which stopped match may navigate.
    flow.session.ready()
    proof=flow.recognize('玩法_3v3_spectator',image)
    flow.session.ready()
    if getattr(proof,'hit',None) is not True:
        raise FlowStopped('3v3来源诊断缺少完整观战身份。')
    return run_id,sha


def recover_navigation(flow):
    source,sha=_source(flow)
    path=flow.journal.root/('3v3-result-recovery-'+source+'.json')
    record=dict(version=1,source_run=source,diagnostic_sha256=sha,
                attempted=[],acknowledged=[],status='pending')
    if path.exists():
        record=json.loads(path.read_text('utf8'))
        if (set(record)!={'version','source_run','diagnostic_sha256','attempted','acknowledged','status'}
                or type(record['version']) is not int or record['version']!=1 or record['source_run']!=source
                or record['diagnostic_sha256']!=sha or record['status']!='pending'
                or not isinstance(record['attempted'],list) or not isinstance(record['acknowledged'],list)
                or any(n not in STEPS for n in record['attempted'])
                or len(record['attempted'])!=len(set(record['attempted']))
                or any(n not in record['attempted'] for n in record['acknowledged'])
                or len(record['acknowledged'])!=len(set(record['acknowledged']))):
            raise FlowStopped('3v3结果恢复记录未知或已完成，未重复继续。')
    else:_write(path,record)
    original_act=flow.act
    def act(name,*args,**kwargs):
        if name not in STEPS:raise FlowStopped('3v3结果恢复动作不属于原结果链。')
        if name in record['attempted']:
            raise FlowStopped('3v3结果恢复已尝试该步骤，未重复点击。')
        record['attempted'].append(name);_write(path,record)
        done=original_act(name,*args,**kwargs)
        if done:
            record['acknowledged'].append(name);_write(path,record)
        return done
    flow.act=act
    original=getattr(flow.session,'deadline',None)
    end=min(flow.now()+45,original if original is not None else float('inf'))
    flow.session.deadline=end
    try:
        three_v_three_results.advance(flow,end,battle_seen=True,navigation_only=True)
        three_v_three_results.finish(flow)
        flow.act=original_act
        flow.home('3v3');flow.capture();flow.require('home');flow.session.ready()
    finally:
        flow.act=original_act;flow.session.deadline=original
    record['status']='completed';_write(path,record)
    flow.evidence.append(dict(name='玩法_3v3_result_recovery',kind='navigation',success=True,
        source_run=source,new_battle=False,completed_runs=0,reward_claimed=False,
        acknowledged=list(record['acknowledged']),returned_home=True))
