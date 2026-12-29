# Smoother Animation Playback Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Ghoul2 bones follow a curve through the stored poses, clip changes stop skipping, and one cvar switches back to today's look.

**Architecture:** The maths goes in a small header with no engine includes, so a standalone test can build it. `G2_TransformBone` uses it when `r_g2AnimCurve` is on; the old code stays as the other branch, unchanged. `G2_Set_Bone_Anim_Index` records the outer poses of the clip it replaces.

**Tech Stack:** C++, CMake, MSVC (VS 2022), rend2 singleplayer.

**Spec:** `docs/superpowers/specs/2026-12-29-smoother-playback-design.md`

## Global Constraints
- Branch `smoother-playback` off `rend2-catchup`. Push only to `Test`.
- Never `MIN()`/`MAX()`; use `Q_min`/`Q_max` or an `if`. Brief, simple comments.
- `r_g2AnimCurve 0` must give today's result exactly: the old lines stay as they are.
- Nothing new in `sg_export`/`sg_import`. No save version bump.
- `shared/rd-rend2/tr_ghoul2.cpp` is also multiplayer's: wrap uses of the cvar and new bone fields in `#ifdef REND2_SP`.
- Don't touch `code/rd-vanilla/`, clips or skeleton files. The game install is read only; test runs use the scratchpad copy.
- Line numbers are from `7d752e68`.

