# Saber Rework Part 1: Wounds and Earned Kills (Implementation Plan)

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** A saber cut on a duelist kills only when it's earned: the victim is Open or knocked
down. Every other cut takes a wound sized by the attacker's style.

**Architecture:** The cut grading in `WP_SaberCutResolve` (`code/game/wp_saber.cpp`) stays as it
is: depth, limb or core, touch, grading up within a swing. Only the health it takes changes.
- A per-swing "earned" flag is taken at the swing's first contact, so a swing that starts on an
  Open victim stays earned after the first frame ends the Open.
- The style sheet gets a `wound` share. The difficulty profile gets `woundToPlayer`.
- `WP_SaberCutEffects` stops opening an NPC on a wound.

**Tech Stack:** C++ (OpenJK SP game DLL), MSVC via CMake. Data files: `ext_data/saberanims.cfg`
and `ext_data/difficulty.cfg` (both optional overrides; code defaults are enough).

**Spec:** `docs/superpowers/specs/2026-12-16-saber-rework-design.md`, Part 1 and "Review pins".

## Global Constraints
- **No `MIN()`/`MAX()`:** use `Q_min`/`Q_max`, `Com_Clamp`, or an inline `if`.
- **Jedi Master check:** `G_IsJediMaster()`.
- **No save-version bump.** The new struct fields live in `saberStyleSheet_t` and
  `difficultyProfile_t`, which are not saved.
- **Everything is behind `WP_SaberRules()`.** `g_saberRules 0` is untouched.
- **No dice.**
- **Victims on the new rules:** the player, and NPCs holding a saber (`victim->s.weapon ==
  WP_SABER`). Other `saberFighter` victims keep today's numbers: wampas, bosses without a saber.
  Troopers and droids never reach `WP_SaberCutResolve`.
- **Wound shares** of max health, or of one stage for a boss (`G_BossStageSize`):

  | Cut | Share |
  |---|---|
  | Solid torso or head | `wound` |
  | Shallow torso or head | `wound` x 0.6 |
  | Limb | `wound` x 0.5 |
  | Touch (under `SABER_TOUCH_DEPTH` 2.5) | `wound` / 6 |

- **Values:**
  - `wound` defaults to 0.35 for every style (per-style values come in Part 3).
  - `woundToPlayer`: 0.8 / 1.0 / 1.2 / 1.4 for profiles 0-3.
  - `g_saberPlayerDamageScale` still multiplies player wounds.
- **Earned kill:**
  - The victim is Open (`WP_SaberOpenTime > 0`) or `PM_InKnockDown` at the swing's first contact.
  - The cut is on the torso or head and at least `SABER_TOUCH_DEPTH` deep.
  - It takes all remaining health. A staged boss loses one stage through the existing
    `G_BossStageClamp`; during `bossStageRecover` it takes nothing.
- **Jedi Master:** a solid torso or head cut (`CUT_KILL` grade) on the player kills, earned or
  not.
- **One opening, one cut:** any cut on an Open fighter still ends the Open.
- **Tests:** there is no automated test suite. Each task's "failing test" is its `Test_Queue.md`
  entry, written first: the in-game check, with the exact log line it expects. "Run the tests"
  means a clean build plus the user's in-game log.
- **Build:** `cd /a/JKEnhanced/OpenJK && cmake --build build --config RelWithDebInfo --parallel
  2>&1 | grep -E "error C|error LNK|fatal"`. Expected: no output.
- **Branch:** `saber-part1-wounds`, off `rend2-catchup`. Merge back locally when done. Push only
  `rend2-catchup` to `Test`, and only when the user asks.

## Review Focus
1. **Grading up on an Open victim:** a swing whose first frame touches an Open Reborn (which
   ends the Open) and then goes deep must still kill. That's the per-swing earned flag. Test in
   Task 1.
2. **Undying:** a player with `undying`, or an NPC that can't die, must take an earned kill only
   once per swing (the existing `cut == CUT_KILL` once-per-swing guard). Test in Task 1.
3. **Bosses:**
   - A boss mid-`bossStageRecover` takes nothing from an earned cut.
   - Outside it, a non-earned solid cut takes 35% of the current stage, not a whole stage.
   - Test in Task 1.
4. **Wampas and bosses without a saber keep today's numbers:** a solid core cut on a wampa
   still kills. Test in Task 1.
