using System;
using System.Collections.Generic;
using System.Runtime.InteropServices;
using UnityEngine;

namespace StarSim
{
    /// Attach to a GameObject in a Unity URP scene alongside the imported `sector09.glb`
    /// and the character + faction building + resource node `.glb` prefabs from `Assets/Models/`.
    public class StarSimRunner : MonoBehaviour
    {
        public uint playerFaction = 0; // 0=Vanguard, 1=Axiom, 2=Xenovir
        public uint enemyFaction = 2;
        public GameObject[] unitPrefabs = new GameObject[19];
        /// Indexed by BuildingKind: 0=CommandHQ, 1=SiphonPylon, 2=BloomTendril, 3=DropArmory, 4=StriderGantry,
        /// 5=ChassisCompiler, 6=SingularityForge, 7=GestationPolyp, 8=ChrysalisPit,
        /// 9=AxiomSentinel, 10=VanguardBastion, 11=XenovirSpine,
        /// 12=VanguardSupplyDepot, 13=AxiomSupplyCapacitor, 14=XenovirSupplyNode.
        /// Vanguard: vanguard_hq_ares_lander, vanguard_t12_drop_armory, vanguard_t3_strider_gantry.
        /// Axiom production: axiom_t12_chassis_compiler, axiom_t3_singularity_forge.
        /// Xenovir production: xenovir_t12_gestation_polyp, xenovir_t3_chrysalis_pit.
        public GameObject[] buildingPrefabs = new GameObject[15];
        /// Faction Command HQ models (CommandHQ is shared BuildingKind 0).
        public GameObject axiomHqPrefab;
        public GameObject xenovirHqPrefab;
        /// Indexed by ResourceKind: 0=Ferrite Alloy, 1=Plasma Flux, 2=Resonance Crystal.
        /// Prefabs: resource_ferrite_alloy, resource_plasma_flux, resource_resonance_crystal.
        public GameObject[] resourcePrefabs = new GameObject[3];

        // Fit each GLB's horizontal extent to the same target width the web client uses.
        private static readonly float[] UnitVisualScale =
        {
            1.349f, 1.089f, 1.311f, 0.268f, 1.071f, 1.066f, 0.391f,
            0.546f, 1.359f, 0.653f, 0.580f, 0.823f, 0.728f,
            0.620f, 1.051f, 1.335f, 0.569f, 0.867f, 0.439f,
        };

        private const float TickSec = 1f / 60f;
        private const float ResourceNodeBrightness = 1.15f;
        private float _accum;
        private float[] _unitBuf = new float[256 * StarSimNative.UnitStride];
        private float[] _buildingBuf = new float[32 * StarSimNative.BuildingStride];
        private float[] _resourceBuf = new float[40 * StarSimNative.ResourceStride];
        private readonly Dictionary<int, GameObject> _views = new Dictionary<int, GameObject>();
        private readonly Dictionary<int, GameObject> _buildingViews = new Dictionary<int, GameObject>();
        private readonly Dictionary<int, GameObject> _resourceViews = new Dictionary<int, GameObject>();
        private readonly HashSet<int> _aliveScratch = new HashSet<int>();
        private readonly HashSet<int> _aliveBuildings = new HashSet<int>();
        private readonly HashSet<int> _aliveResources = new HashSet<int>();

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
            SyncBuildings();
            SyncResources();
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
                    if (prefab != null && kind >= 0 && kind < UnitVisualScale.Length)
                    {
                        go.transform.localScale = Vector3.one * UnitVisualScale[kind];
                    }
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

        private void SyncBuildings()
        {
            int count = (int)StarSimNative.sim_get_buildings_count();
            int needed = count * StarSimNative.BuildingStride;
            if (_buildingBuf.Length < needed)
            {
                _buildingBuf = new float[needed];
            }

            IntPtr ptr = StarSimNative.sim_get_buildings_ptr();
            if (count > 0 && ptr != IntPtr.Zero)
            {
                Marshal.Copy(ptr, _buildingBuf, 0, needed);
            }

            _aliveBuildings.Clear();
            for (int i = 0; i < count; i++)
            {
                int off = i * StarSimNative.BuildingStride;
                int id = Mathf.RoundToInt(_buildingBuf[off]);
                int team = Mathf.RoundToInt(_buildingBuf[off + 1]);
                int faction = Mathf.RoundToInt(_buildingBuf[off + 2]);
                int kind = Mathf.RoundToInt(_buildingBuf[off + 3]);
                float x = _buildingBuf[off + 4];
                float y = _buildingBuf[off + 5];
                float z = _buildingBuf[off + 6];
                float radius = _buildingBuf[off + 7];

                _aliveBuildings.Add(id);
                if (!_buildingViews.TryGetValue(id, out var go))
                {
                    GameObject prefab = null;
                    if (kind == StarSimNative.BuildingCommandHQ)
                    {
                        if (faction == 1) prefab = axiomHqPrefab;
                        else if (faction == 2) prefab = xenovirHqPrefab;
                        else if (buildingPrefabs != null && buildingPrefabs.Length > 0) prefab = buildingPrefabs[0];
                    }
                    else if (buildingPrefabs != null && kind >= 0 && kind < buildingPrefabs.Length)
                    {
                        prefab = buildingPrefabs[kind];
                    }
                    go = prefab != null ? Instantiate(prefab) : GameObject.CreatePrimitive(PrimitiveType.Cube);
                    go.name = $"Building_{id}_Kind{kind}";
                    _buildingViews[id] = go;
                }

                go.transform.position = new Vector3(x, z, y);
                // Normalized building GLBs face +X; west team looks toward the basin.
                float yaw = team == 0 ? 0f : 180f;
                go.transform.rotation = Quaternion.Euler(0f, yaw, 0f);
                go.transform.localScale = Vector3.one * radius;
            }

            var toRemove = new List<int>();
            foreach (var kv in _buildingViews)
            {
                if (!_aliveBuildings.Contains(kv.Key))
                {
                    Destroy(kv.Value);
                    toRemove.Add(kv.Key);
                }
            }
            foreach (int id in toRemove)
            {
                _buildingViews.Remove(id);
            }
        }

