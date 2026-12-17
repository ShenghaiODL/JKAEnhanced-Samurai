# Saber Rework Part 2: Openings and Defending (Implementation Plan)

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Whoever opens a fighter can use the opening at once: they're freed, their next swing is a
quick riposte, and the opened fighter stands still. Perfect parries get the kjk input. Blocked
swings cost the attacker. Masters read repeated swings.

**Architecture:**
- **One entry point for "X opened Y":** `WP_SaberOpenBy` (wp_saber.cpp). It wraps today's
  `WP_SaberSetOpen`, frees the opener and stamps the riposte. Every "opened by someone" call site
  moves to it.
- **The parry tap stays in pmove** (bg_pmove.cpp). Window size, miss cost and the late press
  are game-side (wp_saber.cpp), checked from `ClientThink_real`.
- **NPC reads** replace the dice-free branch of `WP_NPCPerfectParry` (AI_JediBrain.cpp) and are
  wired into `WP_SaberGuardStop`, the one place a raised guard stops a swing under saber rules.

**Tech Stack:** C++ (OpenJK SP game DLL), MSVC via CMake. Optional data: `ext_data/difficulty.cfg`.

**Spec:** `docs/superpowers/specs/2026-12-16-saber-rework-design.md`, Part 2 and "Review pins".
Part 1 (merged `f049b366`) is the base.

## Global Constraints
- **No `MIN()`/`MAX()`:** use `Q_min`/`Q_max`.
- **No dice:** no `Q_irand` in new logic.
- **No save-version bump:** new state is statics or `TIMER_*`, which are saved already. No
  new `playerState_t` or `gNPC_t` fields.
- **Same rules for the player and NPCs.**
- **Behind `WP_SaberRules()`:** everything new. `g_saberRules 0` is untouched.
- **Comments:** brief, simple words. Files are LF.
- **Tests:** there's no automated suite. Each task's "failing test" is its `Test_Queue.md` checks,
  written first. Put them in a new top entry "Saber Part 2: openings and defending" under
  "## Not built yet". The file is CRLF with a UTF-8 BOM; edit it with Python
  (`encoding='utf-8-sig'`, `newline=''`, keep `\r\n`). "Run the tests" = a clean build plus the
  user's log.
- **Build:** `cd /a/JKEnhanced/OpenJK && cmake --build build --config RelWithDebInfo --parallel
  2>&1 | grep -E "error C|error LNK|fatal"`. Expected: no output.
- **Branch:** `saber-part2-openings`, off `rend2-catchup`. Merge back locally. Push only when the
  user asks.
- **Values (spec):**
  - riposte: 500 ms from the Open; the swing plays at x0.87 of its time;
  - parry window: 400 / 300 / 200 ms by difficulty (profiles 0 / 1 / 2, Jedi Master 3 = 200),
    then the existing style, speed and heavy modifiers, capped at 500 ms;
  - late press: 60 ms;
  - miss: 5 Force;
  - blocked swing: 5 Force to the attacker;
  - NPC read: skill 4-5, same side within 1.5 s, or a telegraphed heavy.
