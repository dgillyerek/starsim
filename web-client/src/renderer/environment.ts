import * as THREE from 'three';
import { SKYBOX_URL } from './config';
import { BIOMES, type BiomeDef, type BiomeId } from '../ui/biomes';

export const PLATE_SKY_HFOV = THREE.MathUtils.degToRad(70);

export function plateSkyVerticalFov(aspect: number): number {
  const safeAspect = Math.max(0.1, aspect);
  return 2 * Math.atan(Math.tan(PLATE_SKY_HFOV * 0.5) / safeAspect);
}

export function createPlateSkyMaterial(plate: THREE.Texture): THREE.ShaderMaterial {
  return new THREE.ShaderMaterial({
    side: THREE.BackSide,
    depthWrite: false,
    fog: false,
    toneMapped: false,
    uniforms: {
      map: { value: plate },
      uHfov: { value: PLATE_SKY_HFOV },
      uAspect: { value: 1344 / 756 },
    },
    vertexShader: `
      varying vec3 vViewDir;
      void main() {
        vec4 viewPos = modelViewMatrix * vec4(position, 1.0);
        vViewDir = viewPos.xyz;
        gl_Position = projectionMatrix * viewPos;
      }
    `,
    fragmentShader: `
      uniform sampler2D map;
      uniform float uHfov;
      uniform float uAspect;
      varying vec3 vViewDir;
      void main() {
        vec3 n = normalize(vViewDir);
        float z = -n.z;
        vec2 edgeUv = vec2(clamp(n.x * 0.5 + 0.5, 0.0, 1.0), clamp(n.y * 0.5 + 0.5, 0.0, 1.0));
        vec3 col = texture2D(map, edgeUv).rgb;
        if (z > 0.02) {
          float vfov = 2.0 * atan(tan(uHfov * 0.5) / max(uAspect, 0.1));
          float ndcX = (n.x / z) / tan(uHfov * 0.5);
          float ndcY = (n.y / z) / tan(vfov * 0.5);
          vec2 uv = vec2(ndcX * 0.5 + 0.5, ndcY * 0.5 + 0.5);
          uv = clamp(uv, 0.0, 1.0);
          col = texture2D(map, uv).rgb;
        }
        gl_FragColor = vec4(col, 1.0);
        #include <colorspace_fragment>
      }
    `,
  });
}

export class EnvironmentManager {
  private readonly scene: THREE.Scene;
  sunLight!: THREE.DirectionalLight;
  relayLight?: THREE.PointLight;
  skyDome?: THREE.Mesh;
  skyReady: Promise<void> = Promise.resolve();
  currentBiome: BiomeId = 'sector09';
  private hemiLight!: THREE.HemisphereLight;
  private rimLight!: THREE.DirectionalLight;
  private dustPoints!: THREE.Points;
  private dustMat!: THREE.PointsMaterial;
  private skyMat!: THREE.MeshBasicMaterial;
  private previewSkyMat: THREE.ShaderMaterial | null = null;
  private readonly skyCache = new Map<string, THREE.Texture>();
  private readonly plateCache = new Map<string, THREE.Texture>();
  private basinMistMeshes: THREE.Mesh[] = [];
  gridTerrainMesh: THREE.Mesh | null = null;
  private gridWireframe: THREE.LineSegments | null = null;
  private gridSplatData: Uint8Array | null = null;
  private gridSplatTex: THREE.DataTexture | null = null;
  terrainPbr: {
    basin: THREE.Texture;
    plateau: THREE.Texture;
    ramp: THREE.Texture;
    cliff: THREE.Texture;
    plateauNormal: THREE.Texture;
    plateauRough: THREE.Texture;
  } | null = null;
  private pendingTextureLoads: Promise<void>[] = [];
  private loadTrackedTexture(url: string): THREE.Texture {
    const tex = new THREE.TextureLoader().load(url);
    return tex;
  }
  private brushCursorMesh: THREE.Mesh | null = null;
  private fogOverlayMesh: THREE.Mesh | null = null;
  private fogTexture: THREE.DataTexture | null = null;
  private fogTexData: Uint8Array | null = null;
  onToggleLevelGroup?: (visible: boolean) => void;


