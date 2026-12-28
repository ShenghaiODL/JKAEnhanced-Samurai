# Tooling pass: animation first

## Context
The user wants the back-end tools the mod still lacks, and picked **animation tools** as the first project.
They are dropping the separate skeleton that brought the minigun, amban and pistol clips. The mod goes back to
the **stock `_humanoid`**, and those clips need replacements.

Approving this plan approves **stage 1 only**. Later stages each get a short design first.

## What was found (2026-12-27)
- `Mod Assets` already holds the stock skeleton (21,376 frames). The pk3 in the game install (packed Dec 20)
  still holds the other one (26,012 frames, 251 extra clips).
- **Game code uses only 22 of those 251 clips.** A search of the mod's cfg, NPC, saber, script and menu files found no other use.
- A missing clip is skipped (`PM_SetAnimFinal`, `code/game/bg_panimate.cpp:4709`): the body keeps its previous
  pose. Inferred: with stock files as they are now, a Z-6 carrier's legs would slide while walking.
- **The stealth knockout doesn't work without `BOTH_MELEE5`** (`G_StartSpyTakedown`, `code/game/g_active.cpp:2372`
  returns early). Stock `BOTH_MELEE1` can stand in for it.
- The November "lost finger motion" note was wrong. Stock fingers match the other skeleton; Raven barely animated them.
- Jrbesse registered five more clip names in November (`BOTH_WALK_MINIGUN` and four `BOTH_SPRINT_*`). No code plays them yet.

## Stage 1: replacement clips on the stock skeleton

**The 22 clips**

| Set | Clips |
|---|---|
| Pistol (4) | `ATTACK`, `READY`, `IDLE`, `IDLE2` |
| Z-6 (7) | `ATTACK`, `READY`, `IDLE`, `WALK1`, `WALKBACK1`, `WALK1_STRAFE_L`, `WALK1_STRAFE_R` |
| Amban / cycler (9) | `AIM_ATTACK`, `AIM_READY`, `READY`, `IDLE`, `RELOAD`, `CROUCH_AIM_ATTACK`, `CROUCH_AIM_READY`, `CROUCH_IDLE`, `CROUCH_RELOAD` |
| Other (2) | `BOTH_MELEE5` (stealth knockout punch), `BOTH_P1_S1_BK` (block behind) |

**1a. Stand-ins, so the stock skeleton is safe to ship right away.** Add the 22 names to `animation.cfg`,
pointing at the closest stock frames (pistol to the stock one-handed pistol, amban to the stock rifle poses, Z-6 walks to
stock walks). No new frames and no code change. Poses will look generic, but nothing slides or freezes.

**1b. A gun-pose builder in Blender.** A small add-on of our own beside `jka_anim_tools`:
- pick a stock clip as the base (legs and body motion stay Raven's);
- attach the real gun model, mark where each hand grips it, and lock both hands there;
- pose fingers on the grip, add recoil or a reload move on top;
- export and append to the stock GLA with the existing `glamerge.py`, replacing the stand-in line in `animation.cfg`.
Stock frames are never re-encoded.

**1c. Make the clips with it.** I produce first drafts of all 22; the user adjusts the poses in Blender.
Order: Z-6, amban, pistol, other. `READY` clips are the first frame of `ATTACK`, so there are fewer real poses than names.
Every clip is made from stock motion or from scratch. Nothing is copied from the old skeleton.

**Files:** `animation.cfg` and `_humanoid.gla` in Mod Assets and Staged (backup first, copies identical);
the add-on in its own folder. The live install is only read; the user packs and copies as usual.

**Verification**
1. `Test_Queue.md` checks are written before the work.
2. A script confirms that every clip name the code uses is in `animation.cfg`, inside the GLA's frame range, and that all
   stock frames are byte-identical after a merge.
3. Rendered previews of each draft for the user before any game test.
4. Scripted run on an isolated copy: an NPC with each gun stands, walks four ways, crouches, fires and reloads, with no missing-clip warnings.
5. User check in game: hands sit on each gun in first and third person, muzzle flash lines up, stealth knockout still plays.

## Later stages (separate designs)
2. **Smoother playback in rend2.** `G2_TransformBone` (`shared/rd-rend2/tr_ghoul2.cpp:1563`) blends poses in straight
   lines between stored frames. Curved blending would smooth every clip at once, behind a cvar.
   Risk: saber hits read the same bones.
3. **Hands.** Bulk grips for saber and gun clips, using the finger tools from stage 1.
4. **Cloth and jiggle, live.** Springs on existing bones (`ltail`, `rtail`), then extra bones for chosen characters.
5. **Baking in Blender.** Clean-up, smoothing, and cloth or physics baked into clips.
6. **Mesh that deforms.** Dents and squash, done with the ragdoll because it needs contact points.

## The other projects, in order after this
- Small rend2 fixes from TaystJK: `tr_shader.cpp:1955` and `:3692`, `tr_fbo.cpp:788`, `tr_image.cpp:151`.
- Trial of EffectsEd-Remake (no licence, use only) and JK Studio (GPL-2.0), on copied files, source read first.
- Physics ragdoll in the game DLL with Jolt (MIT): dying bodies first, then living knockdowns.
- Dismemberment: existing caps with physics pieces, then cuts anywhere.
- Blender to `.bsp` (Option A, `Archive/Map_Pipeline.md`), starting with one test room.
- Vulkan last: multiplayer-only source, 52 of our renderer functions missing. Measure rend2 first.

## Housekeeping once approved
- Correct the finger-loss note in memory, `HANDOFF.md` and `Test_Queue.md`, and record the return to the stock skeleton.
- Add this order to `Roadmap.md`.
