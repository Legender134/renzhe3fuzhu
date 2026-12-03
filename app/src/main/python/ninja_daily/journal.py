"""Atomic, app-private assistant ledger with a 05:00 Asia/Shanghai boundary."""
import json
import os
import re
import threading
import uuid
from copy import deepcopy
from datetime import datetime, timedelta, timezone
from pathlib import Path

from .budget import RESOURCES, RESOURCE_NAMES, resolve_resource_plan, validate_limits
from .evidence import RUN_SCOPED_TASKS, classify_unverified_substate, daily_result
from .reason_codes import (
    EXHAUSTED_REWARD as _EXHAUSTED_REWARD_CODE,
    TASK_INTERRUPTED_IN_FLIGHT,
    is_valid_reason_code,
)
from .storage_janitor import collect_pinned_receipt_paths

_TZ = timezone(timedelta(hours=8))
_VERSION = 1
_MAX_RUNS = 30
_MAX_RECEIPTS = 40
_RESULT_STATES = {"completed","checked_unverified","failed","stopped","blocked","unsupported","skipped"}
_EXHAUSTED_REWARD = '已核对本项奖励次数用尽并保存奖励回执。'


def _default_now(): return datetime.now(_TZ)


def game_day(now):
    value = now.astimezone(_TZ)
    if value.hour < 5: value -= timedelta(days=1)
    return value.date().isoformat()


def boundary_text(day): return day + " 05:00 UTC+8"