  constructor(scene: THREE.Scene, renderer: THREE.WebGLRenderer) {
    this.scene = scene;
    const pmrem = new THREE.PMREMGenerator(renderer);
    pmrem.compileCubemapShader();
    const envScene = this.createTwilightStudioEnvScene();
    const envTex = pmrem.fromScene(envScene, 0.035, 0.1, 40).texture;
    this.scene.environment = envTex;
    this.scene.environmentIntensity = 1.0;
    this.disposeEnvScene(envScene);
    pmrem.dispose();

    this.setupSkyDome();
    this.setupLighting();
    this.setupAtmosphereDust();
    this.setupBasinMist();
  }

  updateAtmosphere(dt: number, elapsedSec: number): void {
    if (this.dustPoints) {
      this.dustPoints.rotation.y = elapsedSec * 0.015;
    }
    for (let i = 0; i < this.basinMistMeshes.length; i++) {
      this.basinMistMeshes[i].rotation.z += dt * (i % 2 === 0 ? 1 : -1) * (0.010 + (i % 5) * 0.005);
    }
  }

  private createTwilightStudioEnvScene(): THREE.Scene {
    const envScene = new THREE.Scene();
    envScene.background = new THREE.Color(0x121a2c);

    const sky = new THREE.Mesh(
      new THREE.SphereGeometry(16, 32, 20),
      new THREE.ShaderMaterial({
        side: THREE.BackSide,
        depthWrite: false,
        fog: false,
        vertexShader: `
          varying vec3 vDir;
          void main() {
            vDir = position;
            gl_Position = projectionMatrix * modelViewMatrix * vec4(position, 1.0);
          }
        `,
        fragmentShader: `
          varying vec3 vDir;
          void main() {
            vec3 n = normalize(vDir);
            float h = n.y;
            vec3 zenith = vec3(0.07, 0.12, 0.24);
            vec3 slate = vec3(0.16, 0.22, 0.34);
            vec3 horizon = vec3(0.30, 0.28, 0.34);
            vec3 ground = vec3(0.035, 0.038, 0.048);
            vec3 col = mix(ground, horizon, smoothstep(-0.42, 0.02, h));
            col = mix(col, slate, smoothstep(0.02, 0.38, h));
            col = mix(col, zenith, smoothstep(0.38, 0.92, h));
            float dusk = pow(max(0.0, 1.0 - abs(h) * 2.4), 2.0) * max(0.0, n.x * 0.55 + 0.45);
            col += vec3(0.42, 0.22, 0.08) * dusk * 0.55;
            gl_FragColor = vec4(col, 1.0);
          }
        `,
      }),
    );
    envScene.add(sky);

    const addCard = (
      color: THREE.ColorRepresentation,
      intensity: number,
      size: [number, number],
      pos: [number, number, number],
      rot: [number, number, number],
    ) => {
      const mat = new THREE.MeshBasicMaterial({ side: THREE.DoubleSide, fog: false });
      mat.color.set(color).multiplyScalar(intensity);
      const card = new THREE.Mesh(new THREE.PlaneGeometry(size[0], size[1]), mat);
      card.position.set(pos[0], pos[1], pos[2]);
      card.rotation.set(rot[0], rot[1], rot[2]);
      envScene.add(card);
    };

    // Warm amber horizon bounce cards for gold/obsidian fill
    addCard(0xffb060, 3.4, [10.5, 2.4], [0.0, 0.35, -11.2], [0.0, 0.0, 0.0]);
    addCard(0xff9a48, 2.6, [8.4, 2.0], [10.6, 0.15, 2.4], [0.0, -Math.PI * 0.5, 0.0]);
    addCard(0xffc078, 2.2, [7.6, 1.8], [-10.4, 0.2, -1.6], [0.0, Math.PI * 0.5, 0.0]);
    addCard(0xffaa55, 1.8, [9.0, 1.6], [1.2, 0.05, 11.0], [0.0, Math.PI, 0.0]);

    // Crisp cyan/white overhead specular strips for metallic highlights
    addCard(0xf4fbff, 9.5, [11.5, 0.22], [0.4, 9.4, 0.2], [Math.PI * 0.5, 0.0, 0.18]);
    addCard(0x7aefff, 8.2, [9.8, 0.16], [-1.6, 8.8, -2.4], [Math.PI * 0.5, 0.0, -0.42]);
    addCard(0xffffff, 7.4, [6.4, 0.12], [3.2, 8.2, 3.1], [Math.PI * 0.5, 0.0, 0.72]);
    addCard(0x9af6ff, 6.0, [4.8, 0.10], [-3.8, 7.6, 2.6], [Math.PI * 0.5, 0.0, -0.9]);

    const key = new THREE.Mesh(
      new THREE.SphereGeometry(0.55, 12, 8),
      new THREE.MeshBasicMaterial({ color: 0xeaf6ff, fog: false }),
    );
    (key.material as THREE.MeshBasicMaterial).color.multiplyScalar(12.0);
    key.position.set(4.6, 8.8, 3.4);
    envScene.add(key);

    return envScene;
  }

