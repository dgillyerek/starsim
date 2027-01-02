import * as THREE from 'three';
import { createPlateSkyMaterial } from './environment';
import {
  createWorldMarkerBillboardMaterial,
  createWorldMarkerRingMaterial,
  createWorldMarkerSpriteMaterial,
} from './worldMarkerShaders';
import {
  createBuildingHologramShader,
  createGrowthPulseShader,
} from '../buildingStates/shaders';
import {
  createAxiomHexScanShader,
  createAxiomVoronoiShader,
  createProgressArcShader,
  createRectProgressStripShader,
  createUnderGrateGlowShader,
  createVanguardBlueprintShader,
  createVanguardPrimerFrameShader,
  createVanguardFinishedArmorWarmupMaterial,
  applyVanguardDropPodHullPanels,
  createVanguardWeldSeamShader,
  createXenovirChrysalisShader,
  createXenovirPetalShader,
  createXenovirSplashCrownShader,
  createXenovirSplashJetShader,
  createXenovirWebbingShader,
} from '../constructionVfx/shaders';
import {
  createBeamMaterial,
  createBladeMaterial,
  createChoirRingMaterial,
  createCrackDecalMaterial,
  createFaradayDomeMaterial,
  createFireVolumeMaterial,
  createHexDomeMaterial,
  createPlasmaGlobMaterial as createT3PlasmaGlobMaterial,
  createRingBandMaterial,
  createSmokeVolumeMaterial,
  createStarburstMaterial,
  createTendrilMaterial,
  createTendrilTubeMaterial,
} from './t3Vfx/shaders';
import {
  createClawTrailMaterial,
  createCyanCrackMaterial,
  createCyanStarburstMaterial,
  createEnergyArcMaterial,
  createGoldOrbitMaterial,
  createActiveHexShieldMaterial,
  createHexShieldMaterial,
  createLightningBeamMaterial,
  createLightningRingMaterial,
  createMagentaRingMaterial,
  createMawHaloMaterial,
  createMuzzleFlashMaterial,
  createPlasmaGlobMaterial as createT12PlasmaGlobMaterial,
  createScorchDecalMaterial,
  createSlashRibbonMaterial,
  createThrusterMaterial,
  createWrapArcMaterial,
} from './t12Vfx/shaders';

/**
 * Persistent sub-pixel warmup group keeping one dummy mesh alive per custom
 * ShaderMaterial variant so WebGL never drops program refcount to 0 and
 * triggers synchronous `gl.compileShader` stalls mid-match.
 */
