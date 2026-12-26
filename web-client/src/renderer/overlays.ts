import * as THREE from 'three';
import {
  LINK_STRIDE,
  ORDER_QUEUE_STRIDE,
  ZONE_STRIDE,
  ZoneKind,
} from '../simBridge';
import type {
  RenderedBuildingInfo,
  RenderedResourceInfo,
  RenderedUnitInfo,
  RenderedZoneInfo,
} from './types';
import type { VfxTextureCache } from './vfxTextures';

export class OverlayManager {
  private readonly scene: THREE.Scene;
  private readonly textures: VfxTextureCache;
  readonly overlayGroup = new THREE.Group();
  private overlayLines: THREE.Line[] = [];
  private overlayMarkers: THREE.Mesh[] = [];
  private placementGhost: THREE.Mesh | null = null;
  readonly zoneGroup = new THREE.Group();
  private zoneMeshes: THREE.Mesh[] = [];
  private linkLines!: THREE.LineSegments;
  readonly lastZones: RenderedZoneInfo[] = [];
  private thinRingGeo = new THREE.RingGeometry(0.92, 1.04, 24);
  private quadGeo = new THREE.PlaneGeometry(2, 2);
  private getTeamFactions: () => [number, number];

  constructor(scene: THREE.Scene, textures: VfxTextureCache, getTeamFactions: () => [number, number]) {
    this.scene = scene;
    this.textures = textures;
    this.getTeamFactions = getTeamFactions;
    this.scene.add(this.overlayGroup);
    this.scene.add(this.zoneGroup);
    this.setupMeshLinkLines();
  }

  private get teamFactions(): [number, number] { return this.getTeamFactions(); }
  private selectionTexForFaction(faction: number): THREE.CanvasTexture { return this.textures.selectionTexForFaction(faction); }
  private selectionColorForFaction(faction: number): number { return this.textures.selectionColorForFaction(faction); }
  private getVfxMyceliumTex(): THREE.CanvasTexture { return this.textures.getVfxMyceliumTex(); }
  private getVfxChevronTex(): THREE.CanvasTexture { return this.textures.getVfxChevronTex(); }
  private getVfxHexTex(): THREE.CanvasTexture { return this.textures.getVfxHexTex(); }

  private setupMeshLinkLines(): void {
    const maxVerts = 256;
    const pos = new Float32Array(maxVerts * 3);
    const col = new Float32Array(maxVerts * 3);
    const geo = new THREE.BufferGeometry();
    geo.setAttribute('position', new THREE.BufferAttribute(pos, 3));
    geo.setAttribute('color', new THREE.BufferAttribute(col, 3));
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
    for (const line of this.overlayLines) {
      this.overlayGroup.remove(line);
      line.geometry.dispose();
      (line.material as THREE.Material).dispose();
    }
    for (const marker of this.overlayMarkers) {
      this.overlayGroup.remove(marker);
      (marker.material as THREE.Material).dispose();
    }
    this.overlayLines = [];
    this.overlayMarkers = [];

    const addLine = (x0: number, y0: number, z0: number, x1: number, y1: number, z1: number, color: number) => {
      const geo = new THREE.BufferGeometry().setFromPoints([
        new THREE.Vector3(x0, z0 + 0.18, y0),
        new THREE.Vector3(x1, z1 + 0.18, y1),
      ]);
      const line = new THREE.Line(geo, new THREE.LineBasicMaterial({ color, transparent: true, opacity: 0.85 }));
      this.overlayGroup.add(line);
      this.overlayLines.push(line);
    };
    const addMarker = (x: number, y: number, z: number, color: number, scale = 0.28) => {
      const mesh = new THREE.Mesh(
        this.thinRingGeo,
        new THREE.MeshBasicMaterial({ color, side: THREE.DoubleSide, transparent: true, opacity: 0.9, depthWrite: false }),
      );
      mesh.rotation.x = -Math.PI / 2;
      mesh.position.set(x, z + 0.1, y);
      mesh.scale.setScalar(scale);
      this.overlayGroup.add(mesh);
      this.overlayMarkers.push(mesh);
    };

    if (selectedBuildingId !== null) {
      const b = lastBuildings.get(selectedBuildingId);
      if (b && b.rallySet) {
        const rz = b.z;
        addLine(b.x, b.y, b.z, b.rallyX, b.rallyY, rz, 0x7ad7ff);
        addMarker(b.rallyX, b.rallyY, rz, b.rallyNodeId > 0 ? 0xffd24c : 0x7ad7ff, 0.42);
      }
    }

    if (!queueData || queueCount <= 0 || selectedIds.size === 0) return;
    const byUnit = new Map<number, { seq: number; x: number; y: number; kind: number }[]>();
    for (let i = 0; i < queueCount; i++) {
      const off = i * ORDER_QUEUE_STRIDE;
      const uid = Math.round(queueData[off]);
      if (!selectedIds.has(uid)) continue;
      const seq = Math.round(queueData[off + 1]);
      if (seq <= 0) continue;
      const list = byUnit.get(uid) ?? [];
      list.push({
        seq,
        kind: Math.round(queueData[off + 2]),
        x: queueData[off + 3],
        y: queueData[off + 4],
      });
      byUnit.set(uid, list);
    }
    for (const [uid, waypoints] of byUnit) {
      const unit = lastRenderedUnits.get(uid);
      if (!unit) continue;
      waypoints.sort((a, b) => a.seq - b.seq);
      let px = unit.x;
      let py = unit.y;
      let pz = unit.z;
      for (const wp of waypoints) {
        const wz = pz;
        const col = wp.kind === 2 || wp.kind === 3 || wp.kind === 5 ? 0xff6b78 : wp.kind === 4 ? 0xffd24c : 0x7dffb0;
        addLine(px, py, pz, wp.x, wp.y, wz, col);
        addMarker(wp.x, wp.y, wz, col, 0.26);
        px = wp.x;
        py = wp.y;
        pz = wz;
      }
    }
  }

