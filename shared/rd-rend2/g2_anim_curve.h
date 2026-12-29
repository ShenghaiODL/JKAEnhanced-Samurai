// Smooth curve between stored animation poses.
// No engine includes, so tests/g2_anim_curve can build it alone.
#pragma once

#include <math.h>
#include <string.h>

// A stored bone matrix turns around the model's origin. Mixing its position and rotation
// apart from each other pulls the bone off its joint, so we keep where the joint is instead.
struct g2AnimPose_t
{
	float q[4];		// rotation: w, x, y, z
	float t[3];		// where the bone's joint ends up
};

static inline float G2_QuatDot( const float a[4], const float b[4] )
{
	return a[0] * b[0] + a[1] * b[1] + a[2] * b[2] + a[3] * b[3];
}

// Makes the length 1. If there is nothing left to scale, uses the fallback.
static inline void G2_QuatNormalize( float q[4], const float fallback[4] )
{
	const float length = sqrtf( G2_QuatDot( q, q ) );
	if ( length < 1e-6f )
	{
		memcpy( q, fallback, sizeof( float ) * 4 );
		return;
	}
	for ( int i = 0; i < 4; i++ )
	{
		q[i] /= length;
	}
}

static inline void G2_QuatToRotation( const float unit[4], float mat[3][4] )
{
	const float w = unit[0], x = unit[1], y = unit[2], z = unit[3];

	mat[0][0] = 1.0f - 2.0f * ( y * y + z * z );
	mat[0][1] = 2.0f * ( x * y - w * z );
	mat[0][2] = 2.0f * ( x * z + w * y );
	mat[1][0] = 2.0f * ( x * y + w * z );
	mat[1][1] = 1.0f - 2.0f * ( x * x + z * z );
	mat[1][2] = 2.0f * ( y * z - w * x );
	mat[2][0] = 2.0f * ( x * z - w * y );
	mat[2][1] = 2.0f * ( y * z + w * x );
	mat[2][2] = 1.0f - 2.0f * ( x * x + y * y );
}

// Reads the numbers the way MC_UnCompressQuat does. joint = the bone's origin in the base pose.
static inline void G2_PoseFromComp( const unsigned char *comp, const float joint[3], g2AnimPose_t &out )
{
	static const float noTurn[4] = { 1.0f, 0.0f, 0.0f, 0.0f };
	unsigned short packed[7];
	memcpy( packed, comp, sizeof( packed ) );

	for ( int i = 0; i < 4; i++ )
	{
		out.q[i] = packed[i] / 16383.0f - 2.0f;
	}
	G2_QuatNormalize( out.q, noTurn );

	float mat[3][4];
	G2_QuatToRotation( out.q, mat );
	for ( int i = 0; i < 3; i++ )
	{
		out.t[i] = packed[4 + i] / 64.0f - 512.0f
			+ mat[i][0] * joint[0] + mat[i][1] * joint[1] + mat[i][2] * joint[2];
	}
}

// Back to a stored-style matrix. The pose's q must have length 1, as all functions here leave it.
static inline void G2_PoseToMatrix( const g2AnimPose_t &pose, const float joint[3], float mat[3][4] )
{
	G2_QuatToRotation( pose.q, mat );
	for ( int i = 0; i < 3; i++ )
	{
		mat[i][3] = pose.t[i] - ( mat[i][0] * joint[0] + mat[i][1] * joint[1] + mat[i][2] * joint[2] );
	}
}

// Curve from cur (lerp 0) to next (lerp 1). The outer poses set the direction at each end.
static inline void G2_PoseCurve(
	const g2AnimPose_t &before,
	const g2AnimPose_t &cur,
	const g2AnimPose_t &next,
	const g2AnimPose_t &after,
	float lerp,
	g2AnimPose_t &out )
{
	const float l2 = lerp * lerp;
	const float l3 = l2 * lerp;
	const float inDir = ( l3 - 2.0f * l2 + lerp ) * 0.5f;
	const float outDir = ( l3 - l2 ) * 0.5f;
	const float wBefore = -inDir;
	const float wCur = 2.0f * l3 - 3.0f * l2 + 1.0f - outDir;
	const float wNext = 3.0f * l2 - 2.0f * l3 + inDir;
	const float wAfter = outDir;

	// q and -q are the same rotation. Line them up so the bone takes the short way.
	const float sBefore = G2_QuatDot( before.q, cur.q ) < 0.0f ? -1.0f : 1.0f;
	const float sNext = G2_QuatDot( cur.q, next.q ) < 0.0f ? -1.0f : 1.0f;
	const float sAfter = G2_QuatDot( next.q, after.q ) < 0.0f ? -sNext : sNext;

	g2AnimPose_t result;
	for ( int i = 0; i < 4; i++ )
	{
		result.q[i] = wBefore * sBefore * before.q[i] + wCur * cur.q[i]
			+ wNext * sNext * next.q[i] + wAfter * sAfter * after.q[i];
	}
	for ( int i = 0; i < 3; i++ )
	{
		result.t[i] = wBefore * before.t[i] + wCur * cur.t[i] + wNext * next.t[i] + wAfter * after.t[i];
	}
	G2_QuatNormalize( result.q, cur.q );
	out = result;
}

// The poses on each side of cur->next, never outside the clip.
// startFrame, endFrame and animSpeed mean the same as in boneInfo_t.
static inline void G2_CurveNeighbours(
	int cur,
	int next,
	int startFrame,
	int endFrame,
	float animSpeed,
	bool loop,
	int &before,
	int &after )
{
	const bool backwards = animSpeed < 0.0f;
	// the game starts a backwards clip one past its last pose
	const int first = backwards ? startFrame - 1 : startFrame;
	const int last = backwards ? endFrame + 1 : endFrame - 1;
	const int step = backwards ? -1 : 1;
	const int low = backwards ? last : first;
	const int high = backwards ? first : last;

	before = cur;
	after = next;
	if ( cur == next || cur < low || cur > high || next < low || next > high )
	{
		return;
	}

	if ( cur != first )
	{
		before = cur - step;
	}
	else if ( loop )
	{
		before = last;
	}

	if ( next != last )
	{
		after = next + step;
	}
	else if ( loop )
	{
		after = first;
	}
}
