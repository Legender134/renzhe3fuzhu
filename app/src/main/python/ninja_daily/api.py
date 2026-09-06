"""JSON-string entry points for the Java worker. stop() is concurrency safe."""
import json
import threading
from copy import deepcopy
from pathlib import Path
from .catalog import load_catalog
from .policy import prepare_task,validate_request
from .retry import retry_request
from .budget import BudgetLedger, TASK_COSTS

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

def run(data_root,library_dir,bridge,request_json):
    global _engine
    if not _operation.acquire(False): return _json(dict(state='busy',task=None,message='已有任务或诊断正在运行',results=[]))
    results=[]; items=[]; current=None; ledger=BudgetLedger({})
    try:
        if _quarantined: raise RuntimeError('先前引擎未停止，请重启应用')
        _stop.clear()
        request=validate_request(json.loads(request_json))
        ledger=BudgetLedger(request.get('budgets',{}))
        items=[prepare_task(data_root,id_,request.get('options',{}).get(id_,{}),request.get('budgets',{})) for id_ in request['tasks']]
        _publish(bridge,state='running',task=None,task_name='',total=len(items),message='准备离线资源',results=[],budget=ledger.snapshot())
        from .runtime import Engine
        for item in items:
            if _stop.is_set() or bridge.isStopped(): break
            if item['state']=='ready' and item['id'] in TASK_COSTS:
                try: ledger.available(item['id'])
                except ValueError as exc: item.update(state='skipped',reason=str(exc))
            if item['state']!='ready':
                results.append(dict(id=item['id'],name=item['name'],state=item['state'],reason=item['reason'],evidence=[]))
                continue
            _publish(bridge,task=item['id'],task_name=item['name'],message=item['name'],results=deepcopy(results))
            current=item
            # Fresh native Resource/Tasker and callback state for EACH task.
            _engine=Engine(data_root,library_dir,bridge,_stop,request.get('viewport'),
                           lambda name:_publish(bridge,message=name,budget=ledger.snapshot()),ledger=ledger)
            result=_engine.execute(item); results.append(result)
            current=None
            if result['state'] in ('failed','stopped'): break
            _engine=None
        final='stopped' if _stop.is_set() or bridge.isStopped() else ('failed' if any(x['state']=='failed' for x in results) else 'finished')
        _append_unstarted(items,results,'用户停止，未开始此项。' if final=='stopped' else '前项失败，未开始此项。')
        return _publish(bridge,state=final,task=None,message='运行结束',results=results,budget=ledger.snapshot())
    except Exception as exc:
        if _engine:
            try: _engine.stop()
            except Exception: pass
            _quarantined.append(_engine)
        if current:
            results.append(dict(id=current['id'],name=current['name'],state='stopped' if _stop.is_set() else 'failed',reason=str(exc),evidence=[]))
        _append_unstarted(items,results,'运行已中断，未开始此项。')
        return _publish(bridge,state='stopped' if _stop.is_set() else 'failed',task=None,message=str(exc),results=results,budget=ledger.snapshot())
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
