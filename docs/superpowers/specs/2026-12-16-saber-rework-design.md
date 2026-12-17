# Saber rules rework: design (approved 2026-12-16)


## Context
- **Why:** the user reviewed the saber rules (`Plans and Handoff/Saber_System_Concept.md`,
  2026-12-13).
  - A solid torso cut always kills, but neither the player nor the AI guards reliably enough
    for one cut to decide a duel.
  - The styles have no niche, because tempo, defence and wounds are the same in every style.
  - Openings are unreliable: the opener's own bounce or transition eats the window (log
    2026-12-16 15:03).
  - NPCs are predictable and passive. They hammer a guard that holds, and hover inside reach.
- **Intended outcome:** sabers still feel deadly, but a kill is earned. Each style plays
  differently. NPC duels have a samurai-film rhythm: standoff, burst, apart.
- **Reference:** github.com/kjk-engine/kjk `docs/RULEBOOK.md` (Advanced Combat Rules, Styles and
  Feats, Duelling Behavior) and `docs/SABER-RULES.md` (the Movie Duels spec). The dice-based
  parts are not used.

## Goals
- **Readable:** one rule (a blade reaching a body cuts; only a blade you can see stops it), and
  the picture matches the outcome.
- **Lethal but fair,** revised:
  - A cut on someone who is Open or knocked down kills.
  - Any other cut wounds, and how much depends on the style.
- **No hidden systems:** Force stays the only defence pool, no dice, and every NPC choice has a
  visible reason.
- **Duels with turns:** standoff, then a burst, then apart.
- **"Not locking your animation is king":** no flinch on the player.

**Non-goals:**
- A separate Stamina bar (Force stays the guard: user, 2026-12-16).
- Attack rolls or guard-crush chances.
- New animations (stock stand-ins stay).
- Force-only users, which wait on the Force rework.

**Anti-goals:**
- Any one-cut kill that wasn't earned.
- Kill combos that are guaranteed against NPCs but not against the player.
- An NPC that hovers or hammers a guard.

## Approaches (user picked 1)
1. **Extend the current rules in place (picked).** Per-style numbers go in `saberanims.cfg`,
   global rules become cvars, and `g_saberRules 0` stays the safety net. The fallback is commit
   `11f5767d`.
2. A new `g_saberRules 2` layer. Dropped: it adds a third branch to every saber function.
3. One rules file before anything else. Dropped: a big refactor before anything changes in
   play.

## Part 1: wounds and earned kills
- **Earned kill:** a cut that is solid or shallow on the torso or head kills when the victim is
  Open, or knocked down (`PM_InKnockDown`). A boss loses one stage.
  - 0 Force is not its own condition (user, 2026-12-16): an empty guard already makes the
    fighter Open long.
  - Limbs and touches never kill, earned or not.
  - Grading up within one swing stays.
- **Wound** (any other cut, including any cut on a limb). Shares of max health, or of one stage for a boss:

  | Cut | Wound |
  |---|---|
  | Solid torso or head cut | The attacker's style `wound` |
  | Shallow torso or head cut | `wound` x 0.6 |
  | Limb cut | `wound` x 0.5. The limb penalty stays on a solid limb cut. |
  | A touch (under 2.5 deep) | A sixth of `wound` |

- **The player:** the same rules. `coreCutToPlayer` in `difficulty.cfg` becomes a multiplier on
  the wound. My call: x0.8, x1.0, x1.2 and x1.4 by difficulty.
- **A wound takes nobody's guard** (user, 2026-12-16). A wound is the hit-stop plus health,
  for the player and NPCs alike.
  - The old "a cut on an NPC who wasn't Open opens it short" rule goes, so a wound never chains
    into a guaranteed kill.
  - This keeps the 11-05 decision that the player's guard is never taken away by a cut.
- **Code:** `WP_SaberCutResolve` and the cut tables in `code/game/wp_saber.cpp`. Reuse
  `WP_SaberOpenTime`, `PM_InKnockDown` and `G_BossStageSize`.

## Part 2: openings and defending
- **The opener is freed and gets a riposte.** This applies to anyone who opens someone else:
  perfect parry, guard drained to zero, lock won, or a kick or Push mid-swing.
  - The opener's own bounce, transition and `weaponTime` clear at once, so they're at ready.
  - The opened fighter can't move while Open: NPC ucmd zeroed, player movement held. Their
    Open timer stays as it is today.
  - The opener's first swing within 500 ms plays at x0.87 of its time.
  - A follow-through is not "opened by someone", so it's unchanged.
  - **Code:** `WP_SaberSetOpen` callers in `wp_saber.cpp`, timing in `bg_pmove.cpp`.
- **Perfect parry input (kjk scheme):**
  - Hold block and click attack. The full window opens: 400/300/200 ms by difficulty, then the
    existing Speed, style and heavy modifiers.
  - A press within 60 ms after a blow the ordinary guard stopped makes that stop perfect.
  - A press that perfect-parries nothing costs 5 Force. This replaces the 1 s tap cooldown.
  - **Cvars:** `g_perfectParryWindow` (repurposed), `g_perfectParryLate`,
    `g_perfectParryMissCost`.
