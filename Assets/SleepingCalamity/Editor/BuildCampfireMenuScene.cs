using System;
using System.Collections.Generic;
using System.IO;
using UnityEditor;
using UnityEditor.Animations;
using UnityEditor.SceneManagement;
using UnityEngine;
using UnityEngine.Rendering;
using UnityEngine.Rendering.Universal;
using UnityEngine.SceneManagement;
using SleepingCalamity.MainMenu;

namespace SleepingCalamity.Editor
{
    public static class BuildCampfireMenuScene
    {
        private const string RootAssetDir = "Assets/SleepingCalamity";
        private const string ModelsDir = RootAssetDir + "/Models";
        private const string TexturesDir = RootAssetDir + "/Textures";
        private const string VfxTexDir = TexturesDir + "/VFX";
        private const string MaterialsDir = RootAssetDir + "/Materials";
        private const string AnimDir = RootAssetDir + "/Animations";
        private const string ScenePath = RootAssetDir + "/Scenes/MainMenuCampfire.unity";
        private const string VolumePath = RootAssetDir + "/MainMenuVolumeProfile.asset";

        [MenuItem("Sleeping Calamity/Build Main Menu Campfire Scene")]
        public static void Build()
        {
            EnsureFolders();
            ConfigureUrpPipelineAsset();
            CreateVfxTextures();
            ConfigureAndReimportAllModels();

            var scene = EditorSceneManager.NewScene(NewSceneSetup.EmptyScene, NewSceneMode.Single);
            BuildNightEnvironmentAndSkybox();

            // 1. Environment
            var envRoot = new GameObject("Environment");
            var ground = InstantiateModel(ModelsDir + "/Environment/CampgroundGround.fbx", "CampgroundGround", envRoot.transform);
            var pit = InstantiateModel(ModelsDir + "/Environment/CampfirePit.fbx", "CampfirePit", envRoot.transform);
            var logs = InstantiateModel(ModelsDir + "/Environment/SittingLogs.fbx", "SittingLogs", envRoot.transform);
            var fgProps = InstantiateModel(ModelsDir + "/Environment/ForegroundProps.fbx", "ForegroundProps", envRoot.transform);
            GameObject forestBg = null;
            string forestFbx = ModelsDir + "/Environment/ForestBackdrop.fbx";
            if (AssetDatabase.LoadAssetAtPath<GameObject>(forestFbx) != null)
            {
                forestBg = InstantiateModel(forestFbx, "ForestBackdrop", envRoot.transform);
            }

            UpgradeAllMaterialsInHierarchy(envRoot);
            ApplyEnvironmentPbrTextures(ground, pit, logs, fgProps, forestBg);
            ApplyEmberGlowToFirePit(pit);

            // Measure exact imported log centers in Unity world space!
            // Note: Log_1..Log_4 sit along an arc around the fire at (0,0,0).
            var logPositions = GetLogCenters(logs);
            Vector3 fireCenter = GetFireCenter(pit);
            Debug.Log($"[BuildCampfire] FireCenter={fireCenter}, Logs detected={logPositions.Count}");

            // Determine which side of the fire the logs are on (average vector from fire to logs)
            Vector3 avgLogDir = Vector3.zero;
            foreach (var lp in logPositions.Values) avgLogDir += (lp - fireCenter);
            avgLogDir.y = 0f;
            if (avgLogDir.sqrMagnitude < 0.001f) avgLogDir = Vector3.back;
            avgLogDir.Normalize();

            // 2. Characters (seated on Log_1..Log_4 facing the fire!)
            var partyRoot = new GameObject("PartyCharacters");
            var charRoots = new Dictionary<int, GameObject>();

            for (int i = 1; i <= 4; i++)
            {
                string fbxPath = $"{ModelsDir}/Characters/Char{i}.fbx";
                var charObj = InstantiateModel(fbxPath, $"Character_{i}", partyRoot.transform);
                UpgradeAllMaterialsInHierarchy(charObj);

                Vector3 logCenter = logPositions.ContainsKey($"Log_{i}")
                    ? logPositions[$"Log_{i}"]
                    : new Vector3((i - 2.5f) * 0.9f, 0.19f, avgLogDir.z * 1.15f);

                // Seat character slightly in front of log center (toward fire), feet on ground y=0
                Vector3 toFire = (fireCenter - logCenter);
                toFire.y = 0f;
                toFire.Normalize();

                // Nudge slightly inward toward fire so calves clear log front cleanly
                charObj.transform.position = new Vector3(logCenter.x, 0f, logCenter.z) + toFire * 0.06f;

                // Orient character so their facial forward vector looks toward the fire!
                OrientCharacterToward(charObj, fireCenter);

                // Setup Animator with looping SeatedIdle clip
                SetupCharacterAnimator(charObj, fbxPath, i);

                // Initialize blink blendshapes to 0 (open) so Edit Mode matches runtime start state
                SetBlinkOnChar(charObj, 0f);

                // Attach Blink & Lifelike Idle Motion controllers (calm head motion on Char 2 so cheek-resting hand never clips)
                var blink = charObj.AddComponent<CharacterBlinkController>();
                var idle = charObj.AddComponent<CharacterIdleMotion>();
                SetSerializedPhase(idle, (i - 1) * 2.7f, i == 2 ? 0.22f : 1.0f);

                charRoots[i] = charObj;
            }

            // 3. Weapons mounted cleanly on characters' back/side/waist or ground!
            var weaponsRoot = new GameObject("Weapons");
            MountWeapons(charRoots, logPositions, fireCenter, weaponsRoot.transform);

            // 4. Lighting & Roaring Campfire VFX
            var lightingRoot = new GameObject("LightingAndVFX");
            BuildCampfireLightingAndVfx(fireCenter, lightingRoot.transform);

            // 5. Main Menu Camera + Post-Processing Volume + Minimal Menu UI
            var camObj = BuildMainMenuCamera(fireCenter, avgLogDir);
            BuildPostProcessingVolume();

            // Also place a secondary Back Inspection Camera (disabled) for easy inspection in Unity
            var backCamObj = new GameObject("BackInspectionCamera");
            var backCam = backCamObj.AddComponent<Camera>();
            backCam.enabled = false;
            backCam.fieldOfView = 42f;
            backCam.nearClipPlane = 0.05f;
            backCam.farClipPlane = 60f;
            backCam.backgroundColor = new Color(0.012f, 0.016f, 0.026f, 1f);
            backCam.clearFlags = CameraClearFlags.SolidColor;
            backCamObj.AddComponent<UniversalAdditionalCameraData>().renderPostProcessing = true;
            backCamObj.transform.position = fireCenter + avgLogDir * 3.85f + Vector3.up * 1.15f;
            backCamObj.transform.LookAt(fireCenter + avgLogDir * 0.7f + Vector3.up * 0.72f);

            EditorSceneManager.SaveScene(scene, ScenePath);
            EditorBuildSettings.scenes = new[] { new EditorBuildSettingsScene(ScenePath, true) };
            AssetDatabase.SaveAssets();
            AssetDatabase.Refresh();

            // Render verification screenshots directly from Unity URP!
            CaptureUnityVerificationViews(camObj.GetComponent<Camera>(), backCam, charRoots, fireCenter, avgLogDir);

            Debug.Log("[BuildCampfire] Sleeping Calamity Main Menu scene built successfully at " + ScenePath);
        }

        private static void EnsureFolders()
        {
            string[] dirs =
            {
                RootAssetDir,
                ModelsDir, ModelsDir + "/Characters", ModelsDir + "/Weapons", ModelsDir + "/Environment",
                TexturesDir, VfxTexDir, MaterialsDir, AnimDir,
                RootAssetDir + "/Scenes"
            };
            foreach (var d in dirs)
            {
                if (!AssetDatabase.IsValidFolder(d))
                {
                    string parent = Path.GetDirectoryName(d).Replace('\\', '/');
                    string leaf = Path.GetFileName(d);
                    AssetDatabase.CreateFolder(parent, leaf);
                }
            }
        }

        private static void ConfigureUrpPipelineAsset()
        {
            var urpAsset = AssetDatabase.LoadAssetAtPath<UniversalRenderPipelineAsset>("Assets/Settings/PC_RPAsset.asset");
            if (urpAsset != null)
            {
                GraphicsSettings.defaultRenderPipeline = urpAsset;
                QualitySettings.renderPipeline = urpAsset;
                urpAsset.supportsHDR = true;
                urpAsset.shadowDistance = 30f;
                urpAsset.shadowDepthBias = 1.5f;
                urpAsset.shadowNormalBias = 1.5f;
                urpAsset.additionalLightsShadowmapResolution = 4096;
                urpAsset.msaaSampleCount = 4;
                EditorUtility.SetDirty(urpAsset);
            }
        }

        private static void ConfigureAndReimportAllModels()
        {
            string[] guids = AssetDatabase.FindAssets("t:Model", new[] { ModelsDir });
            foreach (string guid in guids)
            {
                string path = AssetDatabase.GUIDToAssetPath(guid);
                var importer = AssetImporter.GetAtPath(path) as ModelImporter;
                if (importer == null) continue;

                bool isChar = path.Contains("/Characters/");
                importer.globalScale = 1f;
                importer.useFileScale = true;
                importer.importBlendShapes = true;
                importer.importNormals = ModelImporterNormals.Import;
                importer.materialImportMode = ModelImporterMaterialImportMode.ImportViaMaterialDescription;
                importer.materialLocation = ModelImporterMaterialLocation.InPrefab;

                if (isChar)
                {
                    importer.animationType = ModelImporterAnimationType.Generic;
                    importer.importAnimation = true;
                    importer.avatarSetup = ModelImporterAvatarSetup.CreateFromThisModel;
                }
                else
                {
                    importer.animationType = ModelImporterAnimationType.None;
                    importer.importAnimation = false;
                }

                // Extract embedded textures next to model, ensure proper file extensions, and reimport as Texture2D/NormalMap
                string texSubDir = TexturesDir + "/" + Path.GetFileNameWithoutExtension(path);
                if (!AssetDatabase.IsValidFolder(texSubDir))
                {
                    AssetDatabase.CreateFolder(TexturesDir, Path.GetFileNameWithoutExtension(path));
                }
                importer.ExtractTextures(texSubDir);
                FixExtractedTextureExtensions(texSubDir);
                importer.SaveAndReimport();

                if (isChar && importer.defaultClipAnimations != null && importer.defaultClipAnimations.Length > 0)
                {
                    var clips = importer.defaultClipAnimations;
                    for (int i = 0; i < clips.Length; i++)
                    {
                        clips[i].loopTime = true;
                        clips[i].lockRootRotation = true;
                        clips[i].lockRootPositionXZ = true;
                        clips[i].lockRootHeightY = true;
                    }
                    importer.clipAnimations = clips;
                    importer.SaveAndReimport();
                }
            }
            AssetDatabase.Refresh();
            ConfigureExtractedTextureImporters();
        }

        private static void FixExtractedTextureExtensions(string assetFolder)
        {
            string diskFolder = Path.GetFullPath(Path.Combine(Application.dataPath, "..", assetFolder));
            if (!Directory.Exists(diskFolder)) return;

            bool renamedAny = false;
            foreach (string file in Directory.GetFiles(diskFolder))
            {
                if (file.EndsWith(".meta", StringComparison.OrdinalIgnoreCase)) continue;
                string ext = Path.GetExtension(file);
                if (!string.IsNullOrEmpty(ext)) continue;

                byte[] hdr = new byte[12];
                using (var fs = File.OpenRead(file))
                {
                    int read = fs.Read(hdr, 0, hdr.Length);
                    if (read < 4) continue;
                }

                string newExt = null;
                if (hdr[0] == 0x89 && hdr[1] == 0x50 && hdr[2] == 0x4E && hdr[3] == 0x47) newExt = ".png";
                else if (hdr[0] == 0xFF && hdr[1] == 0xD8 && hdr[2] == 0xFF) newExt = ".jpg";
                else if (hdr[0] == 0x52 && hdr[1] == 0x49 && hdr[2] == 0x46 && hdr[3] == 0x46) newExt = ".webp";

                if (newExt != null)
                {
                    string target = file + newExt;
                    if (File.Exists(target)) File.Delete(target);
                    File.Move(file, target);
                    string meta = file + ".meta";
                    if (File.Exists(meta)) File.Delete(meta);
                    renamedAny = true;
                }
            }
            if (renamedAny) AssetDatabase.Refresh();
        }

