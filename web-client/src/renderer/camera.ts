import * as THREE from 'three';
import type { ArenaBounds } from '../simBridge';

export class CameraController {
  readonly camera: THREE.PerspectiveCamera;
  camTarget = new THREE.Vector3(-46, 2.0, 0);
  camDist = 28;
  camYaw = 0;
  camPitch = THREE.MathUtils.degToRad(56);
  private screenShake = 0;
  bounds: ArenaBounds = {
    halfW: 60,
    halfH: 42,
    basinEdgeX: 20,
    plateauEdgeX: 32,
    rampYMin: 14,
    rampYMax: 24,
  };
  private renderer: THREE.WebGLRenderer;
  private getTerrainRaycastMeshes: () => THREE.Object3D[];
  private getSunLight?: () => THREE.DirectionalLight | undefined;
  private getSkyDome?: () => THREE.Mesh | undefined;
  private getGridTerrainMesh?: () => THREE.Mesh | null;
  private terrainHeightFn: ((x: number, y: number) => number) | null = null;
  private readonly _frustum = new THREE.Frustum();
  private readonly _projScreenMatrix = new THREE.Matrix4();
  private readonly _cullSphere = new THREE.Sphere();
  private frustumDirty = true;

  // Cached viewport rect & scratch objects (eliminates per-call getBoundingClientRect reflows & allocations)
  private cachedRect: { left: number; top: number; width: number; height: number } = {
    left: 0,
    top: 0,
    width: 0,
    height: 0,
  };
  private readonly _raycaster = new THREE.Raycaster();
  private readonly _ndc = new THREE.Vector2();
  private readonly _groundPlane = new THREE.Plane(new THREE.Vector3(0, 1, 0), 0);
  private readonly _hit = new THREE.Vector3();
  private readonly _proj = new THREE.Vector3();
  private readonly _lookPos = new THREE.Vector3();
  private readonly _lookTarget = new THREE.Vector3();
  private readonly _corners: readonly THREE.Vector2[] = [
    new THREE.Vector2(-1, -1),
    new THREE.Vector2(1, -1),
    new THREE.Vector2(1, 1),
    new THREE.Vector2(-1, 1),
  ];
  private cachedBounds: { minX: number; maxX: number; minZ: number; maxZ: number } | null = null;
  private boundsDirty = true;

  constructor(
    camera: THREE.PerspectiveCamera,
    renderer: THREE.WebGLRenderer,
    getTerrainRaycastMeshes: () => THREE.Object3D[],
    extras?: {
      getSunLight?: () => THREE.DirectionalLight | undefined;
      getSkyDome?: () => THREE.Mesh | undefined;
      getGridTerrainMesh?: () => THREE.Mesh | null;
    },
  ) {
    this.camera = camera;
    this.renderer = renderer;
    this.getTerrainRaycastMeshes = getTerrainRaycastMeshes;
    this.getSunLight = extras?.getSunLight;
    this.getSkyDome = extras?.getSkyDome;
    this.getGridTerrainMesh = extras?.getGridTerrainMesh;
    this.refreshRect();
    window.addEventListener('resize', () => this.refreshRect(), { passive: true });
  }

  refreshRect(): void {
    const r = this.renderer.domElement.getBoundingClientRect();
    this.cachedRect.left = r.left;
    this.cachedRect.top = r.top;
    this.cachedRect.width = r.width || window.innerWidth || 1;
    this.cachedRect.height = r.height || window.innerHeight || 1;
    this.boundsDirty = true;
  }

  private get rect(): { left: number; top: number; width: number; height: number } {
    if (this.cachedRect.width <= 0 || this.cachedRect.height <= 0) {
      this.refreshRect();
    }
    return this.cachedRect;
  }

  private get sunLight(): THREE.DirectionalLight | undefined { return this.getSunLight?.(); }
  private get skyDome(): THREE.Mesh | undefined { return this.getSkyDome?.(); }
  private get gridTerrainMesh(): THREE.Mesh | null { return this.getGridTerrainMesh?.() ?? null; }

  setArenaBounds(bounds: ArenaBounds): void {
    this.bounds = bounds;
  }

  setTerrainHeightFn(fn: (x: number, y: number) => number): void {
    this.terrainHeightFn = fn;
  }

  isSphereVisible(x: number, y: number, z: number, radius: number): boolean {
    if (this.frustumDirty) {
      this._projScreenMatrix.multiplyMatrices(
        this.camera.projectionMatrix,
        this.camera.matrixWorldInverse,
      );
      this._frustum.setFromProjectionMatrix(this._projScreenMatrix);
      this.frustumDirty = false;
    }
    this._cullSphere.center.set(x, y, z);
    this._cullSphere.radius = radius;
    return this._frustum.intersectsSphere(this._cullSphere);
  }

  addScreenShake(amount: number): void {
    this.screenShake = Math.max(this.screenShake, amount);
  }

  decayScreenShake(dt: number): void {
    if (this.screenShake > 0) {
      this.screenShake = Math.max(0, this.screenShake - dt * 1.4);
      this.updateCameraTransform();
    }
  }