- **Debug lines** (exact formats, used in the user's log reconcile):
  - under `d_saberCombat`: `OPENED %s by %s (%s): %s freed, riposte for 500 ms`, where the
    cause is one of `perfect parry`, `guard drained`, `lock won`, `kick`, `push`;
  - under `d_saberCombat`: `RIPOSTE %s: %s at x0.87`;
  - under `g_debugParry` or `d_saberCombat`:
    - `parry: missed tap, -5 Force`;
    - `parry: LATE press %d ms after the stop -> PERFECT`;
  - under `d_saberCombat`: `perfect parry: %s READ you: you repeated %s (%s side)` or
    `perfect parry: %s READ you: a telegraphed heavy`;
  - the blocked-swing cost uses the existing `guard: %s pays %d Force` line.

## Review Focus
1. **A freed opener that was mid-kick or mid-lock-win anim:** freeing must not cut a kick or a
   lock-win anim into a T-pose. Only saber moves that aren't a live strike are cleared. Test in
   Task 1.
2. **Mashing the parry key:** about 10 presses a second must empty the Force pool in about 2 s
   (5 each). A press that lands a perfect parry or turns a bolt costs nothing. Test in Task 2.
3. **Window stacking:** Easy, a heavy and a fast swing must never give more than 500 ms (plus the
   60 ms late press). Test in Task 2.
4. **Two fighters on one defender:** the side memory belongs to the attacker who swung, so
   alternating attackers don't count as a "repeat". Test in Task 3.
5. **Held while Open, the player:** movement stops but the camera still turns, and no movement
   is held once the Open ends. Test in Task 1.

---

### Task 1: The opener is freed, gets a riposte; the opened fighter is held

**Files:**
- Modify: `code/game/wp_saber.cpp`, `code/game/wp_saber.h`:
  - new `WP_SaberOpenBy` and `WP_SaberRiposteScale`;
  - the call sites in `WP_SaberGuardPay` (guard collapse, ~2404) and `WP_PerfectParryReward`
    (~7196);
  - the push-resist site (~12368).
- Modify: `code/game/g_active.cpp`:
  - the kick-mid-swing site (~2080);
  - the movement hold in `ClientThink_real`, next to the `parryStaggered` button strip (~2670).
- Modify: `code/game/bg_pmove.cpp`:
  - the lock-win Open (~10880);
  - the riposte speed in the saber anim boost block (~10010-10070).
- Modify: `code/game/g_main.cpp`: new cvars.
- Test: `Test_Queue.md` (new top entry).

**Interfaces:**
- **Produces:**
  - `void WP_SaberOpenBy( gentity_t *victim, gentity_t *opener, int ms, const char *cause );`
    (wp_saber.h).
    - It calls `WP_SaberSetOpen( victim, ms )`.
    - If `opener` is a live saber client, it frees the opener. If their `saberMove` is not a
      live strike (`!PM_SaberInAttack`) and they're not in a knockdown, saber lock or kick
      anim, it sets:
      - `weaponTime = 0`;
      - `saberMove = saberMoveNext = LS_READY`;
      - `saberBlocked = BLOCKED_NONE`;
      - `saberBounceMove = LS_NONE`;
      - `torsoAnimTimer = 0`.

      These are the same fields `ClientThink_real`'s riposte block clears (g_active.cpp ~2676).
    - It sets `TIMER_Set( opener, "riposteFrom", g_saberRiposteWindow )` and prints the
      `OPENED` line.
    - `opener` may be NULL; then it's a plain `WP_SaberSetOpen`.
  - `float WP_SaberRiposteScale( gentity_t *ent );` (wp_saber.h):
    - 0.87 (`g_saberRiposteSpeed`) while `ent` has a marked riposte swing; 1.0 otherwise.
    - A swing is marked when a wind-up (`LS_S_TL2BR..LS_S_T2B`) starts while `riposteFrom` is
      running. The mark is `TIMER_Set( ent, "riposteSwing", 1500 )`, and `riposteFrom` is
      removed at the same time, so only the first swing counts.
    - The mark clears when that swing's attack move ends: it's removed when `saberMove` returns
      to a non-start, non-attack move.
  - Cvars (g_main.cpp, archive, with the usual one-line comment):
    - `g_saberRiposteWindow` "500";
    - `g_saberRiposteSpeed` "0.87".

- [ ] **Step 1: Create the branch.** Run `git switch -c saber-part2-openings`. Expected:
  `Switched to a new branch`.
- [ ] **Step 2: Write the failing test.** Create the Test_Queue entry. Setup: `d_saberCombat 1`,
  `g_debugBlock 1`, `d_aiLog -1`, Medium vs `npc spawn reborn_new`. Checks:
  - **Freed after a perfect parry.** Perfect-parry him: `OPENED reborn_new by player (perfect
    parry)`. You can swing at once, with no knockaway recovery first. The swing logs
    `RIPOSTE player: ... at x0.87` and visibly comes out quicker.
  - **Freed after draining him.** Drain his guard to 0: `OPENED ... (guard drained)`. Your next
    swing is a riposte.
  - **Lock and kick.** Win a lock: `(lock won)`. Kick him mid-swing: `(kick)`. Both free you.
  - **He's held.** While he's Open he doesn't step or strafe, only staggers in place. Movement
    comes back when the Open ends.
  - **You're held, camera free.** When he perfect-parries you or drains you (Task 3), you can't
    walk while Open but can turn the camera. Walking comes back when the Open ends.
  - **Only the first swing is quick.** A second swing after the riposte plays at normal speed.
  - **Kick and lock anims aren't cut.** Opening him with a kick or a lock win doesn't snap your
    kick or lock-win anim short.
- [ ] **Step 3: Implement `WP_SaberOpenBy` and the cvars.**
- [ ] **Step 4: Move the call sites to it.**

  | Site | Opener | Cause |
  |---|---|---|
  | `WP_PerfectParryReward` (the `WP_SaberRules()` `WP_SaberSetOpen` on the attacker) | defender | `"perfect parry"` |
  | `WP_SaberGuardPay`'s collapse (the `WP_SaberSetOpen( ent, openMs )`), when `attacker` is a client | attacker | `"guard drained"` |
  | g_active.cpp kick mid-swing | `ent` (the kicker) | `"kick"` |
  | wp_saber.cpp ~12368 push resisted mid-swing | the pusher, if that function has it; otherwise NULL | `"push"` |

  For the lock win in bg_pmove.cpp ~10880: keep its timers, then call a new `extern void
  WP_SaberFreeOpener( gentity_t *opener, gentity_t *victim, const char *cause );` with
  `(pm->gent, genemy, "lock won")`. This is the freeing and riposte half of `WP_SaberOpenBy`,
  split out. `WP_SaberOpenBy` = `WP_SaberSetOpen` + `WP_SaberFreeOpener`.
- [ ] **Step 5: Hold the opened fighter.** In `ClientThink_real`, under `WP_SaberRules()`, for any
  `ent` with `WP_SaberOpenTime( ent ) > 0` that isn't in a knockdown: zero
  `ucmd->forwardmove`, `rightmove` and `upmove`. Leave the angles alone, so the player's camera
  stays free. This one spot covers NPCs too, because their ucmd passes through
  `ClientThink_real`.
- [ ] **Step 6: Riposte speed.**
  - In bg_pmove.cpp's saber anim block, when `windup` (or an attack move `LS_A_TL2BR..LS_A_T2B`)
    starts on `pm->gent`, divide the anim time by the riposte scale:
    - `pm_saberAnimBoost *= 1.0f / WP_SaberRiposteScale( pm->gent )`;
    - scale the wind-up floor `minMs` by `WP_SaberRiposteScale( pm->gent )`.
  - Marking and clearing live in `WP_SaberRiposteScale`'s helpers in wp_saber.cpp. Call a new
    `extern void WP_SaberRiposteMark( gentity_t *ent, int newMove );` at the top of that block.
  - Print the `RIPOSTE` line once, when the mark is set.
- [ ] **Step 7: Build.** Run the build command. Expected: no output.
- [ ] **Step 8: Commit.** `git add` the code files, then `git commit -m "Saber Part 2: openers
  freed, riposte, Open holds still"` with the `Co-Authored-By: Claude Opus 5.5
  <noreply@anthropic.com>` line.

### Task 2: Parry input (kjk scheme)

**Files:**
- Modify: `code/game/g_difficulty.h`, `code/game/g_difficulty.cpp`: new `parryWindow` field.
- Modify: `code/game/wp_saber.cpp`, `code/game/wp_saber.h`:
  - `WP_PerfectParryWindowMs`;
  - `WP_PerfectParrySuccess`;
  - the stop record in `WP_SaberGuardStop`;
  - new `WP_PerfectParryThink`.
- Modify: `code/game/bg_pmove.cpp`, the parry tap (~15522-15539): drop the saber cooldown under
  saber rules.
- Modify: `code/game/g_active.cpp`: call `WP_PerfectParryThink` from `ClientThink_real`, after
  `Pmove`.
- Modify: `code/game/g_main.cpp`: cvars.
- Test: the same Test_Queue entry.

**Interfaces:**
- **Consumes:** Task 1's `WP_SaberOpenBy` (through `WP_PerfectParryReward`, unchanged
  signature).
