/*
===========================================================================
JKEnhanced: d_jediMove, a log of which code changes a saber NPC's movement after
the duel brain has decided. Read only: it never writes input, timers or game state.
===========================================================================
*/
#pragma once

enum
{//the steps of a saber NPC's think, in the order they run
	JM_OUTSIDE = 0,		// before Jedi_Combat (hits, knockdowns, between thinks)
	JM_COUNTERFORCE,
	JM_TACTIC,
	JM_HUNT,
	JM_TIMERSUPDATE,
	JM_DISTANCE,
	JM_TACTICMOVE,		// brain
	JM_EVASION,
	JM_TIMERSAPPLY,
	JM_DEBOUNCE,
	JM_DUELBAND,		// brain
	JM_CHARGE,			// brain
	JM_ATTACKDECIDE,
	JM_IDLE,
	JM_FIREDECIDE,
	JM_ENEMYMOVE,
	JM_JUMPS,
	JM_MOVEDIRCLEAR,
	JM_NOCHASE,			// the rest is the end of Jedi_Attack
	JM_AIRBORNE,
	JM_DUCK,
	JM_ALLYARC,
	JM_TAIL,
	JM_BSTATE,			// after the behaviour state: script flags and the like
	JM_CLIENTTHINK,
	JM_NOCOMBAT,		// Jedi_Combat didn't run (pain, saber lock, special move)
	JM_NUM
};

void		JM_Begin( gentity_t *npc );				// start of Jedi_Combat
qboolean	JM_On( void );							// tracing this NPC now
void		JM_Mark( int step );					// right after a step
void		JM_Own( void );							// the distance rules or the charge took over movement
void		JM_WantBack( void );					// a retreat was asked for
void		JM_Tactic( int tactic, float dist );
void		JM_Blocked( const char *what );			// why the straight line to the enemy failed
void	JM_StepBlocked( const char *what );
void		JM_Chase( void );						// the chase path took this think
void		JM_Band( int state, float dist, float trueDist );	// what the distance rule did this think
void		JM_Final( gentity_t *npc );				// just before ClientThink
void		JM_AfterClient( gentity_t *npc );		// just after it
