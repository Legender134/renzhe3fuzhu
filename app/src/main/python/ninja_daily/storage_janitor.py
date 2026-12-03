"""Best-effort local storage janitor for app-private daily data."""
import json
import re
from pathlib import Path

PENDING_MARKER_FILES = (
    "arena-result-recovery-pending.json",
    "arena-classic-ration-recovery-pending.json",
    "arena-daily-pending.json",
    "arena-rank-pending.json",
)

_RECEIPT_RE = re.compile(r"^receipts/[A-Za-z0-9_-]+-[a-f0-9]{32}\.(?:bin|png)$")
_DIAGNOSTIC_RE = re.compile(r"^diagnostics/[a-f0-9]{32}-[a-f0-9]{32}\.png$")
_RUN_ID_RE = re.compile(r"^[a-f0-9]{32}$")


def _collect_paths(obj, receipt_paths, diagnostic_paths, *, ignore_keys=()):
    if isinstance(obj, str):
        if _RECEIPT_RE.fullmatch(obj):
            receipt_paths.add(obj)
        elif _DIAGNOSTIC_RE.fullmatch(obj):
            diagnostic_paths.add(obj)
        return
    if isinstance(obj, dict):
        for key, value in obj.items():
            if key in ignore_keys:
                continue
            _collect_paths(value, receipt_paths, diagnostic_paths, ignore_keys=ignore_keys)
        return
    if isinstance(obj, list):
        for item in obj:
            _collect_paths(item, receipt_paths, diagnostic_paths, ignore_keys=ignore_keys)


def collect_pinned_receipt_paths(storage_root, receipts=None):
    """Return receipt relative paths pinned by uncompleted recovery markers.

    Ignores ``prior_receipts`` exclusion lists and also pins crash-window receipts
    whose ``run_id`` matches an uncompleted marker's ``receipt_run`` / ``receipt_save_run``.
    Fails closed by raising ``RuntimeError`` if an existing pending marker is unreadable
    or malformed so callers never silently evict a needed recovery receipt.
    """
    root = Path(storage_root)
    pinned = set()
    diag_unused = set()
    for name in PENDING_MARKER_FILES:
        path = root / name
        if not path.is_file():
            continue
        try:
            data = json.loads(path.read_text(encoding="utf-8"))
        except (OSError, ValueError) as exc:
            raise RuntimeError(f"待恢复标记不可读，拒绝淘汰回执: {name}") from exc
        if not isinstance(data, dict):
            raise RuntimeError(f"待恢复标记格式无效，拒绝淘汰回执: {name}")
        if data.get("status") == "completed":
            continue
        _collect_paths(data, pinned, diag_unused, ignore_keys=("prior_receipts",))
        if receipts and not data.get("receipt"):
            save_run = data.get("receipt_run") or data.get("receipt_save_run")
            prior = set(data.get("prior_receipts") or ()) if isinstance(data.get("prior_receipts"), list) else set()
            if isinstance(save_run, str) and _RUN_ID_RE.fullmatch(save_run):
                for item in receipts:
                    if not isinstance(item, dict):
                        continue
                    rel = item.get("path")
                    if (
                        item.get("run_id") == save_run
                        and item.get("task_id") == "arena"
                        and item.get("label") == "reward"
                        and isinstance(rel, str)
                        and _RECEIPT_RE.fullmatch(rel)
                        and rel not in prior
                    ):
                        pinned.add(rel)
    return pinned