class Journal:
    def __init__(self, storage_root, now=None, monotonic=None, recover=True):
        self.root = Path(storage_root)
        self.path = self.root / "daily-journal.json"
        self.now = now or _default_now
        self.monotonic = monotonic
        self._lock = threading.RLock()
        self.data = self._load()
        if recover: self._recover_interrupted()

    def current_day(self): return game_day(self.now())

    def _empty(self):
        return {"version": _VERSION, "active_run": None, "days": {}, "recent_runs": [], "receipts": []}

    def _load(self):
        if not self.path.exists(): return self._empty()
        try:
            value = json.loads(self.path.read_text(encoding="utf-8"))
            if (not isinstance(value, dict) or value.get("version") != _VERSION or
                    set(value) != {"version", "active_run", "days", "recent_runs", "receipts"} or
                    not isinstance(value["days"], dict) or not isinstance(value["recent_runs"], list) or
                    not isinstance(value["receipts"], list)):
                raise ValueError
            for day, row in value["days"].items():
                if not re.fullmatch(r"\d{4}-\d{2}-\d{2}", day) or not isinstance(row, dict) or set(row)!={"tasks","daily_reserved","actions"}: raise ValueError
                reserved=validate_limits(row.get("daily_reserved"), exact=True)
                if not isinstance(row.get("actions"), list) or not isinstance(row.get("tasks"), dict): raise ValueError
                totals=dict.fromkeys(RESOURCES,0)
                for action in row["actions"]:
                    if (not isinstance(action,dict) or set(action)!={"run_id","task","resource","amount","reserved_at"} or
                            not re.fullmatch(r"[a-f0-9]{32}",action["run_id"]) or
                            not self._historical_action(action["task"],action["resource"],action["amount"]) or not isinstance(action["reserved_at"],str)):
                        raise ValueError
                    totals[action["resource"]]+=action["amount"]
                if totals != reserved: raise ValueError
                for task_id,status in row["tasks"].items():
                    if not isinstance(task_id,str) or not self._valid_task_status(status): raise ValueError
            if len(value["recent_runs"]) > _MAX_RUNS or len(value["receipts"]) > _MAX_RECEIPTS: raise ValueError
            for receipt in value["receipts"]:
                if not self._valid_receipt(receipt): raise ValueError
            if value["active_run"] is not None: self._validate_run(value["active_run"],active=True)
            for run in value["recent_runs"]: self._validate_run(run,active=False)
            return value
        except Exception as exc:
            raise ValueError("每日日志损坏，已停止以避免恢复额度") from exc

    @staticmethod
    def _historical_action(task,resource,amount):
        return ((task,resource,amount) in {
            ('house_training','rice',5), ('village','rice',5),
            ('patrol','patrol_rations',2), ('patrol','patrol_rations',4), ('patrol','patrol_rations',8),
            ('arena','rice',1), ('shop','coins',3000), ('shop','coins',6000),
        })

    @staticmethod
    def _valid_task_status(value):
        if not isinstance(value,dict):
            return False
        keys=set(value)
        if not {"state","source","updated_at","reason"}<=keys or keys-{"state","source","updated_at","reason","reason_code"}:
            return False
        if not isinstance(value["updated_at"],str) or not isinstance(value["reason"],str):
            return False
        if "reason_code" in value and not is_valid_reason_code(value["reason_code"]):
            return False
        return ((value["source"]=="manual" and value["state"] in ("completed","unknown")) or
                (value["source"]=="observed" and value["state"] in _RESULT_STATES))

    @staticmethod
    def _valid_receipt(receipt):
        return (isinstance(receipt,dict) and set(receipt)=={"run_id","task_id","label","path","created_at"} and
                re.fullmatch(r"[a-f0-9]{32}",receipt["run_id"]) and re.fullmatch(r"[A-Za-z0-9_-]+",receipt["task_id"]) and
                receipt["label"] in ("reward","settlement") and isinstance(receipt["created_at"],str) and
                re.fullmatch(r"receipts/[A-Za-z0-9_-]+-[a-f0-9]{32}\.(?:bin|png)",receipt["path"]))

    @staticmethod
    def _valid_result(value):
        base={"id","name","state","reason","reason_code","evidence","unstarted","journal_completed"}
        if (not isinstance(value,dict) or
                set(value)<{"id","name","state","reason","evidence"} or not isinstance(value["id"],str) or
                not isinstance(value["name"],str) or value["state"] not in _RESULT_STATES or
                not isinstance(value["reason"],str) or not isinstance(value["evidence"],list)):
            return False
        if "reason_code" in value and not is_valid_reason_code(value["reason_code"]):
            return False
        if (("unstarted" in value and not (value["unstarted"] is True and value["state"]=="skipped")) or
                ("journal_completed" in value and not (value["journal_completed"] is True and value["state"]=="skipped"))):
            return False
        extra=set(value)-base
        if value["id"]=="treasure":
            return extra<={"available"} and ("available" not in value or type(value["available"]) is bool)
        if value["id"]=="bounty":
            if not extra<={"remaining","completed_runs","skill_activation"}: return False
            if "remaining" in value and (type(value["remaining"]) is not int or not 0<=value["remaining"]<=4): return False
            if "completed_runs" in value and (type(value["completed_runs"]) is not int or not 0<=value["completed_runs"]<=4): return False
            if "skill_activation" in value:
                skills=value["skill_activation"]
                if not isinstance(skills,list) or any(not isinstance(skill,dict) or set(skill)!={"ultimate_attempted","ultimate_activated"} or
                        type(skill["ultimate_attempted"]) is not bool or type(skill["ultimate_activated"]) is not bool for skill in skills): return False
            return True
        return not extra

    def _validate_run(self,value,active):
        required={"run_id","day","started_at","request","state","results"}
        allowed=(required|{"started_tasks"}) if active else (required|{"finished_at","elapsed_seconds","receipts"})
        if (not isinstance(value,dict) or set(value)-allowed or not required<=set(value) or
                not re.fullmatch(r"[a-f0-9]{32}",value["run_id"]) or not re.fullmatch(r"\d{4}-\d{2}-\d{2}",value["day"]) or
                not isinstance(value["started_at"],str) or not isinstance(value["results"],list)):
            raise ValueError
        from .policy import validate_request
        request=validate_request(value["request"])
        if request != value["request"] or any(not self._valid_result(row) for row in value["results"]): raise ValueError
        ids=[row["id"] for row in value["results"]]
        if len(ids)!=len(set(ids)) or any(id_ not in request["tasks"] for id_ in ids): raise ValueError
        if active:
            if value["state"]!="running": raise ValueError
            if "started_tasks" in value:
                started_tasks=value["started_tasks"]
                if (not isinstance(started_tasks,list)
                        or len(started_tasks)!=len(set(started_tasks))
                        or any(not isinstance(t,str) or t not in request["tasks"] for t in started_tasks)):
                    raise ValueError
        if not active and (value["state"] not in ("finished","failed","stopped","interrupted") or
                           not isinstance(value.get("finished_at"),str) or type(value.get("elapsed_seconds")) is not int or value["elapsed_seconds"]<0 or
                           not isinstance(value.get("receipts"),list) or any(not self._valid_receipt(x) or x["run_id"]!=value["run_id"] for x in value["receipts"])):
            raise ValueError

    def _write(self):
        self.root.mkdir(parents=True, exist_ok=True)
        temp = self.root / (".daily-journal-" + uuid.uuid4().hex + ".tmp")
        try:
            with temp.open("w", encoding="utf-8", newline="\n") as handle:
                json.dump(self.data, handle, ensure_ascii=False, separators=(",", ":"))
                handle.flush(); os.fsync(handle.fileno())
            os.replace(temp, self.path)
        finally:
            if temp.exists(): temp.unlink()

    def _day_row(self, day=None):
        day = day or game_day(self.now())
        return self.data["days"].setdefault(day, {"tasks": {}, "daily_reserved": dict.fromkeys(RESOURCES, 0), "actions": []})

    def _recover_interrupted(self):
        active = self.data.get("active_run")
        if not active: return
        results=active.get("results", [])
        finished={row["id"] for row in results}
        run_id=active["run_id"]
        started=set(active.get("started_tasks") or ())
        day_actions=self.data.get("days", {}).get(active["day"], {}).get("actions", [])
        for act in day_actions:
            if act.get("run_id") == run_id and isinstance(act.get("task"), str):
                started.add(act["task"])
        for rec in self.data.get("receipts", []):
            if rec.get("run_id") == run_id and isinstance(rec.get("task_id"), str):
                started.add(rec["task_id"])
        for task in active["request"]["tasks"]:
            if task not in finished:
                if task in started:
                    results.append({"id": task, "name": task, "state": "failed",
                                    "reason": "应用在任务执行过程中中断，未确认结果。",
                                    "reason_code": TASK_INTERRUPTED_IN_FLIGHT, "evidence": []})
                else:
                    results.append({"id": task, "name": task, "state": "skipped",
                                    "reason": "应用中断，未确认完成。", "evidence": [], "unstarted": True})
        self._apply_observed(active["day"],results)
        active.pop("started_tasks", None)
        active.update(state="interrupted", finished_at=self.now().isoformat(), elapsed_seconds=0, results=results,
                      receipts=self._run_receipts(run_id))
        self.data["recent_runs"].append(active)
        self.data["recent_runs"] = self.data["recent_runs"][-_MAX_RUNS:]
        self.data["active_run"] = None
        self._write()

    def task_state(self, task_id):
        row = self._day_row().get("tasks", {}).get(task_id)
        if not row: return {"state": "unknown", "source": "local"}
        row = self._daily_status(task_id, row)
        return {"state": row["state"], "source": row["source"]}

    def _daily_status(self, task_id, row, today=None):
        # Older versions recorded selected-run completion as daily completion.
        # Project that status read-only; preserve manual marks and the raw history.
        if (task_id not in RUN_SCOPED_TASKS or row['source'] != 'observed'
                or row['state'] != 'completed'):
            return row
        if row.get('reason_code') == _EXHAUSTED_REWARD_CODE or row['reason'].endswith(_EXHAUSTED_REWARD):
            return row
        day_now = today if today is not None else self.current_day()
        outcome = dict(id=task_id, state='completed', reason=row['reason'], evidence=[])
        for run in reversed(self.data['recent_runs']):
            if run['day'] != day_now: continue
            found = next((result for result in run['results'] if result['id'] == task_id
                          and not result.get('journal_completed') and not result.get('unstarted')), None)
            if found is not None:
                outcome = found
                break
        projected = daily_result(outcome)
        return dict(row, state=projected['state'], reason=projected['reason'])

    def set_task_state(self, task_id, state):
        if state not in ("completed", "unknown") or not isinstance(task_id, str) or not task_id: raise ValueError("无效任务状态")
        with self._lock:
            if self.data["active_run"]: raise RuntimeError("运行期间不能修改任务状态")
            self._day_row()["tasks"][task_id] = {"state": state, "source": "manual", "updated_at": self.now().isoformat(), "reason": "手动标记"}
            self._write()
            return deepcopy(self._day_row()["tasks"][task_id])

    def start_run(self, request):
        with self._lock:
            if self.data["active_run"]: raise RuntimeError("已有运行中的日志")
            now = self.now(); run = {"run_id": uuid.uuid4().hex, "day": game_day(now), "started_at": now.isoformat(),
                                     "request": deepcopy(request), "state": "running", "results": [], "started_tasks": []}
            self.data["active_run"] = run; self._write()
            return deepcopy(run)

    def mark_task_started(self, run_id, task_id):
        with self._lock:
            active = self.data["active_run"]
            if not active or active["run_id"] != run_id: raise RuntimeError("运行日志已失效")
            if not isinstance(task_id, str) or task_id not in active["request"]["tasks"]:
                raise ValueError("任务ID不属于当前运行")
            started = active.setdefault("started_tasks", [])
            if task_id not in started:
                started.append(task_id)
                self._write()

    def record_outcome(self, run_id, result):
        with self._lock:
            active=self.data["active_run"]
            if not active or active["run_id"] != run_id: raise RuntimeError("运行日志已失效")
            if not isinstance(result,dict) or result.get("id") not in active["request"]["tasks"]: raise ValueError("任务结果无效")
            if any(row["id"]==result["id"] for row in active["results"]): raise ValueError("任务结果重复")
            active["results"].append(deepcopy(result)); self._write()

    def _apply_observed(self,day,results,now=None,today=None):
        tasks=self._day_row(day)["tasks"]
        now_dt=now if now is not None else self.now()
        now_iso=now_dt.isoformat()
        day_now=today if today is not None else game_day(now_dt)
        for result in results:
            if result.get("unstarted"): continue
            if result.get("journal_completed"):
                previous=tasks.get(result['id'])
                if (result['id'] in RUN_SCOPED_TASKS and day==day_now and previous and previous['source']=='observed'
                        and self._daily_status(result['id'],previous,today=day_now)['state']=='completed'
                        and not previous['reason'].endswith(_EXHAUSTED_REWARD)):
                    # Promote an old proven completion during a normal write,
                    # before bounded recent-run history can evict its proof.
                    previous['reason']=(previous['reason']+' '+_EXHAUSTED_REWARD).strip()
                    previous['reason_code']=_EXHAUSTED_REWARD_CODE
                continue
            result=daily_result(result)
            reason=result.get('reason','')
            entry={"state":result["state"],"source":"observed","updated_at":now_iso,"reason":reason}
            if result['id'] in RUN_SCOPED_TASKS and result['state']=='completed':
                entry["reason"]=(reason+' '+_EXHAUSTED_REWARD).strip()
                entry["reason_code"]=_EXHAUSTED_REWARD_CODE
            elif is_valid_reason_code(result.get("reason_code")):
                entry["reason_code"]=result["reason_code"]
            tasks[result["id"]]=entry

    def _run_receipts(self,run_id): return [deepcopy(x) for x in self.data["receipts"] if x["run_id"]==run_id]

    def daily_snapshot(self,day=None,*,nonblocking=False):
        if nonblocking:
            if not self._lock.acquire(blocking=False):
                return None
            try:
                reserved=deepcopy(self._day_row(day)["daily_reserved"])
                return {"reserved":reserved}
            finally:
                self._lock.release()
        with self._lock:
            reserved=deepcopy(self._day_row(day)["daily_reserved"])
            return {"reserved":reserved}

    def _check_reservation(self,run_id,task,resource,amount,limits):
        active = self.data["active_run"]
        if not active or active["run_id"] != run_id: raise RuntimeError("运行日志已失效")
        if task not in active['request']['tasks']:
            raise ValueError('预算任务未选择')
        plan=resolve_resource_plan(active['request'].get('options',{}))
        if task not in plan or (resource,amount)!=plan[task][:2]:
            raise ValueError('预算动作与请求资源费用不一致')
        if game_day(self.now()) != active["day"]: raise RuntimeError("运行跨越每日边界，已停止")
        day=self.data['days'].get(active['day'],{})
        actions=day.get('actions',[])
        used=sum(row['task']==task and (task=='shop' or row['run_id']==run_id) for row in actions)
        if used >= plan[task][2]:
            raise ValueError('今日已达到商店授权次数上限' if task=='shop' else '已达到本项消费尝试次数上限')
        reserved=day.get('daily_reserved',dict.fromkeys(RESOURCES,0))
        if limits[resource] - reserved[resource] < amount:
            raise ValueError(RESOURCE_NAMES[resource] + "每日剩余额度不足，已跳过；尚未发出消费手势。")

    def available(self,run_id,task,resource,amount,daily_limits):
        limits=validate_limits(daily_limits)
        with self._lock:
            self._check_reservation(run_id,task,resource,amount,limits)

    def reserve(self, run_id, task, resource, amount, daily_limits):
        limits = validate_limits(daily_limits)
        with self._lock:
            self._check_reservation(run_id,task,resource,amount,limits)
            row = self._day_row(self.data["active_run"]["day"]); reserved = row["daily_reserved"]
            active=self.data["active_run"]
            candidate = deepcopy(self.data)
            day = candidate["days"][active["day"]]
            day["daily_reserved"][resource] += amount
            day["actions"].append({"run_id": run_id, "task": task, "resource": resource, "amount": amount,
                                   "reserved_at": self.now().isoformat()})
            original = self.data; self.data = candidate
            try: self._write()
            except Exception: self.data = original; raise

    def finish_run(self, run_id, results, state="finished", elapsed_seconds=0, *, nonblocking=False):
        if nonblocking:
            if not self._lock.acquire(blocking=False):
                return None
        else:
            self._lock.acquire()
        try:
            active = self.data["active_run"]
            if not active or active["run_id"] != run_id: raise RuntimeError("运行日志已失效")
            now = self.now(); today = game_day(now)
            active.pop("started_tasks", None)
            active.update(state=state, finished_at=now.isoformat(), elapsed_seconds=max(0, int(elapsed_seconds)), results=deepcopy(results))
            self._apply_observed(active["day"],results,now=now,today=today)
            active["receipts"]=self._run_receipts(run_id)
            self.data["recent_runs"].append(active); self.data["recent_runs"] = self.data["recent_runs"][-_MAX_RUNS:]
            self.data["active_run"] = None; self._write(); return deepcopy(active)
        finally:
            self._lock.release()

    def _evicted_receipts_preserving_pinned(self, candidate_receipts):
        if len(candidate_receipts) <= _MAX_RECEIPTS:
            return candidate_receipts
        # Fails closed (raises) if any pending recovery marker is unreadable.
        pinned = collect_pinned_receipt_paths(self.root, receipts=candidate_receipts)
        kept = list(candidate_receipts)
        # Drop oldest unpinned receipts first so active pending recoveries never deadlock.
        while len(kept) > _MAX_RECEIPTS:
            drop_idx = next((idx for idx, item in enumerate(kept) if item.get("path") not in pinned), 0)
            kept.pop(drop_idx)
        return kept

    def record_receipt(self, task_id, image, label):
        if label not in ("reward","settlement"): raise ValueError("最终页不能标记为奖励回执")
        suffix="bin"; payload=None
        if isinstance(image,(bytes,bytearray,memoryview)) and image:
            payload=bytes(image)
        elif getattr(image,"ndim",None) in (2,3) and getattr(image,"size",0):
            import cv2
            ok, encoded=cv2.imencode(".png",image)
            if ok: payload=encoded.tobytes(); suffix="png"
        if not payload: raise ValueError("回执图像无效")
        if not re.fullmatch(r"[A-Za-z0-9_-]+", task_id): raise ValueError("回执任务ID无效")
        with self._lock:
            if not self.data["active_run"]: raise RuntimeError("运行日志已失效")
            run_id=self.data["active_run"]["run_id"]
            if task_id not in self.data["active_run"]["request"]["tasks"]: raise ValueError("回执任务不属于当前运行")
            relative = "receipts/%s-%s.%s" % (task_id, uuid.uuid4().hex, suffix)
            meta = {"run_id": run_id, "task_id": task_id, "label": label, "path": relative.replace("\\", "/"), "created_at": self.now().isoformat()}
            next_receipts = self._evicted_receipts_preserving_pinned(list(self.data["receipts"]) + [meta])
            target = self.root / relative; target.parent.mkdir(parents=True, exist_ok=True)
            temp = target.with_suffix(".tmp"); temp.write_bytes(payload); os.replace(temp, target)
            original = self.data["receipts"]
            self.data["receipts"] = next_receipts
            try:
                self._write()
            except Exception:
                self.data["receipts"] = original
                raise
            return deepcopy(meta)

    def record_diagnostic(self, image):
        """Save the already judged frame without changing ledger or receipts."""
        import hashlib
        with self._lock:
            active = self.data["active_run"]
            run_id = active.get("run_id") if isinstance(active, dict) else None
            if (not isinstance(run_id, str) or not re.fullmatch(r"[a-f0-9]{32}", run_id) or
                    active.get("state") != "running"):
                raise RuntimeError("运行日志已失效")
            if getattr(image, "ndim", None) not in (2, 3) or not getattr(image, "size", 0):
                raise ValueError("诊断图像无效")
            import cv2
            ok, encoded = cv2.imencode(".png", image)
            if not ok: raise ValueError("诊断图像编码失败")
            payload = encoded.tobytes()
            relative = "diagnostics/%s-%s.png" % (run_id, uuid.uuid4().hex)
            target = self.root / relative
            if not target.resolve().is_relative_to(self.root.resolve()):
                raise ValueError("诊断路径不属于本机私有目录")
            target.parent.mkdir(parents=True, exist_ok=True)
            temp = target.with_suffix(".tmp")
            try:
                temp.write_bytes(payload); os.replace(temp, target)
            finally:
                if temp.exists(): temp.unlink()
            return dict(run_id=run_id, path=relative, sha256=hashlib.sha256(payload).hexdigest(),
                        created_at=self.now().isoformat())

    def dashboard(self, catalog):
        day = game_day(self.now()); row = self._day_row(day)
        tasks=[]
        for item in catalog:
            status=row["tasks"].get(item["id"], {"state":"unknown", "source":"local", "updated_at":None, "reason":""})
            status=self._daily_status(item['id'],status)
            row_view={"id":item["id"], "name":item["name"], **status}
            if status.get("state") == "checked_unverified":
                row_view["sub_state"] = classify_unverified_substate(status)
            tasks.append(row_view)
        return {"day":day, "boundary":boundary_text(day), "tasks":tasks,
                "recent_runs":deepcopy(self.data["recent_runs"]), "daily_reserved":deepcopy(row["daily_reserved"]),
                "receipts":deepcopy(self.data["receipts"])}
