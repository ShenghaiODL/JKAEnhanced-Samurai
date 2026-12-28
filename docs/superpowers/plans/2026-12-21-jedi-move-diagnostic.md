# Jedi Movement Ownership: Diagnostic Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:executing-plans (or superpowers:subagent-driven-development) to implement this plan task by task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Status:** Approved by the user 2026-12-24, with the corrections below (they win over the text further down). This plan came from a claude.ai chat on 2026-12-21. It is based on a read-only audit of `rend2-catchup` at commit `3e1da4e` ("Saber: lightning stops if the enemy walks into sword reach mid-cast"). Brainstorming gate: before Task 1, show the user the **Design** section in a few lines and get a go-ahead.

**Goal:** Find out from one play session's log:
- which code changes the Jedi brain's movement after the brain has decided;
- how long a saber NPC takes to actually back off once the brain tells it to.

This is a diagnostic only. **No NPC behaviour changes.**

**User's report:** "I'm pretty positive something else in the code is working against the AI brains actively, or we're not efficient enough that we're stumbling over ourselves."

**Tech Stack:** C++ (OpenJK SP game module, `code/game/`), MSVC via CMake.

---

## Corrections (2026-12-24, checked against HEAD)
1. `Jedi_DuelBand` and `Jedi_ChargeThink` become the intent whenever they take control of movement, even if the input came out unchanged.
2. A strafe timer the brain set (`Jedi_TacticMove`) counts as intent when `Jedi_TimersApply` applies it, not as an override. Strafes others started name the step that started them.
3. The back-off stopwatch starts when the tactic calls for a retreat (`Jedi_Retreat` inside `Jedi_TacticMove`), or when the band or charge steps back. Waits under 100 ms aren't printed.
4. The final input is read just before `ClientThink`, after the script flags and `NPC_AvoidWallsAndCliffs` (both can write it). What `ClientThink` changes is its own step.
5. **Chase path (new top suspect).** `Jedi_Hunt` returns out of `Jedi_Combat` before the distance rules. Each run prints a `CHASE` line with the tactic and what blocked the straight line, and an `over after N ms` line.
6. The `Jedi_Attack` tail is split by reason: told not to chase, in the air, ally in the swing, duck timer, the rest. Steps that act after the distance rules are marked with `*`.
7. `debuglog` also sets `d_jediMove`, so nothing extra has to be typed.

---

## What the audit found

Verify each point against HEAD before relying on it. Line numbers are from `3e1da4e`.
**Sourced** means read in the code. **Inferred** means my reading of what happens in play, not yet seen in a log.

### 1. The gunners have one owner. The Jedi have about ten. (sourced)
- **Gunners:** `ST_Commander` (`AI_Stormtrooper.cpp` ~2147) returns early, with a comment saying each member decides for itself now. `AI_Brain_Think` decides, and the old plumbing only executes.
- **Jedi:** the brain was added on top of the stock Jedi code. In `Jedi_Combat` (`AI_Jedi.cpp` ~7380), the brain decides first, and then all of the following still run every think, in this order:

| Order | Step | Owner | Writes |
|---|---|---|---|
| 1 | `AI_JediCounterForce` | brain | timers, Force |
| 2 | `AI_JediTactic`, then `Jedi_TacticAggression` (~6960) | brain | `duelRole`, `stats.aggression` |
| 3 | `Jedi_CombatTimersUpdate` (~5825) | stock | random strafes, aggression nudges |
| 4 | `Jedi_CombatDistance` (~1410) | stock, partly gated | moves by aggression, timers |
| 5 | `Jedi_TacticMove` (~6982) | brain | advance, retreat, circle, one-shots |
| 6 | `Jedi_FaceEnemy` + `NPC_UpdateAngles` | stock | angles only |
| 7 | `Jedi_EvasionSaber` (~4844) | stock, partly gated | evasions, timers |
| 8 | `Jedi_TimersApply` (~5758), which calls `Jedi_DebounceDirectionChanges` (~5579) | stock | strafe timers into `rightmove`; direction debounce |
| 9 | `Jedi_DuelBand` (~7242) | brain | distance band in an exchange |
| 10 | `Jedi_ChargeThink` (~4441) | brain | the charge |
| 11 | `Jedi_AttackDecide` (~6384) or `Jedi_CombatIdle` (~6035) | mixed | attacks, idle, taunts |
| 12 | `Jedi_CheckEnemyMovement` (~6569) | stock, lightly gated | reactions to enemy special moves |
| 13 | `Jedi_CheckJumps` (~6719) | stock | ledge safety |
| 14 | `NPC_MoveDirClear` block | stock | clears strafe timers |

