using UnityEngine;

namespace SleepingCalamity.MainMenu
{
    /// <summary>
    /// Subtle, slow main-menu camera drift for cinematic depth without distracting from UI.
    /// </summary>
    public class CampfireCameraFloat : MonoBehaviour
    {
        [SerializeField] private float positionAmplitude = 0.018f;
        [SerializeField] private float rotationAmplitudeDeg = 0.25f;
        [SerializeField] private float driftSpeed = 0.18f;

        private Vector3 _basePosition;
        private Quaternion _baseRotation;

        private void Awake()
        {
            _basePosition = transform.localPosition;
            _baseRotation = transform.localRotation;
        }

        private void Update()
        {
            float t = Time.time * driftSpeed;
            float dx = (Mathf.PerlinNoise(t, 2.1f) - 0.5f) * 2f * positionAmplitude;
            float dy = (Mathf.PerlinNoise(t * 0.8f, 6.7f) - 0.5f) * 2f * (positionAmplitude * 0.6f);
            float rx = (Mathf.PerlinNoise(t * 0.9f, 11.3f) - 0.5f) * 2f * rotationAmplitudeDeg;
            float ry = (Mathf.PerlinNoise(t * 0.7f, 19.5f) - 0.5f) * 2f * rotationAmplitudeDeg;

            transform.localPosition = _basePosition + new Vector3(dx, dy, 0f);
            transform.localRotation = _baseRotation * Quaternion.Euler(rx, ry, 0f);
        }
    }
}