        private static void ConfigureExtractedTextureImporters()
        {
            string[] texGuids = AssetDatabase.FindAssets("t:Texture2D", new[] { TexturesDir });
            foreach (string guid in texGuids)
            {
                string tPath = AssetDatabase.GUIDToAssetPath(guid);
                var ti = AssetImporter.GetAtPath(tPath) as TextureImporter;
                if (ti == null) continue;
                string fn = Path.GetFileName(tPath);
                bool isNormal = fn.StartsWith("Normal", StringComparison.OrdinalIgnoreCase) || fn.Contains("_Normal");
                bool isLinearMask = fn.StartsWith("MetallicSmoothness", StringComparison.OrdinalIgnoreCase)
                                 || fn.StartsWith("Occlusion", StringComparison.OrdinalIgnoreCase)
                                 || fn.Contains("_MetallicSmoothness")
                                 || fn.Contains("_Occlusion");
                bool changed = false;
                if (isNormal && ti.textureType != TextureImporterType.NormalMap)
                {
                    ti.textureType = TextureImporterType.NormalMap;
                    changed = true;
                }
                if (isLinearMask && ti.sRGBTexture)
                {
                    ti.sRGBTexture = false;
                    changed = true;
                }
                if (ti.maxTextureSize < 4096)
                {
                    ti.maxTextureSize = 4096;
                    changed = true;
                }
                if (changed) ti.SaveAndReimport();
            }
        }

        private static GameObject InstantiateModel(string assetPath, string name, Transform parent)
        {
            var prefab = AssetDatabase.LoadAssetAtPath<GameObject>(assetPath);
            if (prefab == null)
            {
                Debug.LogError("Missing model asset: " + assetPath);
                return new GameObject(name);
            }
            var go = (GameObject)PrefabUtility.InstantiatePrefab(prefab);
            go.name = name;
            go.transform.SetParent(parent, false);
            return go;
        }

        private static void UpgradeAllMaterialsInHierarchy(GameObject root)
        {
            Shader urpLit = Shader.Find("Universal Render Pipeline/Lit");
            Shader charLit = Shader.Find("SleepingCalamity/CharacterLit");
            if (urpLit == null) return;

            bool isCharacter = root.name.StartsWith("Character_", StringComparison.OrdinalIgnoreCase);
            bool isBowOrQuiver = root.name.Contains("Bow") || root.name.Contains("Quiver") || root.name.Contains("LanternStaff");
            Shader targetShader = (isCharacter && charLit != null) ? charLit : urpLit;
            var microDetailNorm = AssetDatabase.LoadAssetAtPath<Texture2D>(TexturesDir + "/Characters/MicroDetail_NormalGL.png");

            // Map root name to extracted texture folder (Character_1 -> Char1, Weapon_Battleaxe -> Weapon_Battleaxe)
            string texFolderName = root.name.StartsWith("Character_")
                ? "Char" + root.name.Substring("Character_".Length)
                : root.name;
            string texSearchDir = TexturesDir + "/" + texFolderName;

            foreach (var r in root.GetComponentsInChildren<Renderer>(true))
            {
                var mats = r.sharedMaterials;
                bool changed = false;
                for (int i = 0; i < mats.Length; i++)
                {
                    var m = mats[i];
                    if (m == null) continue;
                    string matPath = AssetDatabase.GetAssetPath(m);
                    if (matPath.EndsWith(".fbx", StringComparison.OrdinalIgnoreCase) || matPath.StartsWith(MaterialsDir, StringComparison.OrdinalIgnoreCase))
                    {
                        string rawName = m.name;
                        string safeName = rawName.StartsWith(root.name + "_") ? SanitizeName(rawName) : SanitizeName(root.name + "_" + rawName);
                        string targetPath = $"{MaterialsDir}/{safeName}.mat";
                        var matAsset = AssetDatabase.LoadAssetAtPath<Material>(targetPath);
                        if (matAsset == null)
                        {
                            matAsset = new Material(targetShader) { name = safeName };
                            CopyMaterialProperties(m, matAsset, targetShader);
                            AssetDatabase.CreateAsset(matAsset, targetPath);
                        }
                        else
                        {
                            CopyMaterialProperties(m, matAsset, targetShader);
                        }

                        BindExtractedTexturesByUuid(matAsset, rawName, texSearchDir);

                        if (isCharacter)
                        {
                            // Double-sided rendering prevents thin cloak/hem holes
                            matAsset.SetFloat("_Cull", 0f);
                            matAsset.SetInt("_Cull", 0);
                            if (matAsset.HasProperty("_SSSStrength"))
                            {
                                matAsset.SetColor("_SSSColor", new Color(0.88f, 0.30f, 0.16f, 1f));
                                matAsset.SetFloat("_SSSStrength", 0.18f);
                                matAsset.SetFloat("_CharSmoothScale", 0.46f);
                                matAsset.SetFloat("_ClothSheenStrength", 0.14f);
                                matAsset.SetFloat("_HairRimStrength", root.name == "Character_2" ? 0.16f : 0.14f);
                                matAsset.SetFloat("_AlbedoSat", root.name == "Character_2" ? 0.80f : 0.90f);
                                matAsset.SetFloat("_AlbedoValue", root.name == "Character_3" ? 0.74f : (root.name == "Character_2" ? 0.80f : 0.86f));
                            }
                            if (microDetailNorm != null && matAsset.HasProperty("_DetailNormalMap"))
                            {
                                matAsset.SetTexture("_DetailNormalMap", microDetailNorm);
                                matAsset.SetFloat("_DetailNormalMapScale", 0.22f);
                                matAsset.SetFloat("_DetailTile", 24f);
                            }
                        }
                        else if (root.name.Contains("LanternStaff"))
                        {
                            Color bc = matAsset.GetColor("_BaseColor");
                            matAsset.SetColor("_BaseColor", new Color(bc.r * 0.65f, bc.g * 0.65f, bc.b * 0.68f, 1f));
                            matAsset.SetFloat("_Smoothness", Mathf.Min(0.42f, matAsset.GetFloat("_Smoothness")));
                        }
                        else if (root.name.Contains("Buckler"))
                        {
                            Color bc = matAsset.GetColor("_BaseColor");
                            matAsset.SetColor("_BaseColor", new Color(bc.r * 0.76f, bc.g * 0.74f, bc.b * 0.72f, 1f));
                            matAsset.SetFloat("_Smoothness", Mathf.Min(0.48f, matAsset.GetFloat("_Smoothness")));
                        }
                        else if (isBowOrQuiver)
                        {
                            Color bc = matAsset.GetColor("_BaseColor");
                            matAsset.SetColor("_BaseColor", new Color(bc.r * 0.86f, bc.g * 0.84f, bc.b * 0.82f, 1f));
                            matAsset.SetFloat("_Smoothness", Mathf.Min(0.42f, matAsset.GetFloat("_Smoothness")));
                        }

                        if (rawName.Contains("NeckSeal"))
                        {
                            matAsset.SetColor("_BaseColor", new Color(0.55f, 0.50f, 0.48f, 1f));
                            if (matAsset.HasProperty("_SSSStrength")) matAsset.SetFloat("_SSSStrength", 0.05f);
                        }
                        if (rawName.Contains("EyelidSkin"))
                        {
                            // Match socket ambient depth smoothly so closed lid never reads lighter than eye rim
                            if (matAsset.HasProperty("_AlbedoValue"))
                                matAsset.SetFloat("_AlbedoValue", root.name == "Character_2" ? 0.68f : 0.76f);
                        }
                        if (rawName.Contains("EyelashCrease"))
                        {
                            matAsset.SetFloat("_Cull", 0f);
                            matAsset.SetInt("_Cull", 0);
                            matAsset.SetFloat("_Smoothness", 0.06f);
                            matAsset.SetFloat("_SpecularHighlights", 0f);
                            matAsset.SetFloat("_EnvironmentReflections", 0f);
                            matAsset.EnableKeyword("_SPECULARHIGHLIGHTS_OFF");
                        }
                        EditorUtility.SetDirty(matAsset);
                        mats[i] = matAsset;
                        changed = true;
                    }
                    else if (m.shader != targetShader)
                    {
                        m.shader = targetShader;
                        EditorUtility.SetDirty(m);
                    }
                }
                if (changed) r.sharedMaterials = mats;
            }
        }

        private static void BindExtractedTexturesByUuid(Material dst, string matName, string texSearchDir)
        {
            if (!AssetDatabase.IsValidFolder(texSearchDir)) return;
            // Tripo materials are named tripo_material_<uuid>; textures are Color_<uuid> and NormalGL_<uuid>
            string uuid = null;
            int idx = matName.IndexOf("tripo_material_", StringComparison.OrdinalIgnoreCase);
            if (idx >= 0) uuid = matName.Substring(idx + "tripo_material_".Length);
            if (string.IsNullOrEmpty(uuid)) return; // Do not overwrite custom materials (e.g., EyelidSkin) with Tripo textures!

            string[] guids = AssetDatabase.FindAssets("t:Texture2D", new[] { texSearchDir });
            Texture2D colorTex = null;
            Texture2D normalTex = null;
            Texture2D metallicSmoothTex = null;
            Texture2D occlusionTex = null;
            foreach (string g in guids)
            {
                string p = AssetDatabase.GUIDToAssetPath(g);
                string fn = Path.GetFileNameWithoutExtension(p);
                if (!string.IsNullOrEmpty(uuid) && !fn.Contains(uuid)) continue;
                var tex = AssetDatabase.LoadAssetAtPath<Texture2D>(p);
                if (tex == null) continue;
                if (fn.StartsWith("Color", StringComparison.OrdinalIgnoreCase)) colorTex = tex;
                else if (fn.StartsWith("Normal", StringComparison.OrdinalIgnoreCase)) normalTex = tex;
                else if (fn.StartsWith("MetallicSmoothness", StringComparison.OrdinalIgnoreCase)) metallicSmoothTex = tex;
                else if (fn.StartsWith("Occlusion", StringComparison.OrdinalIgnoreCase)) occlusionTex = tex;
            }

            if (colorTex != null)
            {
                dst.SetTexture("_BaseMap", colorTex);
                dst.SetColor("_BaseColor", Color.white);
            }
            if (normalTex != null)
            {
                dst.SetTexture("_BumpMap", normalTex);
                dst.SetFloat("_BumpScale", 1.0f);
                dst.EnableKeyword("_NORMALMAP");
            }
            if (metallicSmoothTex != null)
            {
                bool isCharacter = texSearchDir.Contains("/Char");
                dst.SetTexture("_MetallicGlossMap", metallicSmoothTex);
                dst.SetFloat("_Metallic", 1.0f);
                // Keep natural satin skin/cloth smoothness on characters while preserving full crisp metal glints on weapons
                dst.SetFloat("_Smoothness", isCharacter ? 0.72f : 1.0f);
                dst.SetFloat("_SmoothnessTextureChannel", 0f);
                dst.EnableKeyword("_METALLICSPECGLOSSMAP");
            }
            if (occlusionTex != null)
            {
                dst.SetTexture("_OcclusionMap", occlusionTex);
                dst.SetFloat("_OcclusionStrength", 0.85f);
            }
        }