5. **After a wound, an NPC isn't Open:** an NPC that takes a non-earned wound is not Open
   afterwards, so the follow-up cut is another wound, not a kill. Test in Task 2.

---

### Task 1: Wound shares and earned kills in `WP_SaberCutResolve`

**Files:**
- Modify: `code/game/wp_saber.h` (`saberStyleSheet_t`: add `float wound;` as the *last* member).
- Modify: `code/game/wp_saber.cpp`:
  - the style sheet defaults and parser (~1873-1990);
  - `WP_SaberCutResolve` (~2842-2978);
  - its comment block (~2639).
- Modify: `code/game/g_difficulty.h` and `code/game/g_difficulty.cpp` (add `woundToPlayer`).
- Test: `G:\My Drive\Sheng's JK Enhanced\Plans and Handoff\Test_Queue.md` (new top entry under
  "## Not built yet"; CRLF, UTF-8 BOM).

**Interfaces:**
- **Produces:**
  - `float saberStyleSheet_t::wound`. 0 in a sheet means "use 0.35". Read it through
    `WP_SaberStyleSheet( level )->wound`, which never returns 0 once loaded.
  - `float difficultyProfile_t::woundToPlayer`, parsed from the `woundToPlayer` key.
    `coreCutToPlayer` stays parsed but is no longer read.
  - The `g_debugDamage` line `cut: WOUND <pct>% of <base> (<style>, <solid|shallow|limb|touch>)
    -> <hp>` or `cut: EARNED KILL (<Open|down>)` or `cut: KILL (Jedi Master)`.

- [ ] **Step 1: Create the branch.** Run `git switch -c saber-part1-wounds`. Expected:
  `Switched to a new branch`.
- [ ] **Step 2: Write the failing test: a `Test_Queue.md` entry.** Title it "Saber Part 1:
  wounds and earned kills". Use `g_debugDamage 1`, `d_saberCombat 1`, Medium against
  `npc spawn reborn_new`. Checks:
  - A clean solid torso cut on a guarding or Neutral Reborn: `cut: WOUND 35%`. He lives.
  - The same cut on a Reborn who is Open (after a guard collapse or a perfect parry) or knocked
    down (after a kick): `cut: EARNED KILL`. He dies.
  - A shallow torso cut gives about 21%, a limb cut about 17%, a touch about 6%.
  - A swing that touches an Open Reborn and then goes deep still kills (`EARNED KILL`).
  - A Reborn's solid cut on a Neutral player takes 35% x the difficulty factor (0.8 / 1.0 /
    1.2). On Jedi Master: `cut: KILL (Jedi Master)`.
  - With `undying`: an earned cut on you leaves 1 health and lands once per swing.
  - Tavion: a non-earned solid cut takes about a third of her stage bar. An earned one takes the
    stage. During the stage-recover window it takes nothing.
  - A wampa still dies to one solid cut.
- [ ] **Step 3: Add the data.**
  - `wound` goes at the end of `saberStyleSheet_t`. Default rows are positional, so the field is
    0 there.
  - In `WP_SaberStyleSheet` (or once, where `s_styleSheet` is filled), treat `wound <= 0` as
    0.35.
  - Parser key: `else if ( !Q_stricmp( token, "wound" ) ) { float f; if ( !COM_ParseFloat( p, &f ) ) sheet->wound = f; }`.
  - Add `woundToPlayer` to `difficultyProfile_t` after `coreCutToPlayer`, with defaults
    `0.8f, 1.0f, 1.2f, 1.4f` in `s_defaultProfiles` and a parser line like `coreCutToPlayer`'s.
- [ ] **Step 4: Implement the earned flag.**
  - Add `static qboolean s_earned[MAX_GENTITIES];` and `static const char *s_earnedWhy[MAX_GENTITIES];`
    next to `s_level`.
  - In the "a new swing" block, set it from `WP_SaberOpenTime( victim ) > 0` ("Open") or
    `PM_InKnockDown( &victim->client->ps )` ("down").