  private disposeEnvScene(envScene: THREE.Scene): void {
    envScene.traverse((obj) => {
      const mesh = obj as THREE.Mesh;
      if (!mesh.isMesh) return;
      mesh.geometry.dispose();
      const mats = Array.isArray(mesh.material) ? mesh.material : [mesh.material];
      for (const mat of mats) mat.dispose();
    });
  }


  private setupSkyDome(): void {
    // Equirectangular skyboxes are lazy-loaded per biome at the 1024x512 web budget.
    const skyTex = this.loadTrackedTexture(SKYBOX_URL);
    skyTex.colorSpace = THREE.SRGBColorSpace;
    skyTex.wrapS = THREE.RepeatWrapping;
    skyTex.wrapT = THREE.ClampToEdgeWrapping;
    skyTex.minFilter = THREE.LinearFilter;
    skyTex.magFilter = THREE.LinearFilter;
    this.skyReady = this.pendingTextureLoads[this.pendingTextureLoads.length - 1] ?? Promise.resolve();

    this.skyMat = new THREE.MeshBasicMaterial({
      map: skyTex,
      side: THREE.BackSide,
      fog: false,
      depthWrite: false,
    });
    this.skyDome = new THREE.Mesh(new THREE.SphereGeometry(410, 48, 28), this.skyMat);
    // Align planetary ring arc squarely across the northern horizon (-Z)
    this.skyDome.rotation.y = Math.PI * 0.5;
    this.scene.add(this.skyDome);
  }

  applyBiome(id: BiomeId): Promise<void> {
    const biome = BIOMES[id] ?? BIOMES.sector09;
    this.currentBiome = biome.id;
    this.applyAtmosphere(biome);
    return this.loadSkyTexture(biome.skyUrl);
  }

  setSkyPreview(enabled: boolean, biome: BiomeDef): void {
    if (!this.skyDome) return;
    if (!enabled) {
      this.skyDome.material = this.skyMat;
      this.skyDome.rotation.y = BIOMES[this.currentBiome].skyYaw;
      this.dustPoints.visible = true;
      for (const mist of this.basinMistMeshes) mist.visible = true;
      return;
    }
    this.dustPoints.visible = false;
    for (const mist of this.basinMistMeshes) mist.visible = false;
    const plate = this.loadPlateTexture(biome.plateUrl);
    if (this.previewSkyMat) this.previewSkyMat.dispose();
    this.previewSkyMat = createPlateSkyMaterial(plate);
    this.skyDome.material = this.previewSkyMat;
    this.skyDome.rotation.set(0, 0, 0);
  }

  setPlateSkyAspect(aspect: number): void {
    if (this.previewSkyMat) this.previewSkyMat.uniforms.uAspect.value = aspect;
  }