After `Jedi_Combat()` returns, the tail of `Jedi_Attack` (~8619) also zeroes `forwardmove`/`rightmove` in some cases (in the air, for example) and clears `BUTTON_ATTACK` in others.

### 2. Prime suspect: `Jedi_DebounceDirectionChanges` (mechanics sourced, effect inferred)
- It is stock code. It never checks the brain, and it rolls random numbers 12 times.
- When `forwardmove > 0` and the `moveforward` timer is done, it starts a random 500 to 2000 ms `moveforward` hold.
- When `forwardmove < 0` while `moveforward` or `movenone` is running, it:
  - sets `forwardmove = 0` (a sideways move stays);
  - clears `moveforward`;
  - starts a 1000 to 2000 ms `movenone` if one isn't already running.
- `Jedi_Retreat` → `Jedi_Move( enemy, qtrue )` (~1060) backs off by flipping `ucmd.forwardmove` to negative and clearing `moveDir`. So the debounce sees the retreat and cancels it.
- `JT_RECOVER` retreats inside 220 and `JT_KEEP_DISTANCE` inside 140 (inside 24 while circling to a flank). All three distances are reach-relative.
- `Jedi_DuelBand` is the only brain step after the debounce, and it returns early for exactly `JT_KEEP_DISTANCE` and `JT_RECOVER`.
- **Inferred effect:** right after pressing, an NPC that switches to RECOVER or KEEP_DISTANCE can stand still or sidestep inside the player's reach for about 1 to 2 s. Under "lethal but fair," that is a free kill.

### 3. Why current logs miss it (sourced)
- `d_aiLog` prints what the brain decided, not what the NPC finally did.
- `d_jediStall` (`NPC.cpp` ~2516) fires only after 2 s with no `forwardmove`, no `rightmove` and no attack, within 200 units. A sidestep resets it. Its print doesn't include `moveforward`, `moveback`, `movenone`, `lastmoveforward`, `strafeLeft`, `strafeRight` or `noStrafe`.

### 4. Other stock code that still rolls dice (rough grep counts, not traced)
| Function | Random rolls | Brain checks |
|---|---|---|
| `Jedi_EvasionSaber` | ~23 | ~6 |
| `Jedi_CheckEnemyMovement` | ~17 | ~2 |
| `Jedi_DebounceDirectionChanges` | 12 | 0 |
| `NPC_Jedi_Pain` | ~10 | ~2 |
| `Jedi_CheckEvadeSpecialAttacks` | ~8 | 0 |
| `Jedi_CombatIdle` | ~5 | ~1 |
| `Jedi_CheckFlipEvasions` | ~3 | 0 |

In `Jedi_CombatTimersUpdate`, the strafe start (`Jedi_Strafe( 1000, 3000, ... )`, with odds 1 in 3 for DEFEND/KEEP_DISTANCE and 1 in 8 otherwise) runs for brain NPCs. Its strafe is applied in `Jedi_TimersApply`, after `Jedi_TacticMove`.

### 5. The aggression channel (sourced, inferred effect)
- `Jedi_TacticAggression` sets `stats.aggression` from the tactic every think.
- Then `Jedi_CombatTimersUpdate` nudges it by ±1 (on `roamTime` and on saber events) before `Jedi_CombatDistance` reads it.
- The comment above `Jedi_TacticAggression` says nudges carry over between rescores. In fact they last one think, because the tactic sets the value again on the next one.
- Likely effect: mostly noise, but it is a second, indirect path into movement.

### 6. CPU (uncertain)
Nothing read points to a CPU problem; the problem looks like too many writers. Not profiled. The `AI_TIMERS` define exists if numbers are wanted.

---

## Design (needs the user's go-ahead)

