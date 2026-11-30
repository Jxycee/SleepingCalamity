using UnityEngine;

namespace SleepingCalamity.MainMenu
{
    /// <summary>
    /// Adds a gentle night-breeze sway to the planted lantern staff or hanging lantern light.
    /// </summary>
    public class LanternSway : MonoBehaviour
    {
        [SerializeField] private float swayAngleDeg = 1.8f;
        [SerializeField] private float swaySpeed = 1.35f;
        [SerializeField] private float seed = 5.4f;

        private Quaternion _baseRotation;

        private void Awake()
        {
            _baseRotation = transform.localRotation;
        }

        private void Update()
        {
            float t = Time.time * swaySpeed;
            float rx = (Mathf.PerlinNoise(t, seed) - 0.5f) * 2f * swayAngleDeg;
            float rz = (Mathf.PerlinNoise(t * 0.8f, seed + 9.2f) - 0.5f) * 2f * swayAngleDeg;
            transform.localRotation = _baseRotation * Quaternion.Euler(rx, 0f, rz);
        }
    }
}
