# Android Local Ninja Assistant Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development. Execute continuously; user has authorized development. Steps use checkbox syntax.

**Goal:** Build a real Android APK which runs MR3A daily task flows on the phone through AccessibilityService, with no Root, Shizuku, PC or cloud runtime.

**Architecture:** Bundle pinned MR3A resources and Python callbacks with MaaFramework Android native libraries via Chaquopy. A guarded custom controller communicates with a Java AccessibilityService; a plain Android UI handles permissions, task selection, progress, stop, diagnostics and local reports. Keep task evidence separate from upstream pipeline success.

**Tech Stack:** Java 17, Android minSdk 30 / compileSdk 35 / targetSdk 35, AGP 8.9.2, Gradle 8.11.1, Chaquopy 17.0.0 / Python 3.10, MaaFramework 5.12.2, MR3A e0c17b978aa350da823721f7cbdc8b0b65620d46, numpy 1.26.2, opencv-python 4.5.1.48, strenum 0.4.15.

**Spec:** docs/superpowers/specs/2026-09-06-ninja-daily-assistant-design.md

## Global Constraints

- Android 11+ (API 30), arm64-v8a and x86_64, no Root / Shizuku / ADB / PC at runtime.
- Target package: com.pandadastudio.ninjamustdie3. App package: io.github.ninjadaily.assistant.
- No Internet permission, remote telemetry, metadata fetch, arbitrary shell or game account credential handling in shipped app.
- Game stays foreground, landscape, unlocked. Stop blocks every new gesture within 2 seconds; screenshot/gesture waits bounded.
- Preserve all 13 upstream daily tasks in catalog. Supported routines actually execute; unsupported entries disabled with reasons. Distinguish imported availability, emulator verification and phone verification.
- Premium resources, purchases, paid revives, keys, summon tokens, invitations, gifts, chat and matchmaking prohibited initially. Ordinary resources require a user-selected budget and reviewed consumption path.
- Per-task fresh mutable state; enforce guards after user options and through custom callback overrides. Frame/coordinate errors, stale frames, non-game foreground and permission revoke fail closed.
- Never infer game completion from Maa Status.Succeeded alone; inspect error nodes, explicit outcome evidence and branch paths. Unknown completion becomes checked/unverified.
- Keep imported licenses and provenance. Preserve existing docs/private .local files. No publishing, deletion or cleaning. Local commits use per-command git -c user.name=Codex -c user.email=codex@localhost.

## File Map and Contracts

- app/src/main/python/ninja_daily/: catalog/configuration/policy, viewport, evidence, Maa runtime and public API.
- app/src/main/python/mr3a_registry.py: in-process registration replacement for transformed upstream decorators.
- vendor/mr3a/: curated upstream assets and agent with license/provenance; no static remote credentials or network downloader.
- scripts/prepare_vendor.py: deterministic fixed-source extraction/patching to app inputs, provenance and checks.
- tests/: Python behavior tests using real task JSON and synthetic controller traces.
- app/src/main/java/io/github/ninjadaily/assistant/: MainActivity, AssistantAccessibilityService, ControlBridge, RunCoordinator; private storage/UI helpers as needed.
- app/src/main/res/: theme, Chinese strings, accessibility declaration and icon.
- app/src/main/assets/: prepared resource payload; app/src/main/jniLibs/: verified Maa native libraries. Generated/ignored inputs must be regenerable.
- build.gradle, settings.gradle, gradle.properties, app/build.gradle, gradlew.bat, gradle/wrapper/: pinned Android build.
- docs/android-usage.md, docs/validation/: usage and measured validation/coverage.

**Public Python API**, exported by ninja_daily.api, JSON strings for Java:
`catalog(data_root: str) -> str`, `diagnose(data_root: str, library_dir: str, bridge) -> str`, `run(data_root: str, library_dir: str, bridge, request_json: str) -> str`, `stop() -> None`, `status() -> str`.
Run blocks on Java worker, never UI. Stop must work concurrently and callbacks honor bridge.isStopped(). Status JSON includes state/task/message/results; each result includes id/name/state/reason/evidence. Request includes task IDs, per-task options, budgets, optional viewport [x,y,width,height].

**Java bridge instance methods**, thread-safe and bounded:
`byte[] capture()` lossless image bytes at physical resolution (BMP24 avoids device-observed PNG compression timeouts); `boolean tap(int x,int y)`; `boolean swipe(int x1,int y1,int x2,int y2,int durationMs)`; `boolean key(int keyCode)` (BACK/HOME only); `boolean launchGame()`; `boolean isReady()`; `boolean isGameForeground()`; `boolean isStopped()`; `void onStatus(String json)`.
Capture may read this app's diagnostic screen for self-test; runtime gestures only target game. No hidden shell APIs. Check frame age/size before actions. UI sets coordinator atomic stop first, then calls Python stop off UI.

`void releaseCapture()` completes capture ownership: copy the returned lossless byte buffer synchronously, then release it in a finally block. The service reuses one buffer and must not overwrite it while a caller owns it. Expired callbacks must not publish frames. Both Python and Java self-test callers follow this contract.

## Task 1: Mobile task runtime and imported flow policy

