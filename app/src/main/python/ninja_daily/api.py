"""JSON-string entry points for the Java worker. stop() is concurrency safe."""
import _thread
import json
import threading
import time
from copy import deepcopy
from pathlib import Path
from .catalog import load_catalog
from .policy import prepare_task,validate_request,village_reward_recovery
from .reason_codes import infer_reason_code
from .retry import retry_request
from .evidence import daily_result
from .budget import BudgetLedger, TASK_COSTS, resolve_resource_plan, validate_limits
from .bridge_controller import query_stopped_bounded
from .storage_janitor import cleanup_daily_storage

_lock=threading.Lock()
_operation=threading.Lock()
_stop_state_lock=threading.Lock()
_stop=threading.Event()
_state=dict(state='idle',task=None,message='就绪',results=[])
_engine=None
# If native cancellation fails, retain callback ownership and refuse further runs.
_quarantined=[]

def _json(value): return json.dumps(value,ensure_ascii=False)

def _detach_exc(exc):
    stack=[exc]
    seen=set()
    while stack:
        cur=stack.pop()
        if cur is None or id(cur) in seen:
            continue
        seen.add(id(cur))
        try: cur.__traceback__=None
        except Exception: pass
        ctx=getattr(cur,'__context__',None)
        if ctx is not None: stack.append(ctx)
        cause=getattr(cur,'__cause__',None)
        if cause is not None: stack.append(cause)
        subs=getattr(cur,'exceptions',None)
        if isinstance(subs,(tuple,list)):
            stack.extend(subs)

def _needs_quarantine(engine,default=True):
    try:
        checker=getattr(engine,'needs_quarantine',None)
        return bool(checker()) if callable(checker) else default
    except Exception:
        return True

def _release_engine(engine):
    if engine is None: return
    release=getattr(engine,'release_sink',None)
    if callable(release):
        try:
            if release() is False:
                _quarantine(engine)
        except Exception:
            _quarantine(engine)

def _quarantine(engine):
    if engine is None: return
    session=getattr(engine,'session',None)
    blocker=getattr(session,'block_gestures',None)
    if callable(blocker):
        try: blocker('引擎已隔离，禁止继续操作')
        except Exception: pass
    if engine not in _quarantined:
        _quarantined.append(engine)

def _finalize_engine(engine,default_quarantine=False):
    if engine is None: return
    closer=getattr(engine,'try_close',None)
    if callable(closer):
        try:
            closed=bool(closer(5))
        except Exception:
            closed=False
        if closed:
            _release_engine(engine)
        else:
            _quarantine(engine)
        return
    if _needs_quarantine(engine,default=default_quarantine):
        _quarantine(engine)
    else:
        _release_engine(engine)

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

def _stop_and_finalize_engine(engine,reason='引擎已停止',default_quarantine=True):
    if engine is None: return
    combined=getattr(engine,'stop_and_try_close',None)
    if callable(combined):
        try:
            closed=bool(combined(reason,5))
        except Exception:
            closed=False
        if closed:
            _release_engine(engine)
        else:
            _quarantine(engine)
        return
    try: engine.stop()
    except Exception: pass
    _finalize_engine(engine,default_quarantine=default_quarantine)

def _api_stop_deadline():
    if _stop.is_set():
        stopped_at=getattr(_stop,'_stopped_at',None)
        if (getattr(_stop,'_stopped_clock',None) is time.monotonic
                and isinstance(stopped_at,(int,float)) and stopped_at<=time.monotonic()):
            return stopped_at+5.0
    return None

def _bridge_stopped_status(bridge,deadline=None,swallow_errors=False):
    if _stop.is_set():
        return True,False
    fn=getattr(bridge,'isStopped',None)
    if not callable(fn):
        expired=deadline is not None and time.monotonic()>=deadline
        return False,expired
    end=deadline if deadline is not None else (time.monotonic()+5.0 if swallow_errors else None)
    return query_stopped_bounded(
        fn,
        stop_event=_stop,
        deadline=end,
        stop_deadline_fn=_api_stop_deadline,
        swallow_errors=swallow_errors,
        check_deadline_before_enqueue=True,
        report_expired=True,
    )

def _bridge_stopped(bridge,deadline=None,swallow_errors=False,check_deadline_before_enqueue=True):
    if _stop.is_set():
        return True
    fn=getattr(bridge,'isStopped',None)
    if not callable(fn):
        return False
    end=deadline if deadline is not None else (time.monotonic()+5.0 if swallow_errors else None)
    return query_stopped_bounded(
        fn,
        stop_event=_stop,
        deadline=end,
        stop_deadline_fn=_api_stop_deadline,
        swallow_errors=swallow_errors,
        check_deadline_before_enqueue=check_deadline_before_enqueue,
    )