- **Produces:**
  - `float difficultyProfile_t::parryWindow`: defaults 400 / 300 / 200 / 200, parser key
    `parryWindow`. `parryWindowScale` stays parsed but is not read under saber rules.
  - Under saber rules, `WP_PerfectParryWindowMs`:
    - base = `G_Difficulty()->parryWindow`;
    - then the existing Speed 3, style, swing-speed and heavy modifiers (missiles: the missile
      scale);
    - result capped at `g_perfectParryMax` (500).
    - `g_perfectParryWindow` and `parryWindowScale` are read only when `g_saberRules 0`.
  - `void WP_PerfectParryThink( gentity_t *player );` (wp_saber.h), called each frame for client
    0 under saber rules. It owns three things:
    - **Miss:**
      - A tap is pending while `ps.saberBlockStartTime` is set.
      - It's missed when either:
        - a newer tap replaces it, i.e. the stamp changed and the old one wasn't consumed; or
        - `level.time - saberBlockStartTime > g_perfectParryMax + g_perfectParryLate`.
      - A miss costs `g_perfectParryMissCost` (5) through `WP_SaberGuardCost( player, NULL, 5 )`,
        prints the miss line and clears the stamp.
      - `WP_PerfectParrySuccess` already clears the stamp; it's the "consumed" signal.
      - A tap within 300 ms of a nearby missile (`ps.lastNearbyMissileTime`) is never charged.
    - **Late press:**
      - When a new tap appears (the stamp is this frame's) and `WP_SaberGuardStop` recorded an
        ordinary stop on the player within `g_perfectParryLate` (60) ms that hasn't been
        upgraded yet, the stop is upgraded.
      - Upgrading calls `WP_PerfectParryReward( player, attacker, heavy, qfalse )` and
        `WP_PerfectParrySuccess(...)`, refunds the Force that stop cost, marks it upgraded and
        prints the LATE line.
      - One upgrade per stopped blow.
    - **Stop record:** statics in wp_saber.cpp, written by `WP_SaberGuardStop`'s ordinary-stop
      path when the defender is client 0: attacker number, time, heavy, cost paid, hit point
      and normal.
  - Cvars:
    - `g_perfectParryMax` "500";
    - `g_perfectParryLate` "60";
    - `g_perfectParryMissCost` "5".
    - `g_perfectParryCooldownSaber` is unused under saber rules. The missile 150 ms debounce
      (`g_perfectParryCooldownMissile`) stays.

- [ ] **Step 1: Write the failing test.** Add these checks to the entry, with `g_debugParry 1`:
  - **Window by difficulty.** On Normal, the `parry:` line shows `window 300 ms` against a
    Medium Reborn (Easy 400, Hard 200).
  - **Window cap.** On Easy against a heavy attack, the window never shows more than 500.
  - **Missed tap costs 5.** A tap with nothing coming: `parry: missed tap, -5 Force`, and Force
    drops by 5.
  - **Mashing empties the pool.** Mash the tap about 10 times a second for 2 s and your Force
    pool empties. The guard collapses at 0 (`GUARD COLLAPSED`).
  - **No cooldown.** Two quick taps about 300 ms apart can both perfect-parry two quick swings.
  - **Late press.** Your plain block stops a swing, and you tap just after (within 60 ms):
    `parry: LATE press N ms after the stop -> PERFECT`. He's Open, and the Force that stop cost
    comes back.
  - **Bolts are free.** Turning blaster bolts with taps never logs a missed tap.
- [ ] **Step 2: Add `parryWindow`** (field, defaults, parser) and the cvars.
- [ ] **Step 3: Change `WP_PerfectParryWindowMs`** per the Interfaces block.
- [ ] **Step 4: Drop the saber tap cooldown under saber rules** in bg_pmove.cpp. A tap always
  restamps, except within `g_perfectParryCooldownMissile` of the last stamp while a missile is
  near.
- [ ] **Step 5: Implement `WP_PerfectParryThink`, the stop record, and the call** in
  `ClientThink_real`.
- [ ] **Step 6: Build.** Expected: no output.
- [ ] **Step 7: Commit.** `"Saber Part 2: parry window by difficulty, miss cost, late press"`.

### Task 3: Blocked swings cost the attacker; masters read you

**Files:**
- Modify: `code/game/wp_saber.cpp`:
  - `WP_SaberGuardStop`: the attacker's cost, the NPC read and the side record;
  - new `WP_SaberSwingSide`.
- Modify: `code/game/AI_JediBrain.cpp`, `WP_NPCPerfectParry`: the saber-rules read.
- Modify: `code/game/g_main.cpp`: cvar.
- Test: the same Test_Queue entry.

**Interfaces:**
- **Consumes:** Task 1 (the read's reward goes through `WP_PerfectParryReward` ->
  `WP_SaberOpenBy`).
- **Produces:**
  - `int WP_SaberSwingSide( int saberMove );` (wp_saber.h). It returns `-1`, `1` or `0` from the
    defender's view, from `saberMoveData[saberMove].startQuad`:
    - the attacker's `Q_TL`, `Q_L`, `Q_BL` = `1` ("right");
    - `Q_TR`, `Q_R`, `Q_BR` = `-1` ("left");
    - `Q_T`, `Q_B` and anything else = `0` ("centre").
  - Per-defender statics in wp_saber.cpp: `s_sideBy[d]`, `s_side[d]`, `s_sideMove[d]`,
    `s_sideTime[d]`.
    - `WP_SaberGuardStop` writes them on every stop (perfect or ordinary), after deciding.
    - They're read by `qboolean WP_SaberRepeatedSide( gentity_t *defender, gentity_t *attacker,
      const char **moveName );` (wp_saber.h). It's true if:
      - the same attacker;
      - within 1500 ms (`g_saberReadMemory`);
      - and the same non-centre side as the current swing.
  - Under `WP_SaberRules()`, `WP_NPCPerfectParry( self )` returns qtrue when:
    - `AI_JediBlockSkill( self ) >= 4`;
    - `self->enemy` is a client;
    - and either `WP_SaberRepeatedSide( self, enemy, ... )` or `WP_IsHeavyAttack( enemy )`.
    - No debounce and no `duelRole` test. The old deterministic branch stays for
      `g_saberRules 0`.
  - `WP_SaberGuardStop`'s `perfect` becomes `player window || ( defender->NPC &&
    WP_NPCPerfectParry( defender ) )`. On an NPC read it prints the READ line.
  - **Blocked swing:** on the ordinary-stop path (after the once-per-swing check),
    `WP_SaberGuardPay( attacker, defender, g_saberBlockedCost )`. Default `g_saberBlockedCost`
    "5". A perfect parry doesn't charge it, because the attacker is Open.

- [ ] **Step 1: Write the failing test.** Add these checks to the entry. Use `npc spawn
  reborn_new` for a regular Reborn. For a skill-5 reader use Tavion or Alora: bosses are block
  skill 5. The implementer adds the cheapest way to spawn one to the entry.
  - **Blocked swing costs you.** When your swing is stopped by his guard, the log shows `guard:
    player pays 5 Force`, once per swing. A swing that misses costs nothing.
  - **His blocked swings cost him.** `guard: reborn_new pays 5 Force` when you stop his swing.
  - **Masters read a repeat.** Against a skill-5 fighter, swing from the same side twice within
    1.5 s. The second is perfect-parried: `perfect parry: <name> READ you: you repeated <move>
    (<side> side)`. You're Open and he's freed (`OPENED player by <name>`).
  - **Alternate and he can't.** Alternating left and right swings is never read.
  - **Heavies get read.** A telegraphed heavy into a raised master guard: `READ you: a
    telegraphed heavy`.
  - **Regular Reborn don't read.** A skill-3 `reborn_new` never logs `READ you`.
  - **Two attackers.** With an ally fighting the same master, your swing after the ally's
    same-side swing is not a "repeat".
- [ ] **Step 2: Implement `WP_SaberSwingSide`, the side statics and `WP_SaberRepeatedSide`.**
- [ ] **Step 3: Rewrite `WP_NPCPerfectParry`'s saber-rules branch** and wire it into
  `WP_SaberGuardStop`.
- [ ] **Step 4: Add the blocked-swing cost** and `g_saberBlockedCost`.
- [ ] **Step 5: Build.** Expected: no output.
- [ ] **Step 6: Commit.** `"Saber Part 2: blocked swings cost, masters read repeats"`.

### Task 4: Docs

**Files** (Drive `Plans and Handoff`; back up each before editing):
- Modify: `Saber_System_Concept.md`:
  - "What opens a fighter": the riposte, held while Open, and the new parry input;
  - replace "NPCs do not perfect-parry" with the read rule;
  - the blocked-swing cost;
  - "Data and cvars": the new cvars and `parryWindow`.
- Modify: `Saber_Rework_Design.md`: mark Part 2 built and untested.
- Copy: this plan to `Plans and Handoff\Saber_Rework_Part2_Plan.md`.

- [ ] **Step 1: Update the doc sections above**, in the doc's plain style, quoting the debug
  lines.
- [ ] **Step 2: Mark the design doc and copy the plan.**
