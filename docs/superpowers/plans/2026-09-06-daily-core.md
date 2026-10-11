# Android daily core 0.3 Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan.

**Goal:** Make daily work visible, bounded and recoverable on the phone, and add evidence-gated bounty/treasure trials.

**Architecture:** Keep the existing Java accessibility bridge and local Maa/Python executor. Add an atomic local journal outside versioned asset directories. Closed task flows retain fresh-frame and foreground gates. The phone owns all configuration and execution; ADB is validation only.

**Tech Stack:** Java 17 / Android API 30+, Chaquopy Python 3.10, MaaFramework 5.12.2, pytest and existing Gradle tests.

**Current state:** [current validation record](../../validation/current.md). The original 0.3 specification is archived with the local consolidation evidence.

## Global Constraints

- Baseline a5f5e6119ab6a5bc498c036cca7a5727c424b736 on dedicated feature/android-local. Work in this checkout; preserve the pre-existing untracked research report and all old local evidence, APKs and signing keys. No remote publication.
- Runtime is Android, no Root and no computer. Preserve screenshot ownership, 2-second frame freshness, foreground checking, cancellation gate and native quarantine.
- Ordinary resource limits default to zero. Daily reservations survive restarts and retries; reservations are not proof of actual game spending. Do not introduce purchases, self-owned map use or invitations/messages in this trial.
- Unknown reward/state stays unknown. Screenshots are private local evidence; never place account screenshots in tracked files or APK assets. Test with synthetic states plus private captured frames.
- Game-day journal uses Asia/Shanghai UTC+8 at 05:00 as an explicitly displayed assistant ledger boundary, not a claim that every game activity resets then. Reconfirm actual activity reset before relying on it for repeat consumption. An active run keeps its original day; crossing the boundary stops further actions.
- Combat modules need a complete observed success path before being called verified. An inaccessible activity or unrecognized roster/BOSS remains blocked with a precise reason. Do not count a menu entry as an implemented combat flow.
- Keep local diagnostics and review packages ignored. Do not delete or move local state at delivery.

## Shared Interfaces

- `api.run(data_root, library_dir, bridge, request_json, storage_root=None)` remains compatible with four-argument tests; persistent mode is enabled only with an explicit app-private storage root.
- Request adds optional `daily_budgets` (same four currencies as `budgets`, missing means zero), `time_limit_seconds` (integer 60..3600, default 1200), and `skip_completed` (boolean, default false). Preserve order. A fresh request's per-run budget and the persisted day remainder both bound reservations. Keep the report's existing `budget` schema for retry validation and add separate `daily_budget` and `journal` fields.
- `api.dashboard(data_root, storage_root)` returns JSON `{day, boundary, tasks:[{id,name,state,source,updated_at,reason}], recent_runs:[...], daily_reserved:{...}}`. Task state is local observed/manual status, never a fabricated live game scan. New day begins unknown.
- `api.set_task_state(data_root, storage_root, task_id, state)` accepts `completed` or `unknown`, records manual source, and refuses mutations during a run.
- `journal` result includes run id, day, elapsed seconds, task outcomes and receipt metadata; private receipt filenames are relative to the storage root. `Journal.record_receipt(task_id, image, label)` stores an exact recognized reward frame when called by a verified flow. A final-page capture cannot be labeled a reward receipt.
- Extend `BudgetLedger` with an optional reserve callback executed before in-memory authorization is committed and before any gesture. Journal persistence failure prevents the gesture; ambiguous reservations stay reserved.
- Deadline/cross-boundary checking belongs in the bridge readiness path as well as between tasks. Finishing a user time budget reports stopped/unstarted truthfully and must not leave native callbacks active.

### Task 1: Persist daily outcomes, reservations and deadlines

**Files:** new `app/src/main/python/ninja_daily/journal.py`, `tests/test_journal.py`; modify `api.py`, `budget.py`, `policy.py`, `retry.py`, `runtime.py`, `bridge_controller.py` and focused existing tests where their public contracts change.

- [x] Write behavioral tests first: reload manual/observed status; boundary reset and active-run boundary stop; same-day two-run shared cap; persist failure emits no spending gesture; retry retains new request fields and cannot restore reserved capacity; deadline blocks stale/native gestures; no-storage API compatibility.
- [x] Implement atomic journal reads/writes (fail closed on malformed ledger), bounded run history, elapsed time and daily reservations. Separate manual and observed task sources; skip only completed tasks when explicitly requested, never checked_unverified.
- [x] Integrate optional persistent storage without writing to vendor/test asset trees. Surface run/day budgets separately. Preserve raw original request per-run limit identity for retries.
- [x] Add private receipt storage with safe local filenames and validate metadata; use no new network/runtime dependency.
- [x] Run focused tests, then the Python suite once; commit only task files. Full report with RED/GREEN evidence in ignored task workspace.

