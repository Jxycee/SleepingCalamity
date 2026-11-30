using UnityEngine;

namespace SleepingCalamity.MainMenu
{
    /// <summary>
    /// Layers subtle breathing, torso sway, and lifelike head glances in LateUpdate
    /// on top of the character's seated base animation pose.
    /// </summary>
    public class CharacterIdleMotion : MonoBehaviour
    {
        [Header("Identity / Phase")]
        [SerializeField] private float phaseOffset = 0f;

        [Header("Breathing")]
        [SerializeField] private float breathFrequencyHz = 0.24f;
        [SerializeField] private float chestBreathPitchDeg = 1.6f;
        [SerializeField] private float shoulderBreathDeg = 0.9f;

        [Header("Subtle Weight Shift & Head Look")]
        [SerializeField] private float spineSwayYawDeg = 1.1f;
        [SerializeField] private float headYawRangeDeg = 4.5f;
        [SerializeField] private float headPitchRangeDeg = 2.5f;
        [SerializeField] private float headRollRangeDeg = 1.4f;
        [SerializeField] private float headLookSpeed = 0.22f;
        [SerializeField] private float headMotionScale = 1.0f;

        private Transform _spine;
        private Transform _chest;
        private Transform _upperChest;
        private Transform _neck;
        private Transform _head;
        private Transform _leftShoulder;
        private Transform _rightShoulder;

        private void Awake()
        {
            _spine = FindBone("Spine");
            _chest = FindBone("Chest");
            _upperChest = FindBone("UpperChest");
            _neck = FindBone("Neck");
            _head = FindBone("Head");
            _leftShoulder = FindBone("Left_Shoulder");
            _rightShoulder = FindBone("Right_Shoulder");

            if (Mathf.Approximately(phaseOffset, 0f))
            {
                phaseOffset = Random.Range(0f, 100f);
            }
        }

        private Transform FindBone(string boneName)
        {
            foreach (var t in GetComponentsInChildren<Transform>(true))
            {
                if (t.name == boneName) return t;
            }
            return null;
        }

        private void LateUpdate()
        {
            float t = Time.time + phaseOffset;

            // Smooth breathing cycle (inhale slightly quicker than exhale)
            float rawWave = Mathf.Sin(t * breathFrequencyHz * Mathf.PI * 2f);
            float breath = 0.5f + 0.5f * rawWave;
            float breathCentered = breath - 0.5f;

            // Subtle torso sway using multi-octave Perlin noise
            float swayYaw = (Mathf.PerlinNoise(t * 0.14f, 1.3f) - 0.5f) * 2f * spineSwayYawDeg;
            float swayRoll = (Mathf.PerlinNoise(t * 0.11f, 7.9f) - 0.5f) * 1.2f;

            if (_spine != null)
            {
                _spine.localRotation *= Quaternion.Euler(breathCentered * chestBreathPitchDeg * 0.4f, swayYaw, swayRoll);
            }

            Transform breathChest = _upperChest != null ? _upperChest : _chest;
            if (breathChest != null)
            {
                breathChest.localRotation *= Quaternion.Euler(-breathCentered * chestBreathPitchDeg, 0f, 0f);
            }

            if (_leftShoulder != null)
            {
                _leftShoulder.localRotation *= Quaternion.Euler(0f, 0f, breathCentered * shoulderBreathDeg);
            }
            if (_rightShoulder != null)
            {
                _rightShoulder.localRotation *= Quaternion.Euler(0f, 0f, -breathCentered * shoulderBreathDeg);
            }

            // Organic head glances (scaled for cheek-resting poses so fingers never clip head)
            float headYaw = (Mathf.PerlinNoise(t * headLookSpeed, 13.7f) - 0.5f) * 2f * headYawRangeDeg * headMotionScale;
            float headPitch = (Mathf.PerlinNoise(t * headLookSpeed * 0.85f, 29.1f) - 0.5f) * 2f * headPitchRangeDeg * headMotionScale;
            float headRoll = (Mathf.PerlinNoise(t * headLookSpeed * 0.65f, 41.3f) - 0.5f) * 2f * headRollRangeDeg * headMotionScale;

            if (_neck != null)
            {
                _neck.localRotation *= Quaternion.Euler(headPitch * 0.35f, headYaw * 0.35f, headRoll * 0.3f);
            }
            if (_head != null)
            {
                _head.localRotation *= Quaternion.Euler(headPitch * 0.65f, headYaw * 0.65f, headRoll * 0.7f);
            }
        }
    }
}
