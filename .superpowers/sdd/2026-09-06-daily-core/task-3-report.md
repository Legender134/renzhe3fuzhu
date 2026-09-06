# Task 3 implementation report

Status: DONE_WITH_CONCERNS

## Implemented

- Added a closed `DailyTrialFlow` for finite bounty and treasury checks.
- Bounty defaults to read-only remaining-count inspection. Public trial is explicit and bounded to 1/2/3/4 completions and 60/30/120 second room waits.
- Public completion requires the scoped 剑心/创心 OCR normalization only with 卫鲤 Lv.120, A刀疤蝠 Lv.80, a fresh battlefield HUD before each skill gesture, exact 恭喜获得 receipt persistence before dismissal, A级每日悬赏 ranking, and remaining-count delta of exactly one.
- Unknown screens, actor/BOSS changes, failure, timeout, stop, and uncertain receipts fail closed. Known not-ready room timeout uses the observed direct top-left return and requires the parent page.
- Treasury remains a read-only bounded entry check with manual handoff and never consumes owned maps.
- Wired the optional Journal through API -> Engine -> callback for exact reward receipt storage.
- Added generated curated recognition definitions; no upstream battle, invitation, purchase, revive, relay, key, messaging, or actor-change callback was imported.

## TDD evidence

RED command:

`$env:PYTHONPATH='app/src/main/python'; & '.local/toolchain/python310/tools/python.exe' -X utf8 -m pytest tests/test_daily_trials.py -q`

Expected failure before implementation: test collection failed with `ModuleNotFoundError: No module named 'ninja_daily.daily_trials'`.

GREEN focused command:

`$env:PYTHONPATH='app/src/main/python'; & '.local/toolchain/python310/tools/python.exe' -X utf8 -m pytest tests/test_daily_trials.py tests/test_api.py tests/test_runtime_policy.py tests/test_payload.py -q`

Result: `36 passed, 7 skipped in 0.45s`.

Native private-frame command (with both `MAA_NATIVE_DIR` and `MAAFW_BINARY_PATH` set to `.local/deps/maa-python/maa/bin`):

`python -X utf8 -m pytest tests/test_daily_trials.py -q`

Result: `18 passed in 24.32s`. Actual pinned Maa recognition passed for private actor, room/BOSS, battlefield HUD, reward receipt, ranking, and before/after count frames. The first native run exposed case-sensitive `LV.80`; the predicate was corrected and regenerated before this green run.

Full suite command:

`$env:PYTHONPATH='app/src/main/python'; python -X utf8 -m pytest -q`

Result: `158 passed, 33 skipped in 1.48s`.

## Files changed

- `app/src/main/python/ninja_daily/daily_trials.py`
- `app/src/main/python/ninja_daily/api.py`
- `app/src/main/python/ninja_daily/callbacks.py`
- `app/src/main/python/ninja_daily/catalog.py`
- `app/src/main/python/ninja_daily/policy.py`
- `app/src/main/python/ninja_daily/runtime.py`
- `scripts/resource_graphs.py`
- `tests/test_daily_trials.py`
- focused catalog/callback allowlist tests
- generated `vendor/mr3a/resource/pipeline/日常试炼.json` and provenance

## Scope and limitations

- The controller's manual trace is evidence for recognition and flow design, not proof that this app automated the complete battle.
- I did not operate MuMu, ADB, or a browser. Emulator/app execution remains controller-owned and `phone_verified`/`emulator_verified` remain false.
- Public trial navigation into the roster/room is deliberately limited to the new guarded callback and exact screen gates. It requires controller integration validation in the current APK before any verified claim.
- The gathered six 集会所 entries contained no 藏宝图 entry, so treasure combat remains unsupported and reports manual handoff truthfully.

## Self-review

- Confirmed reward persistence occurs before receipt dismissal.
- Confirmed ranking alone cannot complete and a missing Journal blocks dismissal.
- Confirmed skill input requires a freshly captured recognized HUD each time.
- Confirmed finite task deadline scales with selected trial count/wait but remains capped by the global run deadline.
- No account screenshot, APK, signing material, `.local` evidence, or research report is tracked.

