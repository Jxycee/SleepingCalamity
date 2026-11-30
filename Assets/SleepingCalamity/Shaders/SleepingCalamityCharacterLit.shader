Shader "SleepingCalamity/CharacterLit"
{
    Properties
    {
        [MainTexture] _BaseMap("Albedo", 2D) = "white" {}
        [MainColor] _BaseColor("Color", Color) = (1,1,1,1)
        _Cutoff("Alpha Cutoff", Range(0.0, 1.0)) = 0.5

        _Smoothness("Smoothness", Range(0.0, 1.0)) = 0.5
        _Metallic("Metallic", Range(0.0, 1.0)) = 0.0
        _MetallicGlossMap("Metallic", 2D) = "white" {}

        _BumpScale("Scale", Float) = 1.0
        [Normal] _BumpMap("Normal Map", 2D) = "bump" {}

        _DetailNormalMapScale("Detail Normal Scale", Range(0.0, 2.0)) = 0.35
        [Normal] _DetailNormalMap("Detail Normal Map", 2D) = "bump" {}
        _DetailTile("Detail Tile", Float) = 22.0

        _OcclusionStrength("Strength", Range(0.0, 1.0)) = 1.0
        _OcclusionMap("Occlusion", 2D) = "white" {}

        [HDR] _EmissionColor("Color", Color) = (0,0,0)
        _EmissionMap("Emission", 2D) = "white" {}

        [Header(AAA Character Lookdev)]
        _SSSColor("Subsurface Scatter Color", Color) = (0.95, 0.32, 0.16, 1.0)
        _SSSStrength("Subsurface Scatter Strength", Range(0.0, 1.5)) = 0.52
        _CharSmoothScale("Character Smoothness Scale", Range(0.1, 1.2)) = 0.68
        _ClothSheenStrength("Cloth Velvet Sheen", Range(0.0, 1.0)) = 0.24
        _HairRimStrength("Hair Fire Rim", Range(0.0, 1.0)) = 0.34
        _AlbedoSat("Albedo Saturation", Range(0.2, 1.5)) = 0.94
        _AlbedoValue("Albedo Value", Range(0.3, 1.5)) = 1.0

        [ToggleOff] _SpecularHighlights("Specular Highlights", Float) = 1.0
        [ToggleOff] _EnvironmentReflections("Environment Reflections", Float) = 1.0
        [ToggleUI] _ReceiveShadows("Receive Shadows", Float) = 1.0
        _Cull("Cull", Float) = 0.0

        [HideInInspector] _Surface("__surface", Float) = 0.0
        [HideInInspector] _Blend("__blend", Float) = 0.0
        [HideInInspector] _SrcBlend("__src", Float) = 1.0
        [HideInInspector] _DstBlend("__dst", Float) = 0.0
        [HideInInspector] _SrcBlendAlpha("__srcA", Float) = 1.0
        [HideInInspector] _DstBlendAlpha("__dstA", Float) = 0.0
        [HideInInspector] _ZWrite("__zw", Float) = 1.0
        [HideInInspector] _AlphaToMask("__alphaToMask", Float) = 0.0
        [HideInInspector] _MainTex("BaseMap", 2D) = "white" {}
        [HideInInspector] _Color("Base Color", Color) = (1,1,1,1)
    }

    SubShader
    {
        Tags
        {
            "RenderType" = "Opaque"
            "RenderPipeline" = "UniversalPipeline"
            "UniversalMaterialType" = "Lit"
            "IgnoreProjector" = "True"
        }
        LOD 300

        HLSLINCLUDE
        #include "Packages/com.unity.render-pipelines.universal/ShaderLibrary/Core.hlsl"

        TEXTURE2D(_BaseMap);             SAMPLER(sampler_BaseMap);
        TEXTURE2D(_BumpMap);             SAMPLER(sampler_BumpMap);
        TEXTURE2D(_DetailNormalMap);     SAMPLER(sampler_DetailNormalMap);
        TEXTURE2D(_MetallicGlossMap);    SAMPLER(sampler_MetallicGlossMap);
        TEXTURE2D(_OcclusionMap);        SAMPLER(sampler_OcclusionMap);
        TEXTURE2D(_EmissionMap);         SAMPLER(sampler_EmissionMap);

        CBUFFER_START(UnityPerMaterial)
            float4 _BaseMap_ST;
            float4 _DetailNormalMap_ST;
            half4 _BaseColor;
            half4 _EmissionColor;
            half4 _SSSColor;
            half _Cutoff;
            half _Smoothness;
            half _Metallic;
            half _BumpScale;
            half _DetailNormalMapScale;
            half _DetailTile;
            half _OcclusionStrength;
            half _SSSStrength;
            half _CharSmoothScale;
            half _ClothSheenStrength;
            half _HairRimStrength;
            half _AlbedoSat;
            half _AlbedoValue;
        CBUFFER_END
        ENDHLSL

        Pass
        {
            Name "ForwardLit"
            Tags { "LightMode" = "UniversalForward" }

            Blend[_SrcBlend][_DstBlend], [_SrcBlendAlpha][_DstBlendAlpha]
            ZWrite[_ZWrite]
            Cull[_Cull]
            AlphaToMask[_AlphaToMask]

            HLSLPROGRAM
            #pragma target 3.0
            #pragma vertex CharLitVertex
            #pragma fragment CharLitFragment

            #pragma shader_feature_local _NORMALMAP
            #pragma shader_feature_local _RECEIVE_SHADOWS_OFF
            #pragma shader_feature_local_fragment _ALPHATEST_ON
            #pragma shader_feature_local_fragment _EMISSION
            #pragma shader_feature_local_fragment _METALLICSPECGLOSSMAP
            #pragma shader_feature_local_fragment _OCCLUSIONMAP
            #pragma shader_feature_local_fragment _SPECULARHIGHLIGHTS_OFF
            #pragma shader_feature_local_fragment _ENVIRONMENTREFLECTIONS_OFF

            #pragma multi_compile _ _MAIN_LIGHT_SHADOWS _MAIN_LIGHT_SHADOWS_CASCADE _MAIN_LIGHT_SHADOWS_SCREEN
            #pragma multi_compile _ _ADDITIONAL_LIGHTS_VERTEX _ADDITIONAL_LIGHTS
            #pragma multi_compile _ EVALUATE_SH_MIXED EVALUATE_SH_VERTEX
            #pragma multi_compile_fragment _ _ADDITIONAL_LIGHT_SHADOWS
            #pragma multi_compile_fragment _ _REFLECTION_PROBE_BLENDING
            #pragma multi_compile_fragment _ _REFLECTION_PROBE_BOX_PROJECTION
            #pragma multi_compile_fragment _ _SHADOWS_SOFT _SHADOWS_SOFT_LOW _SHADOWS_SOFT_MEDIUM _SHADOWS_SOFT_HIGH
            #pragma multi_compile_fragment _ _SCREEN_SPACE_OCCLUSION
            #pragma multi_compile _ _CLUSTER_LIGHT_LOOP
            #pragma multi_compile_fog
            #pragma multi_compile_instancing

            #include "Packages/com.unity.render-pipelines.universal/ShaderLibrary/Lighting.hlsl"

            struct Attributes
            {
                float4 positionOS  : POSITION;
                float3 normalOS    : NORMAL;
                float4 tangentOS   : TANGENT;
                float2 uv          : TEXCOORD0;
                float2 staticLightmapUV : TEXCOORD1;
                UNITY_VERTEX_INPUT_INSTANCE_ID
            };

            struct Varyings
            {
                float2 uv          : TEXCOORD0;
                float3 positionWS  : TEXCOORD1;
                float3 normalWS    : TEXCOORD2;
                half4 tangentWS    : TEXCOORD3;
                half fogFactor     : TEXCOORD5;
                float4 shadowCoord : TEXCOORD6;
                DECLARE_LIGHTMAP_OR_SH(staticLightmapUV, vertexSH, 8);
                float4 positionCS  : SV_POSITION;
                UNITY_VERTEX_INPUT_INSTANCE_ID
                UNITY_VERTEX_OUTPUT_STEREO
            };

            Varyings CharLitVertex(Attributes input)
            {
                Varyings output = (Varyings)0;
                UNITY_SETUP_INSTANCE_ID(input);
                UNITY_TRANSFER_INSTANCE_ID(input, output);
                UNITY_INITIALIZE_VERTEX_OUTPUT_STEREO(output);

                VertexPositionInputs posInputs = GetVertexPositionInputs(input.positionOS.xyz);
                VertexNormalInputs normInputs = GetVertexNormalInputs(input.normalOS, input.tangentOS);

                output.uv = TRANSFORM_TEX(input.uv, _BaseMap);
                output.positionWS = posInputs.positionWS;
                output.normalWS = normInputs.normalWS;
                real sign = input.tangentOS.w * GetOddNegativeScale();
                output.tangentWS = half4(normInputs.tangentWS.xyz, sign);
                output.fogFactor = ComputeFogFactor(posInputs.positionCS.z);
                output.shadowCoord = GetShadowCoord(posInputs);

                OUTPUT_SH(output.normalWS.xyz, output.vertexSH);
                output.positionCS = posInputs.positionCS;
                return output;
            }

            half ComputeSkinWeight(half3 albedo, half metallic, half smoothRaw)
            {
                // Warm flesh tone check + non-metallic + medium dermal smoothness
                half warmDiff = saturate((albedo.r - albedo.b) * 4.5h) * saturate((albedo.g - albedo.b * 0.92h) * 5.0h);
                half luma = dot(albedo, half3(0.299h, 0.587h, 0.114h));
                half rangeMask = smoothstep(0.08h, 0.24h, luma) * (1.0h - smoothstep(0.68h, 0.92h, luma));
                half nonMetal = 1.0h - smoothstep(0.02h, 0.14h, metallic);
                // Avoid sclera / glossy eye highlights (smoothRaw > 0.78)
                half nonEye = 1.0h - smoothstep(0.68h, 0.85h, smoothRaw);
                return saturate(warmDiff * rangeMask * nonMetal * nonEye);
            }

            half4 CharLitFragment(Varyings input, bool isFrontFace : SV_IsFrontFace) : SV_Target
            {
                UNITY_SETUP_INSTANCE_ID(input);
                UNITY_SETUP_STEREO_EYE_INDEX_POST_VERTEX(input);

                half4 albedoAlpha = SAMPLE_TEXTURE2D(_BaseMap, sampler_BaseMap, input.uv) * _BaseColor;
                #if defined(_ALPHATEST_ON)
                    clip(albedoAlpha.a - _Cutoff);
                #endif

                // Subtle saturation & brightness grade for cinematic color harmony
                half luma0 = dot(albedoAlpha.rgb, half3(0.299h, 0.587h, 0.114h));
                half3 albedo = saturate(lerp(luma0.xxx, albedoAlpha.rgb, _AlbedoSat) * _AlbedoValue);

                half metallic = _Metallic;
                half smoothRaw = _Smoothness;
                #if defined(_METALLICSPECGLOSSMAP)
                    half4 ms = SAMPLE_TEXTURE2D(_MetallicGlossMap, sampler_MetallicGlossMap, input.uv);
                    metallic = ms.r * _Metallic;
                    smoothRaw = ms.a * _Smoothness;
                #endif

                half ao = 1.0h;
                #if defined(_OCCLUSIONMAP)
                    ao = LerpWhiteTo(SAMPLE_TEXTURE2D(_OcclusionMap, sampler_OcclusionMap, input.uv).g, _OcclusionStrength);
                #endif

                // Tangent-space base normal + fine skin-pore / cloth weave micro-normal
                half3 normalTS = half3(0.0h, 0.0h, 1.0h);
                #if defined(_NORMALMAP)
                    normalTS = UnpackNormalScale(SAMPLE_TEXTURE2D(_BumpMap, sampler_BumpMap, input.uv), _BumpScale);
                #endif
                half3 detailTS = UnpackNormalScale(SAMPLE_TEXTURE2D(_DetailNormalMap, sampler_DetailNormalMap, input.uv * _DetailTile), _DetailNormalMapScale);
                normalTS = normalize(half3(normalTS.xy + detailTS.xy, normalTS.z));

                float sgn = input.tangentWS.w;
                float3 geomNormalWS = normalize(input.normalWS);
                if (!isFrontFace) geomNormalWS = -geomNormalWS;
                float3 bitangent = sgn * cross(geomNormalWS, input.tangentWS.xyz);
                half3x3 tangentToWorld = half3x3(input.tangentWS.xyz, bitangent.xyz, geomNormalWS);
                float3 normalWS = NormalizeNormalPerPixel(TransformTangentToWorld(normalTS, tangentToWorld));

                half skinWeight = ComputeSkinWeight(albedo, metallic, smoothRaw);
                // Eye catchlight detection: high specular mask or bright sclera -> keep wet corneal sharpness
                half eyeWetMask = smoothstep(0.68h, 0.86h, smoothRaw) * (1.0h - smoothstep(0.05h, 0.25h, metallic));
                half clothWeight = (1.0h - skinWeight) * (1.0h - smoothstep(0.04h, 0.20h, metallic)) * (1.0h - eyeWetMask);

                // Soft highlight roll-off on skin & bright cloth so faces keep natural peach tones and linen folds stay sharp
                half clothLuma = dot(albedo, half3(0.299h, 0.587h, 0.114h));
                half brightClothCompression = 1.0h - smoothstep(0.42h, 0.90h, clothLuma) * 0.34h * clothWeight;
                albedo *= brightClothCompression;

                half scaledSmooth = lerp(smoothRaw * _CharSmoothScale, 0.96h, max(metallic * 0.85h, eyeWetMask));
                // Keep skin matte-satin (never waxy); matte wool/linen < 0.16; hair highlights restrained
                scaledSmooth = lerp(scaledSmooth, clamp(scaledSmooth, 0.08h, 0.24h), skinWeight);
                half darkLeatherMask = clothWeight * (1.0h - smoothstep(0.08h, 0.28h, clothLuma));
                scaledSmooth = lerp(scaledSmooth, lerp(min(scaledSmooth, 0.14h), clamp(scaledSmooth * 1.05h, 0.20h, 0.38h), darkLeatherMask), clothWeight);

                SurfaceData surfaceData = (SurfaceData)0;
                surfaceData.albedo = albedo;
                surfaceData.metallic = metallic;
                surfaceData.specular = half3(0, 0, 0);
                surfaceData.smoothness = saturate(scaledSmooth);
                surfaceData.normalTS = normalTS;
                surfaceData.emission = half3(0, 0, 0);
                #if defined(_EMISSION)
                    surfaceData.emission = SAMPLE_TEXTURE2D(_EmissionMap, sampler_EmissionMap, input.uv).rgb * _EmissionColor.rgb;
                #endif
                surfaceData.occlusion = ao;
                surfaceData.alpha = 1.0h;

                InputData inputData = (InputData)0;
                inputData.positionWS = input.positionWS;
                inputData.normalWS = normalWS;
                inputData.viewDirectionWS = GetWorldSpaceNormalizeViewDir(input.positionWS);
                inputData.shadowCoord = input.shadowCoord;
                inputData.fogCoord = InitializeInputDataFog(float4(input.positionWS, 1.0), input.fogFactor);
                inputData.bakedGI = SAMPLE_GI(input.staticLightmapUV, input.vertexSH, normalWS);
                inputData.normalizedScreenSpaceUV = GetNormalizedScreenSpaceUV(input.positionCS);
                inputData.shadowMask = SAMPLE_SHADOWMASK(input.staticLightmapUV);

                half4 pbrColor = UniversalFragmentPBR(inputData, surfaceData);

                // Subtle Terminator SSS (zero blowout on lit cheeks) + Corneal Catchlight + Velvet Sheen
                half3 extraScatter = half3(0, 0, 0);
                half ndotv = saturate(dot(normalWS, inputData.viewDirectionWS));
                half grazing = pow(1.0h - ndotv, 3.0h);

                #if defined(_ADDITIONAL_LIGHTS)
                uint pixelLightCount = GetAdditionalLightsCount();
                AmbientOcclusionFactor aoFactor = CreateAmbientOcclusionFactor(inputData, surfaceData);
                half4 shadowMask = half4(1, 1, 1, 1);

                LIGHT_LOOP_BEGIN(pixelLightCount)
                    Light light = GetAdditionalLight(lightIndex, inputData, shadowMask, aoFactor);
                    half atten = light.distanceAttenuation * lerp(0.55h, 1.0h, light.shadowAttenuation);
                    half ndotl = dot(normalWS, light.direction);

                    // Terminator-only dermal scatter so keylit face planes never blow out yellow-white
                    half termBand = smoothstep(-0.38h, 0.12h, ndotl) * (1.0h - smoothstep(0.08h, 0.42h, ndotl));
                    extraScatter += _SSSColor.rgb * light.color * (atten * skinWeight * _SSSStrength * termBand * 0.72h);

                    // Crisp wet corneal fire catchlight glint on eyes
                    half3 halfVec = normalize(light.direction + inputData.viewDirectionWS);
                    half specGlint = pow(saturate(dot(normalWS, halfVec)), 140.0h) * eyeWetMask * atten;
                    extraScatter += light.color * (specGlint * 1.45h);

                    // Soft cloth velvet sheen & warm hair rim
                    half rimLight = saturate(ndotl * 0.6h + 0.4h) * grazing * atten;
                    extraScatter += (albedo * 0.65h + half3(0.25h, 0.12h, 0.05h)) * light.color * (rimLight * clothWeight * (_ClothSheenStrength + _HairRimStrength * 0.35h));
                LIGHT_LOOP_END
                #endif

                pbrColor.rgb += extraScatter * ao;
                // Preserve natural skin warmth & stop neon yellow-white highlight saturation under close firelight
                half lumOut = dot(pbrColor.rgb, half3(0.299h, 0.587h, 0.114h));
                half shoulder = lumOut > 0.48h ? (0.48h + (lumOut - 0.48h) / (1.0h + (lumOut - 0.48h) * 1.45h)) / max(lumOut, 1e-4h) : 1.0h;
                pbrColor.rgb *= lerp(1.0h, shoulder, saturate(skinWeight + clothWeight * 0.65h));
                pbrColor.rgb = MixFog(pbrColor.rgb, inputData.fogCoord);
                return pbrColor;
            }
            ENDHLSL
        }

        Pass
        {
            Name "ShadowCaster"
            Tags { "LightMode" = "ShadowCaster" }

            ZWrite On
            ZTest LEqual
            ColorMask 0
            Cull[_Cull]

            HLSLPROGRAM
            #pragma target 3.0
            #pragma vertex ShadowPassVertex
            #pragma fragment ShadowPassFragment
            #pragma shader_feature_local_fragment _ALPHATEST_ON
            #pragma multi_compile_vertex _ _CASTING_PUNCTUAL_LIGHT_SHADOW
            #pragma multi_compile_instancing

            #include "Packages/com.unity.render-pipelines.universal/ShaderLibrary/Shadows.hlsl"

            float3 _LightDirection;
            float3 _LightPosition;

            struct Attributes
            {
                float4 positionOS : POSITION;
                float3 normalOS   : NORMAL;
                float2 uv         : TEXCOORD0;
                UNITY_VERTEX_INPUT_INSTANCE_ID
            };

            struct Varyings
            {
                float2 uv         : TEXCOORD0;
                float4 positionCS : SV_POSITION;
                UNITY_VERTEX_INPUT_INSTANCE_ID
            };

            Varyings ShadowPassVertex(Attributes input)
            {
                Varyings output;
                UNITY_SETUP_INSTANCE_ID(input);
                UNITY_TRANSFER_INSTANCE_ID(input, output);
                float3 positionWS = TransformObjectToWorld(input.positionOS.xyz);
                float3 normalWS = TransformObjectToWorldNormal(input.normalOS);
                #if _CASTING_PUNCTUAL_LIGHT_SHADOW
                    float3 lightDirectionWS = normalize(_LightPosition - positionWS);
                #else
                    float3 lightDirectionWS = _LightDirection;
                #endif
                float4 positionCS = TransformWorldToHClip(ApplyShadowBias(positionWS, normalWS, lightDirectionWS));
                output.positionCS = ApplyShadowClamping(positionCS);
                output.uv = TRANSFORM_TEX(input.uv, _BaseMap);
                return output;
            }

            half4 ShadowPassFragment(Varyings input) : SV_TARGET
            {
                #if defined(_ALPHATEST_ON)
                    half a = SAMPLE_TEXTURE2D(_BaseMap, sampler_BaseMap, input.uv).a * _BaseColor.a;
                    clip(a - _Cutoff);
                #endif
                return 0;
            }
            ENDHLSL
        }

        Pass
        {
            Name "DepthOnly"
            Tags { "LightMode" = "DepthOnly" }

            ZWrite On
            ColorMask R
            Cull[_Cull]

            HLSLPROGRAM
            #pragma target 3.0
            #pragma vertex DepthOnlyVertex
            #pragma fragment DepthOnlyFragment
            #pragma shader_feature_local_fragment _ALPHATEST_ON
            #pragma multi_compile_instancing

            struct Attributes
            {
                float4 positionOS : POSITION;
                float2 uv         : TEXCOORD0;
                UNITY_VERTEX_INPUT_INSTANCE_ID
            };

            struct Varyings
            {
                float2 uv         : TEXCOORD0;
                float4 positionCS : SV_POSITION;
                UNITY_VERTEX_INPUT_INSTANCE_ID
                UNITY_VERTEX_OUTPUT_STEREO
            };

            Varyings DepthOnlyVertex(Attributes input)
            {
                Varyings output = (Varyings)0;
                UNITY_SETUP_INSTANCE_ID(input);
                UNITY_TRANSFER_INSTANCE_ID(input, output);
                UNITY_INITIALIZE_VERTEX_OUTPUT_STEREO(output);
                output.uv = TRANSFORM_TEX(input.uv, _BaseMap);
                output.positionCS = TransformObjectToHClip(input.positionOS.xyz);
                return output;
            }

            half DepthOnlyFragment(Varyings input) : SV_TARGET
            {
                #if defined(_ALPHATEST_ON)
                    half a = SAMPLE_TEXTURE2D(_BaseMap, sampler_BaseMap, input.uv).a * _BaseColor.a;
                    clip(a - _Cutoff);
                #endif
                return input.positionCS.z;
            }
            ENDHLSL
        }

        Pass
        {
            Name "DepthNormals"
            Tags { "LightMode" = "DepthNormals" }

            ZWrite On
            Cull[_Cull]

            HLSLPROGRAM
            #pragma target 3.0
            #pragma vertex DepthNormalsVertex
            #pragma fragment DepthNormalsFragment
            #pragma shader_feature_local_fragment _ALPHATEST_ON
            #pragma multi_compile_fragment _ _GBUFFER_NORMALS_OCT
            #pragma multi_compile_instancing

            #include "Packages/com.unity.render-pipelines.universal/ShaderLibrary/RealtimeLights.hlsl"

            struct Attributes
            {
                float4 positionOS : POSITION;
                float4 tangentOS  : TANGENT;
                float3 normalOS   : NORMAL;
                float2 uv         : TEXCOORD0;
                UNITY_VERTEX_INPUT_INSTANCE_ID
            };

            struct Varyings
            {
                float2 uv         : TEXCOORD0;
                float3 normalWS   : TEXCOORD1;
                float4 positionCS : SV_POSITION;
                UNITY_VERTEX_INPUT_INSTANCE_ID
                UNITY_VERTEX_OUTPUT_STEREO
            };

            Varyings DepthNormalsVertex(Attributes input)
            {
                Varyings output = (Varyings)0;
                UNITY_SETUP_INSTANCE_ID(input);
                UNITY_TRANSFER_INSTANCE_ID(input, output);
                UNITY_INITIALIZE_VERTEX_OUTPUT_STEREO(output);
                output.uv = TRANSFORM_TEX(input.uv, _BaseMap);
                output.positionCS = TransformObjectToHClip(input.positionOS.xyz);
                VertexNormalInputs normalInput = GetVertexNormalInputs(input.normalOS, input.tangentOS);
                output.normalWS = NormalizeNormalPerVertex(normalInput.normalWS);
                return output;
            }

            void DepthNormalsFragment(Varyings input, out half4 outNormalWS : SV_Target0)
            {
                #if defined(_ALPHATEST_ON)
                    half a = SAMPLE_TEXTURE2D(_BaseMap, sampler_BaseMap, input.uv).a * _BaseColor.a;
                    clip(a - _Cutoff);
                #endif
                #if defined(_GBUFFER_NORMALS_OCT)
                    float3 normalWS = normalize(input.normalWS);
                    float2 octNormalWS = PackNormalOctQuadEncode(normalWS);
                    half3 packedNormalWS = PackFloat2To888(saturate(octNormalWS * 0.5 + 0.5));
                    outNormalWS = half4(packedNormalWS, 0.0);
                #else
                    float3 normalWS = NormalizeNormalPerPixel(input.normalWS);
                    outNormalWS = half4(normalWS, 0.0);
                #endif
            }
            ENDHLSL
        }
    }

    FallBack "Universal Render Pipeline/Lit"
}