1. **New cvar `d_jediMove`**: -1 means all saber NPCs, N means entity number N, 0 means off. Register it in `NPC.cpp` next to `d_jediStall`, with flags 0 (works without cheats, like `d_jediStall`).
2. **Movement trace in `Jedi_Combat`.**
   - Take a snapshot of the movement input after each step in the table above: `forwardmove`, `rightmove`, `upmove`, `buttons & (ATTACK|ALT_ATTACK|WALKING)`, and whether `ps.moveDir` is non-zero.
   - Each step is tagged brain or stock.
   - The snapshot right after `Jedi_TacticMove` always becomes this think's **intent**, even if `Jedi_TacticMove` changed nothing: it had the last say and let the input stand. `Jedi_DuelBand` and `Jedi_ChargeThink` update the intent if they change the input.
   - Any stock or mixed step that changes the input after `Jedi_TacticMove` is recorded as an **override**.
   - Strafe timers set earlier (by `Jedi_CombatTimersUpdate`, `Jedi_EvasionSaber` and others) only reach `rightmove` inside `Jedi_TimersApply`, so they show up as `JM_TIMERSAPPLY`. The `MOVE` line also prints which strafe timer was running, so the source can be found.
3. **End-of-think check** (in `NPC.cpp`, right after `NPC_ExecuteBState`, next to the stall check):
   - Take one more snapshot, labelled "after Jedi_Combat (Jedi_Attack / bstate tail)".
   - If a brain step set an intent and the final input differs in sign on forward or right, or `moveDir` was turned on or off, print one `MOVE` line naming the steps that changed it. At most one line per NPC every 300 ms.
4. **Back-off latency.**
   - When the brain's intent becomes "move back" (`forwardmove < 0`) after not being "move back", start a stopwatch.
   - When the final input actually has `forwardmove < 0`, print `BACKOFF ... took N ms`, naming the overriding steps seen while it waited.
   - If the intent stops being "move back" first, print `BACKOFF ... abandoned after N ms`. If nothing has happened after 3 s, print `BACKOFF ... never started in 3 s`.