  ensurePlateTexture(url: string): Promise<THREE.Texture> {
    const cached = this.plateCache.get(url);
    if (cached?.image) return Promise.resolve(cached);
    return new Promise((resolve) => {
      new THREE.TextureLoader().load(
        url,
        (tex) => {
          tex.colorSpace = THREE.SRGBColorSpace;
          tex.minFilter = THREE.LinearFilter;
          tex.magFilter = THREE.LinearFilter;
          tex.generateMipmaps = false;
          this.plateCache.set(url, tex);
          resolve(tex);
        },
        undefined,
        () => resolve(this.loadPlateTexture(url)),
      );
    });
  }

  pinSkyToCamera(camera: THREE.Camera): void {
    if (this.skyDome) this.skyDome.position.copy(camera.position);
  }

  private loadPlateTexture(url: string): THREE.Texture {
    const cached = this.plateCache.get(url);
    if (cached) return cached;
    const plate = this.loadTrackedTexture(url);
    plate.colorSpace = THREE.SRGBColorSpace;
    plate.minFilter = THREE.LinearFilter;
    plate.magFilter = THREE.LinearFilter;
    plate.generateMipmaps = false;
    this.plateCache.set(url, plate);
    return plate;
  }

  private applyAtmosphere(biome: BiomeDef): void {
    this.hemiLight.color.setHex(biome.hemiSky);
    this.hemiLight.groundColor.setHex(biome.hemiGround);
    this.hemiLight.intensity = biome.hemiIntensity;
    this.sunLight.color.setHex(biome.sunColor);
    this.sunLight.intensity = biome.sunIntensity;
    this.rimLight.color.setHex(biome.rimColor);
    this.rimLight.intensity = biome.rimIntensity;
    this.dustMat.color.setHex(biome.dustColor);
    if (this.scene.fog instanceof THREE.FogExp2) {
      this.scene.fog.color.setHex(biome.fogColor);
      this.scene.fog.density = biome.fogDensity;
    }
    this.scene.background = new THREE.Color(biome.fogColor);
  }

  private loadSkyTexture(url: string): Promise<void> {
    const apply = (tex: THREE.Texture) => {
      this.skyMat.map = tex;
      this.skyMat.needsUpdate = true;
      if (this.skyDome) {
        this.skyDome.material = this.skyMat;
        this.skyDome.rotation.y = BIOMES[this.currentBiome].skyYaw;
      }
    };
    const cached = this.skyCache.get(url);
    if (cached) {
      apply(cached);
      return Promise.resolve();
    }
    return new Promise((resolve) => {
      new THREE.TextureLoader().load(
        url,
        (tex) => {
          tex.colorSpace = THREE.SRGBColorSpace;
          tex.wrapS = THREE.RepeatWrapping;
          tex.wrapT = THREE.ClampToEdgeWrapping;
          tex.minFilter = THREE.LinearFilter;
          tex.magFilter = THREE.LinearFilter;
          this.skyCache.set(url, tex);
          apply(tex);
          resolve();
        },
        undefined,
        () => resolve(),
      );
    });
  }

  fbmPixel(x: number, y: number, seed: number): number {
    const hash = (ix: number, iy: number) => {
      const n = Math.sin(ix * 127.1 + iy * 311.7 + seed * 74.7) * 43758.5453;
      return n - Math.floor(n);
    };
    const vnoise = (px: number, py: number) => {
      const ix = Math.floor(px);
      const iy = Math.floor(py);
      const fx = px - ix;
      const fy = py - iy;
      const ux = fx * fx * (3 - 2 * fx);
      const uy = fy * fy * (3 - 2 * fy);
      const a = hash(ix, iy);
      const b = hash(ix + 1, iy);
      const c = hash(ix, iy + 1);
      const d = hash(ix + 1, iy + 1);
      return a + (b - a) * ux + (c - a) * uy + (a - b - c + d) * ux * uy;
    };
    let val = 0;
    let amp = 0.5;
    let freq = 1;
    for (let o = 0; o < 4; o++) {
      val += amp * vnoise(x * freq, y * freq);
      freq *= 2.04;
      amp *= 0.5;
    }
    return val;
  }