        private static void ApplyEnvironmentPbrTextures(GameObject ground, GameObject pit, GameObject logs, GameObject fgProps, GameObject forestBg)
        {
            // 1. Ground PBR (tiling 4.5x4.5 across 18m campground)
            var gColor = AssetDatabase.LoadAssetAtPath<Texture2D>(TexturesDir + "/CampgroundGround/Ground_Color.png");
            var gNorm = AssetDatabase.LoadAssetAtPath<Texture2D>(TexturesDir + "/CampgroundGround/Ground_NormalGL.png");
            var gMs = AssetDatabase.LoadAssetAtPath<Texture2D>(TexturesDir + "/CampgroundGround/Ground_MetallicSmoothness.png");
            var gOcc = AssetDatabase.LoadAssetAtPath<Texture2D>(TexturesDir + "/CampgroundGround/Ground_Occlusion.png");
            foreach (var r in ground.GetComponentsInChildren<Renderer>(true))
            {
                foreach (var m in r.sharedMaterials)
                {
                    if (m == null) continue;
                    m.SetColor("_BaseColor", new Color(0.88f, 0.86f, 0.84f, 1f));
                    if (gColor != null) { m.SetTexture("_BaseMap", gColor); m.SetTextureScale("_BaseMap", new Vector2(4.5f, 4.5f)); }
                    if (gNorm != null) { m.SetTexture("_BumpMap", gNorm); m.SetTextureScale("_BumpMap", new Vector2(4.5f, 4.5f)); m.SetFloat("_BumpScale", 1.25f); m.EnableKeyword("_NORMALMAP"); }
                    if (gMs != null) { m.SetTexture("_MetallicGlossMap", gMs); m.SetTextureScale("_MetallicGlossMap", new Vector2(4.5f, 4.5f)); m.SetFloat("_Metallic", 1f); m.SetFloat("_Smoothness", 1f); m.EnableKeyword("_METALLICSPECGLOSSMAP"); }
                    if (gOcc != null) { m.SetTexture("_OcclusionMap", gOcc); m.SetTextureScale("_OcclusionMap", new Vector2(4.5f, 4.5f)); m.SetFloat("_OcclusionStrength", 0.85f); }
                    EditorUtility.SetDirty(m);
                }
            }

            // 2. Sitting Logs Bark & Fur Pelts
            var bColor = AssetDatabase.LoadAssetAtPath<Texture2D>(TexturesDir + "/SittingLogs/Bark_Color.png");
            var bNorm = AssetDatabase.LoadAssetAtPath<Texture2D>(TexturesDir + "/SittingLogs/Bark_NormalGL.png");
            var bMs = AssetDatabase.LoadAssetAtPath<Texture2D>(TexturesDir + "/SittingLogs/Bark_MetallicSmoothness.png");
            var bOcc = AssetDatabase.LoadAssetAtPath<Texture2D>(TexturesDir + "/SittingLogs/Bark_Occlusion.png");
            var pColor = AssetDatabase.LoadAssetAtPath<Texture2D>(TexturesDir + "/SittingLogs/Pelt_Color.png");
            var pNorm = AssetDatabase.LoadAssetAtPath<Texture2D>(TexturesDir + "/SittingLogs/Pelt_NormalGL.png");
            foreach (var r in logs.GetComponentsInChildren<Renderer>(true))
            {
                foreach (var m in r.sharedMaterials)
                {
                    if (m == null) continue;
                    if (m.name.Contains("Pelt"))
                    {
                        m.SetColor("_BaseColor", new Color(0.95f, 0.90f, 0.85f, 1f));
                        if (pColor != null) m.SetTexture("_BaseMap", pColor);
                        if (pNorm != null) { m.SetTexture("_BumpMap", pNorm); m.SetFloat("_BumpScale", 1.1f); m.EnableKeyword("_NORMALMAP"); }
                        m.SetFloat("_Smoothness", 0.14f);
                    }
                    else
                    {
                        m.SetColor("_BaseColor", Color.white);
                        if (bColor != null) m.SetTexture("_BaseMap", bColor);
                        if (bNorm != null) { m.SetTexture("_BumpMap", bNorm); m.SetFloat("_BumpScale", 1.35f); m.EnableKeyword("_NORMALMAP"); }
                        if (bMs != null) { m.SetTexture("_MetallicGlossMap", bMs); m.SetFloat("_Metallic", 1f); m.SetFloat("_Smoothness", 1f); m.EnableKeyword("_METALLICSPECGLOSSMAP"); }
                        if (bOcc != null) { m.SetTexture("_OcclusionMap", bOcc); m.SetFloat("_OcclusionStrength", 0.9f); }
                    }
                    EditorUtility.SetDirty(m);
                }
            }

            // 3. Re-bind CampfirePit, ForegroundProps & ForestBackdrop extracted Tripo PBR textures
            foreach (var (obj, dirName) in new[] { (pit, "CampfirePit"), (fgProps, "ForegroundProps"), (forestBg, "ForestBackdrop") })
            {
                if (obj == null) continue;
                foreach (var r in obj.GetComponentsInChildren<Renderer>(true))
                {
                    foreach (var m in r.sharedMaterials)
                    {
                        if (m == null) continue;
                        BindExtractedTexturesByUuid(m, m.name, TexturesDir + "/" + dirName);
                        EditorUtility.SetDirty(m);
                    }
                }
            }
        }

        private static void CopyMaterialProperties(Material src, Material dst, Shader urpLit)
        {
            dst.shader = urpLit;
            if (src.HasProperty("_BaseColor")) dst.SetColor("_BaseColor", src.GetColor("_BaseColor"));
            else if (src.HasProperty("_Color")) dst.SetColor("_BaseColor", src.GetColor("_Color"));

            Texture baseMap = src.HasProperty("_BaseMap") ? src.GetTexture("_BaseMap")
                             : (src.HasProperty("_MainTex") ? src.GetTexture("_MainTex") : null);
            dst.SetTexture("_BaseMap", baseMap);

            Texture bumpMap = src.HasProperty("_BumpMap") ? src.GetTexture("_BumpMap") : null;
            dst.SetTexture("_BumpMap", bumpMap);
            if (bumpMap != null)
            {
                dst.EnableKeyword("_NORMALMAP");
            }
            else
            {
                dst.DisableKeyword("_NORMALMAP");
            }

            if (src.HasProperty("_Metallic")) dst.SetFloat("_Metallic", src.GetFloat("_Metallic"));
            if (src.HasProperty("_Smoothness")) dst.SetFloat("_Smoothness", Mathf.Min(0.45f, src.GetFloat("_Smoothness")));
            else dst.SetFloat("_Smoothness", 0.30f); // natural matte-satin skin/leather/cloth
        }

        private static void BuildNightEnvironmentAndSkybox()
        {
            // Custom HDR Night-Forest Reflection Cubemap (dark nocturnal contrast; fire chiaroscuro dominates)
            int sz = 64;
            var cube = new Cubemap(sz, TextureFormat.RGBAHalf, true);
            Color zenith = new Color(0.014f, 0.022f, 0.042f);
            Color horizon = new Color(0.032f, 0.044f, 0.072f);
            Color groundBounce = new Color(0.085f, 0.038f, 0.015f);
            Color moonSpot = new Color(0.42f, 0.56f, 0.88f);
            Vector3 moonDir = new Vector3(0.25f, 0.45f, 0.85f).normalized;

            for (int f = 0; f < 6; f++)
            {
                var face = (CubemapFace)f;
                var cols = new Color[sz * sz];
                for (int y = 0; y < sz; y++)
                {
                    float v = (y + 0.5f) / sz * 2f - 1f;
                    for (int x = 0; x < sz; x++)
                    {
                        float u = (x + 0.5f) / sz * 2f - 1f;
                        Vector3 d = CubemapDir(face, u, v);
                        Color c = d.y >= 0f
                            ? Color.Lerp(horizon, zenith, Mathf.Pow(d.y, 0.65f))
                            : Color.Lerp(horizon, groundBounce, Mathf.Pow(-d.y, 0.5f));
                        float mDot = Mathf.Clamp01(Vector3.Dot(d, moonDir));
                        c += moonSpot * Mathf.Pow(mDot, 28f);
                        cols[y * sz + x] = c;
                    }
                }
                cube.SetPixels(cols, face);
            }
            cube.Apply(true, false);
            AssetDatabase.CreateAsset(cube, MaterialsDir + "/NightForestReflection.cubemap");

            RenderSettings.skybox = null;
            RenderSettings.defaultReflectionMode = DefaultReflectionMode.Custom;
            RenderSettings.customReflectionTexture = cube;
            RenderSettings.reflectionIntensity = 0.80f;
            RenderSettings.ambientMode = AmbientMode.Trilight;
            RenderSettings.ambientSkyColor = new Color(0.095f, 0.125f, 0.210f);
            RenderSettings.ambientEquatorColor = new Color(0.085f, 0.080f, 0.105f);
            RenderSettings.ambientGroundColor = new Color(0.088f, 0.046f, 0.024f);
            RenderSettings.fog = true;
            RenderSettings.fogMode = FogMode.ExponentialSquared;
            RenderSettings.fogColor = new Color(0.018f, 0.024f, 0.040f);
            RenderSettings.fogDensity = 0.018f;
        }

        private static Vector3 CubemapDir(CubemapFace face, float u, float v)
        {
            return face switch
            {
                CubemapFace.PositiveX => new Vector3(1f, -v, -u).normalized,
                CubemapFace.NegativeX => new Vector3(-1f, -v, u).normalized,
                CubemapFace.PositiveY => new Vector3(u, 1f, v).normalized,
                CubemapFace.NegativeY => new Vector3(u, -1f, -v).normalized,
                CubemapFace.PositiveZ => new Vector3(u, -v, 1f).normalized,
                _ => new Vector3(-u, -v, -1f).normalized,
            };
        }

        private static void ApplyEmberGlowToFirePit(GameObject pit)
        {
            var rockDetailNorm = AssetDatabase.LoadAssetAtPath<Texture2D>(TexturesDir + "/CampfirePit/FracturedRock_DetailNormalGL.png");
            foreach (var r in pit.GetComponentsInChildren<Renderer>(true))
            {
                r.shadowCastingMode = UnityEngine.Rendering.ShadowCastingMode.Off;
                foreach (var m in r.sharedMaterials)
                {
                    if (m == null) continue;
                    // Dry fractured granite/basalt with zero glossy clay specular blobs
                    m.SetFloat("_Smoothness", 0.04f);
                    m.SetFloat("_Metallic", 0.0f);
                    m.SetFloat("_SpecularHighlights", 0f);
                    m.EnableKeyword("_SPECULARHIGHLIGHTS_OFF");
                    if (rockDetailNorm != null && m.HasProperty("_DetailNormalMap") && !m.name.Contains("CharredFirewood"))
                    {
                        m.SetTexture("_DetailNormalMap", rockDetailNorm);
                        m.SetTextureScale("_DetailAlbedoMap", new Vector2(12f, 12f));
                        m.SetFloat("_DetailNormalMapScale", 1.55f);
                        m.EnableKeyword("_DETAIL_SCALED");
                    }
                    Color bc = m.HasProperty("_BaseColor") ? m.GetColor("_BaseColor") : Color.white;
                    if (!m.name.Contains("CharredFirewood"))
                    {
                        m.SetColor("_BaseColor", new Color(bc.r * 1.15f, bc.g * 1.06f, bc.b * 0.96f, 1f));
                    }
                    else
                    {
                        m.SetColor("_BaseColor", new Color(bc.r * 0.72f, bc.g * 0.68f, bc.b * 0.64f, 1f));
                    }
                    if (m.name.Contains("CharredFirewood"))
                    {
                        var logAlb = AssetDatabase.LoadAssetAtPath<Texture2D>(VfxTexDir + "/CharredLog_Albedo.png");
                        var logEmi = AssetDatabase.LoadAssetAtPath<Texture2D>(VfxTexDir + "/CharredLog_Emission.png");
                        var logNorm = AssetDatabase.LoadAssetAtPath<Texture2D>(VfxTexDir + "/CharredLog_Normal.png");
                        if (logAlb != null) { m.SetTexture("_BaseMap", logAlb); m.SetColor("_BaseColor", Color.white); }
                        if (logNorm != null) { m.SetTexture("_BumpMap", logNorm); m.SetFloat("_BumpScale", 1.15f); m.EnableKeyword("_NORMALMAP"); }
                        m.EnableKeyword("_EMISSION");
                        if (logEmi != null) m.SetTexture("_EmissionMap", logEmi);
                        m.SetColor("_EmissionColor", new Color(2.2f, 0.56f, 0.05f));
                    }
                    EditorUtility.SetDirty(m);
                }
            }
            // Bright glowing ash/ember coal mound inside the split firewood teepee
            var coalDisc = GameObject.CreatePrimitive(PrimitiveType.Cylinder);
            coalDisc.name = "InnerEmberGlowBed";
            coalDisc.transform.SetParent(pit.transform, false);
            coalDisc.transform.localPosition = new Vector3(0f, 0.055f, 0f);
            coalDisc.transform.localScale = new Vector3(0.52f, 0.030f, 0.52f);
            UnityEngine.Object.DestroyImmediate(coalDisc.GetComponent<Collider>());
            var urpLit = Shader.Find("Universal Render Pipeline/Lit");
            var emberMat = new Material(urpLit) { name = "InnerEmberCoalMat" };
            emberMat.SetColor("_BaseColor", new Color(0.05f, 0.02f, 0.01f, 1f));
            emberMat.SetFloat("_Smoothness", 0.04f);
            emberMat.EnableKeyword("_EMISSION");
            emberMat.SetColor("_EmissionColor", new Color(4.8f, 1.25f, 0.12f));
            AssetDatabase.CreateAsset(emberMat, MaterialsDir + "/InnerEmberCoalMat.mat");
            var cr = coalDisc.GetComponent<Renderer>();
            cr.sharedMaterial = emberMat;
            cr.shadowCastingMode = UnityEngine.Rendering.ShadowCastingMode.Off;
        }

