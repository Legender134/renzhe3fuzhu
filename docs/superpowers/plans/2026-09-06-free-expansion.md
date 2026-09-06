# Free Daily Expansion Implementation Plan

> Execute using superpowers:subagent-driven-development in the current session. Use fresh implementers sequentially, task reviews, then one broad final review. The controller owns device operations, packaging and evidence documents.

**Spec:** `docs/superpowers/specs/2026-09-06-free-expansion-design.md`, together with `docs/superpowers/specs/2026-09-06-ninja-daily-assistant-design.md`.
**Baseline:** `2c7ac6a` on existing isolated local branch `feature/android-local`, clean worktree, no remote.
**Goal:** Installable Android expansion with startup/sign-in, offline landlady quiz, convenient selection and failed-task retry.

## Global Constraints

- Android API 30+, arm64-v8a and x86_64; no Root, Shizuku, host service or INTERNET permission. Game package remains com.pandadastudio.ninjamustdie3. Preserve screenshot ownership, stop gate, foreground/viewport/freshness checks and fresh resource per task.
- No actual spending, gifts, chat, invites or matchmaking. Existing denied consumption branches stay denied. Ordinary resource budgets default to 0. No unknown-dialog affirmative click, random answer, account/server switching or accepting new terms.
- Offline MR3A source remains fixed at e0c17b978aa350da823721f7cbdc8b0b65620d46, MaaFramework 5.12.2. Curate only needed code/data/images, preserve licenses/provenance. Never execute raw upstream or print/import its remote credentials or learning module.
- Keep evidence honest: startup home recognition is not a reward receipt; quiz completion and reward receipt are distinct. New catalog emulator_verified stays false until controller records observed evidence; phone_verified remains false.
- Only the controller uses MuMu/ADB. Implementers may edit their task files, run local tests/builds, and commit selected changes with git -c user.name=Codex -c user.email=codex@localhost. Do not publish or clean generated/user-owned state. Do not dispatch subagents.

## Toolchain and source paths

Repository: D:/workspace/renzhe3fuzhu. `.local/toolchain/paths.json` provides java_home, android_sdk, gradle, gradle_user_home, python. Use that Python (3.10); MAA_NATIVE_DIR is `.local/deps/maa-python/maa/bin`. Native Android libraries already prepared under `.local/deps`. Windows PowerShell scripts containing Chinese must use `python -X utf8` and UTF-8 reads. AGENTS.md applies; only selected task paths may be committed.

Full upstream read-only cache: `.local/research/MR3A-e0c17b978aa350da823721f7cbdc8b0b65620d46`. Existing vendor curation script `scripts/prepare_vendor.py`, curated data `vendor/mr3a`, Python host `app/src/main/python/ninja_daily`, Android host `app/src/main/java/io/github/ninjadaily/assistant`. Tests in `tests` and `app/src/test/java`.

### Task 1: Offline startup/sign-in and quiz flows

**Owned files:** `scripts/prepare_vendor.py`; `vendor/mr3a` required new curated graphs/images/question bank/provenance; `app/src/main/python/ninja_daily/{catalog,policy,callbacks,runtime,evidence}.py`; new `quiz.py` for pure matching plus guarded callback; focused `tests/test_free_expansion.py` and necessary existing affected tests. Generated assets are ignored. Do not edit Java, api.py, or packaging documents.

1. Read current catalog/policy/runtime/callbacks/evidence and native graph tests. Read relevant upstream 启动游戏.json, 竞技场.json, data/老板娘问答.json, recognition and text matching helpers. Raw cloud-learning action module is excluded.
2. Write failing meaningful tests before implementation: unknown/ambiguous/conflicting quiz matches produce no target; exact questions/answers including numbers work; similar questions do not silently choose ties; callbacks respect session readiness; new graphs validate in real native resources with all referenced nodes/custom callbacks registered; quiz graph cannot enter running/spending and startup cannot launch alternate package/accept terms. Result evidence differentiates startup/home, quiz terminal, reward confirmation and failed nodes.
3. Curate narrow explicit local startup and quiz graphs with needed images; do not import the full upstream startup or arena graph and rely on unbounded handlers. Question bank is copied unchanged with provenance. Make ordinary `prepare_vendor.py` reproducible from checked-in vendor and `--source` reproducible from pinned cache. No new heavy dependency.
4. Enable catalog `launch` with entry `启动游戏entry` for current logged-in account, ordinary login screen/daily known sign-in and home. Java already starts official game before executing tasks. Use narrow visual recognizers and preserve unknown-state timeout/stop. Existing entry `arena` remains disabled for combat; add supported distinct `quiz` entry named 老板娘问答 and recognize/exit already-answered state. Avoid blindly dismissing unknown popups. Any fixed-coordinate action needs current recognized screen evidence.
5. Implement local-only question matching using 409-row bank. Prefer normalized exact matching; a fuzzy path must require unique separated best match, handle numbers/negations conservatively, and never random fallback. Match question and answer OCR on the same frame and only return unique visible answer rectangle. Unknown/ambiguous questions stop with a useful reason through session.failure; do not mark entire quiz answered. Provide module interfaces suitable for pure unit tests; allow explicit root path passed when registering callbacks.
6. Preserve FIXED/DENIED reapplication. Add precise startup/quiz completion evidence and reasons without claiming sign-in receipt from home alone. Keep task deadline bounded; do not relax global capture, gesture, stop budgets.
7. Run focused tests through red/green then Python suite once; prepare vendor and native validation. Self-review selected diff and commit. Full Android builds/device validation belong to controller after Task 2.