  setPlacementGhost(x: number, y: number, z: number, radius: number, valid: boolean): void {
    if (!this.placementGhost) {
      const pf = this.teamFactions[0];
      this.placementGhost = new THREE.Mesh(
        this.quadGeo,
        new THREE.MeshBasicMaterial({
          color: this.selectionColorForFaction(pf),
          map: this.selectionTexForFaction(pf),
          side: THREE.DoubleSide,
          transparent: true,
          opacity: 0.86,
          depthWrite: false,
          blending: THREE.AdditiveBlending,
        }),
      );
      this.placementGhost.rotation.x = -Math.PI / 2;
      this.scene.add(this.placementGhost);
    }
    this.placementGhost.visible = true;
    this.placementGhost.position.set(x, z + 0.06, y);
    this.placementGhost.scale.setScalar(radius * 1.22);
    const ghostMat = this.placementGhost.material as THREE.MeshBasicMaterial;
    ghostMat.map = this.selectionTexForFaction(this.teamFactions[0]);
    ghostMat.color.setHex(valid ? this.selectionColorForFaction(this.teamFactions[0]) : 0xff4655);
    ghostMat.needsUpdate = true;
  }

  clearPlacementGhost(): void {
    if (this.placementGhost) this.placementGhost.visible = false;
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
      });
      const mesh = new THREE.Mesh(this.quadGeo, mat);
      mesh.rotation.x = -Math.PI / 2;
      this.zoneGroup.add(mesh);
      this.zoneMeshes.push(mesh);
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
      const pulse = 1.0 + Math.sin(elapsedSec * 4 + i) * 0.04;
      m.scale.setScalar(rad * pulse);
      const mat = m.material as THREE.MeshBasicMaterial;
      if (zkind === ZoneKind.BioBloom) {
        mat.map = this.getVfxMyceliumTex();
        mat.color.setHex(0xffffff);
        mat.opacity = 0.62;
        mat.blending = THREE.AdditiveBlending;
        mat.needsUpdate = true;
      } else if (zkind === ZoneKind.PhalanxAura) {
        mat.map = this.getVfxChevronTex();
        mat.color.setHex(0xffc14a);
        mat.opacity = 0.28;
        mat.blending = THREE.AdditiveBlending;
        mat.needsUpdate = true;
      } else if (zkind === ZoneKind.FaradayAura) {
        mat.map = this.getVfxHexTex();
        mat.color.setHex(0xd4893a);
        mat.opacity = 0.30;
        mat.blending = THREE.AdditiveBlending;
        mat.needsUpdate = true;
      } else if (zkind === ZoneKind.SanctuaryAura) {
        mat.map = this.getVfxHexTex();
        mat.color.setHex(0x62f4ff);
        mat.opacity = 0.32;
        mat.blending = THREE.AdditiveBlending;
        mat.needsUpdate = true;
      } else {
        mat.map = this.getVfxHexTex();
        mat.color.setHex(0x47f5ff);
        mat.opacity = 0.26;
        mat.blending = THREE.AdditiveBlending;
        mat.needsUpdate = true;
      }
    }
  }

  updateMeshLinkLines(linkData: Float32Array, linkCount: number): void {
    const posAttr = this.linkLines.geometry.getAttribute('position') as THREE.BufferAttribute;
    const colAttr = this.linkLines.geometry.getAttribute('color') as THREE.BufferAttribute;
    const maxSegs = Math.min(linkCount, 128);

    for (let i = 0; i < maxSegs; i++) {
      const off = i * LINK_STRIDE;
      const team = Math.round(linkData[off]);
      const x0 = linkData[off + 1];
      const y0 = linkData[off + 2];
      const z0 = linkData[off + 3];
      const x1 = linkData[off + 4];
      const y1 = linkData[off + 5];
      const z1 = linkData[off + 6];

      const v = i * 2;
      posAttr.setXYZ(v, x0, z0 + 0.35, y0);
      posAttr.setXYZ(v + 1, x1, z1 + 0.35, y1);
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
    for (const l of this.overlayLines) {
      this.overlayGroup.remove(l);
      l.geometry.dispose();
      (l.material as THREE.Material).dispose();
    }
    this.overlayLines = [];
    for (const m of this.overlayMarkers) {
      this.overlayGroup.remove(m);
      m.geometry.dispose();
      (m.material as THREE.Material).dispose();
    }
    this.overlayMarkers = [];
    this.clearPlacementGhost();
    for (const z of this.zoneMeshes) {
      this.zoneGroup.remove(z);
      z.geometry.dispose();
      (z.material as THREE.Material).dispose();
    }
    this.zoneMeshes = [];
    this.lastZones.length = 0;
  }
}