  panCamera(dx: number, dz: number): void {
    const limX = Math.max(20, this.bounds.halfW - 4);
    const limY = Math.max(16, this.bounds.halfH - 4);
    this.camTarget.x = THREE.MathUtils.clamp(this.camTarget.x + dx, -limX, limX);
    this.camTarget.z = THREE.MathUtils.clamp(this.camTarget.z + dz, -limY, limY);
    this.updateCameraTransform();
  }

  centerCamera(x: number, y: number): void {
    const limX = Math.max(20, this.bounds.halfW - 4);
    const limY = Math.max(16, this.bounds.halfH - 4);
    this.camTarget.set(
      THREE.MathUtils.clamp(x, -limX, limX),
      2.0,
      THREE.MathUtils.clamp(y, -limY, limY),
    );
    this.updateCameraTransform();
  }

  zoomCamera(delta: number): void {
    this.camDist = THREE.MathUtils.clamp(this.camDist + delta, 11, 95);
    this.updateCameraTransform();
  }

  setGameplayPose(): void {
    this.camPitch = THREE.MathUtils.degToRad(56);
    this.camDist = 28;
    this.camYaw = 0;
    this.camTarget.set(-46, 2.0, 0);
    this.updateCameraTransform();
  }

  setPose(pitch: number, dist: number, yaw: number, target: THREE.Vector3): void {
    this.camPitch = pitch;
    this.camDist = dist;
    this.camYaw = yaw;
    this.camTarget.copy(target);
    this.updateCameraTransform();
  }

  lerpPose(
    fromPitch: number,
    fromDist: number,
    fromYaw: number,
    fromTarget: THREE.Vector3,
    toPitch: number,
    toDist: number,
    toYaw: number,
    toTarget: THREE.Vector3,
    t: number,
  ): void {
    const u = THREE.MathUtils.clamp(t, 0, 1);
    this.camPitch = THREE.MathUtils.lerp(fromPitch, toPitch, u);
    this.camDist = THREE.MathUtils.lerp(fromDist, toDist, u);
    this.camYaw = THREE.MathUtils.lerp(fromYaw, toYaw, u);
    this.camTarget.lerpVectors(fromTarget, toTarget, u);
    this.updateCameraTransform();
  }

  gameplayEye(out = new THREE.Vector3()): THREE.Vector3 {
    const pitch = THREE.MathUtils.degToRad(56);
    const dist = 28;
    const horiz = Math.cos(pitch) * dist;
    const vert = Math.sin(pitch) * dist;
    return out.set(-46, 2.0 + vert, horiz);
  }

  lookFrom(position: THREE.Vector3, target: THREE.Vector3): void {
    this.camera.position.copy(position);
    this.camera.lookAt(target);
    this.camera.updateMatrixWorld();
    if (this.skyDome) {
      this.skyDome.position.copy(position);
    }
    this.boundsDirty = true;
    this.frustumDirty = true;
  }

  lerpLook(
    fromPos: THREE.Vector3,
    fromTarget: THREE.Vector3,
    toPos: THREE.Vector3,
    toTarget: THREE.Vector3,
    t: number,
  ): void {
    const u = THREE.MathUtils.clamp(t, 0, 1);
    this._lookPos.lerpVectors(fromPos, toPos, u);
    this._lookTarget.lerpVectors(fromTarget, toTarget, u);
    this.lookFrom(this._lookPos, this._lookTarget);
  }

  toggleShowcaseAngle(_focus?: { x: number; y: number }): void {
    const heroView = this.camDist > 42 && Math.abs(this.camTarget.x) < 10;
    if (heroView) {
      this.camDist = 28;
      this.camPitch = THREE.MathUtils.degToRad(56);
      this.camTarget.set(-46, 2.0, 0);
    } else {
      this.camDist = 86;
      this.camPitch = THREE.MathUtils.degToRad(29);
      this.camTarget.set(0, 3.2, -3.0);
    }
    this.updateCameraTransform();
  }

  updateCameraTransform(): void {
    const horiz = Math.cos(this.camPitch) * this.camDist;
    const vert = Math.sin(this.camPitch) * this.camDist;
    const sx = this.screenShake > 0 ? (Math.random() - 0.5) * this.screenShake : 0;
    const sz = this.screenShake > 0 ? (Math.random() - 0.5) * this.screenShake : 0;
    this.camera.position.set(
      this.camTarget.x + Math.sin(this.camYaw) * horiz + sx,
      this.camTarget.y + vert,
      this.camTarget.z + Math.cos(this.camYaw) * horiz + sz,
    );
    this.camera.lookAt(this.camTarget.x, this.camTarget.y, this.camTarget.z);
    this.camera.updateMatrixWorld();
    if (this.sunLight) {
      this.sunLight.target.position.set(this.camTarget.x, 0, this.camTarget.z);
      this.sunLight.position.set(this.camTarget.x + 30, 38, this.camTarget.z + 24);
      this.sunLight.target.updateMatrixWorld();
    }
    if (this.skyDome) {
      this.skyDome.position.set(this.camTarget.x, 0, this.camTarget.z);
    }
    this.boundsDirty = true;
    this.frustumDirty = true;
  }