  private setupLighting(): void {
    this.hemiLight = new THREE.HemisphereLight(0x7f9ad0, 0x10141e, 0.30);
    this.scene.add(this.hemiLight);

    this.sunLight = new THREE.DirectionalLight(0xd4e4ff, 1.58);
    this.sunLight.position.set(30, 38, 24);
    this.sunLight.castShadow = true;
    this.sunLight.shadow.mapSize.width = 2048;
    this.sunLight.shadow.mapSize.height = 2048;
    this.sunLight.shadow.camera.near = 8;
    this.sunLight.shadow.camera.far = 140;
    const d = 48;
    this.sunLight.shadow.camera.left = -d;
    this.sunLight.shadow.camera.right = d;
    this.sunLight.shadow.camera.top = d;
    this.sunLight.shadow.camera.bottom = -d;
    this.sunLight.shadow.bias = -0.0004;
    this.sunLight.shadow.normalBias = 0.04;
    this.scene.add(this.sunLight);
    this.scene.add(this.sunLight.target);

    this.rimLight = new THREE.DirectionalLight(0x78a4ee, 0.84);
    this.rimLight.position.set(-48, 22, -38);
    this.scene.add(this.rimLight);

    // Central Orbital Relay Core cyan glow (tight localized pool — keeps outer octagon dark charcoal slate)
    this.relayLight = new THREE.PointLight(0x22d2ff, 7.5, 28, 1.8);
    this.relayLight.position.set(0, 4.4, 0);
    this.scene.add(this.relayLight);

    // Warm tungsten pools along all 4 diagonal bridges & inner bastion parapets
    for (const sx of [-1, 1]) {
      for (const sy of [-1, 1]) {
        const bridgeLight = new THREE.PointLight(0xff9434, 6.2, 20, 1.65);
        bridgeLight.position.set(sx * 18.4, 3.2, sy * 18.4);
        this.scene.add(bridgeLight);
      }
      const parapetLight = new THREE.PointLight(0xff9838, 4.8, 18, 1.65);
      parapetLight.position.set(sx * 32.0, 4.9, 0);
      this.scene.add(parapetLight);
    }
  }


  private setupAtmosphereDust(): void {
    const count = 260;
    const pos = new Float32Array(count * 3);
    for (let i = 0; i < count; i++) {
      pos[i * 3] = (Math.random() - 0.5) * 168;
      pos[i * 3 + 1] = 0.6 + Math.random() * 6.5;
      pos[i * 3 + 2] = (Math.random() - 0.5) * 128;
    }
    const geo = new THREE.BufferGeometry();
    geo.setAttribute('position', new THREE.BufferAttribute(pos, 3));
    this.dustMat = new THREE.PointsMaterial({
      color: 0x7acbff,
      size: 0.14,
      transparent: true,
      opacity: 0.38,
    });
    this.dustPoints = new THREE.Points(geo, this.dustMat);
    this.scene.add(this.dustPoints);
  }