- [ ] **Step 5: Replace the health calculation.** Replace the `int take;` block (~2937-2957) with
  a call to a new helper defined just above `WP_SaberCutResolve`:

  `static int WP_SaberCutTake( gentity_t *attacker, gentity_t *victim, saberCut_t cut, qboolean limb, float total, qboolean earned )`

  It returns the health this cut is worth before `s_dealt[v]` is subtracted:
  - **Old rules:** if the victim is not the player and `victim->s.weapon != WP_SABER`, return
    exactly today's values (`CUT_KILL` = `victim->health`, else stage-or-max / 2, 3 or 6).
  - **Kill:** return `victim->health` when either:
    - `earned && !limb && total >= SABER_TOUCH_DEPTH`, or
    - the victim is the player, `G_IsJediMaster()`, and `cut == CUT_KILL`.
  - **Otherwise a wound:** base x share (table above). Round up with `ceil`.
    - Player: base = `maxHealth x woundToPlayer x g_saberPlayerDamageScale`. Reuse the existing
      `maxHealth` expression.
    - NPC: base = `G_BossStageSize( victim )`, or `victim->max_health` when that is 0.
  - Print the `g_debugDamage` line from the Interfaces block. Name the style with the existing
    style-name helper if there is one, otherwise the number.
  - Keep the rest of `WP_SaberCutResolve` as it is: the `cut == s_level[v]` deeper-only block,
    the kill-once guard, `Q_max( 1, take )`.
- [ ] **Step 6: Update the comment block** at ~2639 to the new rule, briefly: "Earned kill: Open
  or down. Otherwise a wound by the attacker's style. Jedi Master: a solid cut on the player
  kills."
- [ ] **Step 7: Build.** Run the build command. Expected: no output.
- [ ] **Step 8: Commit.**
  `git commit -am "Saber Part 1: wounds by style, earned kills (Open or down)"` with the
  `Co-Authored-By` line.

### Task 2: A wound no longer opens an NPC

**Files:**
- Modify: `code/game/wp_saber.cpp`, `WP_SaberCutEffects` (~2982-3021): its header comment and the
  `else if ( victim->s.number != 0 && TIMER_Done( victim, "bossStageRecover" ) )` branch that calls
  `WP_SaberSetOpen( victim, g_saberOpenShort... )`.
- Test: the same `Test_Queue.md` entry.

**Interfaces:**
- **Consumes:** nothing new.
- **Produces:** after a non-earned cut, `WP_SaberOpenTime( victim ) == 0`. The `wasOpen` branch
  (one opening, one cut) is unchanged.

- [ ] **Step 1: Write the failing test.** Add to the entry:
  - Wound a Neutral Reborn, then cut him again at once: the second cut is another `WOUND`, not
    `EARNED KILL`.
  - `d_aiLog` shows no `-> MINE (you are Open)` style change on *his* side after your wound.
- [ ] **Step 2: Remove the branch.** Under `WP_SaberRules()`, a cut on a fighter who wasn't Open
  sets nothing. Replace the comment with: "A wound costs health only (no Open): an opening has to
  be earned."
- [ ] **Step 3: Build.** Expected: no output.
- [ ] **Step 4: Commit.** `git commit -am "Saber Part 1: a wound no longer opens an NPC"`.

### Task 3: Docs and hand-off

**Files:**
- Modify: `G:\My Drive\Sheng's JK Enhanced\Plans and Handoff\Saber_System_Concept.md`:
  - the "Cuts" table and its bullets;
  - "What opens a fighter": drop "A cut on an NPC who was not Open: Open short".
- Modify: `G:\My Drive\Sheng's JK Enhanced\Plans and Handoff\Saber_Rework_Design.md`: mark Part
  1 as built and untested.
- Copy: this plan to `Plans and Handoff\Saber_Rework_Part1_Plan.md`.

- [ ] **Step 1: Update the Cuts section.**
  - The earned-kill rule.
  - The wound table with 0.35 shares.
  - The player difficulty factors (Jedi Master kills).
  - Bosses: stage shares.
  - The scope line: player and saber holders; wampas and saberless bosses keep the old numbers.
- [ ] **Step 2: Fold in today's 12-16 changes,** which the live doc is missing:
  - kicks knock down a lowered guard with no dice (bosses roll);
  - a trade clash ends both phrases;
  - ABANDON needs a 60 ms gap;
  - the pull gate;
  - a fighter cut while down dies.
- [ ] **Step 3: Copy this plan to Drive.**
- [ ] **Step 4: Run the review.** Use `superpowers:requesting-code-review` on the branch diff
  against `rend2-catchup`. Fix confirmed findings, rebuild, commit.
- [ ] **Step 5: Merge.** `git switch rend2-catchup && git merge --no-ff saber-part1-wounds`,
  build. Expected: no output.