## Fix round 1 — nine review findings

- Removed the fictitious lobby-center transition and the claimed caller graph. The callback now starts at a recognized homepage, opens the recognized 忍者 target, verifies scoped 卫鲤/剑心, returns home, opens 集会所, selects the observed 悬赏令 tile and 每日悬赏 card, and reaches the lobby.
- Read-only, zero-count, join-only and timeout paths return through lobby -> 悬赏令 -> 集会所 -> home. A not-ready joined room uses only the observed direct room -> 悬赏令 exit.
- Public discovery is finite: refresh or a recognized A刀疤蝠 row, at most four attempts inside the selected 30/60/120-second queue bound, explicit expired-team handling, and a fresh A刀疤蝠 Lv80 plus not-ready gate after join.
- Prepared-room exit and automated combat remain unsupported because the requested new controller evidence has not arrived. The corrected public path does not press Prepare or a skill; prepared, intro and running states are recognized as non-actionable/unknown and never guessed through. This also removes the prior mixed queue/battle deadline and repeated skill loop. Options remain experimental and return `checked_unverified` with zero completed runs.
- Each callback click now re-captures and re-recognizes its target. The exact observed invitation overlay is collapsed first and recaptured; an unknown friend overlay stops without any background action. Treasury swipes also recapture and revalidate the gathering page immediately before dispatch.
- Treasury starts from home, includes actor preflight, enters gathering, scans initial/right/left panels, confirms the final gathering page and returns home. It never enters or consumes a map.
- Replaced arbitrary frame advancement with a stateful fake whose click/swipe must be legal for the current source scene and named recognized target. Tests cover exact forward/return order, refresh/join, repeated expired joins, actor/BOSS rejection, known/unknown invites, both gathering ends, stop before join, and prepared/intro/running no-action behavior.
- Generated predicates use the pinned upstream 集会所/悬赏令/每日悬赏/back templates where available. Native private-frame positives cover homepage actor and gathering targets, roster, gathering bounty tile, daily card, A-row join target, room/BOSS/not-ready, receipt/ranking/count and known invite. Blank-frame negatives cover actor, join, invite and receipt compounds.

Fix-round RED: the new path-faithful suite initially failed because the production return helper required a lobby even when the observed not-ready room exit had already reached 悬赏令 (`返回链缺少已知页面：bounty_lobby`). The helper was changed to enter the observed return chain at the currently recognized page.

Fix-round GREEN:

- `pytest tests/test_daily_trials.py -q` with pinned native opt-in: `22 passed in 50.51s`.
- Full Python suite without native opt-in: `155 passed, 40 skipped in 9.54s`.

Open evidence issue: current private evidence still does not authorize Prepare, prepared-room timeout exit, or any 卫鲤 skill timing/action. Controller app execution is required before any emulator-verified claim.

## Fix round 2 — rereview defects

- Invitation handling now uses a bounded collapse loop. A persistent known overlay, known-to-unknown replacement, or overlay still present after two collapses stops. Final pre-gesture capture also passes through this gate before reauthorizing the target.
- `_act_on` accepts full authorizing predicates and rechecks them on the exact fresh frame used for dispatch. Join requires lobby plus the compound first A刀疤蝠 row/its own plus; not-ready exit requires not-ready plus A刀疤蝠Lv80. Tests mutate the row and room state during the final capture and prove no gesture is emitted.
- Removed the invented expired confirmation button. The actual `bounty_reopen.png` failure is recognized natively as a lobby failure state and recovery is only the already-observed lobby Refresh action.
- Treasury now identifies compound left and right endpoints by their three distinct visible entries, retries each direction at most three times, and refuses a definitive scan result after no-op/partial swipes. Alternate-panel treasure detection is covered.
- Split ordinary homepage/gathering navigation from public-only actor qualification. Read-only bounty and treasury operate with an unsupported actor and never open the roster.
- Catalog scope now says `公开队伍资格检查（不战斗）`; inert 1/2/3/4 completion choices were removed pending controller combat evidence. The fallback is not reported as a completed public pilot.