        private static Dictionary<string, Vector3> GetLogCenters(GameObject logsRoot)
        {
            var map = new Dictionary<string, Vector3>();
            foreach (var r in logsRoot.GetComponentsInChildren<Renderer>(true))
            {
                if (r.name.StartsWith("Log_") && !r.name.Contains("Pelt"))
                {
                    map[r.name] = r.bounds.center;
                }
            }
            return map;
        }

        private static Vector3 GetFireCenter(GameObject pit)
        {
            var bounds = GetHierarchyBounds(pit);
            if (bounds.size.sqrMagnitude > 0.0001f)
            {
                return new Vector3(bounds.center.x, 0.03f, bounds.center.z);
            }
            return new Vector3(0f, 0.03f, 0f);
        }

        private static void OrientCharacterToward(GameObject charObj, Vector3 target)
        {
            Transform lEye = FindChildRecursive(charObj.transform, "Left_Eye");
            Transform rEye = FindChildRecursive(charObj.transform, "Right_Eye");
            Vector3 currentForward = charObj.transform.forward;
            if (lEye != null && rEye != null)
            {
                // Left-handed Unity: Up x Left = Forward!
                Vector3 leftVec = (lEye.position - rEye.position);
                leftVec.y = 0f;
                if (leftVec.sqrMagnitude > 0.00001f)
                {
                    currentForward = Vector3.Cross(Vector3.up, leftVec.normalized).normalized;
                }
            }
            Vector3 desiredForward = target - charObj.transform.position;
            desiredForward.y = 0f;
            if (desiredForward.sqrMagnitude > 0.001f)
            {
                Quaternion delta = Quaternion.FromToRotation(currentForward, desiredForward.normalized);
                charObj.transform.rotation = delta * charObj.transform.rotation;
            }
        }

        private static void SetupCharacterAnimator(GameObject charObj, string fbxPath, int idx)
        {
            var anim = charObj.GetComponent<Animator>();
            if (anim == null) anim = charObj.AddComponent<Animator>();
            anim.applyRootMotion = false;

            AnimationClip clip = null;
            foreach (var obj in AssetDatabase.LoadAllAssetsAtPath(fbxPath))
            {
                if (obj is AnimationClip ac && !ac.name.StartsWith("__preview__"))
                {
                    clip = ac;
                    break;
                }
            }
            if (clip != null)
            {
                string ctrlPath = $"{AnimDir}/Char{idx}_Menu.controller";
                var ctrl = AnimatorController.CreateAnimatorControllerAtPath(ctrlPath);
                var sm = ctrl.layers[0].stateMachine;
                var state = sm.AddState("SeatedIdle");
                state.motion = clip;
                sm.defaultState = state;
                anim.runtimeAnimatorController = ctrl;
            }
        }

        private static void SetSerializedPhase(CharacterIdleMotion idle, float phase, float headScale = 1.0f)
        {
            var so = new SerializedObject(idle);
            so.FindProperty("phaseOffset").floatValue = phase;
            var hms = so.FindProperty("headMotionScale");
            if (hms != null) hms.floatValue = headScale;
            so.ApplyModifiedPropertiesWithoutUndo();
        }

        private static void MountWeapons(
            Dictionary<int, GameObject> charRoots,
            Dictionary<string, Vector3> logPositions,
            Vector3 fireCenter,
            Transform weaponsParent)
        {
            // Helper to sample the first frame of SeatedIdle so bone transforms reflect the seated pose in Edit Mode!
            foreach (var kv in charRoots)
            {
                var anim = kv.Value.GetComponent<Animator>();
                if (anim != null && anim.runtimeAnimatorController != null && anim.runtimeAnimatorController.animationClips.Length > 0)
                {
                    anim.runtimeAnimatorController.animationClips[0].SampleAnimation(kv.Value, 0f);
                }
            }

            // 1. Char 1: Battleaxe diagonally across his back matching reference back strap
            var axe = InstantiateModel(ModelsDir + "/Weapons/Weapon_Battleaxe.fbx", "Weapon_Battleaxe", weaponsParent);
            UpgradeAllMaterialsInHierarchy(axe);
            AttachWeaponToCharBone(axe, charRoots[1], "UpperChest", new Vector3(-0.16f, 0.05f, 0.00f), new Vector3(-15f, 168f, 34f));

            // 2. Char 2: Fairy Lantern Staff planted closely beside the redhead female (Char 2)
            var staff = InstantiateModel(ModelsDir + "/Weapons/Weapon_LanternStaff.fbx", "Weapon_LanternStaff", weaponsParent);
            UpgradeAllMaterialsInHierarchy(staff);
            Vector3 log1 = logPositions.ContainsKey("Log_1") ? logPositions["Log_1"] : charRoots[1].transform.position;
            Vector3 log2 = logPositions.ContainsKey("Log_2") ? logPositions["Log_2"] : charRoots[2].transform.position;
            Vector3 staffPos = Vector3.Lerp(log1, log2, 0.78f);
            staffPos.y = 0f;
            staffPos += (fireCenter - staffPos).normalized * 0.06f;
            staff.transform.position = staffPos;
            staff.transform.localScale = Vector3.one * 0.87f;
            Vector3 toFireStaff = (fireCenter - staffPos);
            toFireStaff.y = 0f;
            staff.transform.rotation = Quaternion.LookRotation(toFireStaff.normalized, Vector3.up) * Quaternion.Euler(3f, 8f, -3f);
            staff.AddComponent<LanternSway>();

            // Measured Unity FBX lantern cage center is local (0.001, 1.62, +0.014); scales automatically with staff!
            Vector3 lanternWorldPos = staff.transform.TransformPoint(new Vector3(0.001f, 1.62f, 0.014f));
            var lanternCore = GameObject.CreatePrimitive(PrimitiveType.Sphere);
            lanternCore.name = "LanternFlameCore";
            lanternCore.transform.SetParent(staff.transform, true);
            lanternCore.transform.position = lanternWorldPos;
            lanternCore.transform.localScale = new Vector3(0.048f, 0.074f, 0.048f);
            UnityEngine.Object.DestroyImmediate(lanternCore.GetComponent<Collider>());
            var urpUnlit = Shader.Find("Universal Render Pipeline/Unlit");
            var lCoreMat = new Material(urpUnlit) { name = "LanternCoreGlowMat" };
            lCoreMat.SetColor("_BaseColor", new Color(7.5f, 3.3f, 0.55f, 1f));
            AssetDatabase.CreateAsset(lCoreMat, MaterialsDir + "/LanternCoreGlowMat.mat");
            var lcr = lanternCore.GetComponent<Renderer>();
            lcr.sharedMaterial = lCoreMat;
            lcr.shadowCastingMode = UnityEngine.Rendering.ShadowCastingMode.Off;

            // Assign molten amber HDR glow directly onto recessed glass window sub-material of Weapon_LanternStaff
            // and tint the pole/butterfly/finial forged bronze-iron so only the lantern flame glows bright!
            foreach (var sr in staff.GetComponentsInChildren<Renderer>(true))
            {
                var mats = sr.sharedMaterials;
                bool changed = false;
                for (int mi = 0; mi < mats.Length; mi++)
                {
                    if (mats[mi] == null) continue;
                    if (mats[mi].name.Contains("LanternGlassEmissive"))
                    {
                        var emGlass = new Material(urpUnlit) { name = "LanternGlassEmissive_HDR" };
                        emGlass.SetColor("_BaseColor", new Color(6.4f, 2.55f, 0.36f, 1f));
                        AssetDatabase.CreateAsset(emGlass, MaterialsDir + "/LanternGlassEmissive_HDR.mat");
                        mats[mi] = emGlass;
                        changed = true;
                    }
                    else
                    {
                        if (mats[mi].HasProperty("_BaseColor")) mats[mi].SetColor("_BaseColor", new Color(0.28f, 0.22f, 0.18f, 1f));
                        if (mats[mi].HasProperty("_Metallic")) mats[mi].SetFloat("_Metallic", 0.42f);
                        if (mats[mi].HasProperty("_Smoothness")) mats[mi].SetFloat("_Smoothness", 0.20f);
                        if (mats[mi].HasProperty("_SpecHighlightStrength")) mats[mi].SetFloat("_SpecHighlightStrength", 0.18f);
                        EditorUtility.SetDirty(mats[mi]);
                    }
                }
                if (changed) sr.sharedMaterials = mats;
            }

            // Warm translucent amber glass lantern glow halo shell enveloping the cage softly
            var lanternGlass = GameObject.CreatePrimitive(PrimitiveType.Sphere);
            lanternGlass.name = "LanternGlassGlow";
            lanternGlass.transform.SetParent(staff.transform, true);
            lanternGlass.transform.position = lanternWorldPos;
            lanternGlass.transform.localScale = new Vector3(0.118f, 0.138f, 0.118f);
            UnityEngine.Object.DestroyImmediate(lanternGlass.GetComponent<Collider>());
            var glassMat = new Material(urpUnlit) { name = "LanternGlassGlowMat" };
            glassMat.SetFloat("_Surface", 1f);
            glassMat.SetFloat("_Blend", 2f);
            glassMat.SetInt("_SrcBlend", (int)BlendMode.SrcAlpha);
            glassMat.SetInt("_DstBlend", (int)BlendMode.One);
            glassMat.SetInt("_ZWrite", 0);
            glassMat.EnableKeyword("_SURFACE_TYPE_TRANSPARENT");
            glassMat.renderQueue = 3005;
            glassMat.SetColor("_BaseColor", new Color(2.4f, 1.05f, 0.18f, 0.22f));
            AssetDatabase.CreateAsset(glassMat, MaterialsDir + "/LanternGlassGlowMat.mat");
            var lgr = lanternGlass.GetComponent<Renderer>();
            lgr.sharedMaterial = glassMat;
            lgr.shadowCastingMode = UnityEngine.Rendering.ShadowCastingMode.Off;

            var lanternLightObj = new GameObject("LanternPointLight");
            lanternLightObj.transform.SetParent(staff.transform, true);
            lanternLightObj.transform.position = staff.transform.TransformPoint(new Vector3(-0.10f, 1.50f, 0.16f));
            var ll = lanternLightObj.AddComponent<Light>();
            ll.type = LightType.Point;
            ll.color = new Color(1.0f, 0.64f, 0.24f);
            ll.intensity = 1.45f;
            ll.range = 4.2f;
            ll.shadows = LightShadows.None;
            var llFlicker = lanternLightObj.AddComponent<CampfireLightFlicker>();
            var soL = new SerializedObject(llFlicker);
            soL.FindProperty("baseIntensity").floatValue = 1.45f;
            soL.FindProperty("flickerAmplitude").floatValue = 0.48f;
            soL.FindProperty("positionJitterRadius").floatValue = 0.005f;
            soL.ApplyModifiedPropertiesWithoutUndo();

            // 3. Char 3: Buckler Shield leaning right beside Char 3's outer right leg, Dagger nearly vertical at left belt
            var buckler = InstantiateModel(ModelsDir + "/Weapons/Weapon_BucklerShield.fbx", "Weapon_BucklerShield", weaponsParent);
            UpgradeAllMaterialsInHierarchy(buckler);
            Vector3 log3 = logPositions.ContainsKey("Log_3") ? logPositions["Log_3"] : charRoots[3].transform.position;
            Vector3 c3Fwd = (fireCenter - charRoots[3].transform.position); c3Fwd.y = 0; c3Fwd.Normalize();
            Vector3 c3LeftAxis = Vector3.Cross(Vector3.up, c3Fwd).normalized;
            Vector3 c3OuterRight = -c3LeftAxis;
            buckler.transform.position = new Vector3(log3.x, 0f, log3.z) + c3OuterRight * 0.21f + c3Fwd * 0.21f;
            buckler.transform.rotation = Quaternion.LookRotation((c3Fwd - c3OuterRight * 0.48f).normalized, Vector3.up) * Quaternion.Euler(-14f, 0f, -4f);

            var dagger = InstantiateModel(ModelsDir + "/Weapons/Weapon_Dagger.fbx", "Weapon_Dagger", weaponsParent);
            UpgradeAllMaterialsInHierarchy(dagger);
            AttachWeaponToCharBone(dagger, charRoots[3], "Hips", new Vector3(-0.12f, 0.09f, -0.09f), new Vector3(172f, 0f, -10f));

            // 4. Char 4: Quiver + Recurve Bow framed over inner-right shoulder, Longsword tucked low along left waist/log
            var quiver = InstantiateModel(ModelsDir + "/Weapons/Weapon_Quiver.fbx", "Weapon_Quiver", weaponsParent);
            UpgradeAllMaterialsInHierarchy(quiver);
            AttachWeaponToCharBone(quiver, charRoots[4], "UpperChest", new Vector3(-0.13f, 0.13f, 0.13f), new Vector3(-12f, 15f, -24f));

            var bow = InstantiateModel(ModelsDir + "/Weapons/Weapon_Bow.fbx", "Weapon_Bow", weaponsParent);
            UpgradeAllMaterialsInHierarchy(bow);
            AttachWeaponToCharBone(bow, charRoots[4], "UpperChest", new Vector3(-0.14f, 0.16f, 0.14f), new Vector3(-12f, 18f, -24f));

            var sword = InstantiateModel(ModelsDir + "/Weapons/Weapon_Longsword.fbx", "Weapon_Longsword", weaponsParent);
            UpgradeAllMaterialsInHierarchy(sword);
            AttachWeaponToCharBone(sword, charRoots[4], "Hips", new Vector3(-0.06f, 0.03f, -0.15f), new Vector3(-34f, 14f, 26f));
        }