- **A blocked swing costs the attacker** 5 Force (`g_saberBlockedCost`), on top of the
  defender's stop cost. A swing that misses is free. There's no "tired" state.
- **NPC perfect parry** (no dice). A skill 4-5 NPC whose guard is up in time perfect-parries:
  - a swing from the same side as the attacker's previous swing at it (within 1.5 s), or
  - a telegraphed heavy.

  The effects are the same as the player's. The log line names the reason, e.g. "you repeated
  TL2BR".

## Part 3: style profiles
- **New `saberanims.cfg` keys:**
  - `wound` (share of health);
  - `windupMin` and `windupMax` (replacing the global 300-500 clamp for that style);
  - `strikeSpeed` (default 1.0);
  - `ownStopMult` (multiplies what this style pays for its own stops);
  - `openMult` (multiplies how long it stays Open when broken).
- **Existing keys:** `stopCost` (pressure), `guardArc`, `recover`, phrases.
- **Starting numbers** (user, 2026-12-16: "a good starting point"; tune in testing):

| Style | wound | wind-up | recover | stopCost | guardArc | ownStopMult | openMult |
|---|---|---|---|---|---|---|---|
| Fast | 0.20 | 200-300 | 350 | 12 | 220 | 1.2 | 0.75 |
| Medium | 0.35 | 300-400 | 500 | 20 | 200 | 1.0 | 1.0 |
| Strong | 0.50 | 450-550 | 750 | 32 | 180 | 0.8 | 1.3 |
| Tavion | 0.40 | 200-300 | 450 | 24 | 180 | 1.1 | 1.0 |
| Desann | 0.55 | 500-600 | 800 | 40 | 180 | 0.7 | 1.5 |
| Staff | 0.35 | 300-400 | 500 | 18 | 280 | 1.0 | 1.3 |
| Dual | 0.25 | 200-300 | 450 | 16 | 260 | 1.2 | 0.9 |

- **Dual: "fast and adaptable"** (the user wants both of these):
  - **Guard while attacking: real contact only** (user, 2026-12-16).
    - While Dual attacks, if the off-hand blade physically meets an incoming swing, that counts
      as a guard stop at x1.5 its own stop cost. Today that contact is an incidental, free
      stop.
    - The stop can always be seen. It will come up less often until Dual has its own
      animations.
  - **Stance switch:** turning off the second blade (JA's existing dual-saber toggle) plays with
    Medium's row. Both lit plays with Dual's row. The switch is visible because one blade goes
    out.
- **Code:** `s_defaultStyleSheet` and the `saberanims.cfg` parser (`wp_saber.cpp` ~1873-1930);
  `WP_SaberWindup`; the stop payment; `WP_SaberSetOpen`.

## Part 4: NPC duel rhythm (standoff, burst, apart)
- **Standoff:**
  - The NPC holds at the edge of reach (reach + 16-32 units), circling slowly.
  - The patience trait sets how long it waits. The wait always ends in a commitment.
- **No hovering:** in reach without attacking, the NPC either starts a burst within its
  patience time or steps back out to the edge.
- **Burst:** chosen from what it has read, not taken in turn. In order:
  1. you're Open: the instant cut;
  2. you're turtling (guard held 1-2 s): a guard-breaker (kick, push), with its reason;
  3. otherwise a sequence that starts on the side you guarded least recently.
- **Charge:**
  - Skill 3+ or a boss, 4-8 m out.
  - It stands in a ready pose and shouts for 600 ms, then runs in and ends with one swing.
  - Fast ends with the lunge.
  - The pause is the tell. 4-8 s between charges.
- **Two stopped swings in a row end the burst.** The NPC then steps apart, or uses a
  guard-breaker if one has its reason. It never keeps hammering.
- **Apart:** after a burst's follow-through, every NPC steps back to the edge. Today only skill
  3+ does.
- **Guard side memory (NPC defence):**
  - A parry's side is remembered for 0.9 s.
  - A swing from another side adds 150 / 100 / 50 ms (skill 1-2 / 3-4 / 5) to its guard
    reaction.
- **After winning a lock:** the NPC attacks within 2 s.
- **Code:** `AI_JediTactic` and its situation check (`AI_JediBrain.cpp`); `Jedi_PhraseThink`,
  `Jedi_GuardReact` and `Jedi_DuelBand` (`AI_Jedi.cpp`). Every choice prints its reason under
  `d_aiLog`.

## Builder check: my calls (minor, for the user to check)
- **Branches:** each part merges into `rend2-catchup` once it's built and reviewed, before the
  next part starts. Only `rend2-catchup` is pushed to `Test`.
- **The `wound` key arrives in Part 1.** Every style uses Medium's 0.35 until Part 3 sets the
  per-style values.
- **Bursts keep the phrase strings.** The NPC picks the style's phrase whose first swing
  matches the side it wants. `saberanims.cfg` stays the authority.
- **A staff with one blade off** plays with Medium's row, like Dual (same toggle code,
  `g_svcmds.cpp` ~411-490).

