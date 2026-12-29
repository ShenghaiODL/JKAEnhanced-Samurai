# Smoother animation playback: design (approved 2026-12-29)

Replaces the draft `Tooling Plans\02_Smoother_Playback.md`.

## Why
Animations should flow, most of all saber swings, without changing how fights are tuned.

Today (measured 2026-12-29 on the Mod Assets `_humanoid`, clips only, at a point 40 units from the
right hand as a stand-in for a blade):
- Most clips store 20 poses a second, with straight lines between them. In swings the blade moves
  about 18 units per pose and changes speed sharply at each one (19 units per pose, mean).
- When a new clip interrupts a moving one, the old pose is mixed with its weights swapped, so it is
  off by about half a pose on average and up to a whole one. Raven's own renderer does the same.
- The renderer mixes 30% of the last drawn frame into the body but not into the blade position.
  Read in the code; the visible lag is inferred.

## Goals
- Bones follow a smooth curve through the stored poses, for every clip and model.
- No skip in the old pose when a clip is interrupted.
- What you see is still what cuts: drawn blade and saber hits use the same pose.
- One live switch that brings back today's look exactly.

## Not included
- New or changed clips, clip speeds or skeleton files.
- The jump when a clip starts while an earlier blend is still running. Look again after this.
- Clips played backwards round to a whole pose when interrupted. They keep that.
- The vanilla renderer and multiplayer.
- Blends of aim and look angles.

## Must not happen
- Swing timing changes, or old saves stop loading.
- Feet, heads or guns start to jitter because the trailing is gone.
- Fights with many NPCs get slower in a way you notice.

## Approaches
1. **Curve through four poses (picked).** Fixes the source for all clips. Rebuilding hidden poses
   gets 19% closer to Raven's real one in swings, 36% in wind-ups, 30% in kicks, 42% in walks.
2. Rotation fix only. Cheaper, but keeps the sharp speed changes and gains much less.
3. More poses baked into the skeleton. Touches every clip, bigger file, no gain over 1.

## Design
1. **Curve.** Catmull-Rom through the pose before, the current, the next and the one after, on the
   stored rotations (quaternions, same sign, normalised) and positions.
   - Looping clips wrap around. Other clips repeat their first or last pose. Never reads a pose
     outside the clip.
   - Exactly on a stored pose, use that pose as it is today.
2. **Clip changes.** The old pose is worked out on the same curve with the weights the right way
   round, then blended to the new clip by rotation. Blend length and timing stay.
   - When the clip changes, the bone keeps the two outer pose numbers of the old clip. These are two
     new fields in `boneInfo_t` that are not written to saves. After loading a save mid-blend they
     are unknown, and that one blend uses its two poses only.
3. **Trailing.** With the curve on, the 30% is off for normal characters. Ragdolls keep theirs.
4. **Hits.** Blade position, body hit tests and drawing all read the same bones, so all follow the
   curve. In swings the blade is 2.6 units away from today's path mid-pose on average, 8.1 at 95%.
5. **Switch.** `r_g2AnimCurve`: 1 (default) new, 0 today's look. Works live, not saved to the config.

Dropped from the draft: a limiter against overshoot (near-still blades drifted no less with it) and
a cache of decoded poses (only if the frame time shows a need).

## How we'll know it works
- A small test program covers the curve maths and the choice of poses.
- A test run logs the blade during the same swings with 0 and 1: sharp speed changes at stored poses
  drop clearly, and swing length stays the same.
- Frame time with 10 fighters: if the average rises by more than 5%, stop and decide on the cache.
- The user compares both settings at `timescale 0.3`, then plays normally for cuts and clashes.

## Changed while building (2026-12-29)
- **Positions are joint positions.** A stored bone turns around the model's origin, so moving and turning
  it separately threw shoulders and hands off. Each bone now turns around its own joint.
- **Clip changes keep today's straight mix** instead of blending by rotation. Two clips can be half a turn
  apart, and blending by angle then flips from one way round to the other. Limbs still thin a little there.
- **The trailing step also gave thinned limbs their size back.** That part stays on, without the lag.

## Left to the builder
File layout, helper names, and how the test run logs the blade.
