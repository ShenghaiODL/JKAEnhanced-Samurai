# Saber Rework Part 3: Style Profiles Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Each saber style plays differently: its own wind-up range, wound size, guard arc, stop costs, Open length and riposte window. Dual can guard with its off-hand blade while attacking, and dropping to one blade switches to Medium's row.

**Architecture:**
- Every per-style number lives in the existing style sheet (`saberStyleSheet_t`, built-in defaults in `s_defaultStyleSheet`, overridden by `ext_data/saberanims.cfg`).
- The new keys are read where the rule already happens: the wind-up hold (`bg_pmove.cpp`), the guard's stop payment, `WP_SaberOpenBy`, `WP_SaberRiposteHold` and `WP_SaberTradeClash` (`wp_saber.cpp`).
- Everything new sits behind `WP_SaberRules()`.

**Tech Stack:** C++ (OpenJK SP game module, `code/game/`), MSVC via CMake.

**Spec:** `docs/superpowers/specs/2026-12-16-saber-rework-design.md`, "Part 3: style profiles" (plus the "Part 3 table" review pin).

## Global Constraints

- Work in `code/` only. Use `Q_min`/`Q_max`, never `MIN`/`MAX`. No save-version bumps: statics or TIMER_* only. No random rolls.
- New behaviour goes behind `WP_SaberRules()`. The player and NPCs follow the same rules.
- Never edit `.menu` files. Don't touch player aim.
- **Build:** `cd /a/JKEnhanced/OpenJK && cmake --build build --config RelWithDebInfo --parallel 2>&1 | grep -E "error C|error LNK|fatal"`. No output means clean.
- **Test first:** before each task's code, add its checks to `G:\My Drive\Sheng's JK Enhanced\Plans and Handoff\Test_Queue.md`.
  - Put them under a new section "Part 3: style profiles (untested)".
  - The file is CRLF + UTF-8 BOM. Edit it with Python `utf-8-sig` and `newline=''`: `/c/Users/Sheng/AppData/Local/Programs/Python/Python312/python.exe -I`.
- **Asset parity:** `saberanims.cfg` exists in two identical copies. Back up `Mod Assets` first (`saberanims.cfg.part3.bak` beside it), edit it, then copy it byte-identical to the second copy:
  - `G:\My Drive\Sheng's JK Enhanced\Mod Assets (Including Base Files)\ext_data\saberanims.cfg`
  - `G:\My Drive\Sheng's JK Enhanced\Staged and changed files\Mod Assets (Including Base Files)\ext_data\saberanims.cfg`

  If `G:\My Drive` is missing, stop and tell the user to launch Google Drive.
- **Style table** (spec, verbatim). The `wind-up` column is `windupMin-windupMax`:

| Style | wound | wind-up | recover | stopCost | guardArc | ownStopMult | openMult |
|---|---|---|---|---|---|---|---|
| Fast | 0.20 | 200-300 | 350 | 12 | 220 | 1.2 | 0.75 |
| Medium | 0.35 | 300-400 | 500 | 20 | 200 | 1.0 | 1.0 |
| Strong | 0.50 | 450-550 | 750 | 32 | 180 | 0.8 | 1.3 |
| Tavion | 0.40 | 200-300 | 450 | 24 | 180 | 1.1 | 1.0 |
| Desann | 0.55 | 500-600 | 800 | 40 | 180 | 0.7 | 1.5 |
| Staff | 0.35 | 300-400 | 500 | 18 | 280 | 1.0 | 1.3 |
| Dual | 0.25 | 200-300 | 450 | 16 | 260 | 1.2 | 0.9 |
| Katarn | Medium's row | | | | | | |

  - `strikeSpeed` is 1.0 for every style. `weight` keeps today's values.
- **Riposte window per style** (added to Part 3 by the user, 2026-12-16: "some styles better at following up riposte (dual)"). Key: `riposteWindow`, in ms; 0 means use `g_saberRiposteKillWindow` (100).
  - My starting values: Dual 150; every other style 0.

## Review Focus