## Review pins (user's reviewer notes, 2026-12-16)
- **Scope (sourced):** the cut rules already run only for `saberFighter` victims
  (`wp_saber.cpp:3738`). Troopers and droids still die to any real swing.
  - The wound economy applies to the player and to victims holding a saber.
  - Wampas and bosses without a saber keep today's cut rules. My call: they have no guard to
    earn an opening against.
- **Bosses:**
  - A wound is the style's `wound` x the current stage's health.
  - An earned kill is the rest of the stage, matching `G_BossStageClamp`'s kill-grade cut.
  - During `bossStageRecover` the clamp gives 0, so an earned cut then does nothing.
- **Player lethality, stated plainly:**
  - An earned kill (Open or down) kills on every difficulty. Only the wound size scales.
  - `g_saberPlayerDamageScale` (`wp_saber.cpp:2939`) stacks with the difficulty multiplier.
  - **Jedi Master** (user, 2026-12-16): on Jedi Master only (`G_IsJediMaster()`), any solid
    torso or head cut on the player kills, earned or not. JM stays the "one mistake" mode.
- **One opening, one cut** (user, 2026-12-16): any cut on an Open fighter ends the Open, limb
  cuts and touches included. Wasting an opening on an arm is the attacker's mistake.
- **Parry economy:**
  - Every press that perfect-parries or upgrades nothing costs 5 Force. Mashing at about 10
    presses a second empties the pool in about 2 s.
  - Turning a bolt is free, and the 150 ms missile debounce (`g_perfectParryCooldownMissile`)
    stays.
  - One upgrade per stopped blow.
- **Window stacking:** the style, swing-speed and heavy modifiers multiply on top of 400/300/200.
  - Cap the total at 500 ms (kjk's limit), plus the 60 ms late press.
  - Test the widest case: Easy, a heavy and a fast swing.
- **Burst priority:** the instant cut on an Open enemy overrides the "two stopped swings" break-off.
  A charge's swing counts toward that tally.
- **Riposte:** the 500 ms counts from when the victim became Open. Tune it together with the
  Open lengths (800/1500 ms).
- **Held while Open:** movement is held, but looking and turning stay free for the player.
- **Wind-ups are fixed, not random.** Each swing's natural wind-up is clamped into the style's
  `windupMin`-`windupMax`, so the same swing always takes the same time and can be learned.
- **Part 3 table:**
  - Add Katarn (`SS_KATARN`) with Medium's row.
  - Keep `weight` (lock strength) as an existing per-style key.
- **Side map:**
  - Each swing is classed left, right or centre by where it starts, from the defender's view:
    TL, L and BL starts are one side; TR, R and BR starts the other; T2B and stabs are centre.
  - The side is printed with every side-based reason.
- **Reads come first (one line for testers):** both sides now pay on a block, and wounds never
  open anyone, so raw pressure gets expensive. This is deliberate; don't "fix" it back.
  - Test that a skill-5 Reborn can still be opened by draining his guard to zero, in some number
    of swings that the stopCost-vs-pool numbers give.
  - Skill 4-5 guard reactions (120-180 ms) beat Fast wind-ups, so openings against masters come
    from reads: alternating sides, locks, kicks or Push mid-swing, and draining.

## Left to the builder
- Cvar names and defaults not given above.
- How the player's movement is held while Open.
- How the riposte speed is applied (anim speed vs `weaponTime`).
- The exact edge-of-reach distance per style.
- The log wording.

## Workflow
- After approval: write this to `docs/superpowers/specs/2026-12-16-saber-rework-design.md`,
  commit it, and copy it to Drive `Plans and Handoff`.
- Then `writing-plans`, one plan per part, each on its own branch off `rend2-catchup`.
- Part 1 first.
- Every untested change goes into `Test_Queue.md`.
- `/code-review` before each push to `Test`.

## Verification (per part)
- **Build:** `cmake --build build --config RelWithDebInfo --parallel`.
- **In game:** `debuglog`, `g_debugDamage 1`, `g_debugBlock 1`, `d_saberCombat 1`, `d_aiLog -1`.
  Test Medium against `npc spawn reborn_new` and against Tavion.
- **Part 1:**
  - A clean cut on a guarding or Neutral Reborn wounds (log: `wound 35%`).
  - The same cut on an Open or knocked-down Reborn kills.
  - The player takes a style wound from a Neutral hit and dies when Open.
- **Part 2:**
  - After a guard collapse or a perfect parry, you can swing at once, and he doesn't move.
  - A missed parry click costs 5 Force.
  - A blocked swing costs the attacker 5.
  - A skill 5 NPC perfect-parries a repeated side.
- **Part 3:**
  - Fast's wind-ups are visibly quicker and Strong's slower.
  - Wound sizes differ by style in the log.
  - Dual's off-hand stops a swing mid-attack, and toggling one blade changes the row
    (`d_saberCombat`).
- **Part 4:**
  - `d_aiLog` shows standoff, burst and apart, with no hover longer than the patience time.
  - Two stopped swings lead to a break-off line.
  - A charge shout comes before every charge.
