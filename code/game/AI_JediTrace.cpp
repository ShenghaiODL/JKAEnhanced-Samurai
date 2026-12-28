/*
===========================================================================
JKEnhanced d_jediMove: who moves the saber NPCs. See AI_JediTrace.h.
===========================================================================
*/

#include "b_local.h"
#include "g_functions.h"
#include "AI_JediBrain.h"
#include "AI_JediTrace.h"

extern cvar_t	*d_jediMove;

typedef struct
{
	int			fwd, right, up;//-1, 0, 1
	qboolean	navDir;//steered by the path finder
} jmSnap_t;

static const char *jmNames[JM_NUM] =
{
	"outside Jedi_Combat", "CounterForce", "Tactic", "Hunt", "CombatTimersUpdate", "CombatDistance", "TacticMove",
	"EvasionSaber", "TimersApply", "DebounceDirectionChanges", "DuelBand", "ChargeThink", "AttackDecide",
	"CombatIdle", "FireDecide", "CheckEnemyMovement", "CheckJumps", "MoveDirClear", "told not to chase",
	"in the air", "duck timer", "ally in the swing", "Jedi_Attack end", "script flags", "ClientThink",
	"no combat think (pain, lock)"
};

//this think
static int			jm_ent = -1;
static int			jm_time;
static jmSnap_t		jm_last;
static jmSnap_t		jm_intent;
static qboolean		jm_hasIntent;
static qboolean		jm_owned;//the distance rules or the charge had the say
static qboolean		jm_ownNow;
static qboolean		jm_wantBack;
static qboolean		jm_chased;
static unsigned int	jm_bits;//steps that changed the input after the intent
static int			jm_tactic;
static float		jm_dist;
static char			jm_blocked[128];
static char			jm_step[192];//what cancelled a step, and which ways were open
static jmSnap_t		jm_final;

//per NPC
static int			s_strafeTime[MAX_GENTITIES][2];
static int			s_strafeBy[MAX_GENTITIES];
static int			s_movePrint[MAX_GENTITIES];
static int			s_clientPrint[MAX_GENTITIES];
static int			s_backStart[MAX_GENTITIES];
static qboolean		s_backLate[MAX_GENTITIES];
static unsigned int	s_backBits[MAX_GENTITIES];
static int			s_chaseStart[MAX_GENTITIES];
static int			s_chaseLast[MAX_GENTITIES];
static float		s_chaseDist[MAX_GENTITIES];

//tally
static int			s_tally[JM_NUM];
static int			s_tallyThinks;
static int			s_tallyChase;
static int			s_tallyNext;
static int			s_band[7];		//thinks per distance rule (states as in Jedi_StandoffLog)
static int			s_bandEarly[7];	//of those, walk-ins that only the 300 ms look-ahead asked for

static qboolean JM_Wanted( const gentity_t *npc )
{
	return (qboolean)( d_jediMove && d_jediMove->integer && npc && npc->client && npc->NPC
		&& npc->client->ps.weapon == WP_SABER
		&& ( d_jediMove->integer == -1 || d_jediMove->integer == npc->s.number ) );
}

static int JM_Sign( int v )
{//(the path finder leaves small leftovers: under 10 is standing still)
	return v >= 10 ? 1 : ( v <= -10 ? -1 : 0 );
}

static jmSnap_t JM_Snap( void )
{
	jmSnap_t s;
	s.fwd = JM_Sign( ucmd.forwardmove );
	s.right = JM_Sign( ucmd.rightmove );
	s.up = JM_Sign( ucmd.upmove );
	s.navDir = (qboolean)!VectorCompare( NPC->client->ps.moveDir, vec3_origin );
	return s;
}

static qboolean JM_Same( const jmSnap_t *a, const jmSnap_t *b )
{
	return (qboolean)( a->fwd == b->fwd && a->right == b->right && a->up == b->up );
}

//"back+left", "stand"
static const char *JM_Dir( const jmSnap_t *s )
{
	static char	bufs[4][32];
	static int	which;
	char *buf = bufs[which++ & 3];
	Com_sprintf( buf, sizeof( bufs[0] ), "%s%s%s%s%s",
		s->fwd > 0 ? "forward" : ( s->fwd < 0 ? "back" : "" ),
		s->fwd && s->right ? "+" : "",
		s->right > 0 ? "right" : ( s->right < 0 ? "left" : "" ),
		!s->fwd && !s->right ? "stand" : "",
		s->up > 0 ? "+jump" : ( s->up < 0 ? "+duck" : "" ) );
	return buf;
}

