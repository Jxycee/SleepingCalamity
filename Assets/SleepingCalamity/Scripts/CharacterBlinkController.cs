using System.Collections.Generic;
using UnityEngine;

namespace SleepingCalamity.MainMenu
{
    /// <summary>
    /// Drives natural, randomized eyelid blinking on any SkinnedMeshRenderer
    /// containing EyeBlink_L and EyeBlink_R blendshapes.
    /// </summary>
    public class CharacterBlinkController : MonoBehaviour
    {
        [Header("Blink Timing")]
        [SerializeField] private float minIntervalSeconds = 2.4f;
        [SerializeField] private float maxIntervalSeconds = 5.8f;
        [SerializeField] private float closeDuration = 0.065f;
        [SerializeField] private float holdClosedDuration = 0.030f;
        [SerializeField] private float openDuration = 0.115f;
        [SerializeField, Range(0f, 1f)] private float doubleBlinkChance = 0.18f;
        [SerializeField] private float maxBlendWeight = 100f;

        private struct BlinkTarget
        {
            public SkinnedMeshRenderer Renderer;
            public int LeftIndex;
            public int RightIndex;
        }

        private readonly List<BlinkTarget> _targets = new List<BlinkTarget>();
        private float _nextBlinkTimer;
        private float _blinkElapsed = -1f;
        private bool _pendingDoubleBlink;

        private void Awake()
        {
            RefreshTargets();
            _nextBlinkTimer = Random.Range(0.4f, maxIntervalSeconds);
        }

        public void RefreshTargets()
        {
            _targets.Clear();
            foreach (var smr in GetComponentsInChildren<SkinnedMeshRenderer>(true))
            {
                if (smr.sharedMesh == null) continue;
                int leftIdx = smr.sharedMesh.GetBlendShapeIndex("EyeBlink_L");
                int rightIdx = smr.sharedMesh.GetBlendShapeIndex("EyeBlink_R");
                if (leftIdx >= 0 || rightIdx >= 0)
                {
                    _targets.Add(new BlinkTarget
                    {
                        Renderer = smr,
                        LeftIndex = leftIdx,
                        RightIndex = rightIdx
                    });
                }
            }
        }

        private void Update()
        {
            if (_targets.Count == 0) return;

            if (_blinkElapsed < 0f)
            {
                _nextBlinkTimer -= Time.deltaTime;
                if (_nextBlinkTimer <= 0f)
                {
                    _blinkElapsed = 0f;
                    _pendingDoubleBlink = !_pendingDoubleBlink && Random.value < doubleBlinkChance;
                }
                return;
            }

            _blinkElapsed += Time.deltaTime;
            float totalDuration = closeDuration + holdClosedDuration + openDuration;
            float weight01;

            if (_blinkElapsed < closeDuration)
            {
                float t = Mathf.Clamp01(_blinkElapsed / Mathf.Max(0.001f, closeDuration));
                weight01 = t * t; // fast ease-in close
            }
            else if (_blinkElapsed < closeDuration + holdClosedDuration)
            {
                weight01 = 1f;
            }
            else if (_blinkElapsed < totalDuration)
            {
                float t = Mathf.Clamp01((_blinkElapsed - closeDuration - holdClosedDuration) / Mathf.Max(0.001f, openDuration));
                weight01 = 1f - (1f - (1f - t) * (1f - t)); // smooth ease-out open
            }
            else
            {
                weight01 = 0f;
                _blinkElapsed = -1f;
                _nextBlinkTimer = _pendingDoubleBlink
                    ? Random.Range(0.08f, 0.16f)
                    : Random.Range(minIntervalSeconds, maxIntervalSeconds);
            }

            ApplyWeight(weight01 * maxBlendWeight);
        }

        private void ApplyWeight(float weight)
        {
            for (int i = 0; i < _targets.Count; i++)
            {
                var target = _targets[i];
                if (target.Renderer == null) continue;
                if (target.LeftIndex >= 0) target.Renderer.SetBlendShapeWeight(target.LeftIndex, weight);
                if (target.RightIndex >= 0) target.Renderer.SetBlendShapeWeight(target.RightIndex, weight);
            }
        }
    }
}
