using UnityEngine;

namespace SleepingCalamity.MainMenu
{
    /// <summary>
    /// Flickers the campfire Point Light intensity, color warmth, and position subtly
    /// to simulate a roaring fire illuminating the party.
    /// </summary>
    [RequireComponent(typeof(Light))]
    public class CampfireLightFlicker : MonoBehaviour
    {
        [Header("Intensity")]
        [SerializeField] private float baseIntensity = 6.8f;
        [SerializeField] private float flickerAmplitude = 1.6f;
        [SerializeField] private float primarySpeed = 7.5f;
        [SerializeField] private float surgeSpeed = 2.1f;

        [Header("Color & Motion")]
        [SerializeField] private Color coolFlameColor = new Color(1.0f, 0.50f, 0.24f);
        [SerializeField] private Color hotFlameColor = new Color(1.0f, 0.68f, 0.38f);
        [SerializeField] private float positionJitterRadius = 0.045f;
        [SerializeField] private float seed = 17.3f;

        private Light _light;
        private Vector3 _originLocalPos;

        private void Awake()
        {
            _light = GetComponent<Light>();
            _originLocalPos = transform.localPosition;
        }

        private void Update()
        {
            float t = Time.time;
            float fast = Mathf.PerlinNoise(t * primarySpeed, seed);
            float slow = Mathf.PerlinNoise(t * surgeSpeed, seed + 19.7f);
            float combined = fast * 0.65f + slow * 0.35f; // 0..1

            _light.intensity = Mathf.Max(1f, baseIntensity + (combined - 0.45f) * 2f * flickerAmplitude);
            _light.color = Color.Lerp(coolFlameColor, hotFlameColor, combined);

            float jx = (Mathf.PerlinNoise(t * 5.2f, seed + 3.1f) - 0.5f) * 2f * positionJitterRadius;
            float jy = (Mathf.PerlinNoise(t * 6.0f, seed + 11.4f) - 0.5f) * 2f * positionJitterRadius;
            float jz = (Mathf.PerlinNoise(t * 4.8f, seed + 23.9f) - 0.5f) * 2f * positionJitterRadius;
            transform.localPosition = _originLocalPos + new Vector3(jx, jy, jz);
        }
    }
}
