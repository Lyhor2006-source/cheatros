// GLSL ES; Rules of Survival client v146 ARM64; NeoX runtime; exact engine version unverified.
#ifndef SEPARATE_ALPHA_TEX
#define SEPARATE_ALPHA_TEX 0
#endif

#include "shaderlib/extension.ps"

uniform sampler2D SamplerDiffuse0;

#if SEPARATE_ALPHA_TEX
uniform sampler2D SamplerSepAlphaTex7;
#endif

uniform lowp float blendValue;
#if ALPHA_TEST_ENABLE
uniform lowp float alphaRef;
#endif

uniform mediump vec4 camera_pos;
uniform mediump mat4 ViewMatrix;
uniform lowp vec4 XrayColor;

varying mediump vec4 UV0;
varying highp vec4 PosWorld;
varying highp vec3 NormalWorld;

void main ()
{
	lowp float texAlpha;
	texAlpha = texture2D (SamplerDiffuse0, UV0.xy).w;
	
#if SEPARATE_ALPHA_TEX
	texAlpha = texture2D(SamplerSepAlphaTex7, UV0.xy).a;
#endif

	mediump vec3 viewVec = normalize(camera_pos.xyz - PosWorld.xyz);
	mediump vec3 normal = normalize(NormalWorld);
	mediump float f = 1.0 - clamp(dot(viewVec, normal), 0.0, 1.0);
	gl_FragColor = XrayColor;
	gl_FragColor.a *= texAlpha;

#if ALPHA_TEST_ENABLE
	if((gl_FragColor.a-alphaRef) < 0.0) 
	{
		discard;
	}
#endif
}