**Files:** Create Python modules, tests, vendor and preparation script listed above. Do not edit Java/Gradle.
**Consumes:** fixed source at .local/research/MR3A-e0c17b978aa350da823721f7cbdc8b0b65620d46; controller downloads Maa bindings/native release under .local/deps.
**Produces:** Public Python API/bridge contract above and resource layout documented for Task 2.

- [x] Write failing behavior tests: isolated per-task options, unknown options rejected, hard guards, zero budget skips, complete daily catalog, viewport translation/bounds, error-node precedence, unverified success, stopped/failed callbacks never complete.
- [x] Inspect actual task graphs/imports. Curate attributed vendor; remove downloader/static remote credentials and desktop startup. Replace decorator imports with explicit registry and retain useful offline callbacks/data.
- [x] Implement needed PI imports/options, strict request validation, supported/blocked status and safe free reward/summon/rice paths without gifts. Disable unsafe modules with clear reasons until constrained. Expose individual reward tasks besides daily aggregate.
- [x] Implement pure geometry/evidence logic. Long screens require calibrated viewport or verified black borders; never stretch. Reaching home alone isn't reward evidence.
- [x] Implement custom controller via bridge and in-process registry, pinned library loading, offline metadata, execution/progress/stop/timeout. Each task gets fresh state; guards cover dynamic Context changes and all callbacks. Diagnose loads native runtime/resources, screenshots and read-only home recognition with concise JSON.
- [x] Run RED/GREEN focused tests then full Python suite. Record Android-only test gaps. Self-review and commit only owned files; report API/layout/tests/device gaps.

## Task 2: Android host, permissions, UI and package

**Files:** Java, resources, manifest and Gradle build files above. Python integration fixes only when needed, document reasons.
**Consumes:** Task 1 contracts and layout; controller-provisioned JDK/SDK/native under .local.
**Produces:** debug APKs arm64-v8a/x86_64, Chinese UI, normal accessibility authorization, local status/reports.

- [x] Add meaningful lifecycle/gesture gate tests where separable. Pinned build embeds Python/numpy/OpenCV/native Maa; no Internet permission or external helper.
- [x] Implement public AccessibilityService APIs on correct threads with bounded waits. Close screenshot hardware buffers; avoid deadlocks/stale references. Foreground/lock/frame age/bounds/stop checked immediately before dispatch. Revoke/rotation cancels queued work so stale callbacks cannot input later.
- [x] Single-run coordinator, immediate stop flag, progress and report persistence, off-UI extraction. Deny duplicate start and preserve previous reports. Finally cleanup cannot mask failure.
- [x] Chinese UI: permission setup/status, diagnosis, task rows/support reasons, options/budgets for supported routines, start/stop/results. Small TYPE_ACCESSIBILITY_OVERLAY stop control and visible ongoing status. Handle insets/font sizes and save selection. No false completed badges.
- [x] Build/install in MuMu and verify cold start/library/screenshot, normal authorization and controlled app-owned self-test gesture before game actions. Self-test cannot expose exported automation receiver. Fix integration failures from logs.
- [x] Self-review/report runtime evidence; commit source/config/license metadata. APK/log/toolchain ignored.

## Task 3: Real task verification, packaging and instructions

**Files:** Scoped diagnosed fixes; docs/android-usage.md, docs/validation/2026-09-06-android.md, needed reproducible bootstrap scripts.
**Consumes:** working APK; user's MuMu logged-in game.
**Produces:** dist APKs/checksums/source archive, honest task coverage.

- [x] Controller observes/operates device, implementer fixes diagnosed issues. Read-only game diagnosis, one available free task/repeat, stop/revoke/foreground checks. No resource spending/gifts/invites/chat/match in live test.
- [x] Inspect screenshots and graph logs to expand free-task compatibility and distinguish missing prerequisites from bugs. Per-task executed/checked/skipped/unsupported evidence; don't equate resource load with full daily coverage.
- [x] Demonstrate execution without ADB connection, retrieving local results afterward. Build both ABIs, verify manifest/native ABIs/signing/checksums; record physical phone, long-screen and second-refresh gaps.
- [x] Run relevant tests/build/device checks after fixes, independent broad final review, Chinese usage incl restricted settings if encountered.
- [x] Preserve/inventory local artifacts as keep/archive/cleanup candidate, no deletion or remote publishing. Final explains tested scope and limitations.

## Local delivery disposition

Whole-branch review of 84bfb7b..2fde11f approves the limited local debug build, with no Critical/Important blocker. The selected source ZIP is fixed at reviewed commit 2fde11f and contains 127 files; APK/source/checksums are in dist/android-local-20260906-095620. Root verified source export bytes, signatures, ABI/native hashes and absence of private artifacts. This checklist update changes no packaged source.

Deferred Minor work: align UI/runtime viewport tolerances; add a permanent/limited-time adaptation catalog and a dedicated retry-failed selector if that scope is pursued; retain the ten known lint warnings as polish. Physical phone, long screen,16KB,second refresh,active rotation and second live house cancellation remain unverified. Keep feature/android-local and all local artifacts; no remote publication or cleanup.
