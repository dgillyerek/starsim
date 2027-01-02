import * as THREE from 'three';
import {
  BuildingKind,
  Faction,
  LINK_STRIDE,
  ORDER_QUEUE_STRIDE,
  UnitKind,
  ZONE_STRIDE,
  ZoneKind,
} from '../simBridge';
import {
  AXIOM_CAPACITOR_BUILD_RADIUS,
  AXIOM_HQ_BUILD_RADIUS,
  AXIOM_PYLON_BUILD_RADIUS,
  AXIOM_UNIT_RELAY_BUILD_RADIUS,
  XENOVIR_HQ_BLOOM_RADIUS,
  XENOVIR_SUPPLY_BLOOM_RADIUS,
  XENOVIR_TENDRIL_BLOOM_RADIUS,
} from '../ui/placementCheck';
import type {
  RenderedBuildingInfo,
  RenderedResourceInfo,
  RenderedUnitInfo,
  RenderedZoneInfo,
} from './types';
import type { VfxTextureCache } from './vfxTextures';

const MAX_OVERLAY_SEGS = 256;
const MAX_OVERLAY_MARKERS = 256;
const MAX_LINK_SEGS = 128;

export class OverlayManager {
  private readonly scene: THREE.Scene;
  private readonly textures: VfxTextureCache;
  readonly overlayGroup = new THREE.Group();
  private overlayLines!: THREE.LineSegments;
  private overlayMarkers!: THREE.InstancedMesh;
  private placementGhost: THREE.Mesh | null = null;
  private lastGhostValid: boolean | null = null;
  private lastGhostFaction = -1;
  private buildFieldRings: THREE.Mesh[] = [];
  private buildFieldGeo = new THREE.RingGeometry(0.975, 1.0, 48);
  readonly zoneGroup = new THREE.Group();
  private zoneMeshes: THREE.Mesh[] = [];
  private zoneKinds: number[] = [];
  private linkLines!: THREE.LineSegments;
  private lastLinkCount = 0;
  readonly lastZones: RenderedZoneInfo[] = [];
  private thinRingGeo = new THREE.RingGeometry(0.92, 1.04, 24);
  private quadGeo = new THREE.PlaneGeometry(2, 2);
  private getTeamFactions: () => [number, number];
  private readonly _color = new THREE.Color();

  constructor(scene: THREE.Scene, textures: VfxTextureCache, getTeamFactions: () => [number, number]) {
    this.scene = scene;
    this.textures = textures;
    this.getTeamFactions = getTeamFactions;
    this.scene.add(this.overlayGroup);
    this.scene.add(this.zoneGroup);
    this.setupCommandOverlayPools();
    this.setupMeshLinkLines();
  }

  private setupCommandOverlayPools(): void {
    const lineGeo = new THREE.BufferGeometry();
    lineGeo.setAttribute('position', new THREE.BufferAttribute(new Float32Array(MAX_OVERLAY_SEGS * 6), 3));
    lineGeo.setAttribute('color', new THREE.BufferAttribute(new Float32Array(MAX_OVERLAY_SEGS * 6), 3));
    lineGeo.setDrawRange(0, 0);
    const lineMat = new THREE.LineBasicMaterial({
      vertexColors: true,
      transparent: true,
      opacity: 0.85,
    });
    this.overlayLines = new THREE.LineSegments(lineGeo, lineMat);
    this.overlayLines.frustumCulled = false;
    this.overlayGroup.add(this.overlayLines);

    const markerMat = new THREE.MeshBasicMaterial({
      color: 0xffffff,
      side: THREE.DoubleSide,
      transparent: true,
      opacity: 0.9,
      depthWrite: false,
    });
    this.overlayMarkers = new THREE.InstancedMesh(this.thinRingGeo, markerMat, MAX_OVERLAY_MARKERS);
    this.overlayMarkers.count = 0;
    this.overlayMarkers.frustumCulled = false;
    this.overlayGroup.add(this.overlayMarkers);
  }

  private setupMeshLinkLines(): void {
    const maxVerts = MAX_LINK_SEGS * 2;
    const geo = new THREE.BufferGeometry();
    geo.setAttribute('position', new THREE.BufferAttribute(new Float32Array(maxVerts * 3), 3));
    geo.setAttribute('color', new THREE.BufferAttribute(new Float32Array(maxVerts * 3), 3));
    geo.setDrawRange(0, 0);
    const mat = new THREE.LineBasicMaterial({
      vertexColors: true,
      transparent: true,
      opacity: 0.72,
    });
    this.linkLines = new THREE.LineSegments(geo, mat);
    this.linkLines.frustumCulled = false;
    this.scene.add(this.linkLines);
  }