  private setupBasinMist(): void {
    const buildPuffTex = (rgb: [number, number, number], maxAlpha: number, seed: number) => {
      const size = 256;
      const cv = document.createElement('canvas');
      cv.width = cv.height = size;
      const ctx = cv.getContext('2d')!;
      const img = ctx.createImageData(size, size);
      const half = size * 0.5;
      for (let y = 0; y < size; y++) {
        for (let x = 0; x < size; x++) {
          const dx = (x - half) / half;
          const dy = (y - half) / half;
          const r = Math.hypot(dx, dy);
          const falloff = Math.max(0, 1 - r);
          const smooth = falloff * falloff * (3 - 2 * falloff);
          const wisp = this.fbmPixel(x * 0.028, y * 0.028, seed);
          const alpha = Math.max(0, Math.min(1, smooth * (wisp * 1.45 - 0.14)));
          const idx = (y * size + x) * 4;
          img.data[idx] = rgb[0];
          img.data[idx + 1] = rgb[1];
          img.data[idx + 2] = rgb[2];
          img.data[idx + 3] = Math.round(alpha * maxAlpha);
        }
      }
      ctx.putImageData(img, 0, 0);
      const t = new THREE.CanvasTexture(cv);
      t.colorSpace = THREE.SRGBColorSpace;
      return t;
    };

    // STRICTLY hollow chasm mist ring: ZERO mist over the central octagon deck (r < 19.8)!
    const smokyTex = buildPuffTex([126, 152, 186], 150, 17.3);
    const cyanWispTex = buildPuffTex([84, 198, 240], 125, 43.1);
    const innerMistMat = new THREE.MeshBasicMaterial({
      map: cyanWispTex,
      transparent: true,
      opacity: 0.34,
      depthWrite: false,
      blending: THREE.NormalBlending,
    });
    const outerMistMat = new THREE.MeshBasicMaterial({
      map: smokyTex,
      transparent: true,
      opacity: 0.44,
      depthWrite: false,
      blending: THREE.NormalBlending,
    });
    const unitPlane = new THREE.PlaneGeometry(1, 1);

    const numRing = 28;
    for (let i = 0; i < numRing; i++) {
      const ang = (i / numRing) * Math.PI * 2;
      const isInner = i % 2 === 0;
      const r = isInner ? 23.6 : 27.6;
      const y = isInner ? -1.8 - (i % 3) * 0.85 : -1.05 - (i % 4) * 0.75;
      const sz = isInner ? 12.5 : 15.0;
      const m = new THREE.Mesh(unitPlane, isInner ? innerMistMat : outerMistMat);
      m.scale.set(sz, sz, 1);
      m.rotation.x = -Math.PI / 2;
      m.rotation.z = i * 1.37;
      m.position.set(Math.cos(ang) * r, y, Math.sin(ang) * r);
      this.scene.add(m);
      this.basinMistMeshes.push(m);
    }

    // Extra deep swirling chasm vapor tucked tightly in the N/S void pockets (never overlapping octagon!)
    for (const sx of [-1, 1]) {
      for (const sz of [-25.5, 25.5]) {
        const m = new THREE.Mesh(unitPlane, outerMistMat);
        m.scale.set(16.0, 14.0, 1);
        m.rotation.x = -Math.PI / 2;
        m.rotation.z = sx * sz * 0.1;
        m.position.set(sx * 9.5, -1.55, sz);
        this.scene.add(m);
        this.basinMistMeshes.push(m);
      }
      // Side chasm pockets directly beneath inner bastion walls
      for (const sz of [-8.0, 8.0]) {
        const mSide = new THREE.Mesh(unitPlane, innerMistMat);
        mSide.scale.set(13.0, 16.0, 1);
        mSide.rotation.x = -Math.PI / 2;
        mSide.position.set(sx * 26.2, -2.1, sz);
        this.scene.add(mSide);
        this.basinMistMeshes.push(mSide);
      }
    }
  }