def _finish_journal_quarantined(journal,run_id,results,final,elapsed,timeout=0.2):
    """Flush a quarantined run off-thread with a short real-time bound after _operation is released."""
    done_lock=_thread.allocate_lock()
    done_lock.acquire()
    out=[None]
    err=[None]
    def _worker():
        try:
            out[0]=journal.finish_run(run_id,results,final,elapsed,nonblocking=True)
        except BaseException as exc:
            _detach_exc(exc)
            err[0]=str(exc)
        finally:
            try: done_lock.release()
            except RuntimeError: pass
    try:
        _thread.start_new_thread(_worker,())
    except BaseException as exc:
        _detach_exc(exc)
        return None,str(exc)
    if done_lock.acquire(timeout=timeout):
        done_lock.release()
        return out[0],err[0]
    return None,'日志写入超时，将在重启后恢复'

def _clear_stop_state():
    with _stop_state_lock:
        _stop.clear()
        try:
            _stop._stopped_at=None
            _stop._stopped_clock=None
        except Exception: pass

def stop():
    with _stop_state_lock:
        if not _stop.is_set():
            try:
                _stop._stopped_at=time.monotonic()
                _stop._stopped_clock=time.monotonic
            except Exception: pass
            _stop.set()
    engine=_engine
    if engine:
        try:
            stopper=getattr(engine,'stop_async',None)
            if callable(stopper): stopper()
            else: engine.stop()
        except Exception: pass

def _new_run_telemetry():
    return {
        'engine_init_count': 0,
        'engine_init_total_ms': 0.0,
        'engine_init_max_ms': 0.0,
        'engine_inits': [],
        'capture_count': 0,
        'capture_total_ms': 0.0,
        'capture_max_total_ms': 0.0,
        'capture_max_bridge_ms': 0.0,
        'capture_max_decode_ms': 0.0,
        'capture_max_resize_ms': 0.0,
        'capture_max_java_callback_ms': -1.0,
        'capture_max_java_encode_ms': -1.0,
        'recent_frames': [],
    }


def _record_engine_telemetry(acc, engine, task_id=None):
    if engine is None:
        return
    init_m = getattr(engine, 'init_metrics', None)
    if isinstance(init_m, dict) and init_m:
        total_ms = float(init_m.get('total_ms', 0.0) or 0.0)
        acc['engine_init_count'] += 1
        acc['engine_init_total_ms'] = round(acc['engine_init_total_ms'] + total_ms, 2)
        if total_ms > acc['engine_init_max_ms']:
            acc['engine_init_max_ms'] = round(total_ms, 2)
        entry = dict(init_m)
        if task_id is not None:
            entry['task'] = task_id
        acc['engine_inits'].append(entry)
    snap_fn = getattr(getattr(engine, 'session', None), 'telemetry_snapshot', None)
    if callable(snap_fn):
        try:
            snap = snap_fn()
        except Exception:
            snap = None
        if isinstance(snap, dict) and snap.get('count', 0) > 0:
            cnt = int(snap['count'])
            acc['capture_count'] += cnt
            acc['capture_total_ms'] = round(acc['capture_total_ms'] + float(snap.get('avg_total_ms', 0.0)) * cnt, 2)
            for src, dst in (
                ('max_total_ms', 'capture_max_total_ms'),
                ('max_bridge_ms', 'capture_max_bridge_ms'),
                ('max_decode_ms', 'capture_max_decode_ms'),
                ('max_resize_ms', 'capture_max_resize_ms'),
                ('max_java_callback_ms', 'capture_max_java_callback_ms'),
                ('max_java_encode_ms', 'capture_max_java_encode_ms'),
            ):
                val = snap.get(src)
                if isinstance(val, (int, float)) and not isinstance(val, bool) and float(val) > acc[dst]:
                    acc[dst] = round(float(val), 2)
            frames = snap.get('recent_frames')
            if isinstance(frames, list) and frames:
                acc['recent_frames'] = (acc['recent_frames'] + frames)[-16:]


def _finalize_run_telemetry(acc):
    out = dict(acc)
    cnt = out['capture_count']
    out['capture_avg_total_ms'] = round(out['capture_total_ms'] / cnt, 2) if cnt else 0.0
    return out