        private static void AttachWeaponToCharBone(
            GameObject weapon,
            GameObject charRoot,
            string boneName,
            Vector3 charLocalOffset, // x: +forward/-back, y: +up/-down, z: +right/-left in character frame
            Vector3 eulerInCharFrame)
        {
            Transform bone = FindChildRecursive(charRoot.transform, boneName);
            if (bone == null)
            {
                Debug.LogWarning($"Could not find bone {boneName} on {charRoot.name}");
                return;
            }
            // Build character-aligned basis at bone position:
            // charRoot forward faces fire! Use charRoot.rotation * bone slight tilt or align directly to charRoot frame at bone pos
            // Actually, compute character-space axes from Eye/Head so +Z is forward, +Y is up, +X is right:
            Transform lEye = FindChildRecursive(charRoot.transform, "Left_Eye");
            Transform rEye = FindChildRecursive(charRoot.transform, "Right_Eye");
            Vector3 fwd = charRoot.transform.forward;
            if (lEye != null && rEye != null)
            {
                Vector3 leftVec = (lEye.position - rEye.position);
                leftVec.y = 0f;
                if (leftVec.sqrMagnitude > 0.00001f) fwd = Vector3.Cross(Vector3.up, leftVec.normalized).normalized;
            }
            Vector3 up = Vector3.up;
            Vector3 right = Vector3.Cross(up, fwd).normalized;

            // Convert charLocalOffset (x=fwd, y=up, z=right) into world offset from bone center
            Vector3 worldOffset = fwd * charLocalOffset.x + up * charLocalOffset.y + right * charLocalOffset.z;
            weapon.transform.position = bone.position + worldOffset;
            Quaternion charBasis = Quaternion.LookRotation(fwd, up);
            weapon.transform.rotation = charBasis * Quaternion.Euler(eulerInCharFrame);
            weapon.transform.SetParent(bone, true);
        }

        private static void BuildCampfireLightingAndVfx(Vector3 fireCenter, Transform parent)
        {
            // 1. Primary Shadow-Casting Chiaroscuro Fire Point Light (retuned warmth so skin stays peach, not neon yellow)
            var fireLightObj = new GameObject("CampfireMainLight");
            fireLightObj.transform.SetParent(parent, false);
            fireLightObj.transform.position = fireCenter + new Vector3(0f, 0.50f, -0.05f);
            var fl = fireLightObj.AddComponent<Light>();
            fl.type = LightType.Point;
            fl.color = new Color(1.0f, 0.64f, 0.36f);
            fl.intensity = 3.25f;
            fl.range = 9.5f;
            fl.shadows = LightShadows.Soft;
            fl.shadowStrength = 0.68f;
            fl.shadowBias = 0.14f;
            fl.shadowNormalBias = 0.22f;
            var flFlicker = fireLightObj.AddComponent<CampfireLightFlicker>();
            var soFl = new SerializedObject(flFlicker);
            soFl.FindProperty("baseIntensity").floatValue = 3.25f;
            soFl.FindProperty("flickerAmplitude").floatValue = 0.65f;
            soFl.FindProperty("coolFlameColor").colorValue = new Color(1.0f, 0.56f, 0.28f);
            soFl.FindProperty("hotFlameColor").colorValue = new Color(1.0f, 0.72f, 0.44f);
            soFl.ApplyModifiedPropertiesWithoutUndo();

            // 2. Low Warm Coal-Bed Bounce Light (short range so it illuminates pit & boots without bleeding through back cloaks)
            var fillLightObj = new GameObject("CampfireBounceLight");
            fillLightObj.transform.SetParent(parent, false);
            fillLightObj.transform.position = fireCenter + new Vector3(0f, 0.28f, 0f);
            var bfl = fillLightObj.AddComponent<Light>();
            bfl.type = LightType.Point;
            bfl.color = new Color(0.96f, 0.50f, 0.20f);
            bfl.intensity = 1.65f;
            bfl.range = 3.4f;
            bfl.shadows = LightShadows.None;

            // 2b. Gentle Cool-Neutral Sky Bounce on shadow cheeks/shoulders away from the fire
            var coolLeft = new GameObject("CoolSideFill_Left");
            coolLeft.transform.SetParent(parent, false);
            coolLeft.transform.position = fireCenter + new Vector3(-3.3f, 1.55f, 0.35f);
            var cll = coolLeft.AddComponent<Light>();
            cll.type = LightType.Point;
            cll.color = new Color(0.56f, 0.68f, 0.96f);
            cll.intensity = 0.52f;
            cll.range = 7.5f;
            cll.shadows = LightShadows.None;

            var coolRight = new GameObject("CoolSideFill_Right");
            coolRight.transform.SetParent(parent, false);
            coolRight.transform.position = fireCenter + new Vector3(3.3f, 1.55f, 0.35f);
            var crl = coolRight.AddComponent<Light>();
            crl.type = LightType.Point;
            crl.color = new Color(0.56f, 0.68f, 0.96f);
            crl.intensity = 0.52f;
            crl.range = 7.5f;
            crl.shadows = LightShadows.None;

            // 2c. Restrained low warm fill revealing front pit stones, ash, and boot grounding cleanly
            var frontRimBounce = new GameObject("GroundRimBounceFront");
            frontRimBounce.transform.SetParent(parent, false);
            frontRimBounce.transform.position = fireCenter + new Vector3(-0.10f, 0.65f, -2.0f);
            var frl = frontRimBounce.AddComponent<Light>();
            frl.type = LightType.Point;
            frl.color = new Color(0.96f, 0.56f, 0.28f);
            frl.intensity = 0.62f;
            frl.range = 7.5f;
            frl.shadows = LightShadows.None;

            var frontLeftStone = new GameObject("PitFrontLeftStoneFill");
            frontLeftStone.transform.SetParent(parent, false);
            frontLeftStone.transform.position = fireCenter + new Vector3(-0.48f, 0.48f, -1.45f);
            var flsl = frontLeftStone.AddComponent<Light>();
            flsl.type = LightType.Point;
            flsl.color = new Color(0.92f, 0.56f, 0.26f);
            flsl.intensity = 0.95f;
            flsl.range = 2.4f;
            flsl.shadows = LightShadows.None;

            // 3. Cool Nocturnal Moonlight Rim directional light (silhouette rim separation + tree bark catch)
            var moonObj = new GameObject("MoonlightRim");
            moonObj.transform.SetParent(parent, false);
            moonObj.transform.rotation = Quaternion.Euler(26f, 168f, 0f);
            var ml = moonObj.AddComponent<Light>();
            ml.type = LightType.Directional;
            ml.color = new Color(0.34f, 0.50f, 0.88f);
            ml.intensity = 0.96f;
            ml.shadows = LightShadows.None;

            // 4. Cool mist fill gently revealing ancient pine trunks & canopy depth in dark backdrop
            var treeMoonObj = new GameObject("MoonlightForestFill");
            treeMoonObj.transform.SetParent(parent, false);
            treeMoonObj.transform.position = fireCenter + new Vector3(0f, 3.0f, 5.8f);
            var tml = treeMoonObj.AddComponent<Light>();
            tml.type = LightType.Point;
            tml.color = new Color(0.36f, 0.52f, 0.86f);
            tml.intensity = 15.0f;
            tml.range = 34f;
            tml.shadows = LightShadows.None;

            // 5. Rear moonlight perimeter bounce lifting logs/cloaks/crates in back view out of black crush
            var backBounceObj = new GameObject("BackCampMoonBounce");
            backBounceObj.transform.SetParent(parent, false);
            backBounceObj.transform.position = fireCenter + new Vector3(0f, 2.2f, 3.8f);
            var bml = backBounceObj.AddComponent<Light>();
            bml.type = LightType.Point;
            bml.color = new Color(0.34f, 0.50f, 0.84f);
            bml.intensity = 2.85f;
            bml.range = 12f;
            bml.shadows = LightShadows.None;

            // 6. Gentle eye-catchlight fill
            var eyeBounceObj = new GameObject("SubtleEyeKeyBounce");
            eyeBounceObj.transform.SetParent(parent, false);
            eyeBounceObj.transform.position = fireCenter + new Vector3(0f, 0.86f, -1.55f);
            var ebl = eyeBounceObj.AddComponent<Light>();
            ebl.type = LightType.Point;
            ebl.color = new Color(1.0f, 0.74f, 0.54f);
            ebl.intensity = 0.18f;
            ebl.range = 5.5f;
            ebl.shadows = LightShadows.None;

            // 3-Layer Campfire VFX using feathered 4x4 animated flame tongues & round bokeh embers
            var vfxRoot = new GameObject("CampfireVFX");
            vfxRoot.transform.SetParent(parent, false);
            vfxRoot.transform.position = fireCenter + new Vector3(0f, 0.08f, 0f);

            var flameMat = CreateParticleMaterial("CampfireFlameMat", VfxTexDir + "/FlameFlipbook_4x4.png", additive: true);
            var emberMat = CreateParticleMaterial("CampfireEmberMat", VfxTexDir + "/SoftBokehEmber.png", additive: true);
            var smokeMat = CreateParticleMaterial("CampfireSmokeMat", VfxTexDir + "/SoftSmoke.png", additive: false);

            // 1. Roaring Outer Flame Tongues (4x4 flipbook, feathered edges -> zero hard quad cuts)
            var flamesObj = new GameObject("CoreFlames");
            flamesObj.transform.SetParent(vfxRoot.transform, false);
            var psFlames = flamesObj.AddComponent<ParticleSystem>();
            var rFlames = flamesObj.GetComponent<ParticleSystemRenderer>();
            rFlames.material = flameMat;
            rFlames.renderMode = ParticleSystemRenderMode.Billboard;

            var mF = psFlames.main;
            mF.duration = 4f;
            mF.loop = true;
            mF.prewarm = true;
            mF.startLifetime = new ParticleSystem.MinMaxCurve(0.36f, 0.68f);
            mF.startSpeed = new ParticleSystem.MinMaxCurve(0.72f, 1.25f);
            mF.startSize = new ParticleSystem.MinMaxCurve(0.38f, 0.56f);
            mF.startRotation = new ParticleSystem.MinMaxCurve(-0.14f, 0.14f);
            mF.startColor = new Color(2.85f, 1.15f, 0.20f, 0.94f);
            mF.maxParticles = 180;

            var emF = psFlames.emission;
            emF.rateOverTime = 52f;

            var shF = psFlames.shape;
            shF.shapeType = ParticleSystemShapeType.Cone;
            shF.angle = 11f;
            shF.radius = 0.20f;
            shF.rotation = new Vector3(-90f, 0f, 0f);

            var tsaF = psFlames.textureSheetAnimation;
            tsaF.enabled = true;
            tsaF.mode = ParticleSystemAnimationMode.Grid;
            tsaF.numTilesX = 4;
            tsaF.numTilesY = 4;
            tsaF.animation = ParticleSystemAnimationType.WholeSheet;
            tsaF.timeMode = ParticleSystemAnimationTimeMode.Lifetime;
            tsaF.cycleCount = 1;
            tsaF.startFrame = new ParticleSystem.MinMaxCurve(0f, 1f);

            var colF = psFlames.colorOverLifetime;
            colF.enabled = true;
            var gradF = new Gradient();
            gradF.SetKeys(
                new[] {
                    new GradientColorKey(new Color(1.0f, 0.90f, 0.52f), 0f),
                    new GradientColorKey(new Color(1.0f, 0.45f, 0.08f), 0.45f),
                    new GradientColorKey(new Color(0.75f, 0.12f, 0.02f), 1f)
                },
                new[] {
                    new GradientAlphaKey(0f, 0f),
                    new GradientAlphaKey(0.88f, 0.18f),
                    new GradientAlphaKey(0.50f, 0.65f),
                    new GradientAlphaKey(0f, 1f)
                }
            );
            colF.color = gradF;

            var szF = psFlames.sizeOverLifetime;
            szF.enabled = true;
            szF.size = new ParticleSystem.MinMaxCurve(1f, new AnimationCurve(
                new Keyframe(0f, 0.60f), new Keyframe(0.28f, 1.0f), new Keyframe(1f, 0.22f)));

            var noiseF = psFlames.noise;
            noiseF.enabled = true;
            noiseF.strength = 0.28f;
            noiseF.frequency = 1.8f;
            noiseF.scrollSpeed = 1.4f;

            // 1b. White-Gold Inner Flame Heart (4x4 flipbook billboard, tight inside firewood teepee)
            var innerFlamesObj = new GameObject("InnerFlameCore");
            innerFlamesObj.transform.SetParent(vfxRoot.transform, false);
            var psInner = innerFlamesObj.AddComponent<ParticleSystem>();
            var rInner = innerFlamesObj.GetComponent<ParticleSystemRenderer>();
            rInner.material = flameMat;
            rInner.renderMode = ParticleSystemRenderMode.Billboard;

            var mI = psInner.main;
            mI.duration = 4f;
            mI.loop = true;
            mI.prewarm = true;
            mI.startLifetime = new ParticleSystem.MinMaxCurve(0.30f, 0.56f);
            mI.startSpeed = new ParticleSystem.MinMaxCurve(0.80f, 1.40f);
            mI.startSize = new ParticleSystem.MinMaxCurve(0.24f, 0.38f);
            mI.startRotation = new ParticleSystem.MinMaxCurve(-0.14f, 0.14f);
            mI.startColor = new Color(3.4f, 1.55f, 0.32f, 0.95f);
            mI.maxParticles = 120;

            var emI = psInner.emission;
            emI.rateOverTime = 28f;

            var shI = psInner.shape;
            shI.shapeType = ParticleSystemShapeType.Cone;
            shI.angle = 7f;
            shI.radius = 0.10f;
            shI.rotation = new Vector3(-90f, 0f, 0f);

            var tsaI = psInner.textureSheetAnimation;
            tsaI.enabled = true;
            tsaI.mode = ParticleSystemAnimationMode.Grid;
            tsaI.numTilesX = 4;
            tsaI.numTilesY = 4;
            tsaI.animation = ParticleSystemAnimationType.WholeSheet;
            tsaI.timeMode = ParticleSystemAnimationTimeMode.Lifetime;
            tsaI.cycleCount = 1;
            tsaI.startFrame = new ParticleSystem.MinMaxCurve(0f, 1f);

            var colI = psInner.colorOverLifetime;
            colI.enabled = true;
            colI.color = gradF;

            // 2. Aesthetic Crisp Glowing Round Embers rising & swirling organically (zero streak-rain)
            var embersObj = new GameObject("AestheticEmbers");
            embersObj.transform.SetParent(vfxRoot.transform, false);
            var psEmbers = embersObj.AddComponent<ParticleSystem>();
            var rEmbers = embersObj.GetComponent<ParticleSystemRenderer>();
            rEmbers.material = emberMat;
            rEmbers.renderMode = ParticleSystemRenderMode.Billboard;

            var mE = psEmbers.main;
            mE.duration = 6f;
            mE.loop = true;
            mE.prewarm = true;
            mE.startLifetime = new ParticleSystem.MinMaxCurve(2.2f, 4.4f);
            mE.startSpeed = new ParticleSystem.MinMaxCurve(0.55f, 1.35f);
            mE.startSize = new ParticleSystem.MinMaxCurve(0.012f, 0.032f);
            mE.startColor = new ParticleSystem.MinMaxGradient(
                new Color(3.2f, 1.15f, 0.20f, 1f),
                new Color(4.4f, 1.85f, 0.36f, 1f));
            mE.gravityModifier = -0.10f;
            mE.maxParticles = 320;

            var emE = psEmbers.emission;
            emE.rateOverTime = 64f;

            var shE = psEmbers.shape;
            shE.shapeType = ParticleSystemShapeType.Cone;
            shE.angle = 26f;
            shE.radius = 0.24f;
            shE.rotation = new Vector3(-90f, 0f, 0f);

            var colE = psEmbers.colorOverLifetime;
            colE.enabled = true;
            var gradE = new Gradient();
            gradE.SetKeys(
                new[] {
                    new GradientColorKey(new Color(1.0f, 0.80f, 0.30f), 0f),
                    new GradientColorKey(new Color(1.0f, 0.38f, 0.06f), 0.7f),
                    new GradientColorKey(new Color(0.5f, 0.10f, 0.02f), 1f)
                },
                new[] {
                    new GradientAlphaKey(0f, 0f),
                    new GradientAlphaKey(1f, 0.1f),
                    new GradientAlphaKey(0.85f, 0.7f),
                    new GradientAlphaKey(0f, 1f)
                }
            );
            colE.color = gradE;

            var noiseE = psEmbers.noise;
            noiseE.enabled = true;
            noiseE.strength = 0.95f;
            noiseE.frequency = 0.85f;
            noiseE.scrollSpeed = 0.75f;

            // 2b. Slow Drifting Soft Bokeh Embers (out-of-focus foreground/background sparks matching ref)
            var bokehObj = new GameObject("BokehEmbers");
            bokehObj.transform.SetParent(vfxRoot.transform, false);
            var psBokeh = bokehObj.AddComponent<ParticleSystem>();
            var rBokeh = bokehObj.GetComponent<ParticleSystemRenderer>();
            rBokeh.material = emberMat;
            rBokeh.renderMode = ParticleSystemRenderMode.Billboard;

            var mB = psBokeh.main;
            mB.duration = 8f;
            mB.loop = true;
            mB.prewarm = true;
            mB.startLifetime = new ParticleSystem.MinMaxCurve(3.6f, 6.4f);
            mB.startSpeed = new ParticleSystem.MinMaxCurve(0.24f, 0.62f);
            mB.startSize = new ParticleSystem.MinMaxCurve(0.028f, 0.068f);
            mB.startColor = new ParticleSystem.MinMaxGradient(
                new Color(2.5f, 0.82f, 0.14f, 0.45f),
                new Color(3.2f, 1.30f, 0.24f, 0.65f));
            mB.gravityModifier = -0.05f;
            mB.maxParticles = 96;

            var emB = psBokeh.emission;
            emB.rateOverTime = 14f;

            var shB = psBokeh.shape;
            shB.shapeType = ParticleSystemShapeType.Cone;
            shB.angle = 36f;
            shB.radius = 0.55f;
            shB.rotation = new Vector3(-90f, 0f, 0f);

            var colB = psBokeh.colorOverLifetime;
            colB.enabled = true;
            colB.color = gradE;

            var noiseB = psBokeh.noise;
            noiseB.enabled = true;
            noiseB.strength = 0.65f;
            noiseB.frequency = 0.45f;
            noiseB.scrollSpeed = 0.35f;

            // 3. Constrained Back-lit Warm Smoke Wisps rising high behind flames (never occluding foreground sitters)
            var smokeObj = new GameObject("HeatSmokeWisps");
            smokeObj.transform.SetParent(vfxRoot.transform, false);
            smokeObj.transform.localPosition = new Vector3(0f, 0.96f, 0.28f);
            var psSmoke = smokeObj.AddComponent<ParticleSystem>();
            var rSmoke = smokeObj.GetComponent<ParticleSystemRenderer>();
            rSmoke.material = smokeMat;

            var mS = psSmoke.main;
            mS.duration = 6f;
            mS.loop = true;
            mS.prewarm = true;
            mS.startLifetime = new ParticleSystem.MinMaxCurve(1.6f, 2.8f);
            mS.startSpeed = new ParticleSystem.MinMaxCurve(0.65f, 1.10f);
            mS.startSize = new ParticleSystem.MinMaxCurve(0.28f, 0.52f);
            mS.startRotation = new ParticleSystem.MinMaxCurve(0f, Mathf.PI * 2f);
            mS.startColor = new Color(0.75f, 0.36f, 0.16f, 0.55f);
            mS.maxParticles = 45;

            var emS = psSmoke.emission;
            emS.rateOverTime = 14f;

            var shS = psSmoke.shape;
            shS.shapeType = ParticleSystemShapeType.Cone;
            shS.angle = 7f;
            shS.radius = 0.12f;
            shS.rotation = new Vector3(-90f, 0f, 0f);

            var colS = psSmoke.colorOverLifetime;
            colS.enabled = true;
            var gradS = new Gradient();
            gradS.SetKeys(
                new[] {
                    new GradientColorKey(new Color(0.78f, 0.36f, 0.16f), 0f),
                    new GradientColorKey(new Color(0.28f, 0.18f, 0.15f), 0.55f),
                    new GradientColorKey(new Color(0.12f, 0.11f, 0.14f), 1f)
                },
                new[] {
                    new GradientAlphaKey(0f, 0f),
                    new GradientAlphaKey(0.10f, 0.22f),
                    new GradientAlphaKey(0.06f, 0.65f),
                    new GradientAlphaKey(0f, 1f)
                }
            );
            colS.color = gradS;

            var szS = psSmoke.sizeOverLifetime;
            szS.enabled = true;
            szS.size = new ParticleSystem.MinMaxCurve(1f, new AnimationCurve(
                new Keyframe(0f, 0.50f), new Keyframe(1f, 1.35f)));

            var noiseS = psSmoke.noise;
            noiseS.enabled = true;
            noiseS.strength = 0.14f;
            noiseS.frequency = 0.5f;
        }

