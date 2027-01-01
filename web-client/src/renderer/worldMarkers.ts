import * as THREE from 'three';
import { Faction, ORDER_QUEUE_STRIDE } from '../simBridge';
import type { RenderedBuildingInfo, RenderedUnitInfo } from './types';
import {
  createWorldMarkerBillboardMaterial,
  createWorldMarkerRingMaterial,
  createWorldMarkerSpriteMaterial,
} from './worldMarkerShaders';

export type OrderPingKind = 'move' | 'attack' | 'rally';

const MAX_PINGS = 28;
const MAX_WAYPOINTS = 72;
const MAX_RALLIES = 12;

const MARKER_URLS = {
  rallyVanguard: '/assets/ui/markers/rally_vanguard.png',
  rallyAxiom: '/assets/ui/markers/rally_axiom.png',
  rallyXenovir: '/assets/ui/markers/rally_xenovir.png',
  pingAttack: '/assets/ui/markers/ping_attack.png',
  pingMove: '/assets/ui/markers/ping_move.png',
} as const;

interface PingSlot {
  active: boolean;
  kind: OrderPingKind;
  x: number;
  y: number;
  z: number;
  life: number;
  maxLife: number;
  sprite: THREE.Mesh;
  ring: THREE.Mesh;
}

interface WaypointSlot {
  sprite: THREE.Mesh;
  ring: THREE.Mesh;
}

interface RallySlot {
  sprite: THREE.Sprite;
  ring: THREE.Mesh;
  faction: number;
}

export class WorldMarkerSystem {
  readonly group = new THREE.Group();
  private readonly loader = new THREE.TextureLoader();
  private readonly textures = new Map<string, THREE.Texture>();
  private readonly pingPool: PingSlot[] = [];
  private readonly waypointPool: WaypointSlot[] = [];
  private readonly rallyPool: RallySlot[] = [];
  private readonly pingGeo = new THREE.PlaneGeometry(1, 1);
  private readonly ringGeo = new THREE.PlaneGeometry(1, 1);
  private readonly moveRingMat: THREE.ShaderMaterial;
  private readonly attackRingMat: THREE.ShaderMaterial;
  private readonly rallyRingMats: THREE.ShaderMaterial[];
  private ready = false;
  private loadPromise: Promise<void> | null = null;

  constructor(scene: THREE.Scene) {
    this.group.name = 'worldMarkers';
    scene.add(this.group);
    this.moveRingMat = createWorldMarkerRingMaterial(0x4ce8ff, true);
    this.attackRingMat = createWorldMarkerRingMaterial(0xff4a3a, false);
    this.rallyRingMats = [
      createWorldMarkerRingMaterial(0xffc14a, false),
      createWorldMarkerRingMaterial(0x4ce8ff, false),
      createWorldMarkerRingMaterial(0xd86bff, false),
    ];
    this.buildPools();
    void this.ensureLoaded();
  }

  ensureLoaded(): Promise<void> {
    if (this.ready) return Promise.resolve();
    if (this.loadPromise) return this.loadPromise;
    this.loadPromise = Promise.all(
      Object.values(MARKER_URLS).map(
        (url) =>
          new Promise<void>((resolve) => {
            this.loader.load(
              url,
              (tex) => {
                tex.colorSpace = THREE.SRGBColorSpace;
                tex.anisotropy = 4;
                tex.needsUpdate = true;
                this.textures.set(url, tex);
                resolve();
              },
              undefined,
              () => resolve(),
            );
          }),
      ),
    ).then(() => {
      this.ready = true;
      this.applyTextures();
    });
    return this.loadPromise;
  }

  spawnPing(kind: OrderPingKind, x: number, y: number, z: number): void {
    const slot = this.pingPool.find((p) => !p.active) ?? this.pingPool[0];
    slot.active = true;
    slot.kind = kind;
    slot.x = x;
    slot.y = y;
    slot.z = z;
    slot.life = kind === 'attack' ? 0.72 : 0.64;
    slot.maxLife = slot.life;
    this.bindPingVisual(slot);
    slot.sprite.visible = true;
    slot.ring.visible = true;
  }