1. **The cfg wins over the code table.** If `saberanims.cfg` isn't updated, the game keeps the old numbers. Task 1 edits both copies, and its check reads the numbers from the log.
2. **Old cfg key `windup`.** A cfg that only has `windup N` must still load, so set `windupMin = N`. Without this, the user's cfg prints "unknown key" and the style falls back to a zero minimum. Task 1.
3. **A riposte or held Open must not shrink.** Apply `openMult` only in `WP_SaberOpenBy`, never in `WP_SaberSetOpen`: the riposte hold calls `SetOpen(victim, 1500)` and is released at swing end. Task 3.
4. **Heavy (telegraphed) wind-ups keep `g_saberHeavyWindup`** and are never sped to `windupMax`. Task 2.
5. **Off-hand guard needs both blades lit and a real off-hand contact.** A Dual fighter with saber 2 off, or a main-hand contact, keeps today's mutual trade clash. Task 4.

---

### Task 1: New style keys, the spec's numbers, and the cfg

**Files:**
- Modify: `code/game/wp_saber.h` (`saberStyleSheet_t`, ~line 224)
- Modify: `code/game/wp_saber.cpp` (`s_defaultStyleSheet` ~1873, `WP_ParseSaberStyleBlock` ~1928)
- Modify: both `saberanims.cfg` copies (see Global Constraints)

**Interfaces:**
- Produces these fields on `saberStyleSheet_t`:
  - `int windupMin` (replaces `windup`; rename every use);
  - `int windupMax`;
  - `float strikeSpeed`;
  - `float ownStopMult`;
  - `float openMult`;
  - `int riposteWindow`.
- A 0 in a float field means 1.0, the same way `wound` treats 0. A 0 in `windupMax` means no cap.
- Accessors (in `wp_saber.cpp`, exported in `wp_saber.h`). Each falls back as above:
  - `float WP_SaberStyleStrikeSpeed( int saberAnimLevel )`
  - `float WP_SaberStyleOwnStopMult( int saberAnimLevel )`
  - `float WP_SaberStyleOpenMult( int saberAnimLevel )`
  - `int WP_SaberStyleRiposteWindow( int saberAnimLevel )`: returns `riposteWindow` if it's above 0, otherwise `g_saberRiposteKillWindow->integer`.

- [ ] **Step 1: Write the Test_Queue checks** under "Part 3: style profiles (untested)":
  - With `g_debugDamage 1`, a solid clean cut from each style on a guarding reborn logs a wound of Fast 20%, Medium 35%, Strong 50% (Dual 25%, Staff 35%).
  - Fast's guard covers a little wider than Medium's (220 vs 200 degrees). Strong's and Tavion's cover narrower (180): a swing from a bit off to the side gets through.
  - The console shows no "saberanims.cfg: unknown key" lines at map load.
- [ ] **Step 2:** Add the fields and the accessors.
  - Fill `s_defaultStyleSheet` from the style table. Katarn uses Medium's numbers. Keep each row's anims, `weight` and phrases.
  - Rows are positional, so add the new values to every row in the field order of the struct.
- [ ] **Step 3: Parser.** Add the keys `windupMin`, `windupMax`, `strikeSpeed`, `ownStopMult`, `openMult` and `riposteWindow`.
  - Keep `windup N` as an old name: it sets `windupMin`.
- [ ] **Step 4: The cfg.**
  - In every `style` block, replace `windup` with `windupMin` and `windupMax`.
  - Set `stopCost`, `guardArc`, `recover` and `wound` from the table.
  - Add `ownStopMult` and `openMult` to every block. Add `riposteWindow 150` to `dual` only.
  - Add a `style katarn` block if one is missing.
  - Back up first, and keep both copies byte-identical (check with `cmp`).
- [ ] **Step 5:** Build clean.
- [ ] **Step 6:** Commit with the message "Saber Part 3: style sheet keys and the spec's per-style numbers".

### Task 2: Wind-up range and strike speed per style

