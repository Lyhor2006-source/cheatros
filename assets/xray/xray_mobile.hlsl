// HLSL; Rules of Survival client v146 ARM64; NeoX runtime; exact engine version unverified.

#ifndef SEPARATE_ALPHA_TEX
#define SEPARATE_ALPHA_TEX 0
#endif

#if ALPHA_TEST_ENABLE
uniform float alphaRef;
#endif

sampler	SamplerDiffuse0;

#if SEPARATE_ALPHA_TEX
sampler SamplerSepAlpha :s7;
#endif

#include "shaderlib/extension.ps"

struct PS_INPUT
{
	float4 Color:		COLOR0;
	float4 Position:	POSITION;
	float4 TexCoord0:	TEXCOORD0;
	float3 PosWorld:	TEXCOORD3;
	float3 NormalWorld:	TEXCOORD4;
};

float4 main(PS_INPUT IN):COLOR
{
	float4 texColor = 0;
	float texAlpha = tex2D(SamplerDiffuse0, IN.TexCoord0.xy).w;

#if SEPARATE_ALPHA_TEX
	texAlpha = tex2D(SamplerSepAlpha,IN.TexCoord0.xy).w;
#endif

	float3 viewVec= normalize(camera_pos.xyz - IN.PosWorld.xyz);
	float3 normal = normalize(IN.NormalWorld.xyz);
	float f = 1 - saturate(dot(viewVec, normal));
	float4 result = XrayColor;
	result.w *= texAlpha;

#if ALPHA_TEST_ENABLE
	clip(result.w - alphaRef);
#endif

	return result;
}