  syncCommandOverlays(
    selectedIds: ReadonlySet<number>,
    selectedBuildingId: number | null,
    queueData: Float32Array | null,
    queueCount: number,
    lastRenderedUnits: Map<number, RenderedUnitInfo>,
    lastBuildings: Map<number, RenderedBuildingInfo>,
    _lastResources: Map<number, RenderedResourceInfo>,
  ): void {
    const linePos = this.overlayLines.geometry.getAttribute('position') as THREE.BufferAttribute;
    const lineCol = this.overlayLines.geometry.getAttribute('color') as THREE.BufferAttribute;
    let segCount = 0;

    const addLine = (x0: number, y0: number, z0: number, x1: number, y1: number, z1: number, hex: number) => {
      if (segCount >= MAX_OVERLAY_SEGS) return;
      this._color.setHex(hex);
      const v = segCount * 2;
      linePos.setXYZ(v, x0, z0 + 0.18, y0);
      linePos.setXYZ(v + 1, x1, z1 + 0.18, y1);
      lineCol.setXYZ(v, this._color.r, this._color.g, this._color.b);
      lineCol.setXYZ(v + 1, this._color.r, this._color.g, this._color.b);
      segCount++;
    };

    if (selectedBuildingId !== null) {
      const b = lastBuildings.get(selectedBuildingId);
      if (b && b.rallySet) {
        addLine(b.x, b.y, b.z, b.rallyX, b.rallyY, b.z, 0x7ad7ff);
      }
    }

    if (queueData && queueCount > 0 && selectedIds.size > 0) {
      const byUnit = new Map<number, { seq: number; x: number; y: number; kind: number }[]>();
      for (let i = 0; i < queueCount; i++) {
        const off = i * ORDER_QUEUE_STRIDE;
        const uid = Math.round(queueData[off]);
        if (!selectedIds.has(uid)) continue;
        const seq = Math.round(queueData[off + 1]);
        if (seq <= 0) continue;
        let list = byUnit.get(uid);
        if (!list) {
          list = [];
          byUnit.set(uid, list);
        }
        list.push({
          seq,
          kind: Math.round(queueData[off + 2]),
          x: queueData[off + 3],
          y: queueData[off + 4],
        });
      }
      for (const [uid, waypoints] of byUnit) {
        const unit = lastRenderedUnits.get(uid);
        if (!unit) continue;
        waypoints.sort((a, b) => a.seq - b.seq);
        let px = unit.x;
        let py = unit.y;
        const pz = unit.z;
        for (const wp of waypoints) {
          const col = wp.kind === 2 || wp.kind === 3 || wp.kind === 5 ? 0xff6b78 : wp.kind === 4 ? 0xffd24c : 0x7dffb0;
          addLine(px, py, pz, wp.x, wp.y, pz, col);
          px = wp.x;
          py = wp.y;
        }
      }
    }

    if (segCount > 0 || this.overlayLines.geometry.drawRange.count > 0) {
      linePos.needsUpdate = true;
      lineCol.needsUpdate = true;
      this.overlayLines.geometry.setDrawRange(0, segCount * 2);
    }
    this.overlayMarkers.count = 0;
  }

  setPlacementGhost(x: number, y: number, z: number, radius: number, valid: boolean): void {
    const pf = this.getTeamFactions()[0];
    if (!this.placementGhost) {
      this.placementGhost = new THREE.Mesh(
        this.quadGeo,
        new THREE.MeshBasicMaterial({
          color: this.textures.selectionColorForFaction(pf),
          map: this.textures.selectionTexForFaction(pf),
          side: THREE.DoubleSide,
          transparent: true,
          opacity: 0.86,
          depthWrite: false,
          blending: THREE.AdditiveBlending,
        }),
      );
      this.placementGhost.rotation.x = -Math.PI / 2;
      this.scene.add(this.placementGhost);
      this.lastGhostFaction = pf;
      this.lastGhostValid = valid;
    }
    this.placementGhost.visible = true;
    this.placementGhost.position.set(x, z + 0.06, y);
    this.placementGhost.scale.setScalar(radius * 1.22);
    if (this.lastGhostFaction !== pf || this.lastGhostValid !== valid) {
      const ghostMat = this.placementGhost.material as THREE.MeshBasicMaterial;
      ghostMat.map = this.textures.selectionTexForFaction(pf);
      ghostMat.color.setHex(valid ? this.textures.selectionColorForFaction(pf) : 0xff4655);
      this.lastGhostFaction = pf;
      this.lastGhostValid = valid;
    }
  }

