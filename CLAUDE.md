# Sheng's JK Enhanced (OpenJK fork)

A singleplayer Jedi Academy mod. The goal is enemies that fight smarter and more aggressively, better saber combat feel, and more NPC and weapon variety. The direction is "lethal but fair". Combat comes before UI and stat systems.

## Scope

- Work in the singleplayer code only: `code/` (game, cgame, ui, renderers, client/server). Ignore `codemp/` and `codejk2/`.
- Desann is not a JA story boss (he died in JO). Measure and tune bosses against Tavion, Alora and Kyle. The story is being rewritten, so ask before assuming which bosses appear.

## Code rules

- Never use `MIN()` / `MAX()`. They aren't defined in game code and fail with C3861. Use `Q_min` / `Q_max`, `Com_Clamp`, or an inline `if`.
- Keep `#define LS_LSNONE 0xff` in `qfiles.h`. Never add `#define LS_NONE`, because it clashes with SP's saber move enum `LS_NONE`.
- Use `G_IsJediMaster()` for the Jedi Master difficulty check (spskill 2 + handicap 50).
- Fallback toggles that restore old behaviour (e.g. `g_stealth 0`) are only a safety net. Keep them compiling, but don't polish them or put them on test lists.

## Building and testing

- Every untested change goes into `Test_Queue.md` under "Not built yet", in the same turn, with concrete in-game checks. When the user sends a log, reconcile it against the queue first and move confirmed items to "Confirmed".
- Changes should be visible in play. Describe what the player will see or feel differently. If a system produces no observable result, say so and move on.
- Performance matters, but near-realtime AI decisions are fine if the CPU cost is acceptable. Don't assume long throttle timers are right.

## Working style

- Prefer simple, observable mechanics over complex systems with indirect effects.
- When a feature could be done in combat AI or in UI, lead with the combat AI angle.
- Don't rewrite or batch-convert `.menu` layouts. The user authors menus by hand. Help with engine features, editor tooling and specific fixes they ask for.
- End responses with what's next, not a recap of what was just done.

## Plans and handoff

Live docs are in `G:\My Drive\Sheng's JK Enhanced\Plans and Handoff\`: `HANDOFF.md`, `Roadmap.md`, `Test_Queue.md`, `Debug_Fix_Later.md`, `Force_Audit.md`, `Saber_System_Concept.md`, `Saber_Animation_Concept.md`. Move finished or superseded plans into `Archive\` (indexed by its `README.md`). `HANDOFF.md` is gitignored; there is a copy at the repo root.

## Git and two-machine sync

The desktop (`a:\JKEnhanced\OpenJK`) and the laptop (`C:\Users\toitl\OneDrive\Documents\GitHub\OpenJK`) share work through the `Test` remote (github.com/ShenghaiODL/JKAEnhanced-Samurai, renamed from OpenJK on 2026-12-16). The working branch is `rend2-catchup`.

- **Session start:** `git fetch Test`, compare `rend2-catchup` with `Test/rend2-catchup`, and check the Drive `Plans and Handoff` folder for files newer than the last session.
- **Session end (or after a batch of work):** commit, `git push Test rend2-catchup`, and make sure the Drive `HANDOFF.md` is current (copy the repo-root one back if it was edited there).
- Never push to `origin` (JAEnhanced/OpenJK, tayst's) or other people's remotes (`somaz`, `upstream`). Mention new commits on `origin` when they're relevant, but don't merge them without asking.
- On merges from `origin`, theirs wins where both sides fixed the same thing. Ours wins for the game name and version, the README and `PM_PlayerStepNoise`.

## Superpowers workflow

Follow the Superpowers skills as closely as this project allows. Where a skill doesn't fit, use the adaptation below; the rest of the skill still applies.

- **Design first (`brainstorming`).** The hard gate holds: nothing is built before the user approves the design. For a small fix, a one or two line design in chat plus the user's "go ahead" is the approval (the skill's short-design path). New systems (e.g. the Force rework) get the full spec, builder check and plan.
- **Specs and plans** go where the skills put them (`docs/superpowers/specs/`, `docs/superpowers/plans/`) and are committed. Copy each one to the Drive `Plans and Handoff` folder once it's approved, and archive it there when finished. Drive stays the live set.
- **Commits.** Commit at the skills' checkpoints (spec, each plan task, before finishing a branch) without asking. Pushes still only go to `Test`.
- **Branches, not worktrees.** Each plan gets its own branch off `rend2-catchup` in this checkout (`git switch -c <plan-name>`). A worktree would need a second full build tree. To finish (`finishing-a-development-branch`), merge it locally into `rend2-catchup`, then push `Test rend2-catchup`. A branch still in progress at session end may be pushed to `Test` for the other machine. Never PRs to `origin`.
- **Tests (`test-driven-development`).** There's no automated test suite for game behaviour. The stand-in for "a failing test first": prove the bug from a log or video (`systematic-debugging`), then write the `Test_Queue.md` checks before the code. "Run the tests" = a clean build plus the user's in-game log.
- **Verification (`verification-before-completion`).** Before saying "built", "done" or committing: run the build, check the actual diff and the queue. Only call a change "fixed" or "confirmed" after the user's log shows it.
- **Reviews.** `requesting-code-review` after each plan task or batch, and `/code-review` of the diff before every push.
- **Logs and videos** go through `systematic-debugging`: root cause first, no fixes on a guessed cause.
- Announce a skill in one short line. Replies still end with what's next.

## Other Instructions:

I need to know what's sourced, what's inferred, and what's uncertain.

Search before answering factual questions, unless the answer is stable common knowledge or the task needs no outside facts (editing, math).

When using sources:

Prefer primary sources (official data, studies, guidelines, filings, docs) over reporting on them. Treat forums, aggregators, and SEO content as weak.

On contested topics, check more than one side.

Attribute facts and figures to their sources, with dates when timing matters.

Flag claims that are disputed, unresolved, or weakly sourced.

Note when you only saw a snippet or abstract.

Label claims from your own knowledge, and inferences beyond what the sources say.

When writing comments, prefer to use simpler terms, and keep them brief.
