"""Atomic, app-private assistant ledger with a 05:00 Asia/Shanghai boundary."""
import json
import os
import re
import threading
import uuid
from copy import deepcopy
from datetime import datetime, timedelta, timezone
from pathlib import Path

from .budget import RESOURCES, RESOURCE_NAMES, validate_limits
from .budget import TASK_COSTS

_TZ = timezone(timedelta(hours=8))
_VERSION = 1
_MAX_RUNS = 30
_MAX_RECEIPTS = 40
_RESULT_STATES = {"completed","checked_unverified","failed","stopped","blocked","unsupported","skipped"}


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
                            not re.fullmatch(r"[a-f0-9]{32}",action["run_id"]) or action["task"] not in TASK_COSTS or
                            (action["resource"],action["amount"]) != TASK_COSTS[action["task"]][:2] or not isinstance(action["reserved_at"],str)):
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
    def _valid_task_status(value):
        if (not isinstance(value,dict) or set(value)!={"state","source","updated_at","reason"} or
                not isinstance(value["updated_at"],str) or not isinstance(value["reason"],str)):
            return False
        return ((value["source"]=="manual" and value["state"] in ("completed","unknown")) or
                (value["source"]=="observed" and value["state"] in _RESULT_STATES))

    @staticmethod
    def _valid_receipt(receipt):
        return (isinstance(receipt,dict) and set(receipt)=={"run_id","task_id","label","path","created_at"} and
                re.fullmatch(r"[a-f0-9]{32}",receipt["run_id"]) and re.fullmatch(r"[A-Za-z0-9_-]+",receipt["task_id"]) and
                receipt["label"]=="reward" and isinstance(receipt["created_at"],str) and
                re.fullmatch(r"receipts/[A-Za-z0-9_-]+-[a-f0-9]{32}\.(?:bin|png)",receipt["path"]))

    @staticmethod
    def _valid_result(value):
        base={"id","name","state","reason","evidence","unstarted","journal_completed"}
        if (not isinstance(value,dict) or
                set(value)<{"id","name","state","reason","evidence"} or not isinstance(value["id"],str) or
                not isinstance(value["name"],str) or value["state"] not in _RESULT_STATES or
                not isinstance(value["reason"],str) or not isinstance(value["evidence"],list)):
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
        allowed=required if active else required|{"finished_at","elapsed_seconds","receipts"}
        if (not isinstance(value,dict) or set(value)-allowed or not required<=set(value) or
                not re.fullmatch(r"[a-f0-9]{32}",value["run_id"]) or not re.fullmatch(r"\d{4}-\d{2}-\d{2}",value["day"]) or
                not isinstance(value["started_at"],str) or not isinstance(value["results"],list)):
            raise ValueError
        from .policy import validate_request
        request=validate_request(value["request"])
        if request != value["request"] or any(not self._valid_result(row) for row in value["results"]): raise ValueError
        ids=[row["id"] for row in value["results"]]
        if len(ids)!=len(set(ids)) or any(id_ not in request["tasks"] for id_ in ids): raise ValueError
        if active and value["state"]!="running": raise ValueError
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
        for task in active["request"]["tasks"]:
            if task not in finished:
                results.append({"id": task, "name": task, "state": "skipped", "reason": "应用中断，未确认完成。", "evidence": [], "unstarted": True})
        self._apply_observed(active["day"],results)
        active.update(state="interrupted", finished_at=self.now().isoformat(), elapsed_seconds=0, results=results,
                      receipts=self._run_receipts(active["run_id"]))
        self.data["recent_runs"].append(active)
        self.data["recent_runs"] = self.data["recent_runs"][-_MAX_RUNS:]
        self.data["active_run"] = None
        self._write()

    def task_state(self, task_id):
        row = self._day_row().get("tasks", {}).get(task_id)
        if not row: return {"state": "unknown", "source": "local"}
        return {"state": row["state"], "source": row["source"]}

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
                                     "request": deepcopy(request), "state": "running", "results": []}
            self.data["active_run"] = run; self._write()
            return deepcopy(run)

    def record_outcome(self, run_id, result):
        with self._lock:
            active=self.data["active_run"]
            if not active or active["run_id"] != run_id: raise RuntimeError("运行日志已失效")
            if not isinstance(result,dict) or result.get("id") not in active["request"]["tasks"]: raise ValueError("任务结果无效")
            if any(row["id"]==result["id"] for row in active["results"]): raise ValueError("任务结果重复")
            active["results"].append(deepcopy(result)); self._write()

    def _apply_observed(self,day,results):
        tasks=self._day_row(day)["tasks"]; now=self.now().isoformat()
        for result in results:
            if result.get("unstarted") or result.get("journal_completed"): continue
            tasks[result["id"]]={"state":result["state"],"source":"observed","updated_at":now,"reason":result.get("reason","")}

    def _run_receipts(self,run_id): return [deepcopy(x) for x in self.data["receipts"] if x["run_id"]==run_id]

    def daily_snapshot(self,day=None):
        reserved=deepcopy(self._day_row(day)["daily_reserved"])
        return {"reserved":reserved}

    def reserve(self, run_id, task, resource, amount, daily_limits):
        limits = validate_limits(daily_limits)
        with self._lock:
            active = self.data["active_run"]
            if not active or active["run_id"] != run_id: raise RuntimeError("运行日志已失效")
            if game_day(self.now()) != active["day"]: raise RuntimeError("运行跨越每日边界，已停止")
            row = self._day_row(active["day"]); reserved = row["daily_reserved"]
            if limits[resource] - reserved[resource] < amount:
                raise ValueError(RESOURCE_NAMES[resource] + "每日剩余额度不足，已跳过；尚未发出消费手势。")
            candidate = deepcopy(self.data)
            day = candidate["days"][active["day"]]
            day["daily_reserved"][resource] += amount
            day["actions"].append({"run_id": run_id, "task": task, "resource": resource, "amount": amount,
                                   "reserved_at": self.now().isoformat()})
            original = self.data; self.data = candidate
            try: self._write()
            except Exception: self.data = original; raise

    def finish_run(self, run_id, results, state="finished", elapsed_seconds=0):
        with self._lock:
            active = self.data["active_run"]
            if not active or active["run_id"] != run_id: raise RuntimeError("运行日志已失效")
            now = self.now(); active.update(state=state, finished_at=now.isoformat(), elapsed_seconds=max(0, int(elapsed_seconds)), results=deepcopy(results))
            self._apply_observed(active["day"],results)
            active["receipts"]=self._run_receipts(run_id)
            self.data["recent_runs"].append(active); self.data["recent_runs"] = self.data["recent_runs"][-_MAX_RUNS:]
            self.data["active_run"] = None; self._write(); return deepcopy(active)

    def record_receipt(self, task_id, image, label):
        if label in ("final_page", "final-page") or label != "reward": raise ValueError("最终页不能标记为奖励回执")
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
            target = self.root / relative; target.parent.mkdir(parents=True, exist_ok=True)
            temp = target.with_suffix(".tmp"); temp.write_bytes(payload); os.replace(temp, target)
            meta = {"run_id": run_id, "task_id": task_id, "label": label, "path": relative.replace("\\", "/"), "created_at": self.now().isoformat()}
            self.data["receipts"].append(meta); self.data["receipts"] = self.data["receipts"][-_MAX_RECEIPTS:]; self._write()
            return deepcopy(meta)

    def dashboard(self, catalog):
        day = game_day(self.now()); row = self._day_row(day)
        tasks=[]
        for item in catalog:
            status=row["tasks"].get(item["id"], {"state":"unknown", "source":"local", "updated_at":None, "reason":""})
            tasks.append({"id":item["id"], "name":item["name"], **status})
        return {"day":day, "boundary":boundary_text(day), "tasks":tasks,
                "recent_runs":deepcopy(self.data["recent_runs"]), "daily_reserved":deepcopy(row["daily_reserved"]),
                "receipts":deepcopy(self.data["receipts"])}