        private static Material CreateParticleMaterial(string name, string texPath, bool additive)
        {
            Shader sh = Shader.Find("Universal Render Pipeline/Particles/Unlit");
            if (sh == null) sh = Shader.Find("Particles/Standard Unlit");
            var mat = new Material(sh) { name = name };
            var tex = AssetDatabase.LoadAssetAtPath<Texture2D>(texPath);
            if (tex != null) mat.SetTexture("_BaseMap", tex);
            // Configure Transparent / Additive blending on URP Particles Unlit
            mat.SetFloat("_Surface", 1f); // Transparent
            mat.SetFloat("_Blend", additive ? 2f : 0f); // 2 = Additive, 0 = Alpha
            mat.SetInt("_SrcBlend", (int)BlendMode.SrcAlpha);
            mat.SetInt("_DstBlend", (int)(additive ? BlendMode.One : BlendMode.OneMinusSrcAlpha));
            mat.SetInt("_ZWrite", 0);
            mat.EnableKeyword("_SURFACE_TYPE_TRANSPARENT");
            if (additive) mat.EnableKeyword("_ALPHAPREMULTIPLY_ON");
            mat.renderQueue = 3000;
            AssetDatabase.CreateAsset(mat, $"{MaterialsDir}/{name}.mat");
            return mat;
        }

        private static void CreateVfxTextures()
        {
            CreateRadialTexture(VfxTexDir + "/SoftFlame.png", 128, power: 1.85f, verticalStretch: true);
            CreateRadialTexture(VfxTexDir + "/SoftEmber.png", 64, power: 3.2f, verticalStretch: false);
            CreateRadialTexture(VfxTexDir + "/SoftSmoke.png", 128, power: 1.4f, verticalStretch: false);
            CreateFlameFlipbook4x4(VfxTexDir + "/FlameFlipbook_4x4.png", 512);
            CreateCharredLogTextures(512);
            AssetDatabase.Refresh();
        }

        private static float Smooth01(float e0, float e1, float x)
        {
            float t = Mathf.Clamp01((x - e0) / (e1 - e0));
            return t * t * (3f - 2f * t);
        }