static const char *JM_Steps( unsigned int bits )
{
	static char buf[512];
	buf[0] = 0;
	for ( int i = 0; i < JM_NUM; i++ )
	{
		if ( bits & ( 1u << i ) )
		{
			Q_strcat( buf, sizeof( buf ), va( "%s%s", buf[0] ? ", " : "", jmNames[i] ) );
		}
	}
	return buf[0] ? buf : "nothing seen";
}

static int JM_Left( gentity_t *npc, const char *name )
{//ms left on a timer
	return Q_max( 0, TIMER_Get( npc, name ) - level.time );
}

//remember which step started the strafe now running
static void JM_WatchStrafe( gentity_t *npc, int step )
{
	const int n = npc->s.number;
	const int t[2] = { TIMER_Get( npc, "strafeLeft" ), TIMER_Get( npc, "strafeRight" ) };
	for ( int i = 0; i < 2; i++ )
	{
		if ( t[i] != s_strafeTime[n][i] && t[i] > level.time )
		{
			s_strafeBy[n] = step;
		}
		s_strafeTime[n][i] = t[i];
	}
}

void JM_Begin( gentity_t *npc )
{
	jm_ent = -1;
	if ( !JM_Wanted( npc ) )
	{
		return;
	}
	jm_ent = npc->s.number;
	jm_time = level.time;
	jm_hasIntent = jm_owned = jm_ownNow = jm_wantBack = jm_chased = qfalse;
	jm_bits = 0;
	jm_tactic = JT_NONE;
	jm_dist = 0;
	jm_blocked[0] = 0;
	jm_step[0] = 0;
	jm_last = JM_Snap();
	JM_WatchStrafe( npc, JM_OUTSIDE );
}

qboolean JM_On( void )
{
	return (qboolean)( jm_ent >= 0 && NPC && NPC->s.number == jm_ent && jm_time == level.time );
}

void JM_Own( void )
{
	jm_ownNow = qtrue;
}

void JM_WantBack( void )
{
	jm_wantBack = qtrue;
}

void JM_Tactic( int tactic, float dist )
{
	jm_tactic = tactic;
	jm_dist = dist;
}

void JM_Blocked( const char *what )
{
	Q_strncpyz( jm_blocked, what, sizeof( jm_blocked ) );
}

void JM_StepBlocked( const char *what )
{
	Q_strncpyz( jm_step, what, sizeof( jm_step ) );
}

void JM_Mark( int step )
{
	if ( !JM_On() )
	{
		return;
	}
	const jmSnap_t now = JM_Snap();
	const qboolean changed = (qboolean)!JM_Same( &now, &jm_last );
	JM_WatchStrafe( NPC, step );
	if ( step == JM_DISTANCE )
	{//only a retreat the tactic itself asks for counts
		jm_wantBack = qfalse;
	}
	if ( step == JM_TACTICMOVE )
	{
		jm_intent = now;
		jm_hasIntent = qtrue;
		jm_bits = 0;
	}
	else if ( step == JM_DUELBAND || step == JM_CHARGE )
	{
		if ( jm_ownNow || changed )
		{
			jm_intent = now;
			jm_hasIntent = jm_owned = qtrue;
			jm_wantBack = (qboolean)( now.fwd < 0 );
			jm_bits = 0;
		}
		jm_ownNow = qfalse;
	}
	else if ( changed && jm_hasIntent )
	{
		if ( step == JM_TIMERSAPPLY && s_strafeBy[NPC->s.number] == JM_TACTICMOVE
			&& now.fwd == jm_last.fwd && now.up == jm_last.up )
		{//the brain's own circling
			jm_intent.right = now.right;
		}
		else
		{
			jm_bits |= 1u << step;
		}
	}
	jm_last = now;
}

