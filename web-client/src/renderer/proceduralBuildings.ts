import * as THREE from 'three';
import { BuildingKind, Faction } from '../simBridge';

export interface ProceduralBuildingParts {
  spin?: THREE.Object3D;
  orb?: THREE.Object3D;
  orbBaseY?: number;
}

export function buildProceduralBuildingMesh(
  root: THREE.Group,
  faction: number,
  kind: number,
  radius: number,
  matTrim: THREE.MeshStandardMaterial,
): ProceduralBuildingParts {
  let spin: THREE.Object3D | undefined;
  let orb: THREE.Object3D | undefined;
  let orbBaseY: number | undefined;
  if (kind === BuildingKind.CommandHQ) {
      if (faction === Faction.Vanguard) {
        const matHull = new THREE.MeshStandardMaterial({ color: 0x2c3645, roughness: 0.5, metalness: 0.68 });
        const matDark = new THREE.MeshStandardMaterial({ color: 0x161c24, roughness: 0.6, metalness: 0.72 });
        const base = new THREE.Mesh(new THREE.CylinderGeometry(radius * 0.92, radius * 1.04, 1.0, 8), matDark);
        base.position.y = 0.5;
        base.castShadow = true;
        base.receiveShadow = true;
        root.add(base);
        const upper = new THREE.Mesh(new THREE.BoxGeometry(radius * 1.1, 1.35, radius * 1.1), matHull);
        upper.position.y = 1.45;
        upper.castShadow = true;
        root.add(upper);
        const pad = new THREE.Mesh(new THREE.CylinderGeometry(radius * 0.45, radius * 0.52, 0.25, 8), matTrim);
        pad.position.y = 2.22;
        root.add(pad);
        const radarSpin = new THREE.Group();
        radarSpin.position.set(0, 2.6, 0);
        const dish = new THREE.Mesh(new THREE.BoxGeometry(radius * 0.75, 0.22, 0.16), matTrim);
        radarSpin.add(dish);
        root.add(radarSpin);
        spin = radarSpin;
      } else if (faction === Faction.Axiom) {
        const matObs = new THREE.MeshStandardMaterial({ color: 0x10131c, roughness: 0.24, metalness: 0.85 });
        const matGold = new THREE.MeshStandardMaterial({ color: 0xd4a438, roughness: 0.28, metalness: 0.88 });
        const base = new THREE.Mesh(new THREE.CylinderGeometry(radius * 0.8, radius * 1.0, 0.5, 6), matObs);
        base.position.y = 0.25;
        root.add(base);
        for (let k = 0; k < 4; k++) {
          const ang = (k * Math.PI) / 2 + Math.PI / 4;
          const pylon = new THREE.Mesh(new THREE.ConeGeometry(0.45, 2.4, 4), matObs);
          pylon.position.set(Math.cos(ang) * radius * 0.65, 1.2, Math.sin(ang) * radius * 0.65);
          pylon.rotation.set(Math.sin(ang) * 0.25, ang, -Math.cos(ang) * 0.25);
          pylon.castShadow = true;
          root.add(pylon);
        }
        const core = new THREE.Mesh(new THREE.OctahedronGeometry(0.82, 0), matTrim);
        core.position.y = 2.25;
        orb = core;
        root.add(core);
        const gyro = new THREE.Mesh(new THREE.TorusGeometry(radius * 0.55, 0.10, 8, 24), matGold);
        gyro.position.y = 2.25;
        spin = gyro;
        root.add(gyro);
      } else {
        // Xenovir Brood Hive
        const matChitin = new THREE.MeshStandardMaterial({ color: 0x2a123a, roughness: 0.42, metalness: 0.22 });
        const matSac = new THREE.MeshStandardMaterial({ color: 0x24f0c2, emissive: 0x16c89e, emissiveIntensity: 1.4, roughness: 0.25 });
        const dome = new THREE.Mesh(new THREE.SphereGeometry(radius * 0.86, 14, 10, 0, Math.PI * 2, 0, Math.PI * 0.55), matChitin);
        dome.scale.y = 0.9;
        dome.castShadow = true;
        root.add(dome);
        const crown = new THREE.Mesh(new THREE.SphereGeometry(0.75, 12, 8), matSac);
        crown.position.y = 2.05;
        orb = crown;
        root.add(crown);
        for (let k = 0; k < 6; k++) {
          const ang = (k * Math.PI * 2) / 6;
          const rib = new THREE.Mesh(new THREE.ConeGeometry(0.32, 1.85, 5), matChitin);
          rib.position.set(Math.cos(ang) * radius * 0.72, 0.85, Math.sin(ang) * radius * 0.72);
          rib.rotation.set(Math.sin(ang) * 0.45, ang, -Math.cos(ang) * 0.45);
          root.add(rib);
        }
      }
    } else if (kind === BuildingKind.DropArmory) {
      const matHull = new THREE.MeshStandardMaterial({ color: 0x2a3340, roughness: 0.48, metalness: 0.7 });
      const matDark = new THREE.MeshStandardMaterial({ color: 0x141a22, roughness: 0.58, metalness: 0.74 });
      const base = new THREE.Mesh(new THREE.BoxGeometry(radius * 1.7, 0.55, radius * 1.35), matDark);
      base.position.y = 0.28;
      base.castShadow = true;
      base.receiveShadow = true;
      root.add(base);
      const bay = new THREE.Mesh(new THREE.BoxGeometry(radius * 1.35, 1.15, radius * 1.15), matHull);
      bay.position.y = 1.05;
      bay.castShadow = true;
      root.add(bay);
      const ramp = new THREE.Mesh(new THREE.BoxGeometry(radius * 0.7, 0.12, radius * 0.55), matTrim);
      ramp.position.set(radius * 0.85, 0.12, 0);
      ramp.rotation.z = -0.18;
      root.add(ramp);
    } else if (kind === BuildingKind.StriderGantry) {
      const matHull = new THREE.MeshStandardMaterial({ color: 0x313b48, roughness: 0.46, metalness: 0.72 });
      const matDark = new THREE.MeshStandardMaterial({ color: 0x151b24, roughness: 0.55, metalness: 0.76 });
      const deck = new THREE.Mesh(new THREE.BoxGeometry(radius * 1.85, 0.28, radius * 1.7), matDark);
      deck.position.y = 0.14;
      deck.receiveShadow = true;
      root.add(deck);
      for (const sx of [-1, 1]) {
        const leg = new THREE.Mesh(new THREE.BoxGeometry(0.28, 2.4, 0.28), matHull);
        leg.position.set(sx * radius * 0.72, 1.2, 0);
        leg.castShadow = true;
        root.add(leg);
      }
      const beam = new THREE.Mesh(new THREE.BoxGeometry(radius * 1.7, 0.22, 0.32), matTrim);
      beam.position.y = 2.45;
      root.add(beam);
    } else if (kind === BuildingKind.ChassisCompiler) {
      const matObs = new THREE.MeshStandardMaterial({ color: 0x121722, roughness: 0.28, metalness: 0.84 });
      const matGold = new THREE.MeshStandardMaterial({ color: 0xd4a438, roughness: 0.3, metalness: 0.86 });
      const base = new THREE.Mesh(new THREE.CylinderGeometry(radius * 0.92, radius * 1.05, 0.42, 6), matObs);
      base.position.y = 0.21;
      base.castShadow = true;
      root.add(base);
      const bay = new THREE.Mesh(new THREE.BoxGeometry(radius * 1.25, 1.05, radius * 1.15), matObs);
      bay.position.y = 0.95;
      bay.castShadow = true;
      root.add(bay);
      const ring = new THREE.Mesh(new THREE.TorusGeometry(radius * 0.48, 0.08, 8, 20), matGold);
      ring.position.y = 1.55;
      spin = ring;
      root.add(ring);
    } else if (kind === BuildingKind.SingularityForge) {
      const matObs = new THREE.MeshStandardMaterial({ color: 0x10141e, roughness: 0.26, metalness: 0.86 });
      const matGold = new THREE.MeshStandardMaterial({ color: 0xd4a438, roughness: 0.28, metalness: 0.88 });
      const deck = new THREE.Mesh(new THREE.CylinderGeometry(radius * 1.05, radius * 1.12, 0.28, 8), matObs);
      deck.position.y = 0.14;
      deck.receiveShadow = true;
      root.add(deck);
      for (let k = 0; k < 3; k++) {
        const ang = (k * Math.PI * 2) / 3;
        const pylon = new THREE.Mesh(new THREE.ConeGeometry(0.28, 2.2, 4), matObs);
        pylon.position.set(Math.cos(ang) * radius * 0.62, 1.2, Math.sin(ang) * radius * 0.62);
        pylon.castShadow = true;
        root.add(pylon);
      }
      const core = new THREE.Mesh(new THREE.OctahedronGeometry(0.55, 0), matTrim);
      core.position.y = 1.85;
      orb = core;
      root.add(core);
      const gyro = new THREE.Mesh(new THREE.TorusGeometry(radius * 0.5, 0.07, 8, 22), matGold);
      gyro.position.y = 1.85;
      spin = gyro;
      root.add(gyro);
    } else if (kind === BuildingKind.GestationPolyp) {
      const matChitin = new THREE.MeshStandardMaterial({ color: 0x2a123a, roughness: 0.42, metalness: 0.22 });
      const matSac = new THREE.MeshStandardMaterial({ color: 0x24f0c2, emissive: 0x16c89e, emissiveIntensity: 1.3, roughness: 0.25 });
      const mound = new THREE.Mesh(new THREE.SphereGeometry(radius * 0.78, 12, 8), matChitin);
      mound.scale.y = 0.72;
      mound.position.y = 0.35;
      mound.castShadow = true;
      root.add(mound);
      const sac = new THREE.Mesh(new THREE.SphereGeometry(0.42, 10, 8), matSac);
      sac.position.set(radius * 0.35, 0.85, 0);
      orb = sac;
      root.add(sac);
    } else if (kind === BuildingKind.ChrysalisPit) {
      const matChitin = new THREE.MeshStandardMaterial({ color: 0x241033, roughness: 0.44, metalness: 0.2 });
      const matSac = new THREE.MeshStandardMaterial({ color: 0x2df5c8, emissive: 0x1dd8ae, emissiveIntensity: 1.35, roughness: 0.25 });
      const pit = new THREE.Mesh(new THREE.CylinderGeometry(radius * 0.95, radius * 1.08, 0.38, 10), matChitin);
      pit.position.y = 0.12;
      pit.receiveShadow = true;
      root.add(pit);
      const jaws = new THREE.Mesh(new THREE.TorusGeometry(radius * 0.55, 0.12, 6, 16, Math.PI), matChitin);
      jaws.rotation.x = Math.PI / 2;
      jaws.position.set(radius * 0.15, 0.42, 0);
      root.add(jaws);
      const glow = new THREE.Mesh(new THREE.SphereGeometry(0.38, 10, 8), matSac);
      glow.position.y = 0.55;
      orb = glow;
      root.add(glow);
    } else if (kind === BuildingKind.SiphonPylon) {
      const matObs = new THREE.MeshStandardMaterial({ color: 0x141923, roughness: 0.26, metalness: 0.84 });
      const matCyan = new THREE.MeshStandardMaterial({ color: 0x3ef2ff, emissive: 0x20d6ff, emissiveIntensity: 1.9, roughness: 0.15 });
      const ped = new THREE.Mesh(new THREE.CylinderGeometry(0.35, 0.62, 0.5, 6), matObs);
      ped.position.y = 0.25;
      root.add(ped);
      const spire = new THREE.Mesh(new THREE.ConeGeometry(0.30, 1.45, 4), matObs);
      spire.position.y = 1.1;
      spire.castShadow = true;
      root.add(spire);
      const crystal = new THREE.Mesh(new THREE.OctahedronGeometry(0.26, 0), matCyan);
      crystal.position.y = 2.05;
      orb = crystal;
      root.add(crystal);
      const ring = new THREE.Mesh(new THREE.TorusGeometry(0.42, 0.04, 6, 16), matTrim);
      ring.rotation.x = Math.PI / 2;
      ring.position.y = 1.5;
      spin = ring;
      root.add(ring);
    } else {
      // Xenovir BloomTendril
      const matChitin = new THREE.MeshStandardMaterial({ color: 0x2b123e, roughness: 0.42, metalness: 0.2 });
      const matBulb = new THREE.MeshStandardMaterial({ color: 0x2df5c8, emissive: 0x1dd8ae, emissiveIntensity: 1.5, roughness: 0.25 });
      const mound = new THREE.Mesh(new THREE.SphereGeometry(0.65, 10, 8), matChitin);
      mound.scale.set(1.1, 0.55, 1.1);
      mound.position.y = 0.15;
      root.add(mound);
      const stalk = new THREE.Mesh(new THREE.CylinderGeometry(0.16, 0.30, 1.25, 7), matChitin);
      stalk.position.y = 0.8;
      stalk.castShadow = true;
      root.add(stalk);
      const bulb = new THREE.Mesh(new THREE.SphereGeometry(0.34, 12, 10), matBulb);
      bulb.position.y = 1.52;
      orb = bulb;
      root.add(bulb);
    }

  return { spin, orb, orbBaseY };
}