        private static void CreateFlameFlipbook4x4(string assetPath, int size)
        {
            var tex = new Texture2D(size, size, TextureFormat.RGBA32, false);
            int cell = size / 4;
            for (int y = 0; y < size; y++)
            {
                int row = y / cell;
                float v = (y % cell) / (float)(cell - 1); // 0 bottom .. 1 top
                for (int x = 0; x < size; x++)
                {
                    int col = x / cell;
                    float u = (x % cell) / (float)(cell - 1); // 0 left .. 1 right
                    int idx = row * 4 + col;
                    float seed = idx * 1.73f;

                    // Three parallel upward-tapering flame licks per cell (natural golden-orange flame shapes, no crossing X lines)
                    float flame = 0f;
                    for (int lick = 0; lick < 3; lick++)
                    {
                        float phase = seed + lick * 1.95f;
                        float baseOffset = (lick - 1) * 0.16f;
                        float curl = Mathf.Sin(v * 4.5f + phase) * (0.025f + 0.035f * v);
                        float cx = 0.5f + baseOffset * (1f - v * 0.55f) + curl;
                        float halfW = Mathf.Lerp(0.18f, 0.042f, Mathf.Pow(v, 0.72f));
                        float dx = Mathf.Abs(u - cx) / Mathf.Max(0.01f, halfW);
                        float hLim = lick == 1 ? 0.95f : (0.72f + 0.16f * Mathf.Sin(phase));
                        float vMask = Smooth01(0f, 0.14f, v) * (1f - Smooth01(hLim * 0.48f, hLim, v));
                        float nDetail = 0.72f + 0.28f * Mathf.PerlinNoise(u * 8f + phase, v * 7f - seed * 2f);
                        float tongue = Mathf.Pow(Mathf.Clamp01(1f - dx), 1.35f) * vMask * nDetail;
                        flame = Mathf.Max(flame, tongue);
                    }
                    float core = Mathf.Pow(flame, 1.55f);
                    Color c = new Color(
                        Mathf.Lerp(0.95f, 1.0f, flame),
                        Mathf.Lerp(0.32f, 0.90f, core),
                        Mathf.Lerp(0.04f, 0.40f, core * core),
                        Mathf.Clamp01(flame * 1.30f)
                    );
                    tex.SetPixel(x, y, c);
                }
            }
            tex.Apply();
            File.WriteAllBytes(assetPath, tex.EncodeToPNG());
            UnityEngine.Object.DestroyImmediate(tex);
        }

        private static void CreateCharredLogTextures(int size)
        {
            var alb = new Texture2D(size, size, TextureFormat.RGBA32, false);
            var emi = new Texture2D(size, size, TextureFormat.RGBA32, false);
            var nrm = new Texture2D(size, size, TextureFormat.RGBA32, false);

            float[,] hgt = new float[size, size];
            for (int y = 0; y < size; y++)
            {
                float v = y / (float)(size - 1);
                float endHeat = Smooth01(0.72f, 0.10f, v); // Hot burning tip near fire center (v low)
                for (int x = 0; x < size; x++)
                {
                    float u = x / (float)(size - 1);
                    float grain = Mathf.PerlinNoise(u * 18f, v * 4.5f);
                    float crackRaw = Mathf.Abs(Mathf.Sin(u * Mathf.PI * 14f + grain * 2.2f)) * Mathf.Abs(Mathf.Cos(v * Mathf.PI * 18f + grain * 3.1f));
                    float crack = Mathf.Clamp01(1f - Smooth01(0.0f, 0.24f, crackRaw));
                    hgt[x, y] = grain * 0.55f - crack * 0.45f;

                    float ash = Smooth01(0.35f, 0.85f, grain) * 0.14f;
                    Color baseCol = Color.Lerp(new Color(0.065f + ash, 0.042f + ash * 0.8f, 0.030f + ash * 0.7f, 1f), new Color(0.025f, 0.015f, 0.010f, 1f), crack);
                    alb.SetPixel(x, y, baseCol);

                    float emberMask = crack * (0.30f + 0.70f * endHeat) * (0.55f + 0.45f * grain);
                    emi.SetPixel(x, y, new Color(emberMask, emberMask * 0.28f, emberMask * 0.03f, 1f));
                }
            }
            for (int y = 0; y < size; y++)
            {
                int ym = (y - 1 + size) % size, yp = (y + 1) % size;
                for (int x = 0; x < size; x++)
                {
                    int xm = (x - 1 + size) % size, xp = (x + 1) % size;
                    float dx = (hgt[xp, y] - hgt[xm, y]) * 2.2f;
                    float dy = (hgt[x, yp] - hgt[x, ym]) * 2.2f;
                    Vector3 n = new Vector3(-dx, -dy, 1f).normalized * 0.5f + Vector3.one * 0.5f;
                    nrm.SetPixel(x, y, new Color(n.x, n.y, n.z, 1f));
                }
            }
            alb.Apply(); emi.Apply(); nrm.Apply();
            File.WriteAllBytes(VfxTexDir + "/CharredLog_Albedo.png", alb.EncodeToPNG());
            File.WriteAllBytes(VfxTexDir + "/CharredLog_Emission.png", emi.EncodeToPNG());
            File.WriteAllBytes(VfxTexDir + "/CharredLog_Normal.png", nrm.EncodeToPNG());
            UnityEngine.Object.DestroyImmediate(alb);
            UnityEngine.Object.DestroyImmediate(emi);
            UnityEngine.Object.DestroyImmediate(nrm);
        }

        private static void CreateRadialTexture(string assetPath, int size, float power, bool verticalStretch)
        {
            var tex = new Texture2D(size, size, TextureFormat.RGBA32, false);
            for (int y = 0; y < size; y++)
            {
                float ny = (y / (float)(size - 1)) * 2f - 1f;
                for (int x = 0; x < size; x++)
                {
                    float nx = (x / (float)(size - 1)) * 2f - 1f;
                    float dx = verticalStretch ? nx * 1.35f : nx;
                    float dy = verticalStretch ? (ny - 0.15f) * 0.9f : ny;
                    float d = Mathf.Sqrt(dx * dx + dy * dy);
                    float a = Mathf.Pow(Mathf.Clamp01(1f - d), power);
                    tex.SetPixel(x, y, new Color(1f, 1f, 1f, a));
                }
            }
            tex.Apply();
            File.WriteAllBytes(assetPath, tex.EncodeToPNG());
            UnityEngine.Object.DestroyImmediate(tex);
        }

        private static GameObject BuildMainMenuCamera(Vector3 fireCenter, Vector3 avgLogDir)
        {
            var camObj = new GameObject("Main Camera");
            camObj.tag = "MainCamera";
            var cam = camObj.AddComponent<Camera>();
            cam.fieldOfView = 34f;
            cam.nearClipPlane = 0.08f;
            cam.farClipPlane = 70f;
            cam.backgroundColor = new Color(0.012f, 0.016f, 0.026f, 1f);
            cam.clearFlags = CameraClearFlags.SolidColor;

            var camData = camObj.AddComponent<UniversalAdditionalCameraData>();
            camData.renderPostProcessing = true;
            // Use MSAA 4x from URP Pipeline Asset; avoid SMAA which corrupts URP 17 Forward+ DepthNormals/SSAO buffers
            camData.antialiasing = AntialiasingMode.None;

            // Cinematic AAA menu framing: lower firepit-rim viewpoint (~0.56m) and slightly tighter crop closer to reference
            camObj.transform.position = fireCenter - avgLogDir * 2.45f + Vector3.up * 0.56f;
            camObj.transform.LookAt(fireCenter + avgLogDir * 0.72f + Vector3.up * 0.68f);
            camObj.AddComponent<CampfireCameraFloat>();
            return camObj;
        }

        private static void BuildPostProcessingVolume()
        {
            var profile = ScriptableObject.CreateInstance<VolumeProfile>();
            AssetDatabase.CreateAsset(profile, VolumePath);

            var tonemapping = profile.Add<Tonemapping>(true);
            tonemapping.mode.value = TonemappingMode.ACES;

            var bloom = profile.Add<Bloom>(true);
            bloom.threshold.value = 1.65f;
            bloom.intensity.value = 0.28f;
            bloom.scatter.value = 0.65f;
            bloom.highQualityFiltering.value = true;

            var dof = profile.Add<DepthOfField>(true);
            dof.mode.value = DepthOfFieldMode.Bokeh;
            dof.focusDistance.value = 3.35f;
            dof.focalLength.value = 44f;
            dof.aperture.value = 4.0f;

            var splitToning = profile.Add<SplitToning>(true);
            splitToning.shadows.value = new Color(0.42f, 0.50f, 0.65f, 1f);
            splitToning.highlights.value = new Color(1.0f, 0.86f, 0.72f, 1f);
            splitToning.balance.value = 8f;

            var colorAdj = profile.Add<ColorAdjustments>(true);
            colorAdj.postExposure.value = 0.22f;
            colorAdj.contrast.value = 12f;
            colorAdj.saturation.value = 6f;

            var grain = profile.Add<FilmGrain>(true);
            grain.type.value = FilmGrainLookup.Thin1;
            grain.intensity.value = 0.12f;
            grain.response.value = 0.8f;

            var vignette = profile.Add<Vignette>(true);
            vignette.intensity.value = 0.26f;
            vignette.smoothness.value = 0.48f;

            EditorUtility.SetDirty(profile);

            var volObj = new GameObject("MainMenuGlobalVolume");
            var vol = volObj.AddComponent<Volume>();
            vol.isGlobal = true;
            vol.sharedProfile = profile;
        }

        [MenuItem("Sleeping Calamity/Capture Multi-Angle Renders")]
        public static void CaptureAnglesOnly()
        {
            var scene = EditorSceneManager.OpenScene(ScenePath, OpenSceneMode.Single);
            var frontCam = GameObject.Find("Main Camera")?.GetComponent<Camera>();
            var backCam = GameObject.Find("BackInspectionCamera")?.GetComponent<Camera>();
            var charRoots = new Dictionary<int, GameObject>();
            for (int i = 1; i <= 4; i++)
            {
                var go = GameObject.Find($"Character_{i}");
                if (go != null) charRoots[i] = go;
            }
            var pit = GameObject.Find("CampfirePit");
            var logs = GameObject.Find("SittingLogs");
            Vector3 fireCenter = pit != null ? GetFireCenter(pit) : new Vector3(0f, 0.03f, 0f);
            Vector3 avgLogDir = Vector3.zero;
            if (logs != null)
            {
                foreach (var kv in GetLogCenters(logs)) avgLogDir += (kv.Value - fireCenter);
                avgLogDir.y = 0f;
                if (avgLogDir.sqrMagnitude > 0.001f) avgLogDir.Normalize();
            }
            if (avgLogDir.sqrMagnitude < 0.001f) avgLogDir = Vector3.forward;
            CaptureUnityVerificationViews(frontCam, backCam, charRoots, fireCenter, avgLogDir);
        }