## Review Focus
1. First or last pose of a clip: no pose from the neighbouring clip leaks in (Task 1 tests).
2. Clips of one or two poses, and clips played backwards (Task 1 tests).
3. Stored rotations with opposite signs: the bone takes the short way round (Task 1 tests).
4. A save made mid-blend, and saves from before this change, load and look normal (Task 4).
5. Things the trailing was hiding: feet on slopes, head and torso turning, ragdolls (Task 4 and the user's checks).

---

### Task 1: Curve maths and its test

**Files:**
- Create: `shared/rd-rend2/g2_anim_curve.h`
- Create: `tests/g2_anim_curve/CMakeLists.txt` (own small project, no Boost), `tests/g2_anim_curve/main.cpp`
- Modify: `code/rd-rend2/CMakeLists.txt:45` area (list the header)
- Modify: Drive `Plans and Handoff\Test_Queue.md`

**Interfaces (produces):** all `static inline`, plain floats only.
```cpp
struct g2AnimPose_t { float q[4]; float t[3]; };	// q = w,x,y,z

// same numbers as MC_UnCompressQuat: ushort/16383-2 for q, ushort/64-512 for t
void G2_PoseFromComp( const unsigned char *comp, g2AnimPose_t &out );
// normalises q, same layout as MC_UnCompressQuat
void G2_PoseToMatrix( const g2AnimPose_t &pose, float mat[3][4] );
// Catmull-Rom from cur (lerp 0) to next (lerp 1)
void G2_PoseCurve( const g2AnimPose_t &before, const g2AnimPose_t &cur, const g2AnimPose_t &next,
	const g2AnimPose_t &after, float lerp, g2AnimPose_t &out );
// t 0 = a, t 1 = b, short way round
void G2_PoseBlend( const g2AnimPose_t &a, const g2AnimPose_t &b, float t, g2AnimPose_t &out );
// poses on each side of cur->next. startFrame, endFrame and animSpeed as in boneInfo_t
void G2_CurveNeighbours( int cur, int next, int startFrame, int endFrame, float animSpeed, bool loop,
	int &before, int &after );
```
Clip range: `startFrame .. endFrame-1` forwards, `endFrame+1 .. startFrame` backwards. `before` is one step behind `cur`, `after` one step past `next`, in play direction. Outside the range: wrap if looping, else repeat `cur` / `next`. If `cur == next`, both are `cur`. If the range is empty, or `cur` or `next` is outside it, `before = cur` and `after = next`.

- [ ] **Step 1: Queue the checks.** Back up `Test_Queue.md`, then under "Not built yet" add:
  - Slow motion (`timescale 0.3`), heavy swing, `r_g2AnimCurve` 0 and 1: with 1 the blade flows instead of ticking.
  - Same for a walk, and a parry that cuts a swing short: no skip.
  - Hand stays on the hilt in fast swings.
  - Cuts and clashes land where the blade is, for you and against you.
  - Standing and turning on a slope, looking around: feet, head and gun don't jitter.
  - Bodies and ragdolls fall as before.
  - An old save loads, and one made mid-swing.
  - A big fight feels as fast as before.

- [ ] **Step 2: Write the failing tests** in `main.cpp`. A `CHECK(cond)` macro prints file and line and makes `main` return 1. Tolerance 1e-4 unless noted.

| Test | Asserts |
|---|---|
| decode | comp q ushorts `{49149,32766,32766,32766}`, t `{32768,33408,32128}` → q `{1,0,0,0}`, t `{0,10,-10}`; matrix is identity rotation with that translation |
| matrix layout | 90 degrees about z, q `{.70711,0,0,.70711}` → `mat[0][1] = -1`, `mat[1][0] = 1`, `mat[2][2] = 1` |
| ends exact | four different poses: curve at lerp 0 equals `cur`, at 1 equals `next` |
| even motion | t.x = 0,10,20,30: lerp .25 → 12.5 |
| no sharp change | t.x = 0,0,10,30,30: speed just before and just after the middle pose differs by < 0.1 (step 1e-3) |
| sign flip | negate every number of `next.q`: matrix at lerp .5 is unchanged |
| blend short way | 0 and 90 degrees about z, second q negated, t .5 → 45 degrees; t 0 → a, t 1 → b |
| unit length | curve between poses 90 degrees apart: each matrix row has length 1 |
| neighbours, middle | cur 12, next 13, start 10, end 20 → 11, 14 |
| neighbours, first / last, no loop | 10,11 → 10, 12; 18,19 → 17, 19 |
| neighbours, loop | 10,11 → 19, 12; 19,10 → 18, 11; 18,19 → 17, 10 |
| neighbours, backwards | start 19, end 9, speed -1: 15,14 → 16, 13; 19,18 → 19, 17 |
| neighbours, short | start 10, end 11: 10,10 → 10, 10. Start 10, end 12, no loop: 10,11 → 10, 11; loop: 10,11 → 11, 10 |
| neighbours, bad input | cur 30, next 31, start 10, end 20 → 30, 31 |

- [ ] **Step 3: Run, expect failure.**
  `cmake -S tests/g2_anim_curve -B build/g2_anim_curve_test; cmake --build build/g2_anim_curve_test --config RelWithDebInfo`
  Expected: compile error, `g2_anim_curve.h` not found.

- [ ] **Step 4: Write the header.** Curve: align signs along before, cur, next, after (negate when the dot product with the previous one is below 0), then for q and t: `(2l³-3l²+1)·cur + (l³-2l²+l)·(next-before)/2 + (3l²-2l³)·next + (l³-l²)·(after-cur)/2`, then normalise q. Blend: align, linear mix, normalise. If the length is under 1e-6, use `cur` / `a`.

- [ ] **Step 5: Run, expect pass.** Same build, then `build/g2_anim_curve_test/RelWithDebInfo/g2_anim_curve_test.exe`. Expected: `all passed`, exit code 0.

- [ ] **Step 6: Commit** "Animation curve: maths and tests".

---

### Task 2: Use the curve in the renderer

**Files:**
- Modify: `code/rd-rend2/tr_init.cpp:240` and `:1721` (cvar)
- Modify: `shared/rd-rend2/tr_local.h:288` (extern, `#ifdef REND2_SP`)
- Modify: `shared/rd-rend2/tr_ghoul2.cpp`: `SBoneCalc` (:311), `EvalLow` (:327), `G2_TransformBone` (:1563), `G2_TransformGhoulBones` (:1951)

**Interfaces:**
- Consumes: everything from Task 1.
- Produces: `cvar_t *r_g2AnimCurve`; `SBoneCalc` gains `int beforeFrame, afterFrame, blendBeforeFrame, blendAfterFrame` (-1 = unknown).

- [ ] **Step 1: Baseline.** With the current build in the scratchpad game, add a temporary print to `CG_AddSaberBlade` after the bolt matrix (blade 0 only): `cg.time`, torso clip, blade base, blade direction. Mark it `// TEMP` and never commit it. Scripted player on a flat map, `timescale 0.2`: the same three swings and one swing cut short by a block, four times. Save as `curve_base.log`.
  For each swing compute the blade tip (base + 40 × direction), its speed, and the mean speed change at stored-pose times against the mean elsewhere. Expected: clearly higher at stored poses. If not, the measurement is wrong: fix it before going on.

- [ ] **Step 2: Add the cvar.** `r_g2AnimCurve`, default `"1"`, flag `CVAR_TEMP`, "Smooth curve between animation poses, 0 = old look".

- [ ] **Step 3: Carry the outer poses.** Copy the four new fields from parent to child in `EvalLow`. Reset them to -1 in `G2_TransformGhoulBones` beside the other `TB` fields. After the `G2_TimingModel` call, fill `beforeFrame`/`afterFrame` with `G2_CurveNeighbours( TB.currentFrame, TB.newFrame, bone.startFrame, bone.endFrame, bone.animSpeed, loop, ... )`, `loop` being `bone.flags & BONE_ANIM_OVERRIDE_LOOP`. Set `blendBeforeFrame`/`blendAfterFrame` to -1 where `TB.blendFrame` is set (Task 3 fills them).

- [ ] **Step 4: Branch in `G2_TransformBone` (:1728-1758).** With the cvar off, run the existing code untouched. With it on:
  - `!TB.backlerp` and `!TB.blendMode`: `UnCompressBone`, as today.
  - Current pose: the stored pose if `!TB.backlerp`, else the curve. Today's weights are `newFrame × backlerp`, so `lerp = backlerp`, `cur = currentFrame`, `next = newFrame`.
  - Old pose, if `TB.blendMode`: `cur = (int)TB.blendFrame`, `next = TB.blendOldFrame`, `lerp = TB.blendFrame - cur`. Then `G2_PoseBlend( old, current, TB.blendLerp )`.
  - An outer pose that is -1 or not below `numFrames` is replaced by `cur` (before) or `next` (after).
  - Add one helper that reads a pose from the pool by frame and bone, through `G2_GetBonePoolIndex`.

- [ ] **Step 5: Trailing.** In `G2_TransformGhoulBones`, when the cvar is on and `GHOUL2_RAG_STARTED` is not set, leave `mSmoothingActive` false. `mLastTouch`/`mLastLastTouch` still update, so switching live or turning into a ragdoll doesn't mix in an old pose.

- [ ] **Step 6: Build.** `cmake --build build --config RelWithDebInfo --parallel`. Expected: no errors, no new warnings in these files.

- [ ] **Step 7: Measure.** Same run as Step 1 with 0 and with 1.
  - 0: matches the baseline within its run-to-run spread.
  - 1: speed change at stored poses no longer stands out from the rest.
  - Swing lengths match within one frame.

- [ ] **Step 8: Commit** "Animations follow a curve between poses (r_g2AnimCurve)", without the TEMP print.

---

### Task 3: Outer poses for the clip being replaced

Until this, the old pose has the right weights but only uses its two known poses.

**Files:**
- Modify: `code/game/ghoul2_shared.h:130` area and constructor (:211)
- Modify: `code/rd-rend2/G2_bones.cpp:640-760`
- Modify: `shared/rd-rend2/tr_ghoul2.cpp` (`TB.blendFrame` block, :1597)

**Interfaces:**
- Consumes: `G2_CurveNeighbours`, `SBoneCalc::blendBeforeFrame/blendAfterFrame`.
- Produces: `boneInfo_t::blendBeforeFrame`, `boneInfo_t::blendAfterFrame`, both `int`, at the end of the struct, -1 in the constructor. Comment: "not saved".

- [ ] **Step 1: Measure first.** In the interrupted swing from Task 2, log the tip's jump between the last frame before the block and the first after it, minus the travel expected from its speed. Keep the number for 0 and 1.

- [ ] **Step 2: Add the fields.** Not in `sg_export` or `sg_import`.

- [ ] **Step 3: Fill them** in `G2_Set_Bone_Anim_Index`, where the forwards branch sets `blendFrame` and `blendLerpFrame`, after its end-of-clip fixes: use the old clip's `startFrame`, `endFrame`, `animSpeed` and `blist[index].flags`, with `cur = (int)blendFrame`, `next = blendLerpFrame`. The backwards branch and every place that zeroes `blendFrame` (:738, :745, :831, :1507, :1527) set both to -1. The "blend hasn't started" branch leaves them alone.

- [ ] **Step 4: Read them** into `TB` under `#ifdef REND2_SP`.

- [ ] **Step 5: Build everything.** The struct grew, so exe, game DLL and both renderers must come from the same build. Expected: all four rebuilt, no errors.

- [ ] **Step 6: Measure again.** Expected: with 1 the jump is smaller than with 0 and no larger than in Step 1.

- [ ] **Step 7: Commit** "Clip changes start from the exact pose on the curve".

---

### Task 4: Whole-game checks and handover

**Files:** Drive `Test_Queue.md`, `Roadmap.md`, `HANDOFF.md` (and its repo-root copy), `Tooling Plans\02_Smoother_Playback.md` to `Archive\`.

- [ ] **Step 1: Frame time.** 10 saber fighters in view, `com_speeds 1`, `com_maxfps 0`, 60 s each: 0, 1, 0, 1. Compare the average `all`. Expected: up by 5% or less. If more, stop and ask the user about the pose cache.
- [ ] **Step 2: Saves.** Load a save made with the build before this branch. Save mid-swing and load that. Expected: both load, no warnings, characters look normal in a screenshot.
- [ ] **Step 3: Looks.** Screenshots with 0 and 1: standing and turning on a slope, holding a rifle, a trooper's death. Expected: no broken limbs, feet in the same place. Jitter can't be judged from stills, so it stays on the user's list.
- [ ] **Step 4: Clean up.** `git diff rend2-catchup` shows no TEMP print and nothing in `code/rd-vanilla/`. Rebuild and rerun the Task 1 test.
- [ ] **Step 5: Queue.** Move the Task 1 entries from "Not built yet" into a session near the top. Mark what was *scripted*. Say that all of these must be copied together: `ja_enhanced.x86_64.exe`, `jaenhancedgamex86_64.dll`, `rdcustomsp-rend2_x86_64.dll`, and `rdcustomsp-vanilla_x86_64.dll` if used.
- [ ] **Step 6: Docs and commit.** Update `HANDOFF.md` and `Roadmap.md`, archive the draft.
- [ ] **Step 7:** Final review of the branch, `/code-review`, then ask the user about merging.