  spawnFromColor(x: number, y: number, colorHex: number, z: number): void {
    const kind: OrderPingKind =
      colorHex === 0xff4655 || colorHex === 0xff6b78
        ? 'attack'
        : colorHex === 0x7ad7ff
          ? 'rally'
          : 'move';
    this.spawnPing(kind, x, y, z);
  }

  syncPersistent(
    selectedIds: ReadonlySet<number>,
    selectedBuildingId: number | null,
    queueData: Float32Array | null,
    queueCount: number,
    lastRenderedUnits: Map<number, RenderedUnitInfo>,
    lastBuildings: Map<number, RenderedBuildingInfo>,
    elapsedSec: number,
    getTerrainZ: (x: number, y: number) => number,
  ): void {
    this.syncRallies(selectedBuildingId, lastBuildings, elapsedSec, getTerrainZ, null);
    this.syncWaypoints(selectedIds, queueData, queueCount, lastRenderedUnits, elapsedSec, getTerrainZ);
  }

  syncPreviewRallies(
    lastBuildings: Map<number, RenderedBuildingInfo>,
    elapsedSec: number,
    getTerrainZ: (x: number, y: number) => number,
  ): void {
    this.syncRallies(null, lastBuildings, elapsedSec, getTerrainZ, lastBuildings);
  }

  update(dt: number, elapsedSec: number): void {
    this.moveRingMat.uniforms.uTime.value = elapsedSec;
    this.attackRingMat.uniforms.uTime.value = elapsedSec;
    for (const mat of this.rallyRingMats) mat.uniforms.uTime.value = elapsedSec;

    for (const slot of this.pingPool) {
      if (!slot.active) continue;
      slot.life -= dt;
      if (slot.life <= 0) {
        slot.active = false;
        slot.sprite.visible = false;
        slot.ring.visible = false;
        continue;
      }
      const t = 1 - slot.life / slot.maxLife;
      const pop = t < 0.18 ? 0.55 + (t / 0.18) * 0.55 : 1.1 - (t - 0.18) * 0.18;
      const fade = t < 0.7 ? 1 : 1 - (t - 0.7) / 0.3;
      const base = slot.kind === 'attack' ? 2.85 : slot.kind === 'rally' ? 2.35 : 2.65;
      slot.sprite.position.set(slot.x, slot.z + 0.07, slot.y);
      slot.sprite.scale.setScalar(base * pop);
      (slot.sprite.material as THREE.MeshBasicMaterial).opacity = 0.96 * fade;
      slot.ring.position.set(slot.x, slot.z + 0.05, slot.y);
      slot.ring.scale.setScalar(base * (0.72 + t * 0.85));
      (slot.ring.material as THREE.ShaderMaterial).uniforms.uOpacity.value = 0.85 * fade;
    }
  }

  clear(): void {
    for (const slot of this.pingPool) {
      slot.active = false;
      slot.sprite.visible = false;
      slot.ring.visible = false;
    }
    for (const slot of this.waypointPool) {
      slot.sprite.visible = false;
      slot.ring.visible = false;
    }
    for (const slot of this.rallyPool) {
      slot.sprite.visible = false;
      slot.ring.visible = false;
    }
  }

