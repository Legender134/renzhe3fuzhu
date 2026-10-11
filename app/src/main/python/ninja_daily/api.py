"""JSON-string entry points for the Java worker. stop() is concurrency safe."""
import json
import threading
import time
from copy import deepcopy
from pathlib import Path
from .catalog import load_catalog
from .policy import prepare_task,validate_request,village_reward_recovery
from .retry import retry_request
from .evidence import daily_result
from .budget import BudgetLedger, TASK_COSTS, resolve_resource_plan, validate_limits

_lock=threading.Lock()
_operation=threading.Lock()
_stop=threading.Event()
_state=dict(state='idle',task=None,message='就绪',results=[])
_engine=None
# If native cancellation fails, retain callback ownership and refuse further runs.
_quarantined=[]

def _json(value): return json.dumps(value,ensure_ascii=False)

def _publish(bridge=None,**fields):
    with _lock:
        _state.update(fields); value=_json(_state)
    if bridge:
        try: bridge.onStatus(value)
        except Exception: pass
    return value

def _begin_run(bridge,total,budget):
    with _lock:
        _state.clear()
        _state.update(state='running',task=None,task_name='',total=total,message='准备离线资源',results=[],budget=budget)
        value=_json(_state)
    if bridge:
        try: bridge.onStatus(value)
        except Exception: pass
    return value

def catalog(data_root):
    try: return _json(dict(tasks=load_catalog(data_root),version='5.12.2',source_commit='e0c17b978aa350da823721f7cbdc8b0b65620d46'))
    except Exception as exc: return _json(dict(tasks=[],error=str(exc)))

def status():
    with _lock: return _json(_state)

def stop():
    _stop.set()
    engine=_engine
    if engine:
        try: engine.stop()
        except Exception: pass

def _append_unstarted(items,results,reason):
    finished={row['id'] for row in results}
    for item in items:
        if item['id'] not in finished:
            if item['state']=='ready':
                results.append(dict(id=item['id'],name=item['name'],state='skipped',reason=reason,evidence=[],unstarted=True))
            else:
                results.append(dict(id=item['id'],name=item['name'],state=item['state'],reason=item['reason'],evidence=[]))

def retry(request_json,report_json):
    """Prepare a retry request only; an explicit caller action must run it."""
    try:
        request=retry_request(json.loads(request_json),json.loads(report_json))
        if request is None:
            return _json(dict(state='empty',message='上次运行没有失败、停止或未开始的项目。',candidates=[]))
        candidates=request['tasks']
        return _json(dict(state='ready',message='将重试%d项：%s'%(len(candidates),'、'.join(candidates)),
                          candidates=candidates,request=request))
    except Exception as exc:
        return _json(dict(state='failed',message='重试记录无效：'+str(exc),candidates=[]))

def dashboard(data_root,storage_root):
    try:
        from .journal import Journal
        return _json(Journal(storage_root,recover=False).dashboard(load_catalog(data_root)))
    except Exception as exc: return _json(dict(error=str(exc)))

def set_task_state(data_root,storage_root,task_id,state):
    if not _operation.acquire(False): return _json(dict(state='busy',message='运行期间不能修改任务状态'))
    try:
        if not any(x['id']==task_id for x in load_catalog(data_root)): raise ValueError('未知任务：'+task_id)
        from .journal import Journal
        value=Journal(storage_root,recover=False).set_task_state(task_id,state)
        return _json(dict(id=task_id,**value))
    except Exception as exc: return _json(dict(state='failed',message=str(exc)))
    finally: _operation.release()