Fix-round RED: the path test initially failed after an observed expired join because production treated the real lobby failure state as an unknown list instead of refreshing it (`公开队伍列表状态未知，未加入。`).

Fix-round GREEN:

- Native focused suite including current home, endpoint, expired-row, room, invite, receipt/ranking and blank negatives: `32 passed in 67.88s`.
- Non-native focused suite: `15 passed, 17 skipped in 8.13s`.

Public battle pilot remains open pending prepared-exit and 卫鲤 action-contract evidence; no combat completion is claimed.

## Fix round 3 — public single-ultimate pilot

- Restored the explicit public pilot and 1/2/3/4 completion choices after receiving the prepared-room and skill evidence. Read-only remains the default.
- A run prepares only from a freshly recognized not-ready A刀疤蝠Lv80 room. It treats intro/pre-HUD frames as passive, starts the 180-second combat bound only after a known battle phase, and emits exactly one Accessibility 50 ms gesture at normalized `(80,340)` after a fresh compound Lv80/timer/colored-health/ready-icon HUD.
- Activation is reported only after the observed delayed 卫鲤 cut-in/fireworks state. A persistent ready icon cannot cause another gesture. Follow-up combo buttons remain unsupported and untouched.
- Completion requires a journaled reward receipt before dismissal, the A-rank result, and an exact one-count decrement. Each requested completion rejoins a public room.
- A prepared start timeout now clicks the observed `取消准备`, verifies the same known boss in the not-ready state, and only then uses the observed room back route. It never presses back while prepared.
- Fresh authorization was added to the homepage actor entry and final treasury return. Treasury also checks an endpoint immediately after its third and final swipe.

Fix-round RED: `pytest tests/test_daily_trials.py -q` produced `3 failed, 13 passed, 17 skipped`; the failures showed that the new pilot had no recognized Prepare target and could not authorize the prepared-timeout route.

Focused GREEN without native opt-in: `16 passed, 17 skipped in 8.22s`.

Native evidence added for the observed prepared button, full battlefield HUD, and delayed cut-in. The first native cut-in predicate failed against `frame-050.png`; its stylized title was not OCR-readable, so it was replaced with a compound fire/white-ink visual predicate. The focused positive plus blank-negative check then passed: `2 passed, 34 deselected in 6.55s`.

Final GREEN verification:

- Native private-frame suite: `36 passed in 79.99s`.
- Full Python suite without native opt-in: `163 passed, 46 skipped in 10.43s`.

Evidence limit: the manual probe visually proves one activation and the later receipt/ranking, but does not prove exact skill damage. The app has not run this route, so `emulator_verified` remains false until the controller performs the reserved current-APK pilot.

## Fix round 4 — pilot blockers

- Corrected the receipt and ranking compound `box_index` values so dispatch uses the observed blank dismissal area and bottom yellow confirmation button. Native tests now assert the returned coordinates, rather than only predicate hits.
- The task cap now budgets each selected run as queue wait + 60-second start/pre-HUD + 180-second combat + 30-second receipt wait. The request/global deadline remains the hard upper bound through `min(task_deadline, overall_deadline)`.
- Split start/pre-HUD timing from combat/receipt timing. After the sole permitted ultimate gesture, a recognized boss HUD without the ready icon is a passive state; it cannot emit another gesture and may proceed to the receipt.

Round-4 RED: focused collection failed with `ImportError: cannot import name 'trial_task_cap'`, proving the new phase-budget contract was absent.

Round-4 GREEN:

- Focused non-native suite: `17 passed, 22 skipped in 8.14s`.
- Native private-frame suite, including returned action-box assertions: `39 passed in 72.52s`.
- Full Python suite without native opt-in: `164 passed, 48 skipped in 9.55s`.

An additional RED assertion found that the expanded cap also applied to read-only checks (`330 != 180`). The helper now retains the 180-second cap outside explicit public mode.