**Files:**
- Modify: `code/game/wp_saber.cpp` (`WP_SaberWindup` ~1916)
- Modify: `code/game/bg_pmove.cpp` (wind-up cap and fill ~10020-10077)
- Modify: `code/game/g_main.cpp` (remove `g_saberWindupMin` and `g_saberWindupCap`)

**Interfaces:**
- Consumes `windupMin` and `windupMax` from Task 1, and `WP_SaberStyleStrikeSpeed`.
- `int WP_SaberWindup( int saberAnimLevel )` now returns the style's `windupMin`, with no global clamp.
- Produces `int WP_SaberWindupMax( int saberAnimLevel )`: the style's `windupMax`, where 0 means no cap.

- [ ] **Step 1: Test_Queue checks.**
  - With `g_debugBlock 1`, a Strong swing whose stock wind-up is longer prints "WINDUP ... played in 550". A Desann swing prints "played in 600".
  - Fast and Tavion openings start visibly quicker than Medium's (200 ms vs 300 ms).
  - A telegraphed heavy still holds at full draw for `g_saberHeavyWindup`.
- [ ] **Step 2: In `bg_pmove.cpp`:**
  - Replace `g_saberWindupCap->integer` with `WP_SaberWindupMax( pm->ps->saberAnimLevel )` for non-heavy wind-ups.
  - For strike moves (`LS_A_TL2BR`..`LS_A_T2B`), multiply `pm_saberAnimBoost` by the style's `strikeSpeed`. Do it where the riposte boost is applied, under `WP_SaberRules()`.
- [ ] **Step 3:** Remove the two cvars and their externs. Update the comments that name them.
- [ ] **Step 4:** Build clean. Grep `code/` for `g_saberWindupCap|g_saberWindupMin`; there should be no hits.
- [ ] **Step 5:** Commit with the message "Saber Part 3: per-style wind-up range and strike speed".

### Task 3: Own-stop cost, Open length and riposte window per style

**Files:**
- Modify: `code/game/wp_saber.cpp`, in three places:
  - the stop payment, `cost = ... stopCost` near line 2919;
  - `WP_SaberOpenBy` near line 2331;
  - `WP_SaberRiposteHold` near line 2161.

**Interfaces:**
- Consumes `WP_SaberStyleOwnStopMult`, `WP_SaberStyleOpenMult` and `WP_SaberStyleRiposteWindow` from Task 1.

- [ ] **Step 1: Test_Queue checks.**
  - Blocking the same Medium swing costs a Fast guard more Force than a Strong guard: 20 x 1.2 = 24 vs 20 x 0.8 = 16, before the Saber Defense reduction. With `g_debugBlock 1`, compare the logged costs.
  - A drained or perfect-parried Fast fighter stays Open for a shorter time than a Strong one, with the same cause (x0.75 vs x1.3). `d_saberCombat` shows the ms.
  - As Dual, a riposte that starts 120-150 ms after you can act logs "riposte in time". As Medium the same timing logs "too late (window 100)".
- [ ] **Step 2: Stop payment.**
  - Multiply the non-heavy `cost` by the defender's `ownStopMult` (`dps->saberAnimLevel`), before the Saber Defense reduction.
  - Heavy stops get the multiplier too. My call: the spec says "what this style pays for its own stops", with no exception for heavies.
- [ ] **Step 3: Open length.**
  - In `WP_SaberOpenBy`, scale `ms` by the victim's `openMult` before `WP_SaberSetOpen`.
  - Do not change `WP_SaberSetOpen` itself (Review Focus 3).
  - Include the scaled ms in the existing `d_saberCombat` line if one prints there; otherwise add one.
- [ ] **Step 4: Riposte window.**
  - In `WP_SaberRiposteHold`, `window` = `WP_SaberStyleRiposteWindow( opener->client->ps.saberAnimLevel )`.
  - Also widen the early-click hold in `G_RiposteEarlyClick` (`g_active.cpp`) to the same window, so Dual's early click works across its wider window. It is the 100 ms constant there.
- [ ] **Step 5:** Build clean.
- [ ] **Step 6:** Commit with the message "Saber Part 3: per-style stop cost, Open length and riposte window".

### Task 4: Dual's off-hand guard while attacking