  getViewportGroundBounds(): { minX: number; maxX: number; minZ: number; maxZ: number } | null {
    if (!this.boundsDirty && this.cachedBounds) {
      return this.cachedBounds;
    }
    let minX = Infinity;
    let maxX = -Infinity;
    let minZ = Infinity;
    let maxZ = -Infinity;
    let any = false;
    for (let i = 0; i < 4; i++) {
      this._raycaster.setFromCamera(this._corners[i], this.camera);
      if (this._raycaster.ray.intersectPlane(this._groundPlane, this._hit)) {
        any = true;
        if (this._hit.x < minX) minX = this._hit.x;
        if (this._hit.x > maxX) maxX = this._hit.x;
        if (this._hit.z < minZ) minZ = this._hit.z;
        if (this._hit.z > maxZ) maxZ = this._hit.z;
      }
    }
    this.boundsDirty = false;
    if (!any) {
      this.cachedBounds = null;
      return null;
    }
    if (!this.cachedBounds) {
      this.cachedBounds = { minX, maxX, minZ, maxZ };
    } else {
      this.cachedBounds.minX = minX;
      this.cachedBounds.maxX = maxX;
      this.cachedBounds.minZ = minZ;
      this.cachedBounds.maxZ = maxZ;
    }
    return this.cachedBounds;
  }

  screenToGround(clientX: number, clientY: number): THREE.Vector2 | null {
    const r = this.rect;
    this._ndc.set(
      ((clientX - r.left) / r.width) * 2 - 1,
      -((clientY - r.top) / r.height) * 2 + 1,
    );
    this._raycaster.setFromCamera(this._ndc, this.camera);

    const hFn = this.terrainHeightFn;
    if (hFn) {
      const origin = this._raycaster.ray.origin;
      const dir = this._raycaster.ray.direction;
      if (Math.abs(dir.y) > 1e-4) {
        const tStart = Math.max(0, (20 - origin.y) / dir.y);
        const tEnd = Math.max(tStart, (-10 - origin.y) / dir.y);
        const steps = 28;
        const dt = (tEnd - tStart) / steps;
        let prevT = tStart;
        let prevDiff = origin.y + dir.y * prevT - hFn(origin.x + dir.x * prevT, origin.z + dir.z * prevT);
        for (let i = 1; i <= steps; i++) {
          const t = tStart + dt * i;
          const px = origin.x + dir.x * t;
          const pz = origin.z + dir.z * t;
          const diff = origin.y + dir.y * t - hFn(px, pz);
          if ((prevDiff >= 0 && diff <= 0) || (prevDiff <= 0 && diff >= 0)) {
            let lo = prevT;
            let hi = t;
            for (let b = 0; b < 6; b++) {
              const mid = (lo + hi) * 0.5;
              const md = origin.y + dir.y * mid - hFn(origin.x + dir.x * mid, origin.z + dir.z * mid);
              if ((prevDiff >= 0 && md <= 0) || (prevDiff <= 0 && md >= 0)) {
                hi = mid;
              } else {
                lo = mid;
              }
            }
            const ft = (lo + hi) * 0.5;
            return new THREE.Vector2(origin.x + dir.x * ft, origin.z + dir.z * ft);
          }
          prevT = t;
          prevDiff = diff;
        }
      }
    }

    const gridMesh = this.gridTerrainMesh;
    if (gridMesh && gridMesh.visible) {
      const hits = this._raycaster.intersectObject(gridMesh, false);
      if (hits.length > 0) {
        return new THREE.Vector2(hits[0].point.x, hits[0].point.z);
      }
    } else if (!hFn) {
      const meshes = this.getTerrainRaycastMeshes();
      if (meshes.length > 0) {
        const hits = this._raycaster.intersectObjects(meshes, false);
        if (hits.length > 0) {
          return new THREE.Vector2(hits[0].point.x, hits[0].point.z);
        }
      }
    }

    if (this._raycaster.ray.intersectPlane(this._groundPlane, this._hit)) {
      return new THREE.Vector2(this._hit.x, this._hit.z);
    }
    return null;
  }

  worldToScreen(
    wx: number,
    wy: number,
    wz: number,
    out?: { x: number; y: number; visible: boolean },
  ): { x: number; y: number; visible: boolean } {
    this._proj.set(wx, wy, wz).project(this.camera);
    const r = this.rect;
    const x = (this._proj.x * 0.5 + 0.5) * r.width;
    const y = (-this._proj.y * 0.5 + 0.5) * r.height;
    const visible = this._proj.z >= -1 && this._proj.z <= 1;
    if (out) {
      out.x = x;
      out.y = y;
      out.visible = visible;
      return out;
    }
    return { x, y, visible };
  }
}
