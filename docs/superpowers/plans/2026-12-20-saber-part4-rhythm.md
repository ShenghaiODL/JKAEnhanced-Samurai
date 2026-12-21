# Saber Rework Part 4: NPC Duel Rhythm Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** NPC saber duels get a standoff, burst, apart rhythm. NPCs wait outside reach instead of hovering in it, open on the side you guarded least recently, break off after two stopped swings, all step apart after a burst, guard a side switch more slowly, and skilled ones charge with a visible tell.

**Architecture:**
- Movement is decided in `Jedi_DuelBand` (`AI_Jedi.cpp`). The choice of what to do is made in `AI_JediTactic` (`AI_JediBrain.cpp`). The swings are picked in `Jedi_PhraseThink` (`AI_Jedi.cpp`). Guard timing is set in `Jedi_GuardReact`. The bookkeeping for stops and sides is in `WP_SaberGuardStop` (`wp_saber.cpp`).
- New state lives in per-entity statics or TIMER_*. No save fields.
- Everything new sits behind `WP_SaberRules()`. Every choice prints its reason under `d_aiLog`.

**Tech Stack:** C++ (OpenJK SP game module, `code/game/`), MSVC via CMake.

**Spec:** `docs/superpowers/specs/2026-12-16-saber-rework-design.md`, "Part 4: NPC duel rhythm" and the "Burst priority" and "Side map" review pins.

## Already built (checked 2026-12-20; do not rebuild)
- **You're Open, so he cuts at once.** This is the `answer` in `Jedi_PhraseThink`, and it overrides the beat.
- **Turtling, so a guard-breaker.** `AI_JediForcePick` picks kick, push or pull, and logs "enemy turtling".
- **Patience in reach.** `SIT_NEAR` in `AI_JediTactic` logs "waits for you to commit (patience N, M ms)", then "done waiting".
- **Winning a lock.** The loser is Open, so the answer above covers it.
- **Giving ground in the follow-through.** This exists for skill 3+ only (`Jedi_DuelBand`, `phrase == 1`). Task 4 widens it.

