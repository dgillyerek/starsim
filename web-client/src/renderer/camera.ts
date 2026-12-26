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
  }

  private get sunLight(): THREE.DirectionalLight | undefined { return this.getSunLight?.(); }
  private get skyDome(): THREE.Mesh | undefined { return this.getSkyDome?.(); }
  private get gridTerrainMesh(): THREE.Mesh | null { return this.getGridTerrainMesh?.() ?? null; }

  setArenaBounds(bounds: ArenaBounds): void {
    this.bounds = bounds;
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

  toggleShowcaseAngle(_focus?: { x: number; y: number }): void {
    const heroView = this.camDist > 42 && Math.abs(this.camTarget.x) < 10;
    if (heroView) {
      // Return to tactical RTS view on West Command Bastion
      this.camDist = 28;
      this.camPitch = THREE.MathUtils.degToRad(56);
      this.camTarget.set(-46, 2.0, 0);
    } else {
      // Exact sector09_keyart.jpg Hero Composition Framing (full West & East bastions + north radar mesas + ringed skybox!)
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
    if (this.sunLight) {
      this.sunLight.target.position.set(this.camTarget.x, 0, this.camTarget.z);
      this.sunLight.position.set(this.camTarget.x + 30, 38, this.camTarget.z + 24);
      this.sunLight.target.updateMatrixWorld();
    }
    if (this.skyDome) {
      this.skyDome.position.set(this.camTarget.x, 0, this.camTarget.z);
    }
  }

  getViewportGroundBounds(): { minX: number; maxX: number; minZ: number; maxZ: number } | null {
    const plane = new THREE.Plane(new THREE.Vector3(0, 1, 0), 0);
    const ray = new THREE.Raycaster();
    const hit = new THREE.Vector3();
    const corners = [
      new THREE.Vector2(-1, -1),
      new THREE.Vector2(1, -1),
      new THREE.Vector2(1, 1),
      new THREE.Vector2(-1, 1),
    ];
    let minX = Infinity;
    let maxX = -Infinity;
    let minZ = Infinity;
    let maxZ = -Infinity;
    let any = false;
    for (const c of corners) {
      ray.setFromCamera(c, this.camera);
      if (ray.ray.intersectPlane(plane, hit)) {
        any = true;
        minX = Math.min(minX, hit.x);
        maxX = Math.max(maxX, hit.x);
        minZ = Math.min(minZ, hit.z);
        maxZ = Math.max(maxZ, hit.z);
      }
    }
    return any ? { minX, maxX, minZ, maxZ } : null;
  }

  screenToGround(clientX: number, clientY: number): THREE.Vector2 | null {
    const rect = this.renderer.domElement.getBoundingClientRect();
    const ndcX = ((clientX - rect.left) / rect.width) * 2 - 1;
    const ndcY = -((clientY - rect.top) / rect.height) * 2 + 1;
    const raycaster = new THREE.Raycaster();
    raycaster.setFromCamera(new THREE.Vector2(ndcX, ndcY), this.camera);

    if (this.gridTerrainMesh && this.gridTerrainMesh.visible) {
      const hits = raycaster.intersectObject(this.gridTerrainMesh, false);
      if (hits.length > 0) {
        return new THREE.Vector2(hits[0].point.x, hits[0].point.z);
      }
    } else if (this.getTerrainRaycastMeshes().length > 0) {
      const hits = raycaster.intersectObjects(this.getTerrainRaycastMeshes(), false);
      if (hits.length > 0) {
        return new THREE.Vector2(hits[0].point.x, hits[0].point.z);
      }
    }

    const plane = new THREE.Plane(new THREE.Vector3(0, 1, 0), 0);
    const hit = new THREE.Vector3();
    if (raycaster.ray.intersectPlane(plane, hit)) {
      return new THREE.Vector2(hit.x, hit.z);
    }
    return null;
  }

  worldToScreen(wx: number, wy: number, wz: number): { x: number; y: number; visible: boolean } {
    const v = new THREE.Vector3(wx, wy, wz);
    v.project(this.camera);
    const rect = this.renderer.domElement.getBoundingClientRect();
    return {
      x: (v.x * 0.5 + 0.5) * rect.width,
      y: (-v.y * 0.5 + 0.5) * rect.height,
      visible: v.z >= -1 && v.z <= 1,
    };
  }


}