### Task 2: Phone today panel, plans and history

**Files:** modify `MainActivity.java`, `RunCoordinator.java`; add a focused Java helper only if needed to keep view/state code readable; update Java behavioral tests and `docs/android-usage.md`.

- [x] Pass app files directory as explicit journal storage root; load dashboard on worker and refresh after runs/manual edits. Do not block UI thread or allow mutation while busy.
- [x] Show today task states, source and manual completion/reset controls. Clearly label local observations. Offer ordered selected tasks, explicit skip-completed, 10/20/40-minute budget choices and stop at limits.
- [x] Persist independent per-run and daily currency limits, all default zero; show today's reserved and remaining values accurately. No premium-currency input and no implicit change from old caps to daily authorization.
- [x] Show recent task/run outcomes, elapsed time, pending manual items and available local reward receipts; support private image preview without exporting account images.
- [x] Preserve permission/self-test/diagnose/start/retry/stop and prevent automatic enabling of new experimental battle tasks in free preset. Run targeted Java tests and compile before commit.

### Task 3: Evidence-gated bounty and treasure trials

**Files:** new focused Python trial flow and tests; modify `catalog.py`, `callbacks.py`, `policy.py`, resource preparation and generated curated definitions only as required. Private evidence packet under `.local/daily-core-device/`.

- [ ] Controller first collects current UI entry, qualification/reward counters, team/solo choices, roster/BOSS and receipt states without spending resources or sending messages. Inspect the pinned upstream flows as reference only; never import unchecked battle/invitation callbacks.
- [ ] Implement a closed bounded path for the combinations supported by the evidence packet: existing public room or free solo daily path, explicit attempt/wait limits, known combat timing, no revive/purchases/invitations, receipt confirmation and return. Attach actual recognized reward frame to journal before dismissal.
- [ ] Treasury maps: separate joining existing rooms from consuming maps; this trial never consumes owned maps. If game version/activity/qualification prevents a full observed path, expose a read-only availability check with manual handoff and keep combat marked unsupported. State this evidence limitation instead of simulating success.
- [ ] Test free/no-reward/unknown-page/timeout/failure/uncertain-receipt/stop cases with production flow logic. Validate available complete path in MuMu and repeat no-reward/zero-budget path. Update exact scope strings based on evidence, not intent.

### Task 4: Integration, review and candidate delivery

**Files:** `app/build.gradle`, `docs/validation/2026-09-06-daily-core.md`, usage docs and task-relevant fixes.

- [x] Review task diffs and fix important findings, then review the complete baseline-to-candidate diff independently.
- [x] Rebuild pinned assets; run Python suite, both ABI Java tests, Android lint and assemble both debug APKs using existing offline toolchain/signing identity.
- [x] Install x86_64 upgrade in MuMu; verify persistent dashboard, manual correction, limits, retry, cancellation and at least available daily path. Record exact conditions, failures and phone-only gaps.
- [x] Deliver 0.3 candidate APKs with hashes and precise supported/experimental scope. Preserve all old evidence. Inventory task local-only state as keep/archive/cleanup candidates without mutations.

### Task 5: Resume resource management after user approval on 2026-09-07

The user authorized continuing the missing daily features. This extends the accepted roadmap's resource settings; it does not reopen completed core work.

**Files:** `budget.py`, `api.py`, `journal.py`, `policy.py`, `catalog.py`, `resource_actions.py`, necessary `callbacks.py`, `scripts/resource_graphs.py`, curated resource/provenance, `MainActivity.java` copy, and focused budget/retry/journal/resource/catalog tests.

**Interfaces:** Optional `options.patrol.巡逻路线` values `忍村（2小时）`, `忍之谷（4小时）`, `竹叶寨（8小时）`; omitted keeps 2 hours. Optional `options.village.最多扫荡次数` values `1`, `2`; omitted keeps 2. No new top-level request fields. Fixed supported route costs are 2/4/8 特制兵粮丸, one dispatch maximum. Sweep remains 5 rice each; training remains current selected ninja, 5 rice, one start. Run/day currency limits still default zero.