  updateProceduralGrid(
    meta: { width: number; height: number; cellSize: number; originX: number; originY: number },
    cells: Float32Array,
  ): void {
    const stride = 5;
    const totalW = meta.width * meta.cellSize;
    const totalH = meta.height * meta.cellSize;
    const segW = Math.max(1, meta.width - 1);
    const segH = Math.max(1, meta.height - 1);
    const count = meta.width * meta.height;

    if (!this.gridSplatData || !this.gridSplatTex || this.gridSplatData.length !== count * 4) {
      this.gridSplatData = new Uint8Array(count * 4);
      this.gridSplatTex = new THREE.DataTexture(
        this.gridSplatData,
        meta.width,
        meta.height,
        THREE.RGBAFormat,
      );
      this.gridSplatTex.magFilter = THREE.LinearFilter;
      this.gridSplatTex.minFilter = THREE.LinearFilter;
      this.gridSplatTex.wrapS = THREE.ClampToEdgeWrapping;
      this.gridSplatTex.wrapT = THREE.ClampToEdgeWrapping;
      this.gridSplatTex.flipY = true;
    }

    if (!this.gridTerrainMesh) {
      const geo = new THREE.PlaneGeometry(totalW, totalH, segW, segH);
      geo.rotateX(-Math.PI / 2);

      const mat = new THREE.MeshStandardMaterial({
        color: 0xffffff,
        roughness: 0.88,
        metalness: 0.14,
      });
      if (this.terrainPbr) {
        const pbr = this.terrainPbr;
        mat.map = pbr.plateau;
        mat.normalMap = pbr.plateauNormal;
        mat.normalScale.set(0.85, 0.85);
        mat.roughnessMap = pbr.plateauRough;
        const splatTex = this.gridSplatTex;
        mat.customProgramCacheKey = () => 'starsim-editable-grid-pbr-v1';
        mat.onBeforeCompile = (shader) => {
          shader.uniforms.uGridSplat = { value: splatTex };
          shader.uniforms.uPlateauTex = { value: pbr.plateau };
          shader.uniforms.uBasinTex = { value: pbr.basin };
          shader.uniforms.uRampTex = { value: pbr.ramp };
          shader.uniforms.uCliffTex = { value: pbr.cliff };
          shader.fragmentShader = shader.fragmentShader
            .replace(
              '#include <common>',
              `#include <common>
              uniform sampler2D uGridSplat;
              uniform sampler2D uPlateauTex;
              uniform sampler2D uBasinTex;
              uniform sampler2D uRampTex;
              uniform sampler2D uCliffTex;`,
            )
            .replace(
              '#include <map_fragment>',
              `#include <map_fragment>
              #if defined(USE_MAP)
                vec4 gs = texture2D( uGridSplat, vMapUv );
                vec2 tuv = vMapUv * vec2(12.0, 8.4);
                vec3 cPlat  = texture2D( uPlateauTex, tuv ).rgb;
                vec3 cBasin = texture2D( uBasinTex, tuv * 1.05 ).rgb;
                vec3 cRamp  = texture2D( uRampTex, tuv * 1.6 ).rgb;
                vec3 cCliff = texture2D( uCliffTex, tuv * 0.9 ).rgb * 0.65;
                float sumW = max(0.001, gs.r + gs.g + gs.b + gs.a);
                vec3 gridCol = (cPlat * gs.r + cBasin * gs.g + cRamp * gs.b + cCliff * gs.a) / sumW;
                diffuseColor.rgb = gridCol;
              #endif`,
            );
        };
      }

      this.gridTerrainMesh = new THREE.Mesh(geo, mat);
      this.gridTerrainMesh.position.set(
        meta.originX + totalW * 0.5,
        0.04,
        meta.originY + totalH * 0.5,
      );
      this.gridTerrainMesh.receiveShadow = true;
      this.gridTerrainMesh.visible = false;

      const wireGeo = new THREE.WireframeGeometry(geo);
      const wireMat = new THREE.LineBasicMaterial({
        color: 0x5ab4ff,
        transparent: true,
        opacity: 0.24,
      });
      this.gridWireframe = new THREE.LineSegments(wireGeo, wireMat);
      this.gridWireframe.position.y = 0.04;
      this.gridWireframe.visible = false;
      this.gridTerrainMesh.add(this.gridWireframe);

      this.scene.add(this.gridTerrainMesh);
    }

    const pos = this.gridTerrainMesh.geometry.attributes.position as THREE.BufferAttribute;
    const sd = this.gridSplatData;
    for (let gy = 0; gy < meta.height; gy++) {
      for (let gx = 0; gx < meta.width; gx++) {
        const idx = gy * meta.width + gx;
        const ci = idx * stride;
        const h = cells[ci] ?? 0;
        const tt = Math.round(cells[ci + 4] ?? 0);
        if (idx < pos.count) {
          pos.setY(idx, h);
        }
        const so = idx * 4;
        // R = Plateau (3), G = Basin (0), B = Ramp (2), A = Chasm/Cliff (1)
        sd[so] = tt === 3 ? 255 : 0;
        sd[so + 1] = tt === 0 ? 255 : 0;
        sd[so + 2] = tt === 2 ? 255 : 0;
        sd[so + 3] = tt === 1 ? 255 : 0;
      }
    }
    pos.needsUpdate = true;
    this.gridSplatTex.needsUpdate = true;
    this.gridTerrainMesh.geometry.computeVertexNormals();
    if (this.gridWireframe) {
      this.gridWireframe.geometry.dispose();
      this.gridWireframe.geometry = new THREE.WireframeGeometry(this.gridTerrainMesh.geometry);
    }
  }