        private static void CaptureUnityVerificationViews(
            Camera frontCam,
            Camera backCam,
            Dictionary<int, GameObject> charRoots,
            Vector3 fireCenter,
            Vector3 avgLogDir)
        {
            string outDir = Path.GetFullPath(Path.Combine(Application.dataPath, "../Reference/main_menu"));
            Directory.CreateDirectory(outDir);

            // Advance particles & render motion comparison frame at t+1.2s to verify flicker & flame tongue separation in motion
            foreach (var ps in UnityEngine.Object.FindObjectsByType<ParticleSystem>())
            {
                ps.Simulate(1.5f, true, true);
            }

            RenderCameraToPng(frontCam, 1280, 720, Path.Combine(outDir, "unity_front_menu.png"));
            RenderCameraToPng(backCam, 1280, 720, Path.Combine(outDir, "unity_back_weapons.png"));

            foreach (var ps in UnityEngine.Object.FindObjectsByType<ParticleSystem>())
            {
                ps.Simulate(1.2f, true, false);
            }
            RenderCameraToPng(frontCam, 1280, 720, Path.Combine(outDir, "unity_front_motion_t2.png"));

            // Additional Multi-Angle Inspection Cameras for Neon Critique
            Vector3 campRight = Vector3.Cross(Vector3.up, avgLogDir).normalized;
            var angleSpecs = new (string file, Vector3 pos, Vector3 lookAt, float fov)[]
            {
                ("unity_angle_left_3q.png",   fireCenter - avgLogDir * 2.55f - campRight * 2.55f + Vector3.up * 1.15f, fireCenter + avgLogDir * 0.65f + Vector3.up * 0.72f, 40f),
                ("unity_angle_right_3q.png",  fireCenter - avgLogDir * 2.55f + campRight * 2.55f + Vector3.up * 1.15f, fireCenter + avgLogDir * 0.65f + Vector3.up * 0.72f, 40f),
                ("unity_angle_high_camp.png", fireCenter - avgLogDir * 4.20f + campRight * 0.65f + Vector3.up * 2.65f, fireCenter + avgLogDir * 0.75f + Vector3.up * 0.45f, 42f),
                ("unity_angle_pit_detail.png",fireCenter - avgLogDir * 1.85f + Vector3.up * 0.62f,                     fireCenter + avgLogDir * 0.45f + Vector3.up * 0.35f, 38f),
            };
            foreach (var (file, pos, lookAt, fov) in angleSpecs)
            {
                var aObj = new GameObject("TempAngleCam");
                var aCam = aObj.AddComponent<Camera>();
                aCam.fieldOfView = fov;
                aCam.nearClipPlane = 0.05f;
                aCam.farClipPlane = 70f;
                aCam.backgroundColor = frontCam != null ? frontCam.backgroundColor : new Color(0.012f, 0.016f, 0.028f, 1f);
                aCam.clearFlags = CameraClearFlags.SolidColor;
                aObj.AddComponent<UniversalAdditionalCameraData>().renderPostProcessing = true;
                aObj.transform.position = pos;
                aObj.transform.LookAt(lookAt);
                RenderCameraToPng(aCam, 1280, 720, Path.Combine(outDir, file));
                UnityEngine.Object.DestroyImmediate(aObj);
            }

            // Close-up Char1..Char4 in Unity URP (disable distant DoF temporarily so 0.70m closeups stay razor sharp)
            var vol = UnityEngine.Object.FindAnyObjectByType<Volume>();
            DepthOfField sceneDof = null;
            if (vol != null && vol.sharedProfile != null) vol.sharedProfile.TryGet(out sceneDof);
            bool prevDofState = sceneDof != null && sceneDof.active;
            if (sceneDof != null) sceneDof.active = false;

            for (int idx = 1; idx <= 4; idx++)
            {
                if (!charRoots.TryGetValue(idx, out var ch) || ch == null) continue;
                string tag = $"char{idx}";
                Transform cHead = FindChildRecursive(ch.transform, "Head");
                Transform lEye = FindChildRecursive(ch.transform, "Left_Eye");
                Transform rEye = FindChildRecursive(ch.transform, "Right_Eye");
                if (cHead != null && lEye != null && rEye != null)
                {
                    var closeObj = new GameObject("TempCloseCam");
                    var closeCam = closeObj.AddComponent<Camera>();
                    closeCam.fieldOfView = 24f;
                    closeCam.nearClipPlane = 0.05f;
                    closeCam.backgroundColor = frontCam.backgroundColor;
                    closeCam.clearFlags = CameraClearFlags.SolidColor;
                    closeObj.AddComponent<UniversalAdditionalCameraData>().renderPostProcessing = true;

                    Vector3 eyeMid = (lEye.position + rEye.position) * 0.5f;
                    Vector3 leftVec = (lEye.position - rEye.position);
                    Vector3 faceFwd = Vector3.Cross(Vector3.up, leftVec.normalized).normalized;
                    Vector3 lookTarget = eyeMid - Vector3.up * 0.02f;
                    closeObj.transform.position = lookTarget + faceFwd * 0.70f + Vector3.up * 0.03f;
                    closeObj.transform.LookAt(lookTarget);

                    RenderCharWithBakedBlink(closeCam, ch, 0f, 512, 512, Path.Combine(outDir, $"unity_{tag}_open.png"));
                    if (idx <= 2)
                    {
                        RenderCharWithBakedBlink(closeCam, ch, 50f, 512, 512, Path.Combine(outDir, $"unity_{tag}_midblink.png"));
                        RenderCharWithBakedBlink(closeCam, ch, 100f, 512, 512, Path.Combine(outDir, $"unity_{tag}_blink.png"));
                    }
                    UnityEngine.Object.DestroyImmediate(closeObj);
                }
            }
            if (sceneDof != null) sceneDof.active = prevDofState;

            // Neutral Studio Light verification pass (confirms lids, hands, boots & meshes free of firelight tint!)
            RenderNeutralLightVerificationViews(frontCam, backCam, charRoots, outDir);
        }

        private static void RenderNeutralLightVerificationViews(
            Camera frontCam,
            Camera backCam,
            Dictionary<int, GameObject> charRoots,
            string outDir)
        {
            var disabledLights = new List<(Light l, bool wasEnabled)>();
            foreach (var l in UnityEngine.Object.FindObjectsByType<Light>())
            {
                disabledLights.Add((l, l.enabled));
                l.enabled = false;
            }
            var disabledPss = new List<(ParticleSystem ps, bool wasActive)>();
            foreach (var ps in UnityEngine.Object.FindObjectsByType<ParticleSystem>())
            {
                disabledPss.Add((ps, ps.gameObject.activeSelf));
                ps.gameObject.SetActive(false);
            }

            Color prevSky = RenderSettings.ambientSkyColor;
            Color prevEq = RenderSettings.ambientEquatorColor;
            Color prevGnd = RenderSettings.ambientGroundColor;
            RenderSettings.ambientSkyColor = new Color(0.32f, 0.34f, 0.38f);
            RenderSettings.ambientEquatorColor = new Color(0.26f, 0.27f, 0.29f);
            RenderSettings.ambientGroundColor = new Color(0.18f, 0.18f, 0.18f);

            var keyObj = new GameObject("TempNeutralKey");
            keyObj.transform.rotation = Quaternion.Euler(32f, 24f, 0f);
            var nKey = keyObj.AddComponent<Light>();
            nKey.type = LightType.Directional;
            nKey.color = new Color(0.96f, 0.96f, 0.98f);
            nKey.intensity = 1.15f;

            var fillObj = new GameObject("TempNeutralBackFill");
            fillObj.transform.rotation = Quaternion.Euler(28f, -155f, 0f);
            var nFill = fillObj.AddComponent<Light>();
            nFill.type = LightType.Directional;
            nFill.color = new Color(0.90f, 0.92f, 0.98f);
            nFill.intensity = 0.65f;

            RenderCameraToPng(frontCam, 1280, 720, Path.Combine(outDir, "neutral_front.png"));
            RenderCameraToPng(backCam, 1280, 720, Path.Combine(outDir, "neutral_back.png"));

            var volN = UnityEngine.Object.FindAnyObjectByType<Volume>();
            DepthOfField nDof = null;
            if (volN != null && volN.sharedProfile != null) volN.sharedProfile.TryGet(out nDof);
            bool prevNDof = nDof != null && nDof.active;
            if (nDof != null) nDof.active = false;

            for (int idx = 1; idx <= 2; idx++)
            {
                if (!charRoots.TryGetValue(idx, out var ch) || ch == null) continue;
                Transform lEye = FindChildRecursive(ch.transform, "Left_Eye");
                Transform rEye = FindChildRecursive(ch.transform, "Right_Eye");
                if (lEye != null && rEye != null)
                {
                    var closeObj = new GameObject("TempNeutralCloseCam");
                    var closeCam = closeObj.AddComponent<Camera>();
                    closeCam.fieldOfView = 24f;
                    closeCam.nearClipPlane = 0.05f;
                    closeCam.backgroundColor = new Color(0.16f, 0.17f, 0.19f, 1f);
                    closeCam.clearFlags = CameraClearFlags.SolidColor;
                    closeObj.AddComponent<UniversalAdditionalCameraData>().renderPostProcessing = true;
                    Vector3 eyeMid = (lEye.position + rEye.position) * 0.5f;
                    Vector3 faceFwd = Vector3.Cross(Vector3.up, (lEye.position - rEye.position).normalized).normalized;
                    Vector3 lookTarget = eyeMid - Vector3.up * 0.02f;
                    closeObj.transform.position = lookTarget + faceFwd * 0.70f + Vector3.up * 0.03f;
                    closeObj.transform.LookAt(lookTarget);
                    RenderCharWithBakedBlink(closeCam, ch, 100f, 512, 512, Path.Combine(outDir, $"neutral_char{idx}_blink.png"));
                    UnityEngine.Object.DestroyImmediate(closeObj);
                }
            }
            if (nDof != null) nDof.active = prevNDof;

            UnityEngine.Object.DestroyImmediate(keyObj);
            UnityEngine.Object.DestroyImmediate(fillObj);
            RenderSettings.ambientSkyColor = prevSky;
            RenderSettings.ambientEquatorColor = prevEq;
            RenderSettings.ambientGroundColor = prevGnd;
            foreach (var (ps, wasActive) in disabledPss) ps.gameObject.SetActive(wasActive);
            foreach (var (l, wasEnabled) in disabledLights) l.enabled = wasEnabled;
        }

        private static void RenderCharWithBakedBlink(Camera cam, GameObject charObj, float weight, int w, int h, string outPath)
        {
            SetBlinkOnChar(charObj, weight);
            var tempObjs = new List<GameObject>();
            var tempMeshes = new List<Mesh>();
            var hiddenSmrs = new List<SkinnedMeshRenderer>();

            // In Edit Mode, Camera.Render() does not trigger GPU/CPU blendshape skinning reliably,
            // so temporarily bake each eyelid SMR with active blendshape weights into a MeshRenderer.
            foreach (var smr in charObj.GetComponentsInChildren<SkinnedMeshRenderer>(true))
            {
                if (smr.sharedMesh == null || smr.sharedMesh.blendShapeCount == 0) continue;
                var baked = new Mesh();
                smr.BakeMesh(baked, true);
                var tmp = new GameObject("TempBakedBlink_" + smr.name);
                tmp.transform.position = smr.transform.position;
                tmp.transform.rotation = smr.transform.rotation;
                tmp.transform.localScale = Vector3.one;
                tmp.AddComponent<MeshFilter>().sharedMesh = baked;
                tmp.AddComponent<MeshRenderer>().sharedMaterials = smr.sharedMaterials;
                smr.enabled = false;
                tempObjs.Add(tmp);
                tempMeshes.Add(baked);
                hiddenSmrs.Add(smr);
            }

            RenderCameraToPng(cam, w, h, outPath);

            foreach (var smr in hiddenSmrs) smr.enabled = true;
            foreach (var go in tempObjs) UnityEngine.Object.DestroyImmediate(go);
            foreach (var m in tempMeshes) UnityEngine.Object.DestroyImmediate(m);
            SetBlinkOnChar(charObj, 0f);
        }

        private static void SetBlinkOnChar(GameObject charObj, float weight)
        {
            foreach (var smr in charObj.GetComponentsInChildren<SkinnedMeshRenderer>(true))
            {
                if (smr.sharedMesh == null) continue;
                int count = smr.sharedMesh.blendShapeCount;
                if (count > 0)
                {
                    Debug.Log($"[BuildCampfire] {charObj.name}/{smr.name} blendShapeCount={count}");
                }
                int l = smr.sharedMesh.GetBlendShapeIndex("EyeBlink_L");
                int r = smr.sharedMesh.GetBlendShapeIndex("EyeBlink_R");
                if (l >= 0) smr.SetBlendShapeWeight(l, weight);
                if (r >= 0) smr.SetBlendShapeWeight(r, weight);
                if (l >= 0 || r >= 0)
                {
                    smr.updateWhenOffscreen = true;
                    smr.enabled = false;
                    smr.enabled = true;
                }
            }
        }

        private static void RenderCameraToPng(Camera cam, int width, int height, string path)
        {
            bool prevAsync = ShaderUtil.allowAsyncCompilation;
            ShaderUtil.allowAsyncCompilation = false;
            var rt = new RenderTexture(width, height, 24, RenderTextureFormat.ARGB32);
            var prevTarget = cam.targetTexture;
            var prevActive = RenderTexture.active;
            bool wasEnabled = cam.enabled;
            cam.enabled = true;
            cam.targetTexture = rt;
            // Warm up URP DepthNormals / SSAO / SkinnedMesh buffers before final pixel capture
            cam.Render();
            cam.Render();

            RenderTexture.active = rt;
            var tex = new Texture2D(width, height, TextureFormat.RGBA32, false);
            tex.ReadPixels(new Rect(0, 0, width, height), 0, 0);
            tex.Apply();
            File.WriteAllBytes(path, tex.EncodeToPNG());

            cam.targetTexture = prevTarget;
            cam.enabled = wasEnabled;
            RenderTexture.active = prevActive;
            ShaderUtil.allowAsyncCompilation = prevAsync;
            UnityEngine.Object.DestroyImmediate(tex);
            rt.Release();
            UnityEngine.Object.DestroyImmediate(rt);
        }

        private static Transform FindChildRecursive(Transform root, string targetName)
        {
            if (root.name == targetName) return root;
            for (int i = 0; i < root.childCount; i++)
            {
                var found = FindChildRecursive(root.GetChild(i), targetName);
                if (found != null) return found;
            }
            return null;
        }

        private static Bounds GetHierarchyBounds(GameObject root)
        {
            var renderers = root.GetComponentsInChildren<Renderer>(true);
            if (renderers.Length == 0) return new Bounds(root.transform.position, Vector3.one * 0.2f);
            Bounds b = renderers[0].bounds;
            for (int i = 1; i < renderers.Length; i++) b.Encapsulate(renderers[i].bounds);
            return b;
        }

        private static string SanitizeName(string s)
        {
            foreach (char c in Path.GetInvalidFileNameChars()) s = s.Replace(c, '_');
            return s.Replace(' ', '_');
        }
    }
}