## Global Constraints
- Work in `code/` only. Use `Q_min`/`Q_max`, never `MIN`/`MAX`. No save-version bumps: statics or TIMER_* only.
- **No random rolls.** Ties are broken in a fixed order (rotation, then entity number).
- New behaviour goes behind `WP_SaberRules()`. The player is never moved or steered by these rules.
- `enemy_dist` / `enemyDist` in these functions is measured from the blade's reach: 0 is the edge of striking range, and a negative value is inside it.
- **Build:** `cd /a/JKEnhanced/OpenJK && cmake --build build --config RelWithDebInfo --parallel 2>&1 | grep -E "error C|error LNK|fatal"`. No output means clean.
- **Test first:** before each task's code, add its checks to `G:\My Drive\Sheng's JK Enhanced\Plans and Handoff\Test_Queue.md`, in a new top section "Saber Part 4: duel rhythm (built ..., not tested)".
  - The file is CRLF + UTF-8 BOM. Edit it with Python `utf-8-sig` and `newline=''`: `/c/Users/Sheng/AppData/Local/Programs/Python/Python312/python.exe -I`.
  - If `G:\My Drive` is missing, stop and tell the user to launch Google Drive.
- **Spec values (verbatim):**
  - standoff at reach + 16-32 units;
  - side memory 0.9 s, adding 150 / 100 / 50 ms for skill 1-2 / 3-4 / 5;
  - charge for skill 3+ or a boss, 4-8 m out, with a 600 ms shout, then 4-8 s between charges;
  - two stopped swings end the burst.
- **My conversion:** 1 unit is about 1 inch, so 4-8 m = 160-320 units from the NPC to the enemy (`Distance`, not reach-relative).
- **In-game setup for every check:** `debuglog`, `d_aiLog -1`, `g_debugBlock 1`, `d_saberCombat 1`. Then `npc spawn reborn_new`, and Tavion for the skill 5 and boss cases.

## Review Focus
1. **An Open enemy still gets cut at once.** Break-off, standoff and charge must never delay the `answer` path ("Burst priority" pin). Task 3 pins this.
2. **The player chasing an NPC that backs off.** The standoff must not turn into an endless retreat. Patience keeps running while he steps back, and a skilled NPC's give-ground still ends at a wall. Task 1 pins this.
3. **Groups.** `JT_KEEP_DISTANCE` (waiting its turn) and the second blade keep their own spacing. The standoff applies only to the lead or a lone duellist. Task 1.
4. **A charge interrupted** (pushed, gripped, knocked down, or the enemy goes out of sight) ends cleanly. The NPC is never stuck in the shout pose. Task 6.
5. **Scripted NPCs.** `SCF_CHASE_ENEMIES` off, or `SCF_DONT_FIRE`, keep today's hold-the-spot behaviour. No standoff walk-ins and no charges. Tasks 1 and 6.

---

### Task 1: Standoff outside reach, no hovering

**Files:**
- Modify: `code/game/AI_Jedi.cpp` (`Jedi_DuelBand` ~6869)
- Modify: `code/game/AI_JediBrain.cpp` (`AI_JediTactic`, `SIT_NEAR` ~1028)

**Rule:**
- An NPC that isn't pressing waits at the edge: `enemy_dist` 16-32. "Pressing" means role `JT_PRESS` with a phrase allowed now, or a phrase under way.
- Under 16 it steps back. Over 32 it walks in, but only with `SCF_CHASE_ENEMIES`, as today.
- Between 16 and 32 it circles with today's side-step beat.
- When patience runs out ("done waiting") or the phrase gap ends, it walks in and starts the phrase as before.
- The existing branches stay as they are:
  - giving ground while the enemy swings;
  - pressing in with a phrase (`phrase == 2`);
  - the follow-through step-back (Task 4 changes this one).
- `SIT_NEAR`'s `inReach` hysteresis (32, then 64) already holds the 16-32 ring as "in reach", so patience keeps counting while the NPC waits there.

**Interfaces:**
- Produces `qboolean Jedi_PressingNow( gentity_t *npc )` in `AI_Jedi.cpp`. It returns true if a phrase is under way, or if the tactic is `JT_PRESS` and `Jedi_PhraseThink` would start a phrase this think (gap done, attack delay done). `Jedi_DuelBand` uses it to choose between holding the edge and walking in.

- [ ] **Step 1: Test_Queue checks.**
  - A lone Reborn you don't attack stands just outside his reach and circles. `d_aiLog` shows "waits for you to commit", then "done waiting". He walks in and swings. He never stands inside reach without swinging for longer than his patience (logged ms).
  - Step into his reach and hold still: he steps back out to the edge (`standoff: steps back to the edge (dist N)`), or attacks if his patience is up.
  - Back away from him: he follows to the edge, and doesn't hold you at arm's length forever. A phrase comes within his patience time.
  - In a group, the one waiting its turn keeps its distance as before (`someone else has the lead`).
- [ ] **Step 2:** Implement the rule in `Jedi_DuelBand`. Add `Jedi_PressingNow`. Log each standoff movement change once under `d_aiLog` (`standoff: steps back / holds the edge / walks in`), not every think.
- [ ] **Step 3:** Build clean.
- [ ] **Step 4:** Commit with the message "Saber Part 4: standoff outside reach, no hovering".

### Task 2: Bursts open on the side you guarded least recently

**Files:**
- Modify: `code/game/wp_saber.cpp` (beside `WP_SaberSwingSide` ~2877, and the side bookkeeping in `WP_SaberGuardStop` ~3013)
- Modify: `code/game/wp_saber.h`
- Modify: `code/game/AI_Jedi.cpp` (`Jedi_PhraseThink`, phrase start ~6020)

**Side map** (spec pin): a swing is classed by where it starts, from the defender's view.
- Attacker starts at TL, L or BL: it comes at the defender's **right**.
- Attacker starts at TR, R or BR: it comes at the defender's **left**.
- T2B, stabs and anything non-directional: **centre**.

**Interfaces:**
- Produces in `wp_saber.cpp`, exported in `wp_saber.h`:
  - `enum { SWING_FLANK_CENTRE = 0, SWING_FLANK_RIGHT = 1, SWING_FLANK_LEFT = 2 };`
  - `int WP_SaberSwingFlank( int saberMove )`
  - `const char *WP_SaberFlankName( int flank )`: returns "your right", "your left" or "the centre".
  - `int WP_SaberFlankGuardedAt( const gentity_t *attacker, const gentity_t *defender, int flank )`: the `level.time` at which the defender's guard last stopped one of this attacker's swings on that flank, or 0 if it never has. Record it in `WP_SaberGuardStop`, once per swing, next to the existing side memory: `[attacker][flank]`, together with which defender it was.
- Task 5 uses `WP_SaberSwingFlank`.

**Rule:**
- At phrase start, not for an `answer` on an Open enemy, the NPC takes the phrase whose first swing's flank has the oldest `WP_SaberFlankGuardedAt`. A flank never guarded counts as oldest.
- Ties go to the next phrase in today's rotation. This keeps it learnable and free of dice.
- Log: `JEDI <name> (<n>): phrase K opens on <flank> (you last guarded it N ms ago / never)`.

- [ ] **Step 1: Test_Queue checks.**
  - Block a few of a Reborn's bursts. Each new phrase's log line names a flank, and it's the one your guard met least recently.
  - It isn't strictly in turn any more: the phrase numbers in the log no longer run 0, 1, 2, 3.
  - Block only swings from one side: the next burst opens on the other side, or the centre.
- [ ] **Step 2:** Add the flank functions and the per-attacker flank times.
- [ ] **Step 3:** Change the phrase pick at phrase start in `Jedi_PhraseThink`, and add the log line.
- [ ] **Step 4:** Build clean.
- [ ] **Step 5:** Commit with the message "Saber Part 4: bursts open on the side you guarded least recently".

### Task 3: Two stopped swings end the burst

**Files:**
- Modify: `code/game/wp_saber.cpp` (`WP_SaberGuardStop`, the plain-stop path)
- Modify: `code/game/wp_saber.h`
- Modify: `code/game/AI_Jedi.cpp` (`Jedi_PhraseThink`)
- Modify: `code/game/AI_JediBrain.cpp` (`AI_JediTactic`)

**Interfaces:**
- Produces:
  - `int WP_SaberOwnStopsInPhrase( const gentity_t *attacker )`: how many of this attacker's swings a guard has stopped since `WP_SaberOwnStopsClear`. Count once per swing, plain stops and perfect parries both.
  - `void WP_SaberOwnStopsClear( gentity_t *attacker )`: called at every phrase start (`Jedi_PhraseThink`) and by `Jedi_PhraseBreak`.
  - `qboolean Jedi_BrokeOff( const gentity_t *npc )`: true until the NPC is back at the standoff edge (`enemy_dist` >= 16) or 1500 ms have passed.

**Rule:**
- While a phrase is under way, the second stopped swing ends it the way `Jedi_PhraseBreak` does.
- Then, if `AI_JediForcePick` has a guard-breaker with its reason, he uses it. Otherwise he steps apart (`Jedi_BrokeOff`), with `Jedi_DuelBand` backing him to the edge.
- Log `JEDI <name> (<n>): breaks off - you stopped 2 swings` plus the follow-up (`kick - enemy turtling` / `steps apart`).
- **Burst priority:** if the enemy is Open, the `answer` path still fires at once, break-off or not.
- A charge's swing (Task 6) counts toward the tally.

- [ ] **Step 1: Test_Queue checks.**
  - Block two swings of a Reborn's 3-swing phrase: the third never comes, `breaks off - you stopped 2 swings` is logged, and he steps back to the edge or kicks or pushes with a reason.
  - Perfect-parry one swing: he's Open as before, and the break-off line doesn't matter.
  - If you're Open right after his break-off (your guard drained), he still cuts at once.
- [ ] **Step 2:** Add the counter and its clear calls.
- [ ] **Step 3:** Add the break-off in `Jedi_PhraseThink` and the follow-up choice in `AI_JediTactic`. Add the log lines.
- [ ] **Step 4:** Build clean.
- [ ] **Step 5:** Commit with the message "Saber Part 4: two stopped swings end the burst".

### Task 4: Every NPC steps apart after a burst

**Files:**
- Modify: `code/game/AI_Jedi.cpp` (`Jedi_DuelBand`, `phrase == 1` branch)

**Rule:**
- Drop the `AI_JediBlockSkill( NPC ) >= 3` gate and the `enemy_dist < 24` limit.
- After any burst's follow-through, every NPC backs to the standoff edge (`enemy_dist` 16). This goes through Task 1's standoff, so skill only changes when the guard comes back up (`recover`), not whether he steps apart.

- [ ] **Step 1: Test_Queue check.** A skill 1-2 Reborn (`reborn`, not `reborn_new`) steps back out of reach after every phrase. Before, he stayed in your face.
- [ ] **Step 2:** Implement.
- [ ] **Step 3:** Build clean.
- [ ] **Step 4:** Commit with the message "Saber Part 4: every NPC steps apart after a burst".

### Task 5: Guard side memory

**Files:**
- Modify: `code/game/AI_Jedi.cpp` (`Jedi_GuardReactionMs` ~4323, `Jedi_GuardReact` ~4478, `Jedi_GuardDownReason`)
- Modify: `code/game/wp_saber.cpp` and `wp_saber.h` (a per-swing start time beside `s_swingId` ~2561)

**Interfaces:**
- Consumes `WP_SaberSwingFlank` (Task 2).
- Produces:
  - `int WP_SaberThisSwingTime( const gentity_t *ent )`: ms since the current swing (`s_swingId`) began, or -1.
  - `int WP_SaberLastParryFlank( const gentity_t *defender, int *ageMs )`: the flank of the last swing this defender's guard stopped, read from the existing `s_sideMove` / `s_sideTime`.

**Rule:**
- If the enemy's current swing comes from a different flank than the NPC's last parry, and that parry was 900 ms ago or less, the NPC's guard needs its reaction time plus 150 / 100 / 50 ms (blockSkill 1-2 / 3-4 / 5).
- That delay counts from the start of this swing, not from the start of the run.
- While the swing is still inside the delay, the held guard (`saberBlockingTime`) doesn't cover it. Drop the hold for the switched swing.
- `Jedi_GuardDownReason` names the case: `side switch: your swing came from <flank>, he guarded <flank> (needs N ms more)`.

- [ ] **Step 1: Test_Queue checks.**
  - Against a skill 5 Reborn or Tavion, alternate sides fast (left-to-right, then right-to-left): some switched swings land, and `GUARD DOWN ... side switch` shows `needs 50 ms more` for skill 5 and 150 for a skill 1 Reborn.
  - The same side twice in a row: no side-switch line.
- [ ] **Step 2:** Implement the two accessors and the reaction change.
- [ ] **Step 3:** Build clean.
- [ ] **Step 4:** Commit with the message "Saber Part 4: guard side memory".

### Task 6: The charge

**Files:**
- Modify: `code/game/AI_JediBrain.cpp` (`AI_JediTactic`, `SIT_FAR` menu)
- Modify: `code/game/AI_Jedi.cpp` (new `Jedi_ChargeThink`, called from `Jedi_Combat` before `Jedi_DuelBand`)

**Interfaces:**
- Produces:
  - `qboolean AI_JediChargeReady( gentity_t *npc, float rawDist, const char **why )`: the conditions below.
  - `void Jedi_ChargeStart( gentity_t *npc )`;
  - `int Jedi_ChargeStage( const gentity_t *npc )`: 0 none, 1 shout, 2 run.

**Rule:**
- **Ready** when all of these hold:
  - skill (blockSkill) 3+ or `NPCAI_BOSS_CHARACTER`;
  - `SCF_CHASE_ENEMIES` set and `SCF_DONT_FIRE` clear;
  - the enemy has a saber and is in clear line of sight;
  - `Distance` 160-320 units;
  - 4000-8000 ms since the last charge. The wait is fixed per NPC, `4000 + ( s.number % 5 ) * 1000`, not rolled.
- **Shout, 600 ms:**
  - no movement, facing the enemy;
  - the style's saber stance held;
  - a voice event: `EV_ANGER1 + ( charges so far % 3 )`, with `G_AddVoiceEvent`;
  - log `JEDI <name> (<n>): CHARGE - shout (dist N)`.
- **Run:**
  - full run, not walking, straight at the enemy;
  - once in reach, a one-swing phrase. It opens on Task 2's least-guarded flank. Fast style uses `LS_A_LUNGE` instead.
  - If the lunge can't be forced through `g_saberPhraseNext` (pmove's lunge conditions), use the flank swing and note it in the commit.
- **Ends:**
  - after that swing;
  - if 2000 ms of running pass without reaching;
  - or at once on knockdown, Open, grip, Force push, or lost sight.
- The swing counts toward Task 3's tally.

- [ ] **Step 1: Test_Queue checks.**
  - Stand 5-7 m from Tavion and wait: she stops, shouts (you hear it, about half a second), then runs in with one swing. Log: `CHARGE - shout`, then `phrase ... opens on ...`.
  - Push her during the shout: the charge ends (`CHARGE - broken: pushed`), and there's no frozen pose.
  - No second charge within 4 s.
  - A skill 1-2 Reborn never charges.
  - A Fast-style charger ends with the lunge, if the lunge works (see the commit note).
- [ ] **Step 2:** Implement `AI_JediChargeReady` and the `SIT_FAR` choice (role `JT_PRESS`, choice text `charge - <why>`).
- [ ] **Step 3:** Implement `Jedi_ChargeThink` (shout, run, ends) and the log lines.
- [ ] **Step 4:** Build clean.
- [ ] **Step 5:** Commit with the message "Saber Part 4: the charge".

### Finish
- [ ] `/code-review` of `rend2-catchup..saber-part4-rhythm`. Fix the findings, build clean, merge into `rend2-catchup` locally, then `git push Test rend2-catchup`.
- [ ] Copy this plan to Drive `Plans and Handoff`. Update `Saber_System_Concept.md` with the duel rhythm rules, and the handoff.
