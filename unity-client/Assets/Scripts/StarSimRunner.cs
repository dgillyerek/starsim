using System;
using System.Collections.Generic;
using System.Runtime.InteropServices;
using UnityEngine;

namespace StarSim
{
    /// Attach to a GameObject in a Unity URP scene alongside the imported `sector09.glb`
    /// and the 10 character `.glb` prefabs from `Assets/Models/`.
    public class StarSimRunner : MonoBehaviour
    {
        public uint playerFaction = 0; // 0=Vanguard, 1=Axiom, 2=Xenovir
        public uint enemyFaction = 2;
        public GameObject[] unitPrefabs = new GameObject[10];

        private const float TickSec = 1f / 60f;
        private float _accum;
        private float[] _unitBuf = new float[256 * StarSimNative.UnitStride];
        private readonly Dictionary<int, GameObject> _views = new Dictionary<int, GameObject>();
        private readonly HashSet<int> _aliveScratch = new HashSet<int>();

        void Start()
        {
            StarSimNative.sim_init_matchup(playerFaction, enemyFaction, 1337);
        }

        void Update()
        {
            _accum += Mathf.Min(Time.deltaTime, 0.1f);
            while (_accum >= TickSec)
            {
                StarSimNative.sim_step();
                _accum -= TickSec;
            }

            float alpha = Mathf.Clamp01(_accum / TickSec);
            SyncUnits(alpha);
        }

        private void SyncUnits(float alpha)
        {
            int count = (int)StarSimNative.sim_get_units_count();
            int needed = count * StarSimNative.UnitStride;
            if (_unitBuf.Length < needed)
            {
                _unitBuf = new float[needed];
            }

            IntPtr ptr = StarSimNative.sim_get_units_ptr();
            if (count > 0 && ptr != IntPtr.Zero)
            {
                Marshal.Copy(ptr, _unitBuf, 0, needed);
            }

            _aliveScratch.Clear();
            for (int i = 0; i < count; i++)
            {
                int off = i * StarSimNative.UnitStride;
                int id = Mathf.RoundToInt(_unitBuf[off]);
                int kind = Mathf.RoundToInt(_unitBuf[off + 2]);
                float x = _unitBuf[off + 3];
                float y = _unitBuf[off + 4];
                float z = _unitBuf[off + 5];
                float px = _unitBuf[off + 6];
                float py = _unitBuf[off + 7];
                float pz = _unitBuf[off + 8];
                float facingRad = _unitBuf[off + 9];

                _aliveScratch.Add(id);
                if (!_views.TryGetValue(id, out var go))
                {
                    var prefab = kind >= 0 && kind < unitPrefabs.Length ? unitPrefabs[kind] : null;
                    go = prefab != null ? Instantiate(prefab) : GameObject.CreatePrimitive(PrimitiveType.Capsule);
                    go.name = $"Unit_{id}_Kind{kind}";
                    _views[id] = go;
                }

                float ix = Mathf.Lerp(px, x, alpha);
                float iy = Mathf.Lerp(py, y, alpha);
                float iz = Mathf.Lerp(pz, z, alpha);
                go.transform.position = new Vector3(ix, iz, iy);
                go.transform.rotation = Quaternion.Euler(0f, -facingRad * Mathf.Rad2Deg, 0f);
            }

            var toRemove = new List<int>();
            foreach (var kv in _views)
            {
                if (!_aliveScratch.Contains(kv.Key))
                {
                    Destroy(kv.Value);
                    toRemove.Add(kv.Key);
                }
            }
            foreach (int id in toRemove)
            {
                _views.Remove(id);
            }
        }
    }
}