def _append_unstarted(items,results,reason):
    finished={row['id'] for row in results}
    for item in items:
        if item['id'] not in finished:
            if item['state']=='ready':
                results.append(dict(id=item['id'],name=item['name'],state='skipped',reason=reason,evidence=[],unstarted=True))
            else:
                row=dict(id=item['id'],name=item['name'],state=item['state'],reason=item['reason'],evidence=[])
                if item.get('journal_completed'): row['journal_completed']=True
                results.append(row)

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
    op_held=True
    def _release_op():
        nonlocal op_held
        if op_held:
            op_held=False
            _operation.release()
    results=[]; items=[]; current=None; ledger=BudgetLedger({}); journal=None; run_meta=None; started=time.monotonic()
    deadline=None; lease=None; invitation=None; invitation_prepared=False; run_total=0; owned_engine=None
    run_telemetry=_new_run_telemetry()
    try:
        if _quarantined:
            payload=dict(state='failed',task=None,task_name='',total=0,
                         message='先前引擎未停止，请重启应用',results=[],budget=ledger.snapshot())
            value=_json(payload)
            if bridge:
                try: bridge.onStatus(value)
                except Exception: pass
            return value
        _clear_stop_state()
        _begin_run(bridge,0,ledger.snapshot())
        request=validate_request(json.loads(request_json))
        if request.get('block_invitations') and storage_root is None:
            raise ValueError('屏蔽邀请必须使用可持久化的恢复记录。')
        if storage_root is not None:
            from .invite_settings import InvitationLease
            lease=InvitationLease(storage_root)
            if lease.pending():invitation=dict(state='pending',restore_pending=True)
        resource_plan=resolve_resource_plan(request.get('options',{}))
        run_total=len(request['tasks'])
        _publish(bridge,total=run_total)
        deadline=started+request.get('time_limit_seconds',1200)
        if storage_root is not None:
            from .journal import Journal
            journal=Journal(storage_root); run_meta=journal.start_run(request)
            callback=lambda task,resource,amount:journal.reserve(run_meta['run_id'],task,resource,amount,request.get('daily_budgets',{}))
        else: callback=None
        ledger=BudgetLedger(request.get('budgets',{}),reserve_callback=callback,plan=resource_plan)
        items=[prepare_task(data_root,id_,request.get('options',{}).get(id_,{}),request.get('budgets',{}),resource_plan) for id_ in request['tasks']]
        run_total=len(items)
        for item in items:
            if item['id']=='shop' and item['state']=='ready' and journal is None:
                item.update(state='blocked',reason='商店购买必须使用可持久化的每日日志。')
        if journal and request.get('skip_completed'):
            for item in items:
                if journal.task_state(item['id'])['state']=='completed': item.update(state='skipped',reason='今日本地记录已完成。',journal_completed=True)
        _publish(bridge,state='running',task=None,task_name='',total=run_total,message='准备离线资源',results=[],budget=ledger.snapshot())
        from .runtime import Engine
        def _should_halt_run():
            if _stop.is_set():
                return True
            if journal and journal.current_day()!=run_meta['day']:
                return True
            br_stop,br_exp=_bridge_stopped_status(bridge,deadline=deadline)
            return br_stop or br_exp
        def invitation_step(command):
            global _engine
            nonlocal invitation, owned_engine
            if _quarantined: raise RuntimeError('先前引擎未停止，请重启应用')
            _publish(bridge,message='屏蔽本轮组队邀请' if command=='begin' else '恢复组队邀请设置')
            if _should_halt_run():
                return False
            owned_engine=Engine(data_root,library_dir,bridge,_stop,request.get('viewport'),
                                lambda name:_publish(bridge,message=name,budget=ledger.try_snapshot()),ledger=ledger,
                                deadline=deadline,day=run_meta['day'] if run_meta else None,
                                day_provider=journal.current_day if journal else None,journal=journal)
            _engine=owned_engine
            if _should_halt_run():
                engine=owned_engine; owned_engine=None
                if _engine is engine: _engine=None
                _finalize_engine(engine,default_quarantine=False); engine=None
                if _quarantined: raise RuntimeError('先前引擎未停止，请重启应用')
                return False
            invitation=owned_engine.invitation_settings(lease,command)
            _record_engine_telemetry(run_telemetry,owned_engine,'invitation:'+str(command))
            engine=owned_engine; owned_engine=None
            if _engine is engine: _engine=None
            _finalize_engine(engine,default_quarantine=False); engine=None
            _publish(bridge,invitation_settings=invitation)
            if _quarantined: raise RuntimeError('先前引擎未停止，请重启应用')
            if invitation['state']=='failed':raise RuntimeError('邀请设置：'+invitation['reason'])
            return True
        for item in items:
            if _quarantined: raise RuntimeError('先前引擎未停止，请重启应用')
            if _should_halt_run(): break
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
            invitation_ran=False
            if not invitation_prepared and item['id']!='launch':
                if lease and lease.pending():
                    invitation_ran=True
                    if not invitation_step('restore'): break
                if request.get('block_invitations'):
                    invitation_ran=True
                    if not invitation_step('begin'): break
                invitation_prepared=True
            if _quarantined: raise RuntimeError('先前引擎未停止，请重启应用')
            if invitation_ran and _should_halt_run(): break
            _publish(bridge,task=item['id'],task_name=item['name'],message=item['name'],results=deepcopy(results))
            if (_stop.is_set()
                    or (journal and journal.current_day()!=run_meta['day'])
                    or time.monotonic()>=deadline
                    or _stop.is_set()):
                break
            current=item
            # Fresh native Resource/Tasker and callback state for EACH task.
            owned_engine=Engine(data_root,library_dir,bridge,_stop,request.get('viewport'),
                                lambda name:_publish(bridge,message=name,budget=ledger.try_snapshot()),ledger=ledger,
                                deadline=deadline,day=run_meta['day'] if run_meta else None,
                                day_provider=journal.current_day if journal else None,journal=journal)
            _engine=owned_engine
            if (_stop.is_set() or (journal and journal.current_day()!=run_meta['day'])
                    or (getattr(owned_engine,'_stop_lock',None) is not None and _should_halt_run())):
                engine=owned_engine; owned_engine=None
                if _engine is engine: _engine=None
                _finalize_engine(engine,default_quarantine=False); engine=None
                current=None
                break
            if journal and callable(getattr(journal,'mark_task_started',None)):
                journal.mark_task_started(run_meta['run_id'],item['id'])
            raw=owned_engine.execute(item)
            _record_engine_telemetry(run_telemetry,owned_engine,item['id'])
            engine=owned_engine; owned_engine=None
            if _engine is engine: _engine=None
            _finalize_engine(engine,default_quarantine=False); engine=None
            result=daily_result(raw)
            if result.get('state')=='failed' and 'reason_code' not in result:
                code=infer_reason_code(result.get('reason',''),item['id'])
                if code:
                    result=dict(result,reason_code=code)
            results.append(result)
            # The task has an outcome even if persisting it fails.
            current=None
            if _quarantined: break
            if journal: journal.record_outcome(run_meta['run_id'],result)
            if result['state'] in ('failed','stopped'): break
        real_quarantine=any(callable(getattr(q,'needs_quarantine',None)) for q in _quarantined)
        if real_quarantine:
            limit_stop=False
            final='failed'
        else:
            day_crossed=bool(journal and journal.current_day()!=run_meta['day'])
            if _stop.is_set():
                limit_stop=day_crossed
                final='stopped'
            elif day_crossed:
                limit_stop=True
                final='stopped'
            else:
                br_stop,br_exp=_bridge_stopped_status(bridge,deadline=deadline)
                limit_stop=br_exp or (not br_stop and time.monotonic()>=deadline)
                if _stop.is_set():
                    br_stop=True
                    limit_stop=False
                final='stopped' if (br_stop or limit_stop) else ('failed' if any(x['state']=='failed' for x in results) else 'finished')
        if final=='finished' and not _quarantined and lease and lease.pending():
            invitation_step('restore')
            real_quarantine=any(callable(getattr(q,'needs_quarantine',None)) for q in _quarantined)
            if real_quarantine or _quarantined:
                limit_stop=False
                final='failed'
            else:
                day_crossed=bool(journal and journal.current_day()!=run_meta['day'])
                if _stop.is_set():
                    limit_stop=day_crossed
                    final='stopped'
                elif day_crossed:
                    limit_stop=True
                    final='stopped'
                else:
                    br_stop,br_exp=_bridge_stopped_status(bridge,deadline=deadline)
                    limit_stop=br_exp or (not br_stop and time.monotonic()>=deadline)
                    if _stop.is_set():
                        br_stop=True
                        limit_stop=False
                    if br_stop or limit_stop:
                        final='stopped'
        reason='先前引擎未停止，未开始此项。' if real_quarantine else ('时间或每日边界已到，未开始此项。' if limit_stop else ('用户停止，未开始此项。' if final=='stopped' else '前项失败，未开始此项。'))
        _append_unstarted(items,results,reason)
        budget_snap=ledger.try_snapshot() if real_quarantine else ledger.snapshot()
        journal_result=None
        if real_quarantine and _quarantined:
            _release_op()
        if journal:
            if real_quarantine:
                journal_result,_=_finish_journal_quarantined(journal,run_meta['run_id'],results,final,time.monotonic()-started)
            else:
                journal_result=journal.finish_run(run_meta['run_id'],results,final,time.monotonic()-started)
        fields=dict(state=final,task=None,task_name='',total=run_total,
                    message='先前引擎未停止，请重启应用' if real_quarantine else '运行结束',
                    results=results,budget=budget_snap,telemetry=_finalize_run_telemetry(run_telemetry))
        if lease:
            try:fields['invitation_settings']=dict(invitation or {},restore_pending=bool(lease.pending()))
            except Exception:fields['invitation_settings']=dict(state='invalid_record',restore_pending=True)
        elif invitation is not None:
            fields['invitation_settings']=dict(invitation,restore_pending=bool(invitation.get('restore_pending',False)))
        if journal and (not real_quarantine or journal_result is not None):
            snap=journal.daily_snapshot(run_meta['day'],nonblocking=real_quarantine)
            if snap is not None:
                daily_limits=validate_limits(request.get('daily_budgets',{})); daily_reserved=snap['reserved']
                fields.update(daily_budget=dict(limits=daily_limits,reserved=daily_reserved,
                                                remaining={k:daily_limits[k]-daily_reserved[k] for k in daily_limits}),journal=journal_result)
        return _publish(bridge,**fields)
    except Exception as exc:
        orphan=getattr(exc,'_quarantine_engine',None)
        if orphan is not None and orphan is not owned_engine:
            _quarantine(orphan)
        engine=owned_engine; owned_engine=None
        if engine is not None:
            _record_engine_telemetry(run_telemetry,engine,current['id'] if current else None)
            if _engine is engine: _engine=None
            _stop_and_finalize_engine(engine,default_quarantine=True)
            engine=None
        exc_text=str(exc)
        quarantine_failure=bool(_quarantined) and (
            any(callable(getattr(q,'needs_quarantine',None)) for q in _quarantined)
            or (isinstance(exc,RuntimeError) and ('先前引擎未停止' in exc_text or '引擎未及时停止' in exc_text))
        )
        if quarantine_failure:
            _release_op()
            user_stop=False
            limit_stop=False
        else:
            try: day_crossed=bool(journal and run_meta and journal.current_day()!=run_meta['day'])
            except Exception: day_crossed=False
            deadline_reached=deadline is not None and time.monotonic()>=deadline
            limit_stop=deadline_reached or day_crossed
            if _stop.is_set():
                user_stop=True
            elif deadline_reached:
                user_stop=False
            else:
                user_stop,br_exp=_bridge_stopped_status(bridge,deadline=deadline,swallow_errors=True)
                if br_exp or (not user_stop and deadline is not None and time.monotonic()>=deadline):
                    limit_stop=True
                if _stop.is_set():
                    user_stop=True
        user_or_limit_stop=(not quarantine_failure) and (user_stop or limit_stop)
        if quarantine_failure:
            failure_reason=exc_text if ('未停止' in exc_text or '未及时停止' in exc_text) else '先前引擎未停止，请重启应用'
        elif user_stop:
            failure_reason='用户停止'
        elif limit_stop:
            failure_reason='运行时间预算或每日边界已到，已停止。'
        else:
            failure_reason=exc_text
        if current:
            results.append(dict(id=current['id'],name=current['name'],state='stopped' if user_or_limit_stop else 'failed',reason=failure_reason,evidence=[]))
        _append_unstarted(items,results,'运行已中断，未开始此项。')
        final='stopped' if user_or_limit_stop else 'failed'
        budget_snap=ledger.try_snapshot() if quarantine_failure else ledger.snapshot()
        fields=dict(state=final,task=None,task_name='',total=run_total,message=failure_reason,results=results,budget=budget_snap,telemetry=_finalize_run_telemetry(run_telemetry))
        if lease:
            try:fields['invitation_settings']=dict(invitation or {},restore_pending=bool(lease.pending()))
            except Exception:fields['invitation_settings']=dict(state='invalid_record',restore_pending=True)
        if journal and run_meta:
            try:
                if quarantine_failure:
                    jres,jerr=_finish_journal_quarantined(journal,run_meta['run_id'],results,final,time.monotonic()-started)
                    if jres is not None: fields['journal']=jres
                    elif jerr: fields['journal_error']=jerr
                else:
                    fields['journal']=journal.finish_run(run_meta['run_id'],results,final,time.monotonic()-started)
            except Exception as journal_exc: fields['journal_error']=str(journal_exc)
        _detach_exc(exc)
        return _publish(bridge,**fields)
    finally:
        engine=owned_engine; owned_engine=None
        if engine is not None:
            if _engine is engine: _engine=None
            _stop_and_finalize_engine(engine,default_quarantine=True)
        _release_op()