//the rules measure to where the enemy will be in 300 ms; trueDist is where they are now
void JM_Band( int state, float dist, float trueDist )
{
	if ( !JM_On() || state < 1 || state > 6 )
	{
		return;
	}
	s_band[state]++;
	if ( ( state == 3 && trueDist <= 24.0f && dist > 24.0f ) || ( state == 4 && trueDist <= 0.0f && dist > 0.0f )
		|| ( state == 5 && trueDist <= -16.0f && dist > -16.0f ) )
	{
		s_bandEarly[state]++;
	}
}

void JM_Chase( void )
{
	if ( !JM_On() )
	{
		return;
	}
	const int n = NPC->s.number;
	jm_chased = qtrue;
	s_tallyChase++;
	if ( !s_chaseStart[n] || level.time - s_chaseLast[n] > 300 || s_chaseLast[n] > level.time )
	{
		s_chaseStart[n] = level.time;
		s_chaseDist[n] = jm_dist;
		gi.Printf( S_COLOR_MAGENTA "[%d] CHASE %s (%d) %s: runs at you, skipping the distance rules | blocked by: %s | dist %.0f, input %s\n",
			level.time, NPC->NPC_type, n, AI_JediTacticName( jm_tactic ), jm_blocked[0] ? jm_blocked : "?", jm_dist,
			JM_Dir( &jm_last ) );
	}
	s_chaseLast[n] = level.time;
}

//how long a wanted retreat was held up
static void JM_BackOff( gentity_t *npc, qboolean ran, qboolean goingBack )
{
	const int n = npc->s.number;
	if ( s_backStart[n] > level.time )
	{//(a load)
		s_backStart[n] = 0;
	}
	if ( !ran )
	{
		if ( s_backStart[n] )
		{
			s_backBits[n] |= 1u << JM_NOCOMBAT;
		}
		return;
	}
	const int waited = s_backStart[n] ? level.time - s_backStart[n] : 0;
	const char *how = NULL;
	if ( !jm_wantBack )
	{
		how = "abandoned after";
	}
	else if ( goingBack )
	{
		how = "took";
	}
	if ( how )
	{
		if ( s_backStart[n] && waited >= 100 )
		{
			gi.Printf( S_COLOR_YELLOW "[%d] BACKOFF %s (%d) %s: %s %d ms (held by: %s) | dist %.0f\n", level.time,
				npc->NPC_type, n, AI_JediTacticName( jm_tactic ), how, waited, JM_Steps( s_backBits[n] ), jm_dist );
		}
		s_backStart[n] = 0;
		return;
	}
	if ( !s_backStart[n] )
	{
		s_backStart[n] = level.time;
		s_backBits[n] = 0;
		s_backLate[n] = qfalse;
	}
	s_backBits[n] |= jm_bits;
	if ( waited >= 3000 && !s_backLate[n] )
	{
		s_backLate[n] = qtrue;
		gi.Printf( S_COLOR_YELLOW "[%d] BACKOFF %s (%d) %s: not started in 3 s (held by: %s) | dist %.0f\n", level.time,
			npc->NPC_type, n, AI_JediTacticName( jm_tactic ), JM_Steps( s_backBits[n] ), jm_dist );
	}
}

static void JM_Tally( void )
{
	if ( s_tallyNext - level.time > 15000 || !s_tallyNext )
	{//(first use, or a load)
		s_tallyNext = level.time + 15000;
		return;
	}
	if ( level.time < s_tallyNext )
	{
		return;
	}
	s_tallyNext = level.time + 15000;
	char line[768];
	line[0] = 0;
	for ( ;; )
	{//highest first
		int best = -1;
		for ( int i = 0; i < JM_NUM; i++ )
		{
			if ( s_tally[i] && ( best < 0 || s_tally[i] > s_tally[best] ) )
			{
				best = i;
			}
		}
		if ( best < 0 )
		{
			break;
		}
		Q_strcat( line, sizeof( line ), va( ", %s %d", jmNames[best], s_tally[best] ) );
		s_tally[best] = 0;
	}
	if ( s_tallyThinks )
	{
		gi.Printf( S_COLOR_CYAN "[%d] JEDIMOVE tally 15s: %d thinks, chase path %d%s\n", level.time, s_tallyThinks, s_tallyChase, line );
	}
	if ( s_band[1] + s_band[2] + s_band[3] + s_band[4] + s_band[5] + s_band[6] )
	{
		gi.Printf( S_COLOR_CYAN "[%d] JEDIMOVE rules 15s: steps back %d, holds %d, walks in %d (%d early), walks in to attack %d (%d early), presses in %d (%d early), gives ground %d\n",
			level.time, s_band[1], s_band[2], s_band[3], s_bandEarly[3], s_band[4], s_bandEarly[4], s_band[5], s_bandEarly[5], s_band[6] );
	}
	memset( s_band, 0, sizeof( s_band ) );
	memset( s_bandEarly, 0, sizeof( s_bandEarly ) );
	s_tallyThinks = s_tallyChase = 0;
}