**Report:** private task-1-report.md beside brief: changes, source derivation, exact tests and output, TDD evidence, graph behavior/unsupported states, commits, concerns. Return <=15 lines with status/commits/tests/report path.

### Task 2: Selection presets and persisted failed-task retry

**Owned files:** `app/src/main/python/ninja_daily/api.py`, new `retry.py`, necessary `policy.py` request-count limit if added catalog count requires it; `app/src/main/java/io/github/ninjadaily/assistant/{MainActivity,RunCoordinator}.java`, focused `tests/test_retry.py` and Android tests if pure unit tests help. Read Task 1 committed catalog/evidence interface; do not change its flow logic without reporting concrete integration issue.

1. Add pure Python retry_request(request, report) helper and API JSON wrapper. Select only failed/stopped items and explicitly unstarted items from the same submitted request in original order; blocked, unsupported, completed and checked_unverified are excluded. Add an explicit unstarted marker to api.py appended-unstarted results rather than matching Chinese reason strings. Validate result/request identity, duplicates and options through existing validator; preserve budgets/viewport/options only for selected tasks. Zero candidates returns clear user message and no run.
2. Tests first: failed plus unstarted ordered subset, stopped item, exclude completed/checked/blocked, mismatched IDs/duplicate report rows/corrupt JSON rejected, preserve selected options and viewport without mutation, empty candidate, current-run validation and no automatic retry loop.
3. RunCoordinator stores a request/report pair only for actual task runs, atomically as one preferences value, separately from lastReport used for diagnosis/selftest. Do not associate late reports with a newer request; use per-start local captured request. Restores pair after activity/process recreation. Diagnostic errors/selftest never become retryable task reports. Normal busy/service/stop gate still governs retry. No new exported interface.
4. MainActivity adds buttons 免费日常预设, 清空选择, 重试上次未完成项. Preset selects launch first, all supported individual free tasks including quiz, excludes aggregate when individual rewards selected; user still presses 开始. Clear only affects selection. Retry builds from saved pair, launches only after the explicit retry click, indicates candidates or reason none. Existing config edits must not rewrite saved retry settings. New tasks appear with truthful pending validation labels. Completed display becomes general 已确认完成 while reason communicates actual proof. Align viewport UI ratio tolerance with Python .003 if touching validation.
5. Run focused tests and Python suite once; Gradle :app:testX86_64DebugUnitTest :app:assembleDebug :app:lintX86_64Debug using existing paths. Record existing vs new lint warnings. Self-review and commit only owned files.

**Report:** private task-2-report.md beside brief, same contract including exact commands/output and persistence semantics. Return <=15 lines.

## Controller acceptance and delivery

After task gates, verify fresh APK on MuMu through normal UI, startup, quiz if available, retry/stop and prior free task regression. Inspect actual screenshots; no guessing tap targets. Generate unique evidence files and truthful validation notes. Repair device-discovered implementation issues through original implementer then scoped review. Run final whole expansion review on most capable model over baseline..HEAD with task evidence and deferred minors. Package fresh arm64/x86_64 APKs, git source ZIP, hashes and manifest into a new dist directory, preserving old delivery. Ensure exact reviewed source and package hashes match; share APK/usage links with concise limitations. Inventory task-relevant local-only state as keep/archive/cleanup candidate without deleting anything. Root may write plans, validation/usage/build docs, packaging helpers, and private evidence but not bypass implementation fix review.