5. **Tally:** while `d_jediMove` is on, print one `JEDIMOVE tally` line every 15 s of game time. It counts overrides per step across all NPCs, then resets.
6. **Stall print upgrades:**
   - Add the remaining ms of `moveforward`, `moveback`, `movenone`, `lastmoveforward`, `strafeLeft`, `strafeRight`, `noStrafe`, `noRetreat`, `walking`, `roamTime` and `jediTactic`, using `TIMER_Get( ent, name ) - level.time` when `TIMER_Exists`.
   - `d_jediStall 2` ignores `rightmove` (a sidestep doesn't count as moving) and fires after 1000 ms instead of 2000.
7. **Read only.** Nothing here writes `ucmd`, `moveDir`, timers or any game state. No save fields (statics only). No random rolls.

---

## Global Constraints
- Work in `code/` only. Use `Q_min`/`Q_max`, never `MIN`/`MAX`. No save-version bumps: statics only.
- New code sits behind `d_jediMove` / `d_jediStall`. With both at 0, behaviour and output are the same as before.
- Mark a step only where it already runs. Don't reorder, gate or "fix" anything in this plan (systematic-debugging: root cause first).
- **Branch:** `git switch -c jedi-move-diagnostic` off `rend2-catchup`. Commit at each task checkpoint. Push only to `Test`, as CLAUDE.md says.
- **Build:** same as the Part 4 plan: `cd /a/JKEnhanced/OpenJK && cmake --build build --config RelWithDebInfo --parallel 2>&1 | grep -E "error C|error LNK|fatal"`. No output means clean.
- **Test first:** before each task's code, add its checks to `G:\My Drive\Sheng's JK Enhanced\Plans and Handoff\Test_Queue.md`, in a new top section "Jedi movement diagnostic (built ..., not tested)". The file is LF + UTF-8 BOM. If `G:\My Drive` is missing, stop and tell the user to launch Google Drive.
- **In-game setup for every check:** `debuglog`, `d_jediMove -1`, `d_jediStall 2`, `npc spawn reborn_new`, and Tavion for boss checks. Leave `d_aiLog` at the NPC's entity number (not -1), so its tactic changes line up with the `MOVE` lines without flooding the log.

## Review Focus
1. **Zero behaviour change.** Diff review: no write to `ucmd`, `ps`, `NPCInfo`, timers or the RNG in the new code. With the cvars at 0, no new lines print.
2. **Correct attribution.** A snapshot is taken after every step that can write movement, including the early return when `NPC_Jumping()`, the hunt branch that returns from `Jedi_Combat`, and the `Jedi_Attack` tail. A step missing a mark would hand its changes to the next step.
3. **One NPC per trace.** `ucmd` is a global shared by all NPCs. The trace stores the entity number at its start, and the end-of-think check does nothing if it doesn't match, or if `Jedi_Combat` didn't run this think.
4. **Log volume.** The rate limit and the tally keep a 2-minute Tavion duel readable.

---

### Task 1: Trace helper and step marks

**Files:**
- Modify: `code/game/AI_Jedi.cpp` (helpers near the top; marks in `Jedi_Combat` ~7380, `Jedi_TimersApply` ~5758 and `Jedi_Attack` ~8619)
- Modify: `code/game/NPC.cpp` (cvar registration ~2610)

- [ ] Add the Task 1 checks to Test_Queue (see Task 5).
- [ ] Register `d_jediMove` (flags 0) next to `d_jediStall`, and declare it in `b_local.h` next to `d_aiLog`.
- [ ] Add the helpers. Sketch (simple names; adjust to the file's style):

```cpp
// JKEnhanced d_jediMove: which step changed a saber NPC's movement this think (read only)
typedef struct { int fwd, right, up, buttons; qboolean navDir; } jmSnap_t;
enum { JM_ENTRY, JM_COUNTERFORCE, JM_TACTIC, JM_TIMERSUPDATE, JM_DISTANCE, JM_TACTICMOVE, JM_EVASION,
       JM_TIMERSAPPLY, JM_DEBOUNCE, JM_DUELBAND, JM_CHARGE, JM_ATTACKDECIDE, JM_IDLE, JM_FIREDECIDE,
       JM_ENEMYMOVE, JM_JUMPS, JM_MOVEDIRCLEAR, JM_HUNT, JM_TAIL, JM_NUM };
// per think: entity, last snapshot, brain intent, which steps overrode it (bit per step)
// global: override tally per step since the last tally print
```

- `JM_Begin()` at the top of `Jedi_Combat`: if `d_jediMove` matches this NPC, store the entity number, take the entry snapshot, and clear the intent and override bits.
- `JM_Mark( step, brain )` after each step: take a snapshot and compare it with the last one.
  - `JM_TACTICMOVE`: the snapshot always becomes the intent, changed or not, and the override bits clear.
  - `JM_DUELBAND`, `JM_CHARGE`: if the snapshot changed, it becomes the intent and the override bits clear.
  - Any other step after `JM_TACTICMOVE`: if the snapshot changed, set that step's bit.
  - Steps before `JM_TACTICMOVE` (`JM_COUNTERFORCE`, `JM_TACTIC`, `JM_TIMERSUPDATE`, `JM_DISTANCE`) are recorded for the tally's "what came in" context only.
- [ ] In `Jedi_TimersApply`, mark `JM_TIMERSAPPLY` just before `Jedi_DebounceDirectionChanges()` and `JM_DEBOUNCE` just after it, so the debounce gets its own column.
- [ ] Mark before each early `return` in `Jedi_Combat` (`NPC_Jumping` → `JM_ATTACKDECIDE`, the hunt branch → `JM_HUNT`).
- [ ] Build clean. Commit: "Jedi movement diagnostic: trace marks (no behaviour change)".

### Task 2: End-of-think check, `MOVE` lines and tally

**Files:** `code/game/AI_Jedi.cpp` (`JM_End`), `code/game/NPC.cpp` (call it right after `NPC_ExecuteBState( self )` ~2514)

- [ ] `JM_End( gentity_t *npc )`:
  - Return if the trace isn't active for this entity this think.
  - Mark `JM_TAIL` (stock).
  - If an intent exists and the final input differs from it (sign of `fwd`, sign of `right`, or `navDir`), add 1 to the tally of each step whose bit is set.
  - Print, at most once per 300 ms per NPC:
    `MOVE <npc_type>(<n>) <tactic>: brain F<f> R<r> -> final F<f> R<r>, changed by <step list>` (step list in run order). If `JM_TIMERSAPPLY` or `JM_DEBOUNCE` is in the list, add the remaining ms of `strafeLeft`/`strafeRight`/`moveforward`/`moveback`/`movenone`.
- [ ] Tally: every 15 000 ms of `level.time` while `d_jediMove` is on, print `JEDIMOVE tally 15s: <step> <count>, ...` (non-zero only, highest first), then reset.
- [ ] Build clean. Commit.

### Task 3: Back-off stopwatch

**Files:** `code/game/AI_Jedi.cpp` (`JM_End`)

- [ ] Per-entity statics: stopwatch start time and the override bits seen while waiting.
- [ ] When the intent's `fwd < 0` and the last think's intent wasn't, start the stopwatch.
- [ ] While it runs, OR in each think's override bits.
- [ ] When the final input has `fwd < 0`, print `BACKOFF <npc_type>(<n>) <tactic>: took <ms> ms (held by: <steps>)` and stop.
- [ ] When the intent stops being backward first, print `... abandoned after <ms> ms (held by: ...)`.
- [ ] At 3000 ms, print `... never started in 3 s (held by: ...)`.
- [ ] Reset the stopwatch on death, losing the enemy, or `JT_NONE`.
- [ ] Build clean. Commit.

### Task 4: Stall print upgrades

**Files:** `code/game/NPC.cpp` (stall check ~2516)

- [ ] Add one more `STALL` line listing the remaining ms of each timer named in Design point 6, with `-` for timers that don't exist.
- [ ] `d_jediStall 2`: the "is moving" test ignores `rightmove`, and the threshold is 1000 ms. `d_jediStall 1` stays exactly as it is.
- [ ] Build clean. Commit.

### Task 5: Test_Queue checks (write these before the code)

Under "Jedi movement diagnostic (built ..., not tested)":
1. **Nothing changes when off.** `d_jediMove 0`, `d_jediStall 0`: duel a Reborn for 30 s. No `MOVE`, `BACKOFF` or `JEDIMOVE` lines, and the fight feels the same as before.
2. **Back-off after pressing.** One Reborn. Let it press, then keep blocking until `d_aiLog` shows SPENT → recover. Expect a `BACKOFF` line with its time in ms and the steps that held it.
3. **Waiting its turn.** Two Reborn. The second one (keep distance) circles. Expect `MOVE` lines for it, if anything overrides its circling or back-off.
4. **Boss duel.** Tavion for 2 minutes. `JEDIMOVE tally` prints every 15 s and the log stays readable.
5. **Sidestep stall.** `d_jediStall 2`. A Reborn that sidesteps in reach for 1 s+ without swinging prints `STALL` with the new timer line.

Then the user plays, runs `debuglog`, and sends the log.

### Task 6: Read the log (no fixes yet)

- [ ] Reconcile the log against Test_Queue first, as CLAUDE.md says. Move confirmed checks to "Confirmed".
- [ ] Use systematic-debugging. Rank the steps by override count and by `BACKOFF` time. For each of the top steps, quote two or three log lines and say what the player would have seen.
- [ ] Check the prime suspect: is `JM_DEBOUNCE` in the `held by` list of most slow `BACKOFF`s? Are its back-off times about 1 to 2 s?
- [ ] Bring the user the ranked findings and the options below. **Don't build any of them without the user's go-ahead.**

**Fix options to bring to the user (not approved):**
- **Debounce:** skip `Jedi_DebounceDirectionChanges` for brain NPCs when `duelRole != JT_NONE`, since the brain has its own hold timers and hysteresis. Or clear `moveforward`/`moveback`/`movenone` whenever the tactic changes.
- **Random strafes:** skip the strafe start in `Jedi_CombatTimersUpdate` for brain duelists, since `Jedi_TacticMove` and `Jedi_DuelBand` already handle circling.
- **Evasions and enemy-movement reactions:** decide each case. A reflex the player can read (dodging a lunge) stays, but runs at a fixed point. Dice go, or move under the brain.
- **Aggression:** make `Jedi_TacticAggression` the only writer for brain NPCs, and fix the comment.

## Later: one owner for Jedi movement (needs its own spec)
The gunners already work like this: the brain owns the output, and the stock functions only carry it out, plus safety checks (ledges, walls). The Jedi should end up the same way. Any later structure, behavior tree included, only helps if it owns the final input. Put on top of the current stack, a tree would just be one more writer. Once the log has shown which writers matter, this needs a full brainstorming spec.