  syncBuildFieldRings(
    buildingKind: number,
    lastBuildings: Map<number, RenderedBuildingInfo>,
    lastRenderedUnits: Map<number, RenderedUnitInfo>,
  ): void {
    const isAxiomField =
      buildingKind === BuildingKind.ChassisCompiler ||
      buildingKind === BuildingKind.SingularityForge ||
      buildingKind === BuildingKind.AxiomSentinel;
    const isXenovirField =
      buildingKind === BuildingKind.GestationPolyp ||
      buildingKind === BuildingKind.ChrysalisPit ||
      buildingKind === BuildingKind.XenovirSupplyNode ||
      buildingKind === BuildingKind.XenovirSpine;

    const specs: Array<{ x: number; y: number; z: number; r: number }> = [];
    if (isAxiomField) {
      for (const b of lastBuildings.values()) {
        if (b.team !== 0 || b.constructProgress < 0.999) continue;
        let r = 0;
        if (b.kind === BuildingKind.CommandHQ && b.faction === Faction.Axiom) {
          r = AXIOM_HQ_BUILD_RADIUS;
        } else if (b.kind === BuildingKind.AxiomSupplyCapacitor) {
          r = AXIOM_CAPACITOR_BUILD_RADIUS;
        } else if (b.kind === BuildingKind.SiphonPylon) {
          r = AXIOM_PYLON_BUILD_RADIUS;
        }
        if (r > 0) specs.push({ x: b.x, y: b.y, z: b.z, r });
      }
      for (const u of lastRenderedUnits.values()) {
        if (u.team !== 0) continue;
        const isRelay =
          (u.kind === UnitKind.Tessera && u.formMode === 1) ||
          u.kind === UnitKind.SanctumWarden;
        if (isRelay) specs.push({ x: u.x, y: u.y, z: u.z, r: AXIOM_UNIT_RELAY_BUILD_RADIUS });
      }
    } else if (isXenovirField) {
      for (const b of lastBuildings.values()) {
        if (b.team !== 0 || b.constructProgress < 0.999) continue;
        let r = 0;
        if (b.kind === BuildingKind.CommandHQ && b.faction === Faction.Xenovir) {
          r = XENOVIR_HQ_BLOOM_RADIUS;
        } else if (b.kind === BuildingKind.XenovirSupplyNode) {
          r = XENOVIR_SUPPLY_BLOOM_RADIUS;
        } else if (b.kind === BuildingKind.BloomTendril) {
          r = XENOVIR_TENDRIL_BLOOM_RADIUS;
        }
        if (r > 0) specs.push({ x: b.x, y: b.y, z: b.z, r });
      }
    }

    const color = isAxiomField ? 0x3ef0ff : 0xd06bff;
    while (this.buildFieldRings.length < specs.length) {
      const mat = new THREE.MeshBasicMaterial({
        color,
        side: THREE.DoubleSide,
        transparent: true,
        opacity: 0.42,
        depthWrite: false,
        blending: THREE.AdditiveBlending,
      });
      const mesh = new THREE.Mesh(this.buildFieldGeo, mat);
      mesh.rotation.x = -Math.PI / 2;
      this.overlayGroup.add(mesh);
      this.buildFieldRings.push(mesh);
    }
    for (let i = 0; i < this.buildFieldRings.length; i++) {
      const m = this.buildFieldRings[i];
      if (i >= specs.length) {
        m.visible = false;
        continue;
      }
      const sp = specs[i];
      m.visible = true;
      m.position.set(sp.x, sp.z + 0.14, sp.y);
      m.scale.setScalar(sp.r);
      const mat = m.material as THREE.MeshBasicMaterial;
      mat.color.setHex(color);
    }
  }

  clearPlacementGhost(): void {
    if (this.placementGhost) this.placementGhost.visible = false;
    for (const r of this.buildFieldRings) {
      r.visible = false;
    }
  }

