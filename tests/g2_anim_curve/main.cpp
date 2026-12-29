// Tests for shared/rd-rend2/g2_anim_curve.h
#include "g2_anim_curve.h"

#include <cmath>
#include <cstdio>

static int failures = 0;

#define CHECK( cond ) \
	do { if ( !(cond) ) { printf( "%s:%d failed: %s\n", __FILE__, __LINE__, #cond ); failures++; } } while ( 0 )

static bool Near( float a, float b, float tolerance = 1e-4f )
{
	return std::fabs( a - b ) <= tolerance;
}

static bool SameMatrix( const float a[3][4], const float b[3][4] )
{
	for ( int i = 0; i < 3; i++ )
	{
		for ( int j = 0; j < 4; j++ )
		{
			if ( !Near( a[i][j], b[i][j] ) )
			{
				return false;
			}
		}
	}
	return true;
}

static const float noPivot[3] = { 0, 0, 0 };

static bool SamePose( const g2AnimPose_t &a, const g2AnimPose_t &b )
{
	float ma[3][4], mb[3][4];
	G2_PoseToMatrix( a, noPivot, ma );
	G2_PoseToMatrix( b, noPivot, mb );
	return SameMatrix( ma, mb );
}

static g2AnimPose_t TurnZ( float degrees, float x = 0.0f )
{
	const float half = degrees * 3.14159265f / 360.0f;
	const g2AnimPose_t pose = { { std::cos( half ), 0.0f, 0.0f, std::sin( half ) }, { x, 0.0f, 0.0f } };
	return pose;
}

static void FlipSign( g2AnimPose_t &pose )
{
	for ( int i = 0; i < 4; i++ )
	{
		pose.q[i] = -pose.q[i];
	}
}

static void TestDecode()
{
	const unsigned short comp[7] = { 49149, 32766, 32766, 32766, 32768, 33408, 32128 };
	g2AnimPose_t pose;
	G2_PoseFromComp( (const unsigned char *)comp, noPivot, pose );
	CHECK( Near( pose.q[0], 1.0f ) && Near( pose.q[1], 0.0f ) && Near( pose.q[2], 0.0f ) && Near( pose.q[3], 0.0f ) );
	CHECK( Near( pose.t[0], 0.0f ) && Near( pose.t[1], 10.0f ) && Near( pose.t[2], -10.0f ) );

	const float expected[3][4] = { { 1, 0, 0, 0 }, { 0, 1, 0, 10 }, { 0, 0, 1, -10 } };
	float mat[3][4];
	G2_PoseToMatrix( pose, noPivot, mat );
	CHECK( SameMatrix( mat, expected ) );
}

static void TestMatrixLayout()
{
	// all three axes, so a swapped row or sign shows
	const float h = 0.70710678f;
	const g2AnimPose_t x = { { h, h, 0, 0 }, { 0, 0, 0 } };
	const g2AnimPose_t y = { { h, 0, h, 0 }, { 0, 0, 0 } };
	const g2AnimPose_t z = { { h, 0, 0, h }, { 0, 0, 0 } };
	const float ex[3][4] = { { 1, 0, 0, 0 }, { 0, 0, -1, 0 }, { 0, 1, 0, 0 } };
	const float ey[3][4] = { { 0, 0, 1, 0 }, { 0, 1, 0, 0 }, { -1, 0, 0, 0 } };
	const float ez[3][4] = { { 0, -1, 0, 0 }, { 1, 0, 0, 0 }, { 0, 0, 1, 0 } };
	float mat[3][4];
	G2_PoseToMatrix( x, noPivot, mat );
	CHECK( SameMatrix( mat, ex ) );
	G2_PoseToMatrix( y, noPivot, mat );
	CHECK( SameMatrix( mat, ey ) );
	G2_PoseToMatrix( z, noPivot, mat );
	CHECK( SameMatrix( mat, ez ) );
}

static void TestCurve()
{
	const g2AnimPose_t a = TurnZ( 0, 3 ), b = TurnZ( 40, 7 ), c = TurnZ( 95, -2 ), d = TurnZ( 100, 5 );
	g2AnimPose_t out;

	// ends exact
	G2_PoseCurve( a, b, c, d, 0.0f, out );
	CHECK( SamePose( out, b ) );
	G2_PoseCurve( a, b, c, d, 1.0f, out );
	CHECK( SamePose( out, c ) );

	// even motion stays even
	G2_PoseCurve( TurnZ( 0, 0 ), TurnZ( 0, 10 ), TurnZ( 0, 20 ), TurnZ( 0, 30 ), 0.25f, out );
	CHECK( Near( out.t[0], 12.5f ) );

	// a stored rotation can have either sign
	g2AnimPose_t flipped = c;
	FlipSign( flipped );
	g2AnimPose_t out2;
	G2_PoseCurve( a, b, c, d, 0.5f, out );
	G2_PoseCurve( a, b, flipped, d, 0.5f, out2 );
	CHECK( SamePose( out, out2 ) );
	flipped = a;
	FlipSign( flipped );
	G2_PoseCurve( flipped, b, c, d, 0.5f, out2 );
	CHECK( SamePose( out, out2 ) );
	flipped = d;
	FlipSign( flipped );
	G2_PoseCurve( a, b, c, flipped, 0.5f, out2 );
	CHECK( SamePose( out, out2 ) );

	// the bone keeps its size
	G2_PoseCurve( TurnZ( 0 ), TurnZ( 90 ), TurnZ( 180 ), TurnZ( 270 ), 0.5f, out );
	float mat[3][4];
	G2_PoseToMatrix( out, noPivot, mat );
	for ( int i = 0; i < 3; i++ )
	{
		CHECK( Near( mat[i][0] * mat[i][0] + mat[i][1] * mat[i][1] + mat[i][2] * mat[i][2], 1.0f ) );
	}
}

static void TestNoSharpChange()
{
	const float x[5] = { 0, 0, 10, 30, 30 };
	g2AnimPose_t p[5];
	for ( int i = 0; i < 5; i++ )
	{
		p[i] = TurnZ( 0, x[i] );
	}
	const float step = 1e-2f;
	g2AnimPose_t before, after;
	G2_PoseCurve( p[0], p[1], p[2], p[3], 1.0f - step, before );
	G2_PoseCurve( p[1], p[2], p[3], p[4], step, after );
	const float speedIn = ( x[2] - before.t[0] ) / step;
	const float speedOut = ( after.t[0] - x[2] ) / step;
	CHECK( Near( speedIn, 15.0f, 0.5f ) );
	CHECK( Near( speedIn, speedOut, 0.5f ) );
}

// packs a bone turned about its own joint, the way the skeleton file stores it
static void PackTurnX( float degrees, const float joint[3], unsigned short comp[7] )
{
	const float half = degrees * 3.14159265f / 360.0f;
	const float c = std::cos( half * 2 ), s = std::sin( half * 2 );
	const float q[4] = { std::cos( half ), std::sin( half ), 0, 0 };
	const float t[3] = { 0, joint[1] - ( c * joint[1] - s * joint[2] ), joint[2] - ( s * joint[1] + c * joint[2] ) };
	for ( int i = 0; i < 4; i++ )
	{
		comp[i] = (unsigned short)std::floor( ( q[i] + 2.0f ) * 16383.0f + 0.5f );
	}
	for ( int i = 0; i < 3; i++ )
	{
		comp[4 + i] = (unsigned short)std::floor( ( t[i] + 512.0f ) * 64.0f + 0.5f );
	}
}

static bool JointStays( const g2AnimPose_t &pose, const float joint[3] )
{
	float mat[3][4];
	G2_PoseToMatrix( pose, joint, mat );
	for ( int i = 0; i < 3; i++ )
	{
		const float at = mat[i][0] * joint[0] + mat[i][1] * joint[1] + mat[i][2] * joint[2] + mat[i][3];
		if ( !Near( at, joint[i], 0.05f ) )
		{
			return false;
		}
	}
	return true;
}

// a shoulder is far from the model's origin. It must not move when the arm turns.
static void TestJointStaysPut()
{
	const float shoulder[3] = { 0, 8, 55 };
	unsigned short comp[4][7];
	g2AnimPose_t p[4], out;
	const float turns[4] = { 0, 20, 140, 160 };
	for ( int i = 0; i < 4; i++ )
	{
		PackTurnX( turns[i], shoulder, comp[i] );
		G2_PoseFromComp( (const unsigned char *)comp[i], shoulder, p[i] );
		CHECK( JointStays( p[i], shoulder ) );
	}
	G2_PoseCurve( p[0], p[1], p[2], p[3], 0.4f, out );
	CHECK( JointStays( out, shoulder ) );
}

static void Neighbours( int line, int cur, int next, int start, int end, float speed, bool loop, int wantBefore, int wantAfter )
{
	int before = -99, after = -99;
	G2_CurveNeighbours( cur, next, start, end, speed, loop, before, after );
	if ( before != wantBefore || after != wantAfter )
	{
		printf( "%s:%d failed: poses %d,%d of %d-%d gave %d,%d, wanted %d,%d\n", __FILE__, line, cur, next, start, end,
			before, after, wantBefore, wantAfter );
		failures++;
	}
}

static void TestNeighbours()
{
	Neighbours( __LINE__, 12, 13, 10, 20, 1.0f, false, 11, 14 );
	// ends of a clip
	Neighbours( __LINE__, 10, 11, 10, 20, 1.0f, false, 10, 12 );
	Neighbours( __LINE__, 18, 19, 10, 20, 1.0f, false, 17, 19 );
	// loops wrap
	Neighbours( __LINE__, 10, 11, 10, 20, 1.0f, true, 19, 12 );
	Neighbours( __LINE__, 19, 10, 10, 20, 1.0f, true, 18, 11 );
	Neighbours( __LINE__, 18, 19, 10, 20, 1.0f, true, 17, 10 );
	// Backwards, poses 19 down to 10. The game starts these one past the last pose.
	Neighbours( __LINE__, 15, 14, 20, 10, -1.0f, false, 16, 13 );
	Neighbours( __LINE__, 20, 19, 20, 10, -1.0f, false, 20, 19 );
	Neighbours( __LINE__, 19, 18, 20, 10, -1.0f, false, 19, 17 );
	Neighbours( __LINE__, 12, 11, 20, 10, -1.0f, false, 13, 11 );
	Neighbours( __LINE__, 12, 11, 20, 10, -1.0f, true, 13, 19 );
	Neighbours( __LINE__, 19, 18, 20, 10, -1.0f, true, 11, 17 );
	Neighbours( __LINE__, 10, 20, 20, 10, -1.0f, true, 10, 20 );
	Neighbours( __LINE__, 11, 10, 11, 10, -1.0f, false, 11, 10 );
	// very short clips
	Neighbours( __LINE__, 10, 10, 10, 11, 1.0f, false, 10, 10 );
	Neighbours( __LINE__, 10, 11, 10, 12, 1.0f, false, 10, 11 );
	Neighbours( __LINE__, 10, 11, 10, 12, 1.0f, true, 11, 10 );
	// poses that aren't in the clip
	Neighbours( __LINE__, 30, 31, 10, 20, 1.0f, false, 30, 31 );
	Neighbours( __LINE__, 5, 6, 10, 10, 1.0f, true, 5, 6 );
}

int main()
{
	TestDecode();
	TestMatrixLayout();
	TestCurve();
	TestNoSharpChange();
	TestJointStaysPut();
	TestNeighbours();
	if ( failures )
	{
		printf( "%d failed\n", failures );
		return 1;
	}
	printf( "all passed\n" );
	return 0;
}