  private buildPools(): void {
    for (let i = 0; i < MAX_PINGS; i++) {
      const sprite = new THREE.Mesh(this.pingGeo, createWorldMarkerSpriteMaterial(null));
      sprite.rotation.x = -Math.PI / 2;
      sprite.visible = false;
      sprite.frustumCulled = false;
      sprite.renderOrder = 4;
      const ring = new THREE.Mesh(this.ringGeo, this.moveRingMat.clone());
      ring.rotation.x = -Math.PI / 2;
      ring.visible = false;
      ring.frustumCulled = false;
      ring.renderOrder = 3;
      this.group.add(sprite, ring);
      this.pingPool.push({
        active: false,
        kind: 'move',
        x: 0,
        y: 0,
        z: 0,
        life: 0,
        maxLife: 1,
        sprite,
        ring,
      });
    }

    for (let i = 0; i < MAX_WAYPOINTS; i++) {
      const sprite = new THREE.Mesh(this.pingGeo, createWorldMarkerSpriteMaterial(null));
      sprite.rotation.x = -Math.PI / 2;
      sprite.visible = false;
      sprite.frustumCulled = false;
      sprite.renderOrder = 3;
      const ring = new THREE.Mesh(this.ringGeo, this.moveRingMat.clone());
      ring.rotation.x = -Math.PI / 2;
      ring.visible = false;
      ring.frustumCulled = false;
      this.group.add(sprite, ring);
      this.waypointPool.push({ sprite, ring });
    }

    for (let i = 0; i < MAX_RALLIES; i++) {
      const sprite = new THREE.Sprite(createWorldMarkerBillboardMaterial(null));
      sprite.center.set(0.5, 0.06);
      sprite.visible = false;
      sprite.frustumCulled = false;
      sprite.renderOrder = 5;
      const ring = new THREE.Mesh(this.ringGeo, this.rallyRingMats[0].clone());
      ring.rotation.x = -Math.PI / 2;
      ring.visible = false;
      ring.frustumCulled = false;
      this.group.add(sprite, ring);
      this.rallyPool.push({ sprite, ring, faction: -1 });
    }
  }

  private applyTextures(): void {
    for (const slot of this.pingPool) this.bindPingVisual(slot);
    for (const slot of this.waypointPool) {
      this.setMeshMap(slot.sprite, this.textures.get(MARKER_URLS.pingMove) ?? null);
    }
  }

  private bindPingVisual(slot: PingSlot): void {
    const url = slot.kind === 'attack' ? MARKER_URLS.pingAttack : MARKER_URLS.pingMove;
    this.setMeshMap(slot.sprite, this.textures.get(url) ?? null);
    const ringMat = slot.ring.material as THREE.ShaderMaterial;
    const src = slot.kind === 'attack' ? this.attackRingMat : this.moveRingMat;
    ringMat.uniforms.uColor.value.copy(src.uniforms.uColor.value);
    ringMat.uniforms.uDiamond.value = slot.kind === 'attack' ? 0 : 1;
  }

  private setMeshMap(mesh: THREE.Mesh, map: THREE.Texture | null): void {
    const mat = mesh.material as THREE.MeshBasicMaterial;
    if (mat.map !== map) {
      mat.map = map;
      mat.needsUpdate = true;
    }
  }

  private rallyUrl(faction: number): string {
    if (faction === Faction.Axiom) return MARKER_URLS.rallyAxiom;
    if (faction === Faction.Xenovir) return MARKER_URLS.rallyXenovir;
    return MARKER_URLS.rallyVanguard;
  }

  private syncRallies(
    selectedBuildingId: number | null,
    lastBuildings: Map<number, RenderedBuildingInfo>,
    elapsedSec: number,
    getTerrainZ: (x: number, y: number) => number,
    previewAll: Map<number, RenderedBuildingInfo> | null,
  ): void {
    let used = 0;
    if (previewAll) {
      for (const b of previewAll.values()) {
        if (b.rallySet && b.team === 0) this.placeRally(used++, b, elapsedSec, getTerrainZ);
      }
    } else if (selectedBuildingId !== null) {
      const b = lastBuildings.get(selectedBuildingId);
      if (b && b.rallySet && b.team === 0) {
        this.placeRally(used++, b, elapsedSec, getTerrainZ);
      }
    }
    for (let i = used; i < this.rallyPool.length; i++) {
      this.rallyPool[i].sprite.visible = false;
      this.rallyPool[i].ring.visible = false;
    }
  }