def collect_referenced_paths(storage_root, *, reports_dir=None, state_dir=None):
    """Return (receipt_paths, diagnostic_paths, protected_diag_runs) referenced on disk.

    Validates any present ``daily-journal.json`` via the read-only ``Journal`` loader
    and scans all pending markers, arena daily history, and optional retained reports.
    Fails closed (returns ``None, None, None``) if any file is unreadable or schema-invalid.
    """
    root = Path(storage_root)
    receipts = set()
    diagnostics = set()
    protected_diag_runs = set()

    journal_path = root / "daily-journal.json"
    if journal_path.is_file():
        try:
            from .journal import Journal

            data = Journal(root, recover=False).data
            _collect_paths(data, receipts, diagnostics)
            active = data.get("active_run") if isinstance(data, dict) else None
            if isinstance(active, dict):
                active_run_id = active.get("run_id")
                if isinstance(active_run_id, str) and _RUN_ID_RE.fullmatch(active_run_id):
                    protected_diag_runs.add(active_run_id)
        except Exception:
            return None, None, None

    marker_paths = [root / name for name in PENDING_MARKER_FILES]
    marker_paths.append(root / "invitation-settings.json")
    for path in sorted(root.glob("3v3-result-recovery-*.json")):
        marker_paths.append(path)

    for path in marker_paths:
        if not path.is_file():
            continue
        try:
            data = json.loads(path.read_text(encoding="utf-8"))
        except (OSError, ValueError):
            return None, None, None
        _collect_paths(data, receipts, diagnostics)
        if isinstance(data, dict) and data.get("status") != "completed":
            source_run = data.get("source_run")
            if isinstance(source_run, str) and _RUN_ID_RE.fullmatch(source_run):
                protected_diag_runs.add(source_run)

    history_dir = root / "arena-daily-history"
    if history_dir.is_dir():
        for path in sorted(history_dir.glob("*.json")):
            try:
                data = json.loads(path.read_text(encoding="utf-8"))
                _collect_paths(data, receipts, diagnostics)
            except (OSError, ValueError):
                return None, None, None

    if reports_dir is not None:
        rep_root = Path(reports_dir)
        if rep_root.is_dir():
            for path in sorted(rep_root.glob("report-*.json")):
                if not path.is_file():
                    continue
                try:
                    data = json.loads(path.read_text(encoding="utf-8"))
                    _collect_paths(data, receipts, diagnostics)
                except (OSError, ValueError):
                    return None, None, None

    if state_dir is not None:
        last_report = Path(state_dir) / "last-report.json"
        if last_report.is_file():
            try:
                text = last_report.read_text(encoding="utf-8").strip()
                if text:
                    data = json.loads(text)
                    _collect_paths(data, receipts, diagnostics)
            except (OSError, ValueError):
                return None, None, None

    return receipts, diagnostics, protected_diag_runs


def _safe_unlink(root_resolved, path):
    try:
        resolved = path.resolve()
        if not resolved.is_relative_to(root_resolved) or not path.is_file():
            return 0
        size = path.stat().st_size
        path.unlink()
        return size
    except OSError:
        return 0


def cleanup_daily_storage(storage_root, *, max_diagnostics=80, reports_dir=None, state_dir=None):
    """Prune unreferenced orphan receipts and excess unreferenced diagnostics."""
    root = Path(storage_root)
    summary = {"deleted_receipts": 0, "deleted_diagnostics": 0, "freed_bytes": 0}
    if not root.is_dir():
        return summary
    ref_receipts, ref_diagnostics, protected_diag_runs = collect_referenced_paths(
        root, reports_dir=reports_dir, state_dir=state_dir
    )
    if ref_receipts is None or ref_diagnostics is None:
        return summary
    root_resolved = root.resolve()

    receipts_dir = root / "receipts"
    if receipts_dir.is_dir():
        for entry in sorted(receipts_dir.iterdir()):
            if not entry.is_file():
                continue
            rel = "receipts/" + entry.name
            if rel in ref_receipts:
                continue
            if _RECEIPT_RE.fullmatch(rel):
                freed = _safe_unlink(root_resolved, entry)
                if not entry.exists():
                    summary["deleted_receipts"] += 1
                    summary["freed_bytes"] += freed

    diagnostics_dir = root / "diagnostics"
    if diagnostics_dir.is_dir():
        unreferenced = []
        for entry in diagnostics_dir.iterdir():
            if not entry.is_file():
                continue
            rel = "diagnostics/" + entry.name
            if rel in ref_diagnostics or not _DIAGNOSTIC_RE.fullmatch(rel):
                continue
            run_prefix = entry.name.split("-", 1)[0]
            if run_prefix in protected_diag_runs:
                continue
            try:
                mtime = entry.stat().st_mtime_ns
            except OSError:
                continue
            unreferenced.append((mtime, entry))
        unreferenced.sort(key=lambda pair: (pair[0], pair[1].name), reverse=True)
        for _, entry in unreferenced[max(0, int(max_diagnostics)):]:
            freed = _safe_unlink(root_resolved, entry)
            if not entry.exists():
                summary["deleted_diagnostics"] += 1
                summary["freed_bytes"] += freed

    return summary