  updateGroundZones(zoneData: Float32Array, zoneCount: number, elapsedSec: number): void {
    this.lastZones.length = 0;
    while (this.zoneMeshes.length < zoneCount) {
      const mat = new THREE.MeshBasicMaterial({
        color: 0x2df5c8,
        side: THREE.DoubleSide,
        transparent: true,
        opacity: 0.28,
        depthWrite: false,
        blending: THREE.AdditiveBlending,
      });
      const mesh = new THREE.Mesh(this.quadGeo, mat);
      mesh.rotation.x = -Math.PI / 2;
      this.zoneGroup.add(mesh);
      this.zoneMeshes.push(mesh);
      this.zoneKinds.push(-1);
    }
    for (let i = 0; i < this.zoneMeshes.length; i++) {
      const m = this.zoneMeshes[i];
      if (i >= zoneCount) {
        m.visible = false;
        continue;
      }
      const off = i * ZONE_STRIDE;
      const zkind = Math.round(zoneData[off]);
      const team = Math.round(zoneData[off + 1]);
      const x = zoneData[off + 2];
      const y = zoneData[off + 3];
      const z = zoneData[off + 4];
      const rad = zoneData[off + 5];
      this.lastZones.push({ kind: zkind, team, x, y, radius: rad });

      m.visible = true;
      m.position.set(x, z + 0.045, y);
      m.scale.setScalar(rad * (1.0 + Math.sin(elapsedSec * 4 + i) * 0.04));

      if (this.zoneKinds[i] !== zkind) {
        this.zoneKinds[i] = zkind;
        const mat = m.material as THREE.MeshBasicMaterial;
        if (zkind === ZoneKind.BioBloom) {
          mat.map = this.textures.getVfxMyceliumTex();
          mat.color.setHex(0xffffff);
          mat.opacity = 0.62;
        } else if (zkind === ZoneKind.PhalanxAura) {
          mat.map = this.textures.getVfxChevronTex();
          mat.color.setHex(0xffc14a);
          mat.opacity = 0.28;
        } else if (zkind === ZoneKind.FaradayAura) {
          mat.map = this.textures.getVfxHexTex();
          mat.color.setHex(0xd4893a);
          mat.opacity = 0.16;
        } else if (zkind === ZoneKind.SanctuaryAura) {
          mat.map = this.textures.getVfxHexTex();
          mat.color.setHex(0x62f4ff);
          mat.opacity = 0.14;
        } else {
          mat.map = this.textures.getVfxHexTex();
          mat.color.setHex(0x47f5ff);
          mat.opacity = 0.26;
        }
        mat.needsUpdate = true;
      }
    }
  }

  updateMeshLinkLines(linkData: Float32Array, linkCount: number): void {
    const maxSegs = Math.min(linkCount, MAX_LINK_SEGS);
    if (maxSegs === 0 && this.lastLinkCount === 0) {
      return;
    }
    this.lastLinkCount = maxSegs;
    const posAttr = this.linkLines.geometry.getAttribute('position') as THREE.BufferAttribute;
    const colAttr = this.linkLines.geometry.getAttribute('color') as THREE.BufferAttribute;

    for (let i = 0; i < maxSegs; i++) {
      const off = i * LINK_STRIDE;
      const team = Math.round(linkData[off]);
      const v = i * 2;
      posAttr.setXYZ(v, linkData[off + 1], linkData[off + 3] + 0.35, linkData[off + 2]);
      posAttr.setXYZ(v + 1, linkData[off + 4], linkData[off + 6] + 0.35, linkData[off + 5]);
      if (team === 0) {
        colAttr.setXYZ(v, 0.25, 0.92, 1.0);
        colAttr.setXYZ(v + 1, 0.25, 0.92, 1.0);
      } else {
        colAttr.setXYZ(v, 1.0, 0.72, 0.25);
        colAttr.setXYZ(v + 1, 1.0, 0.72, 0.25);
      }
    }
    posAttr.needsUpdate = true;
    colAttr.needsUpdate = true;
    this.linkLines.geometry.setDrawRange(0, maxSegs * 2);
  }

  clear(): void {
    this.overlayLines.geometry.setDrawRange(0, 0);
    this.overlayMarkers.count = 0;
    this.lastLinkCount = 0;
    this.linkLines.geometry.setDrawRange(0, 0);
    this.clearPlacementGhost();
    for (const z of this.zoneMeshes) {
      z.visible = false;
    }
    this.lastZones.length = 0;
  }
}