def diagnose(data_root,library_dir,bridge):
    global _engine
    if not _operation.acquire(False): return _json(dict(state='busy',message='已有任务正在运行'))
    resource_loaded=False
    saved_metrics={}
    owned_engine=None
    try:
        if _quarantined: raise RuntimeError('先前引擎未停止，请重启应用')
        _clear_stop_state()
        from .runtime import Engine
        owned_engine=Engine(data_root,library_dir,bridge,_stop)
        _engine=owned_engine
        resource_loaded=True
        result=owned_engine.diagnose()
        saved_metrics=owned_engine.session.capture_metrics
        result['capture_metrics']=saved_metrics
        init_metrics=getattr(owned_engine,'init_metrics',None)
        if isinstance(init_metrics,dict) and init_metrics:
            result['init_metrics']=dict(init_metrics)
        engine=owned_engine; owned_engine=None
        if _engine is engine: _engine=None
        _finalize_engine(engine,default_quarantine=False); engine=None
        if _quarantined:
            raise RuntimeError('引擎未及时停止，请重启应用后再运行')
        return _json(dict(state='diagnosed',message='离线资源与截图已检查；主页识别不代表领奖完成。',**result))
    except Exception as exc:
        orphan=getattr(exc,'_quarantine_engine',None)
        if orphan is not None and orphan is not owned_engine:
            _quarantine(orphan)
        engine=owned_engine; owned_engine=None
        if engine is not None and _engine is engine: _engine=None
        had_engine=resource_loaded or engine is not None
        capture_metrics=getattr(getattr(engine,'session',None),'capture_metrics',saved_metrics) if engine is not None else saved_metrics
        if engine:
            ctrl_ok=getattr(engine,'_controller_drained',None)
            try: ctrl_clean=bool(ctrl_ok()) if callable(ctrl_ok) else True
            except Exception: ctrl_clean=False
            has_native_work=(getattr(engine,'_active_job',None) is not None
                             or getattr(engine,'_stop_job',None) is not None
                             or getattr(engine,'_stop_posted',False)
                             or getattr(engine,'_stop_in_progress',False)
                             or getattr(engine,'_native_ops',0)>0
                             or getattr(engine,'_posting_ops',0)>0
                             or getattr(engine,'_native_job_undrained',True) is not False
                             or not ctrl_clean)
            if has_native_work:
                _stop_and_finalize_engine(engine,'诊断失败',default_quarantine=True)
            else:
                try: engine.session.block_gestures('诊断失败')
                except Exception: pass
                _finalize_engine(engine,default_quarantine=True)
            engine=None
        _detach_exc(exc)
        return _json(dict(state='failed',message=str(exc),resource_loaded=had_engine,screenshot=False,home_recognized=False,
                         capture_metrics=capture_metrics))
    finally:
        engine=owned_engine; owned_engine=None
        if engine is not None:
            if _engine is engine: _engine=None
            _stop_and_finalize_engine(engine,'诊断失败',default_quarantine=True)
        _operation.release()


def cleanup_storage(storage_root, max_diagnostics=80, reports_dir=None, state_dir=None):
    """Best-effort cleanup of unreferenced orphan receipts and excess diagnostics."""
    if not _operation.acquire(False):
        return _json(dict(state='busy', deleted_receipts=0, deleted_diagnostics=0, freed_bytes=0))
    try:
        summary = cleanup_daily_storage(
            storage_root,
            max_diagnostics=max_diagnostics,
            reports_dir=reports_dir,
            state_dir=state_dir,
        )
        return _json(dict(state='ok', **summary))
    except Exception as exc:
        return _json(dict(state='failed', message=str(exc), deleted_receipts=0, deleted_diagnostics=0, freed_bytes=0))
    finally:
        _operation.release()