void JM_Final( gentity_t *npc )
{
	if ( !JM_Wanted( npc ) || !npc->enemy || npc->health <= 0 )
	{
		if ( npc )
		{
			s_backStart[npc->s.number] = 0;
			s_chaseStart[npc->s.number] = 0;
		}
		return;
	}
	const int n = npc->s.number;
	const qboolean ran = JM_On();
	JM_Tally();
	JM_Mark( JM_BSTATE );
	jm_final = JM_Snap();
	JM_BackOff( npc, ran, (qboolean)( jm_final.fwd < 0 ) );
	if ( s_chaseStart[n] && ran && !jm_chased && level.time - s_chaseLast[n] > 300 )
	{
		gi.Printf( S_COLOR_MAGENTA "[%d] CHASE %s (%d): over after %d ms, dist %.0f -> %.0f\n", level.time, npc->NPC_type, n,
			s_chaseLast[n] - s_chaseStart[n], s_chaseDist[n], jm_dist );
		s_chaseStart[n] = 0;
	}
	if ( !ran )
	{
		return;
	}
	s_tallyThinks++;
	if ( !jm_hasIntent || JM_Same( &jm_final, &jm_intent ) )
	{
		return;
	}
	for ( int i = 0; i < JM_NUM; i++ )
	{
		if ( jm_bits & ( 1u << i ) )
		{
			s_tally[i]++;
		}
	}
	if ( level.time - s_movePrint[n] < 500 && level.time >= s_movePrint[n] )
	{
		return;
	}
	s_movePrint[n] = level.time;
	const char *timers = "";
	if ( jm_bits & ( ( 1u << JM_TIMERSAPPLY ) | ( 1u << JM_DEBOUNCE ) ) )
	{
		timers = va( " | ms left: strafeLeft %d strafeRight %d (by %s) moveforward %d moveback %d movenone %d",
			JM_Left( npc, "strafeLeft" ), JM_Left( npc, "strafeRight" ), jmNames[s_strafeBy[n]],
			JM_Left( npc, "moveforward" ), JM_Left( npc, "moveback" ), JM_Left( npc, "movenone" ) );
	}
	char extra[448];
	Q_strncpyz( extra, timers, sizeof( extra ) );//(va's buffers are used again below)
	if ( jm_step[0] )
	{
		Q_strcat( extra, sizeof( extra ), " | blocked by: " );
		Q_strcat( extra, sizeof( extra ), jm_step );
	}
	gi.Printf( S_COLOR_YELLOW "[%d] MOVE %s (%d) %s: brain %s -> final %s, changed by %s%s | dist %.0f%s\n", level.time,
		npc->NPC_type, n, AI_JediTacticName( jm_tactic ), JM_Dir( &jm_intent ), JM_Dir( &jm_final ), JM_Steps( jm_bits ),
		jm_owned ? " (after the distance rules)" : "", jm_dist, extra );
}

void JM_AfterClient( gentity_t *npc )
{
	if ( !JM_Wanted( npc ) || !JM_On() )
	{
		return;
	}
	const int n = npc->s.number;
	const jmSnap_t now = JM_Snap();
	if ( now.fwd == jm_final.fwd && now.right == jm_final.right )
	{
		return;
	}
	s_tally[JM_CLIENTTHINK]++;
	if ( level.time - s_clientPrint[n] < 2000 && level.time >= s_clientPrint[n] )
	{
		return;
	}
	s_clientPrint[n] = level.time;
	gi.Printf( "[%d] MOVE %s (%d): ClientThink changed %s -> %s (torso %s)\n", level.time, npc->NPC_type, n,
		JM_Dir( &jm_final ), JM_Dir( &now ), animTable[npc->client->ps.torsoAnim].name );
}