  setGridWireframeVisible(visible: boolean): void {
    if (this.gridWireframe) {
      this.gridWireframe.visible = visible;
    }
  }

  setProceduralGridVisible(visible: boolean): void {
    if (this.gridTerrainMesh) {
      this.gridTerrainMesh.visible = visible;
    }
    this.onToggleLevelGroup?.(!visible);
  }

  setBrushCursor(visible: boolean, wx: number, wy: number, radius: number, height: number): void {
    if (!visible) {
      if (this.brushCursorMesh) this.brushCursorMesh.visible = false;
      return;
    }
    if (!this.brushCursorMesh) {
      const geo = new THREE.RingGeometry(0.82, 1.0, 40);
      geo.rotateX(-Math.PI / 2);
      const mat = new THREE.MeshBasicMaterial({
        color: 0x4ae8ff,
        transparent: true,
        opacity: 0.85,
        side: THREE.DoubleSide,
        depthWrite: false,
      });
      this.brushCursorMesh = new THREE.Mesh(geo, mat);
      this.brushCursorMesh.renderOrder = 25;
      this.scene.add(this.brushCursorMesh);
    }
    this.brushCursorMesh.visible = true;
    this.brushCursorMesh.position.set(wx, height + 0.18, wy);
    this.brushCursorMesh.scale.set(radius, 1, radius);
  }

  updateFogOverlay(
    enabled: boolean,
    meta: { width: number; height: number; cellSize: number; originX: number; originY: number },
    fogGrid: Uint8Array,
  ): void {
    if (!enabled || fogGrid.length < meta.width * meta.height) {
      if (this.fogOverlayMesh) this.fogOverlayMesh.visible = false;
      return;
    }
    const len = meta.width * meta.height;
    if (!this.fogOverlayMesh || !this.fogTexture || !this.fogTexData || this.fogTexData.length !== len * 4) {
      this.fogTexData = new Uint8Array(len * 4);
      this.fogTexture = new THREE.DataTexture(
        this.fogTexData,
        meta.width,
        meta.height,
        THREE.RGBAFormat,
      );
      this.fogTexture.magFilter = THREE.LinearFilter;
      this.fogTexture.minFilter = THREE.LinearFilter;
      const totalW = meta.width * meta.cellSize;
      const totalH = meta.height * meta.cellSize;
      const geo = new THREE.PlaneGeometry(totalW, totalH);
      geo.rotateX(-Math.PI / 2);
      const mat = new THREE.MeshBasicMaterial({
        map: this.fogTexture,
        transparent: true,
        depthWrite: false,
      });
      if (this.fogOverlayMesh) {
        this.scene.remove(this.fogOverlayMesh);
      }
      this.fogOverlayMesh = new THREE.Mesh(geo, mat);
      this.fogOverlayMesh.position.set(
        meta.originX + totalW * 0.5,
        4.4,
        meta.originY + totalH * 0.5,
      );
      this.fogOverlayMesh.renderOrder = 20;
      this.scene.add(this.fogOverlayMesh);
    }
    this.fogOverlayMesh.visible = true;
    const data = this.fogTexData;
    let changed = false;
    for (let i = 0; i < len; i++) {
      const s = fogGrid[i];
      const o = i * 4;
      const a = s === 2 ? 0 : s === 1 ? 130 : 215;
      if (data[o + 3] !== a) {
        data[o] = 6;
        data[o + 1] = 10;
        data[o + 2] = 18;
        data[o + 3] = a;
        changed = true;
      }
    }
    if (changed) {
      this.fogTexture.needsUpdate = true;
    }
  }

}