  private placeRally(
    index: number,
    b: RenderedBuildingInfo,
    elapsedSec: number,
    getTerrainZ: (x: number, y: number) => number,
  ): void {
    const slot = this.rallyPool[index];
    if (!slot) return;
    const z = getTerrainZ(b.rallyX, b.rallyY);
    const bob = Math.sin(elapsedSec * 2.4) * 0.06;
    const pulse = 1 + Math.sin(elapsedSec * 3.1) * 0.035;
    const tex = this.textures.get(this.rallyUrl(b.faction)) ?? null;
    const mat = slot.sprite.material as THREE.SpriteMaterial;
    if (mat.map !== tex) {
      mat.map = tex;
      mat.needsUpdate = true;
    }
    slot.sprite.visible = true;
    slot.sprite.position.set(b.rallyX, z + 0.02 + bob, b.rallyY);
    const height = b.faction === Faction.Axiom ? 2.95 : b.faction === Faction.Xenovir ? 2.75 : 2.85;
    slot.sprite.scale.set(height * 0.82 * pulse, height * pulse, 1);
    slot.ring.visible = true;
    slot.ring.position.set(b.rallyX, z + 0.045, b.rallyY);
    slot.ring.scale.setScalar(2.05 * pulse);
    const ringMat = slot.ring.material as THREE.ShaderMaterial;
    const src = this.rallyRingMats[b.faction === Faction.Axiom ? 1 : b.faction === Faction.Xenovir ? 2 : 0];
    ringMat.uniforms.uColor.value.copy(src.uniforms.uColor.value);
    ringMat.uniforms.uOpacity.value = 0.55;
    slot.faction = b.faction;
  }

  private syncWaypoints(
    selectedIds: ReadonlySet<number>,
    queueData: Float32Array | null,
    queueCount: number,
    lastRenderedUnits: Map<number, RenderedUnitInfo>,
    elapsedSec: number,
    getTerrainZ: (x: number, y: number) => number,
  ): void {
    let used = 0;
    if (queueData && queueCount > 0 && selectedIds.size > 0) {
      const seen = new Set<string>();
      for (let i = 0; i < queueCount && used < MAX_WAYPOINTS; i++) {
        const off = i * ORDER_QUEUE_STRIDE;
        const uid = Math.round(queueData[off]);
        if (!selectedIds.has(uid)) continue;
        const seq = Math.round(queueData[off + 1]);
        if (seq <= 0) continue;
        const kind = Math.round(queueData[off + 2]);
        const x = queueData[off + 3];
        const y = queueData[off + 4];
        const key = `${kind}:${x.toFixed(2)}:${y.toFixed(2)}`;
        if (seen.has(key)) continue;
        seen.add(key);
        if (!lastRenderedUnits.get(uid)) continue;
        const attack = kind === 2 || kind === 3 || kind === 5;
        this.placeWaypoint(used++, x, y, getTerrainZ(x, y), attack, elapsedSec, seq);
      }
    }
    for (let i = used; i < this.waypointPool.length; i++) {
      this.waypointPool[i].sprite.visible = false;
      this.waypointPool[i].ring.visible = false;
    }
  }

  private placeWaypoint(
    index: number,
    x: number,
    y: number,
    z: number,
    attack: boolean,
    elapsedSec: number,
    seq: number,
  ): void {
    const slot = this.waypointPool[index];
    const url = attack ? MARKER_URLS.pingAttack : MARKER_URLS.pingMove;
    this.setMeshMap(slot.sprite, this.textures.get(url) ?? null);
    const pulse = 1 + Math.sin(elapsedSec * 4.2 + seq) * 0.05;
    slot.sprite.visible = true;
    slot.sprite.position.set(x, z + 0.065, y);
    slot.sprite.scale.setScalar((attack ? 1.78 : 1.64) * pulse);
    (slot.sprite.material as THREE.MeshBasicMaterial).opacity = 0.88;
    const ringMat = slot.ring.material as THREE.ShaderMaterial;
    const src = attack ? this.attackRingMat : this.moveRingMat;
    ringMat.uniforms.uColor.value.copy(src.uniforms.uColor.value);
    ringMat.uniforms.uDiamond.value = attack ? 0 : 1;
    ringMat.uniforms.uOpacity.value = 0.42;
    slot.ring.visible = true;
    slot.ring.position.set(x, z + 0.04, y);
    slot.ring.scale.setScalar(1.35 * pulse);
  }
}