export function createShaderKeepAliveGroup(): THREE.Group {
  const group = new THREE.Group();
  group.name = 'shaderKeepAliveGroup';
  group.position.set(0, -500, 0);
  group.scale.setScalar(0.0001);
  group.frustumCulled = false;

  const geo = new THREE.PlaneGeometry(0.01, 0.01);
  const posCount = geo.attributes.position.count;
  geo.setAttribute('aCenter', new THREE.BufferAttribute(new Float32Array(posCount * 3), 3));

  const dummyClip = new THREE.Plane(new THREE.Vector3(0, 1, 0), 1e6);
  const cyan = new THREE.Color(0x4ce8ff);
  const gold = new THREE.Color(0xffd27a);
  const dark = new THREE.Color(0x161c24);

  const plateTex = new THREE.DataTexture(new Uint8Array([8, 12, 20, 255]), 1, 1);
  plateTex.needsUpdate = true;

  // Wave 3 biome props export double-sided PBR maps (albedo/normal/MR/AO/emissive).
  // Keep that MeshStandard variant alive so the first editor placement does not hitch.
  const propTex = new THREE.DataTexture(new Uint8Array([180, 180, 180, 255]), 1, 1);
  propTex.needsUpdate = true;
  const propStandard = new THREE.MeshStandardMaterial({
    map: propTex,
    normalMap: propTex,
    aoMap: propTex,
    roughnessMap: propTex,
    metalnessMap: propTex,
    emissiveMap: propTex,
    emissive: new THREE.Color(0xffffff),
    side: THREE.DoubleSide,
  });
  const propGhost = propStandard.clone();
  propGhost.transparent = true;
  propGhost.opacity = 0.55;
  propGhost.depthWrite = false;

  // Remaining T12 construction/ruin stages (Axiom holograms, Xenovir sacs, gantry
  // rings) still add unmapped double-sided PBR: translucent shells (BLEND,
  // depthWrite off) and opaque emissive embers/sparks/beacons. Vanguard Drop
  // Armory early/mid stages no longer ship cyan hologram materials.
  const stageHologram = new THREE.MeshStandardMaterial({
    color: 0x083d5c,
    emissive: 0x0a6aa6,
    emissiveIntensity: 0.65,
    metalness: 0.05,
    roughness: 0.2,
    transparent: true,
    opacity: 0.45,
    depthWrite: false,
    side: THREE.DoubleSide,
  });
  const stageHologramMapped = stageHologram.clone();
  stageHologramMapped.map = propTex;
  stageHologramMapped.emissiveMap = propTex;
  const stageEmber = new THREE.MeshStandardMaterial({
    color: 0xff6110,
    emissive: 0xff6b0d,
    emissiveIntensity: 8.5,
    metalness: 0,
    roughness: 0.15,
    side: THREE.DoubleSide,
  });
  const stageEmberMapped = stageEmber.clone();
  stageEmberMapped.map = propTex;
  stageEmberMapped.emissiveMap = propTex;

  // Destroyed-unit wrecks fade by cloning MeshStandard materials to a translucent
  // variant; keep that program alive so the first sink/fade does not hitch.
  const wreckFade = new THREE.MeshStandardMaterial({
    map: propTex,
    normalMap: propTex,
    roughnessMap: propTex,
    metalnessMap: propTex,
    emissiveMap: propTex,
    emissive: new THREE.Color(0x224466),
    transparent: true,
    opacity: 0.55,
    depthWrite: false,
  });
  wreckFade.onBeforeCompile = (shader) => {
    shader.fragmentShader = shader.fragmentShader.replace(
      '#include <alphamap_fragment>',
      '#include <alphamap_fragment>\n\tdiffuseColor.a = opacity;',
    );
  };
  wreckFade.customProgramCacheKey = () => 'wreck-body-fade-opacity';
  const wreckIchor = new THREE.MeshBasicMaterial({
    color: 0x6a28c8,
    transparent: true,
    opacity: 0.42,
    depthWrite: false,
    side: THREE.DoubleSide,
  });
  // Xenovir v2 wrecks ship alpha-feathered BLEND ichor puddles. Keep that
  // mapped translucent program alive so the first death does not hitch.
  const wreckPuddle = new THREE.MeshStandardMaterial({
    map: propTex,
    transparent: true,
    opacity: 0.52,
    depthWrite: false,
    side: THREE.DoubleSide,
    polygonOffset: true,
    polygonOffsetFactor: -2,
    polygonOffsetUnits: -2,
  });
  // Vesper v10 wrecks ship BLEND tentacles that stay translucent at rest and fade
  // by material opacity rather than the opaque-body fade program.
  const wreckTentacle = new THREE.MeshStandardMaterial({
    color: 0x14212b,
    transparent: true,
    opacity: 0.52,
    depthWrite: false,
    side: THREE.DoubleSide,
  });

  const materials: THREE.Material[] = [
    createPlateSkyMaterial(plateTex),
    // buildingStates
    createBuildingHologramShader(0),
    createBuildingHologramShader(1),
    createBuildingHologramShader(2),
    createGrowthPulseShader(),

    // constructionVfx
    createProgressArcShader(cyan, gold, dark, 0, 0.4, 0.5),
    createRectProgressStripShader(0.5, 0.5),
    createUnderGrateGlowShader(),
    createVanguardBlueprintShader(dummyClip),
    createVanguardPrimerFrameShader(dummyClip),
    createVanguardFinishedArmorWarmupMaterial(dummyClip),
    (() => {
      const hull = new THREE.MeshStandardMaterial({ color: 0xd8dce2, roughness: 0.42, metalness: 0.28 });
      applyVanguardDropPodHullPanels(hull);
      return hull;
    })(),
    createVanguardWeldSeamShader(),
    createAxiomVoronoiShader(dummyClip),
    createAxiomHexScanShader(),
    createXenovirChrysalisShader(),
    createXenovirSplashCrownShader(),
    createXenovirSplashJetShader(),
    createXenovirWebbingShader(),
    createXenovirPetalShader(),

    // t3Vfx
    createHexDomeMaterial(cyan, gold),
    createFaradayDomeMaterial(),
    createBeamMaterial(true),
    createBeamMaterial(false),
    createStarburstMaterial(),
    createRingBandMaterial(cyan, false),
    createRingBandMaterial(gold, true),
    createTendrilMaterial(true),
    createTendrilMaterial(false),
    createTendrilMaterial(true, true),
    createChoirRingMaterial(true),
    createChoirRingMaterial(false),
    createCrackDecalMaterial(),
    createBladeMaterial(),
    createT3PlasmaGlobMaterial(),
    createTendrilTubeMaterial(true),
    createTendrilTubeMaterial(false),
    createFireVolumeMaterial(),
    createSmokeVolumeMaterial(),

    // t12Vfx
    createLightningBeamMaterial(true),
    createLightningBeamMaterial(false),
    createCyanStarburstMaterial(),
    createLightningRingMaterial(),
    createSlashRibbonMaterial(true),
    createSlashRibbonMaterial(false),
    createT12PlasmaGlobMaterial(true),
    createT12PlasmaGlobMaterial(false),
    createHexShieldMaterial(),
    createActiveHexShieldMaterial(),
    createMuzzleFlashMaterial(true),
    createMuzzleFlashMaterial(false),
    createEnergyArcMaterial(),
    createGoldOrbitMaterial(),
    createMagentaRingMaterial(),
    createMawHaloMaterial(),
    createCyanCrackMaterial(),
    createClawTrailMaterial(),
    createWrapArcMaterial(),
    createScorchDecalMaterial(),
    createThrusterMaterial(),
    propStandard,
    propGhost,
    stageHologram,
    stageHologramMapped,
    stageEmber,
    stageEmberMapped,
    wreckFade,
    wreckIchor,
    wreckPuddle,
    wreckTentacle,
    createWorldMarkerRingMaterial(0x4ce8ff, true),
    createWorldMarkerRingMaterial(0xff4a3a, false),
    createWorldMarkerRingMaterial(0xffc14a, false),
    createWorldMarkerRingMaterial(0xd86bff, false),
    createWorldMarkerSpriteMaterial(plateTex),
  ];

  for (const mat of materials) {
    const mesh = new THREE.Mesh(geo, mat);
    mesh.frustumCulled = false;
    mesh.castShadow = false;
    mesh.receiveShadow = false;
    group.add(mesh);
  }

  // Plate-cut sprites/decals and untonemapped plasma use MeshBasic/Sprite programs
  // that would otherwise compile on the first shot. Selective bloom stays on the
  // existing UnrealBloomPass; these materials only skip ACES on the plasma layer.
  const plateSpriteAdd = new THREE.SpriteMaterial({
    transparent: true,
    opacity: 0.96,
    depthWrite: false,
    blending: THREE.AdditiveBlending,
  });
  const plateSpriteNorm = new THREE.SpriteMaterial({
    transparent: true,
    opacity: 0.96,
    depthWrite: false,
    blending: THREE.NormalBlending,
  });
  const plasmaSprite = new THREE.SpriteMaterial({
    transparent: true,
    opacity: 0.9,
    depthWrite: false,
    blending: THREE.AdditiveBlending,
    toneMapped: false,
  });
  const markerBillboard = createWorldMarkerBillboardMaterial(plateTex);
  const plateDecal = new THREE.MeshBasicMaterial({
    transparent: true,
    opacity: 0.94,
    depthWrite: false,
    blending: THREE.AdditiveBlending,
    side: THREE.DoubleSide,
  });
  for (const mat of [plateSpriteAdd, plateSpriteNorm, plasmaSprite, markerBillboard]) {
    const sprite = new THREE.Sprite(mat);
    sprite.frustumCulled = false;
    group.add(sprite);
  }
  const decalMesh = new THREE.Mesh(geo, plateDecal);
  decalMesh.frustumCulled = false;
  group.add(decalMesh);
  // Atlas beam quads use a mapped MeshBasic program. Keep one alive so the
  // first stretched beam does not hitch.
  const plateBeam = new THREE.MeshBasicMaterial({
    map: plateTex,
    transparent: true,
    opacity: 0.96,
    depthWrite: false,
    blending: THREE.AdditiveBlending,
    side: THREE.DoubleSide,
  });
  const beamMesh = new THREE.Mesh(geo, plateBeam);
  beamMesh.frustumCulled = false;
  group.add(beamMesh);

  return group;
}