        private void SyncResources()
        {
            int count = (int)StarSimNative.sim_get_resources_count();
            int needed = count * StarSimNative.ResourceStride;
            if (_resourceBuf.Length < needed)
            {
                _resourceBuf = new float[needed];
            }

            IntPtr ptr = StarSimNative.sim_get_resources_ptr();
            if (count > 0 && ptr != IntPtr.Zero)
            {
                Marshal.Copy(ptr, _resourceBuf, 0, needed);
            }

            _aliveResources.Clear();
            for (int i = 0; i < count; i++)
            {
                int off = i * StarSimNative.ResourceStride;
                int id = Mathf.RoundToInt(_resourceBuf[off]);
                int kind = Mathf.RoundToInt(_resourceBuf[off + 1]);
                float x = _resourceBuf[off + 2];
                float y = _resourceBuf[off + 3];
                float z = _resourceBuf[off + 4];
                float radius = _resourceBuf[off + 5];
                float amountRatio = _resourceBuf[off + 6];

                if (amountRatio <= 0.001f)
                {
                    if (_resourceViews.TryGetValue(id, out var depleted))
                    {
                        depleted.SetActive(false);
                    }
                    continue;
                }

                _aliveResources.Add(id);
                if (!_resourceViews.TryGetValue(id, out var go))
                {
                    GameObject prefab = null;
                    if (resourcePrefabs != null && kind >= 0 && kind < resourcePrefabs.Length)
                    {
                        prefab = resourcePrefabs[kind];
                    }
                    go = prefab != null ? Instantiate(prefab) : GameObject.CreatePrimitive(PrimitiveType.Sphere);
                    go.name = $"Resource_{id}_Kind{kind}";
                    BrightenResourceNode(go);
                    _resourceViews[id] = go;
                }

                go.SetActive(true);
                go.transform.position = new Vector3(x, z, y);
                go.transform.rotation = Quaternion.identity;
                // Normalized GLBs have larger horizontal extent 2.0; shrink with remaining amount.
                float sc = radius * (0.45f + 0.55f * Mathf.Clamp01(amountRatio));
                go.transform.localScale = Vector3.one * sc;
            }

            var toRemove = new List<int>();
            foreach (var kv in _resourceViews)
            {
                if (!_aliveResources.Contains(kv.Key))
                {
                    Destroy(kv.Value);
                    toRemove.Add(kv.Key);
                }
            }
            foreach (int id in toRemove)
            {
                _resourceViews.Remove(id);
            }
        }

        private static void BrightenResourceNode(GameObject go)
        {
            foreach (var renderer in go.GetComponentsInChildren<Renderer>())
            {
                var mats = renderer.materials;
                for (int i = 0; i < mats.Length; i++)
                {
                    var mat = mats[i];
                    if (mat == null) continue;
                    if (mat.HasProperty("_BaseColor"))
                    {
                        var c = mat.GetColor("_BaseColor");
                        mat.SetColor("_BaseColor", c * ResourceNodeBrightness);
                    }
                    else if (mat.HasProperty("_Color"))
                    {
                        var c = mat.GetColor("_Color");
                        mat.SetColor("_Color", c * ResourceNodeBrightness);
                    }
                    if (mat.HasProperty("_EmissionColor"))
                    {
                        var e = mat.GetColor("_EmissionColor");
                        if (e.maxColorComponent > 0.001f)
                        {
                            mat.SetColor("_EmissionColor", e * ResourceNodeBrightness);
                        }
                    }
                }
                renderer.materials = mats;
            }
        }
    }
}