- [x] Write behavioral tests demonstrating selected 4/8-hour cost propagation to policy preflight, request-specific ledger, reservation journal/reload and retry validation. A report charging 2 for a requested 4-hour route is rejected. Existing 2-hour journals remain readable. A one-sweep request cannot authorize a second sweep even with spare rice.
- [x] Add a small validated resource-plan helper or equivalent focused functions in `budget.py`; use the same resolved plan in preflight, execution and retry. Never accept a caller-provided arbitrary cost table. Journal historical validation may allow the closed set of known route amounts, while the live ledger binds the requested route exactly.
- [x] Add fresh compound route selection/start predicates using controller frames `patrol_routes.png`, `patrol_4h.png`, `patrol_8h.png` under `.local/daily-bounty-20260907`. Each selected row independently verifies name, duration, exact cost/currency, selection border and no extra food. Row geometry changes when selected; verify both selection and start with actual native recognizers. No screenshots become tracked assets; existing neutral templates may be reused at verified ROIs.
- [x] Connect selections to ResourceFlow and generic Android catalog spinners; keep unsupported/unknown cost, food, state and receipt failures stopped. The phone persists options through existing UI mechanisms. Tests execute production flow for chosen route, wrong route/cost/no-food, consumed cap, zero budget and cancellation.
- [x] Run focused tests and independent task review, then controller performs full Python/dual ABI Java/lint/build. Controller alone handles actual resource-consuming validation, only within separately approved temporary caps; without that approval test zero-budget and non-consuming navigation only. Record exact evidence scope.

## Execution checkpoint
Tasks 1 and 2 implementation and review gates are complete. Task 3 closed-flow source/test gate is complete; complete real-APK public battle, receipt preview and counter-zero repeat remain unverified. Latest public pilot stops on refresh cooldown, and latest readonly retest timed out entering the bounty parent page. This remains an experimental candidate, not a verified complete daily-battle module.

Task 4 final review and its single fix wave are complete: runtime 4b4899b fixes duplicate outcomes after a transient journal write error; scoped re-review approves the core candidate. Final full Python 254 passed / 3 skipped, Java 21 per ABI, lint 0 errors / 13 baseline warnings per ABI, clean dual-ABI build and signed upgrade passed. Final APK free preset stops at the inherited rank flow after launch/rice success and three checked-unverified tasks; later tasks are unstarted. The explicit launch→zero-budget patrol run then finished correctly. The final saved journal reopens with 21 unique-task runs, no active run and all resource reservations zero. Candidate packaging is complete at dist/android-daily-core-20260906-224508, source snapshot a501800. Both copied APKs match the verified hashes; all 16 Python modules and 85 curated assets match that source/prepared payload. All seven delivered content files match the manifest. This later plan closure changes no runtime or packaged content. Task 3 checkboxes remain open where they combine source implementation with outstanding device combat evidence; no full-battle completion is implied. Exact evidence and limitations are consolidated in docs/validation/2026-09-06-daily-core.md.


## Continuation checkpoint 2026-09-07

Task 5 selected resource options, closed cost/cap propagation, journal/retry validation and zero-budget phone UI gate are complete; its two independent review findings are addressed and scoped re-review passed. Current code has three patrol routes and 1/2-sweep options with all resource limits defaulting to zero. Full Python 287passed3skipped, amended Journal/resource124passed, title native/payload4passed, both ABI Java21 each and lint0errors13baseline each passed. Actual consumption remains unverified because the temporary resource-cap question has not been answered.

Task 3 cooldown and independent refresh/join limits passed task review; parent-title ROI interference is fixed and re-reviewed. Actual app Retry entered the A80 public room after a delayed server transition, but the delayed room was then misclassified as a lobby. The final continuation fix and its deadline amendment are now complete: focused 14 passed, whole trial file non-native 56 passed/37 skipped, final scoped review all findings addressed with no new Critical/Important breakage. Final dual-ABI APKs rebuilt and exact-source/signature/resource checks passed. Before the final device retest, the foreground unexpectedly changed from helper to the game's friends screen with no new helper report; device actions are paused pending confirmation of concurrent operation. Full automatic bounty battle/receipt and the final deadline amendment's APK rerun remain unverified. Read-only audit confirms nine free selections, all eight caps zero, no active run, 29 recent runs, no receipts or resource actions. Treasure entry closed September3 per the official August6 bulletin, so only its existing availability check applies. Earlier checkpoint paragraphs are historical0.3 evidence, not the current rank/resource status; current evidence is docs/validation/current.md.