def run(data_root,library_dir,bridge,request_json,storage_root=None):
    global _engine
    if not _operation.acquire(False): return _json(dict(state='busy',task=None,message='已有任务或诊断正在运行',results=[]))
    results=[]; items=[]; current=None; ledger=BudgetLedger({}); journal=None; run_meta=None; started=time.monotonic()
    lease=None; invitation=None; invitation_prepared=False
    try:
        _stop.clear()
        _begin_run(bridge,0,ledger.snapshot())
        if _quarantined: raise RuntimeError('先前引擎未停止，请重启应用')
        request=validate_request(json.loads(request_json))
        if request.get('block_invitations') and storage_root is None:
            raise ValueError('屏蔽邀请必须使用可持久化的恢复记录。')
        if storage_root is not None:
            from .invite_settings import InvitationLease
            lease=InvitationLease(storage_root)
            if lease.pending():invitation=dict(state='pending',restore_pending=True)
        resource_plan=resolve_resource_plan(request.get('options',{}))
        _publish(bridge,total=len(request['tasks']))
        deadline=started+request.get('time_limit_seconds',1200)
        if storage_root is not None:
            from .journal import Journal
            journal=Journal(storage_root); run_meta=journal.start_run(request)
            callback=lambda task,resource,amount:journal.reserve(run_meta['run_id'],task,resource,amount,request.get('daily_budgets',{}))
        else: callback=None
        ledger=BudgetLedger(request.get('budgets',{}),reserve_callback=callback,plan=resource_plan)
        items=[prepare_task(data_root,id_,request.get('options',{}).get(id_,{}),request.get('budgets',{}),resource_plan) for id_ in request['tasks']]
        for item in items:
            if item['id']=='shop' and item['state']=='ready' and journal is None:
                item.update(state='blocked',reason='商店购买必须使用可持久化的每日日志。')
        if journal and request.get('skip_completed'):
            for item in items:
                if journal.task_state(item['id'])['state']=='completed': item.update(state='skipped',reason='今日本地记录已完成。',journal_completed=True)
        _publish(bridge,state='running',task=None,task_name='',total=len(items),message='准备离线资源',results=[],budget=ledger.snapshot())
        from .runtime import Engine
        def invitation_step(command):
            global _engine
            nonlocal invitation
            _publish(bridge,message='屏蔽本轮组队邀请' if command=='begin' else '恢复组队邀请设置')
            _engine=Engine(data_root,library_dir,bridge,_stop,request.get('viewport'),
                           lambda name:_publish(bridge,message=name,budget=ledger.snapshot()),ledger=ledger,
                           deadline=deadline,day=run_meta['day'] if run_meta else None,
                           day_provider=journal.current_day if journal else None,journal=journal)
            invitation=_engine.invitation_settings(lease,command)
            _engine=None
            _publish(bridge,invitation_settings=invitation)
            if invitation['state']=='failed':raise RuntimeError('邀请设置：'+invitation['reason'])
        for item in items:
            if _stop.is_set() or bridge.isStopped() or time.monotonic()>=deadline or (journal and journal.current_day()!=run_meta['day']): break
            arena_observation = item['id']=='arena' and item.get('gameplay',{}).get('mode')=='objective_progress'
            if item['state']=='ready' and item['id'] in TASK_COSTS and not item.get('recovery_only') and not arena_observation:
                try:
                    ledger.available(item['id'])
                    if journal:
                        spec=ledger.task_plan(item['id'])
                        journal.available(run_meta['run_id'],item['id'],spec[0],spec[1],request.get('daily_budgets',{}))
                except ValueError as exc:
                    if item['id']=='village': village_reward_recovery(item,str(exc))
                    else: item.update(state='skipped',reason=str(exc))
            if item['state']!='ready':
                result=dict(id=item['id'],name=item['name'],state=item['state'],reason=item['reason'],evidence=[])
                if item.get('journal_completed'): result['journal_completed']=True
                results.append(result)
                if journal: journal.record_outcome(run_meta['run_id'],result)
                continue
            # Login/sign-in may need to reach HOME first. Every ordinary task
            # waits for pending restoration and this run's invitation setting.
            if not invitation_prepared and item['id']!='launch':
                if lease and lease.pending():invitation_step('restore')
                if request.get('block_invitations'):invitation_step('begin')
                invitation_prepared=True
            _publish(bridge,task=item['id'],task_name=item['name'],message=item['name'],results=deepcopy(results))
            current=item
            # Fresh native Resource/Tasker and callback state for EACH task.
            _engine=Engine(data_root,library_dir,bridge,_stop,request.get('viewport'),
                           lambda name:_publish(bridge,message=name,budget=ledger.snapshot()),ledger=ledger,
                           deadline=deadline,day=run_meta['day'] if run_meta else None,
                           day_provider=journal.current_day if journal else None,journal=journal)
            result=daily_result(_engine.execute(item)); results.append(result)
            # The task has an outcome even if persisting it fails.
            current=None
            if journal: journal.record_outcome(run_meta['run_id'],result)
            if result['state'] in ('failed','stopped'): break
            _engine=None
        limit_stop=time.monotonic()>=deadline or (journal and journal.current_day()!=run_meta['day'])
        final='stopped' if _stop.is_set() or bridge.isStopped() or limit_stop else ('failed' if any(x['state']=='failed' for x in results) else 'finished')
        if final=='finished' and lease and lease.pending():invitation_step('restore')
        reason='时间或每日边界已到，未开始此项。' if limit_stop else ('用户停止，未开始此项。' if final=='stopped' else '前项失败，未开始此项。')
        _append_unstarted(items,results,reason)
        journal_result=journal.finish_run(run_meta['run_id'],results,final,time.monotonic()-started) if journal else None
        fields=dict(state=final,task=None,message='运行结束',results=results,budget=ledger.snapshot())
        if invitation is not None:
            fields['invitation_settings']=dict(invitation,restore_pending=bool(lease.pending()))
        if journal:
            daily_limits=validate_limits(request.get('daily_budgets',{})); daily_reserved=journal.daily_snapshot(run_meta['day'])['reserved']
            fields.update(daily_budget=dict(limits=daily_limits,reserved=daily_reserved,
                                            remaining={k:daily_limits[k]-daily_reserved[k] for k in daily_limits}),journal=journal_result)
        return _publish(bridge,**fields)
    except Exception as exc:
        if _engine:
            try: _engine.stop()
            except Exception: pass
            _quarantined.append(_engine)
        failure_reason='用户停止' if _stop.is_set() else str(exc)
        if current:
            results.append(dict(id=current['id'],name=current['name'],state='stopped' if _stop.is_set() else 'failed',reason=failure_reason,evidence=[]))
        _append_unstarted(items,results,'运行已中断，未开始此项。')
        final='stopped' if _stop.is_set() else 'failed'
        fields=dict(state=final,task=None,message=failure_reason,results=results,budget=ledger.snapshot())
        if lease:
            try:fields['invitation_settings']=dict(invitation or {},restore_pending=bool(lease.pending()))
            except Exception:fields['invitation_settings']=dict(state='invalid_record',restore_pending=True)
        if journal and run_meta:
            try: fields['journal']=journal.finish_run(run_meta['run_id'],results,final,time.monotonic()-started)
            except Exception as journal_exc: fields['journal_error']=str(journal_exc)
        return _publish(bridge,**fields)
    finally:
        _engine=None; _operation.release()

def diagnose(data_root,library_dir,bridge):
    global _engine
    if not _operation.acquire(False): return _json(dict(state='busy',message='已有任务正在运行'))
    try:
        if _quarantined: raise RuntimeError('先前引擎未停止，请重启应用')
        _stop.clear()
        from .runtime import Engine
        _engine=Engine(data_root,library_dir,bridge,_stop)
        result=_engine.diagnose()
        result['capture_metrics']=_engine.session.capture_metrics
        return _json(dict(state='diagnosed',message='离线资源与截图已检查；主页识别不代表领奖完成。',**result))
    except Exception as exc:
        if _engine:
            try: _engine.stop('诊断失败')
            except Exception: pass
            _quarantined.append(_engine)
        return _json(dict(state='failed',message=str(exc),resource_loaded=_engine is not None,screenshot=False,home_recognized=False,
                         capture_metrics=getattr(getattr(_engine,'session',None),'capture_metrics',{})))
    finally:
        _engine=None; _operation.release()