**Files:**
- Modify: `code/game/wp_saber.cpp` (`WP_SaberTradeClash` ~3893)

**Rule:**
- It applies when the victim of a would-be trade clash is in `SS_DUAL` with `vps->dualSabers` and both sabers lit, and the closest blade within `g_saberTradeClash` is on saber 1 (the off-hand).
- Then it is a guard stop, not a mutual bounce:
  - only the attacker bounces (`BLOCKED_ATK_BOUNCE`, `SEF_BLOCKED`, `Jedi_PhraseBreak( attacker )`);
  - the Dual fighter's swing carries on;
  - spark and sound as today.
- The Dual fighter pays 1.5 x what an ordinary guard stop of that swing would cost them:
  - the attacker's `stopCost`, or `g_saberHeavyStopCost` for a heavy;
  - times their own `ownStopMult`;
  - with the same Saber Defense reduction;
  - paid through `WP_SaberGuardPay`.
- If that empties their Force, the existing drain path opens them as usual.
- Check order: the saber-lock gate runs first, unchanged.

- [ ] **Step 1: Test_Queue checks.**
  - As Dual, attack into a reborn's swing so that your left blade meets his. With `g_debugBlock 1` the log prints `OFF-HAND GUARD`: he bounces, your swing finishes, and the cost is about 1.5x a normal stop.
  - With the second saber off (toggled), the same contact is an ordinary `TRADE CLASH` (both bounce).
  - An NPC Dual (e.g. a dual-saber reborn) gets the same stop against you.
- [ ] **Step 2:** Track which saber gives `bestDist` in the existing blade loop, then add the branch and log line `OFF-HAND GUARD` (same `g_debugBlock` gate and format as `TRADE CLASH`, plus the cost).
  - The guard-stop cost code is in the stop payment near line 2919. Write one small helper, `static int WP_SaberStopCost( gentity_t *defender, gentity_t *attacker, qboolean heavy )`, used by both places. Use the same heavy test as the stop payment.
- [ ] **Step 3:** Build clean.
- [ ] **Step 4:** Commit with the message "Saber Part 3: Dual's off-hand blade guards while attacking".

### Task 5: One blade lit plays with Medium's row

**Files:**
- Modify: `code/game/bg_pmove.cpp` (style override ~12645-12710)

**Found:**
- Stock JA already switches style when a blade goes out:
  - dual sabers with saber 2 off are forced to `SS_FAST` (`bg_pmove.cpp` ~12706);
  - a staff with one blade uses its saber file's `singleBladeStyle` (~12651), and keeps `SS_STAFF` if that is `SS_NONE`.
- The spec wants Medium's row. My call: switch the stance itself to `SS_MEDIUM`, so the swings you see match the numbers. Swapping only the numbers would leave Fast's look with Medium's timing.

- [ ] **Step 1: Test_Queue checks.**
  - As Dual, toggle the second saber off. The stance changes to Medium's (single-saber Medium swings), and `d_saberCombat` / the HUD style reads Medium. Toggle it back on: Dual again.
  - With a staff that has no single-blade style, one blade lit plays Medium. A staff whose saber file names a single-blade style keeps that style.
- [ ] **Step 2: Implement, under `WP_SaberRules()`:**
  - the dual branch's `SS_FAST` becomes `SS_MEDIUM`;
  - a staff (`saber[0].numBlades > 1`, not `dualSabers`) with `singleBladeStyle == SS_NONE` and only blade 0 lit is forced to `SS_MEDIUM`, with `animLevelOverridden = qtrue`. Place this check before the `cg.saberAnimLevelPending` branch.
- [ ] **Step 3:** Build clean.
- [ ] **Step 4:** Commit with the message "Saber Part 3: one blade lit plays Medium".

### Finish

- [ ] `/code-review` of `rend2-catchup..saber-part3-styles`. Fix the findings, build clean, merge into `rend2-catchup` locally, then `git push Test rend2-catchup`.
- [ ] Copy this plan to Drive `Plans and Handoff`. Update `Saber_System_Concept.md`'s style section with the new keys.
