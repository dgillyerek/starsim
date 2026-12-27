import * as THREE from 'three';

/** Tuned Axiom HQ crystal colors from the isolated Consensus Spire viewer. */
export const AXIOM_HQ_CRYSTAL = {
  coreColor: '#72f8ff',
  midColor: '#14b4e8',
  edgeColor: '#06569c',
  ridgeColor: '#c8ffff',
  coreBoost: 1.58,
} as const;

export function addBarycentricCoords(geom: THREE.BufferGeometry): THREE.BufferGeometry {
  const nonIdx = geom.index ? geom.toNonIndexed() : geom.clone();
  const count = nonIdx.attributes.position.count;
  const bary = new Float32Array(count * 3);
  for (let i = 0; i < count; i += 3) {
    bary[(i + 0) * 3 + 0] = 1;
    bary[(i + 0) * 3 + 1] = 0;
    bary[(i + 0) * 3 + 2] = 0;
    bary[(i + 1) * 3 + 0] = 0;
    bary[(i + 1) * 3 + 1] = 1;
    bary[(i + 1) * 3 + 2] = 0;
    bary[(i + 2) * 3 + 0] = 0;
    bary[(i + 2) * 3 + 1] = 0;
    bary[(i + 2) * 3 + 2] = 1;
  }
  nonIdx.setAttribute('aBary', new THREE.BufferAttribute(bary, 3));
  nonIdx.computeVertexNormals();
  return nonIdx;
}

export function createAxiomHqCrystalAuraTexture(): THREE.CanvasTexture {
  const canvas = document.createElement('canvas');
  canvas.width = 256;
  canvas.height = 256;
  const ctx = canvas.getContext('2d')!;
  const gradient = ctx.createRadialGradient(128, 128, 4, 128, 128, 124);
  gradient.addColorStop(0.0, 'rgba(90, 245, 255, 0.30)');
  gradient.addColorStop(0.32, 'rgba(28, 210, 250, 0.15)');
  gradient.addColorStop(0.68, 'rgba(15, 160, 220, 0.06)');
  gradient.addColorStop(1.0, 'rgba(0, 100, 180, 0.0)');
  ctx.fillStyle = gradient;
  ctx.fillRect(0, 0, 256, 256);
  const tex = new THREE.CanvasTexture(canvas);
  tex.colorSpace = THREE.SRGBColorSpace;
  return tex;
}

export function createAxiomHqCrystalLayers(crystalNode: THREE.Object3D, auraTex: THREE.CanvasTexture): void {
  const backMat = new THREE.ShaderMaterial({
    transparent: true,
    depthWrite: false,
    fog: false,
    side: THREE.BackSide,
    uniforms: {
      uDeepColor: { value: new THREE.Color(AXIOM_HQ_CRYSTAL.edgeColor) },
      uMidColor: { value: new THREE.Color(AXIOM_HQ_CRYSTAL.midColor) },
      uRidgeColor: { value: new THREE.Color(AXIOM_HQ_CRYSTAL.ridgeColor) },
    },
    vertexShader: `
      attribute vec3 aBary;
      varying vec3 vBary;
      varying vec3 vWorldPos;
      varying vec3 vLocalPos;
      void main() {
        vBary = aBary;
        vLocalPos = position;
        vec4 wp = modelMatrix * vec4(position, 1.0);
        vWorldPos = wp.xyz;
        gl_Position = projectionMatrix * viewMatrix * wp;
      }
    `,
    fragmentShader: `
      uniform vec3 uDeepColor;
      uniform vec3 uMidColor;
      uniform vec3 uRidgeColor;
      varying vec3 vBary;
      varying vec3 vWorldPos;
      varying vec3 vLocalPos;
      void main() {
        vec3 rawN = cross(dFdx(vWorldPos), dFdy(vWorldPos));
        vec3 N = dot(rawN, rawN) > 1e-12 ? normalize(rawN) : vec3(0.0, 1.0, 0.0);
        vec3 V = normalize(cameraPosition - vWorldPos);
        float ndv = clamp(abs(dot(N, V)), 0.0, 1.0);
        vec3 col = mix(uDeepColor, uMidColor, 0.25 + 0.60 * ndv);
        gl_FragColor = vec4(col, 0.92);
      }
    `,
  });

  const frontMat = new THREE.ShaderMaterial({
    transparent: true,
    depthWrite: true,
    fog: false,
    side: THREE.FrontSide,
    uniforms: {
      uCoreColor: { value: new THREE.Color(AXIOM_HQ_CRYSTAL.coreColor) },
      uMidColor: { value: new THREE.Color(AXIOM_HQ_CRYSTAL.midColor) },
      uEdgeColor: { value: new THREE.Color(AXIOM_HQ_CRYSTAL.edgeColor) },
      uRidgeColor: { value: new THREE.Color(AXIOM_HQ_CRYSTAL.ridgeColor) },
      uCoreBoost: { value: AXIOM_HQ_CRYSTAL.coreBoost },
      uLightDir: { value: new THREE.Vector3(0.45, 0.55, 0.70).normalize() },
    },
    vertexShader: `
      attribute vec3 aBary;
      varying vec3 vBary;
      varying vec3 vLocalPos;
      varying vec3 vWorldPos;
      varying vec3 vCenterWorld;
      varying float vWorldScale;
      void main() {
        vBary = aBary;
        vLocalPos = position;
        vec4 wp = modelMatrix * vec4(position, 1.0);
        vWorldPos = wp.xyz;
        vCenterWorld = (modelMatrix * vec4(0.0, 0.0, 0.0, 1.0)).xyz;
        vWorldScale = length(modelMatrix[0].xyz);
        gl_Position = projectionMatrix * viewMatrix * wp;
      }
    `,
    fragmentShader: `
      uniform vec3 uCoreColor;
      uniform vec3 uMidColor;
      uniform vec3 uEdgeColor;
      uniform vec3 uRidgeColor;
      uniform float uCoreBoost;
      uniform vec3 uLightDir;
      varying vec3 vBary;
      varying vec3 vLocalPos;
      varying vec3 vWorldPos;
      varying vec3 vCenterWorld;
      varying float vWorldScale;
      void main() {
        vec3 rawN = cross(dFdx(vWorldPos), dFdy(vWorldPos));
        vec3 N = dot(rawN, rawN) > 1e-12 ? normalize(rawN) : vec3(0.0, 1.0, 0.0);
        vec3 V = normalize(cameraPosition - vWorldPos);
        float NdotV = clamp(abs(dot(N, V)), 0.0, 1.0);
        float NdotL = clamp(dot(N, uLightDir), 0.0, 1.0);
        float NdotL2 = clamp(dot(N, normalize(vec3(-0.70, 0.30, 0.65))), 0.0, 1.0);
        float NdotL3 = clamp(dot(N, normalize(vec3(0.15, -0.75, 0.64))), 0.0, 1.0);

        float facetShade = 0.24 + 0.82 * NdotL + 0.20 * NdotL2 + 0.24 * NdotL3;

        vec3 rel = vWorldPos - vCenterWorld;
        vec3 perp = rel - V * dot(rel, V);
        float s = max(vWorldScale, 0.0001);
        float rx = perp.x / (0.115 * s);
        float ry = (perp.y + 0.015 * s) / (0.185 * s);
        float rz = perp.z / (0.115 * s);
        float coreMask = exp(-2.3 * (rx * rx + ry * ry + rz * rz));

        vec3 body = mix(uEdgeColor, uMidColor, smoothstep(0.05, 0.85, NdotV * 0.52 + NdotL * 0.48));
        body *= facetShade;
        body = mix(body, uCoreColor * uCoreBoost, clamp(coreMask * 0.92, 0.0, 0.92));

        vec3 d = fwidth(vBary);
        vec3 sharpEdge = smoothstep(vec3(0.0), max(d * 1.35, vec3(1e-5)), vBary);
        float ridgeSharp = 1.0 - min(min(sharpEdge.x, sharpEdge.y), sharpEdge.z);
        float frontWeight = smoothstep(0.25, 0.85, NdotV);

        vec3 H = normalize(uLightDir + V);
        float spec = pow(max(dot(N, H), 0.0), 36.0) * 0.85;
        float fresnel = pow(1.0 - NdotV, 2.5) * 0.30;

        vec3 finalCol = body + uRidgeColor * (ridgeSharp * 0.44 * frontWeight + spec * 0.75 + fresnel * 0.85);
        float alpha = mix(0.68, 0.96, clamp(coreMask * 0.60 + (1.0 - NdotV) * 0.45, 0.0, 1.0));
        gl_FragColor = vec4(finalCol, alpha);
      }
    `,
  });

  const coreHaloMat = new THREE.ShaderMaterial({
    transparent: true,
    depthWrite: false,
    depthTest: true,
    fog: false,
    blending: THREE.AdditiveBlending,
    side: THREE.FrontSide,
    uniforms: {
      uCoreColor: { value: new THREE.Color(AXIOM_HQ_CRYSTAL.coreColor) },
      uBoost: { value: AXIOM_HQ_CRYSTAL.coreBoost * 0.24 },
    },
    vertexShader: `
      varying vec3 vLocalPos;
      varying vec3 vWorldPos;
      varying vec3 vCenterWorld;
      varying float vWorldScale;
      void main() {
        vLocalPos = position;
        vec4 wp = modelMatrix * vec4(position, 1.0);
        vWorldPos = wp.xyz;
        vCenterWorld = (modelMatrix * vec4(0.0, 0.0, 0.0, 1.0)).xyz;
        vWorldScale = length(modelMatrix[0].xyz);
        gl_Position = projectionMatrix * viewMatrix * wp;
      }
    `,
    fragmentShader: `
      uniform vec3 uCoreColor;
      uniform float uBoost;
      varying vec3 vLocalPos;
      varying vec3 vWorldPos;
      varying vec3 vCenterWorld;
      varying float vWorldScale;
      void main() {
        vec3 V = normalize(cameraPosition - vWorldPos);
        vec3 rel = vWorldPos - vCenterWorld;
        vec3 perp = rel - V * dot(rel, V);
        float s = max(vWorldScale, 0.0001);
        float rx = perp.x / (0.095 * s);
        float ry = (perp.y + 0.015 * s) / (0.155 * s);
        float rz = perp.z / (0.095 * s);
        float g = exp(-3.2 * (rx * rx + ry * ry + rz * rz));
        gl_FragColor = vec4(uCoreColor * uBoost * g, g);
      }
    `,
  });

  const origMeshes: THREE.Mesh[] = [];
  crystalNode.traverse((child) => {
    if ((child as THREE.Mesh).isMesh) origMeshes.push(child as THREE.Mesh);
  });
  for (const cm of origMeshes) {
    const baryGeom = addBarycentricCoords(cm.geometry);
    cm.geometry = baryGeom;
    cm.material = frontMat;
    cm.castShadow = false;
    cm.receiveShadow = false;
    cm.renderOrder = 2;
    cm.userData.axiomHqOwned = true;

    const backMesh = new THREE.Mesh(baryGeom, backMat);
    backMesh.renderOrder = 1;
    backMesh.userData.axiomHqOwned = true;
    cm.add(backMesh);

    const innerCore = new THREE.Mesh(baryGeom, coreHaloMat);
    innerCore.scale.setScalar(1.01);
    innerCore.renderOrder = 3;
    innerCore.userData.axiomHqOwned = true;
    cm.add(innerCore);

    const auraSprite = new THREE.Sprite(
      new THREE.SpriteMaterial({
        map: auraTex,
        transparent: true,
        blending: THREE.AdditiveBlending,
        depthWrite: false,
        depthTest: true,
        fog: false,
      }),
    );
    auraSprite.scale.set(0.64, 0.84, 1.0);
    auraSprite.renderOrder = 4;
    auraSprite.userData.axiomHqOwned = true;
    cm.add(auraSprite);
  }
}

/** Isolated Chassis Compiler holo-ring colors / blending. */
export const AXIOM_COMPILER_CRYSTAL = {
  coreColor: '#9cfbff',
  midColor: '#28c8f5',
  edgeColor: '#0d6eb8',
  ridgeColor: '#c8ffff',
  frontRidgeColor: '#e2ffff',
  coreBoost: 1.55,
} as const;

export function createAxiomCompilerHoloRingMaterial(): THREE.ShaderMaterial {
  return new THREE.ShaderMaterial({
    transparent: true,
    depthWrite: false,
    fog: false,
    blending: THREE.AdditiveBlending,
    side: THREE.DoubleSide,
    uniforms: {
      uMidColor: { value: new THREE.Color(AXIOM_COMPILER_CRYSTAL.midColor) },
      uRidgeColor: { value: new THREE.Color(AXIOM_COMPILER_CRYSTAL.frontRidgeColor) },
      uCoreColor: { value: new THREE.Color(AXIOM_COMPILER_CRYSTAL.coreColor) },
    },
    vertexShader: `
      varying vec3 vWorldPos;
      varying vec3 vWorldNormal;
      varying vec3 vLocalPos;
      void main() {
        vLocalPos = position;
        vec4 wp = modelMatrix * vec4(position, 1.0);
        vWorldPos = wp.xyz;
        vWorldNormal = normalize(mat3(modelMatrix) * normal);
        gl_Position = projectionMatrix * viewMatrix * wp;
      }
    `,
    fragmentShader: `
      uniform vec3 uMidColor;
      uniform vec3 uRidgeColor;
      uniform vec3 uCoreColor;
      varying vec3 vWorldPos;
      varying vec3 vWorldNormal;
      varying vec3 vLocalPos;
      void main() {
        vec3 N = normalize(vWorldNormal);
        vec3 V = normalize(cameraPosition - vWorldPos);
        float ndv = clamp(abs(dot(N, V)), 0.0, 1.0);
        float fres = pow(1.0 - ndv, 1.65);
        float scan = 0.92 + 0.08 * sin(vLocalPos.y * 140.0 + vLocalPos.x * 36.0);
        vec3 col = mix(uMidColor, uRidgeColor, 0.28 + 0.72 * fres);
        col = mix(col, uCoreColor, fres * 0.35);
        col *= scan * 1.28;
        float alpha = clamp(0.34 + 0.52 * fres, 0.0, 0.90);
        gl_FragColor = vec4(col, alpha);
      }
    `,
  });
}

export function applyAxiomCompilerHoloRings(ringsNode: THREE.Object3D): void {
  const mat = createAxiomCompilerHoloRingMaterial();
  const meshes: THREE.Mesh[] = [];
  ringsNode.traverse((child) => {
    if ((child as THREE.Mesh).isMesh) meshes.push(child as THREE.Mesh);
  });
  for (const mesh of meshes) {
    mesh.geometry = mesh.geometry.clone();
    mesh.material = mat;
    mesh.castShadow = false;
    mesh.receiveShadow = false;
    mesh.renderOrder = 2;
    mesh.userData.axiomCompilerOwned = true;
  }
}

/** Isolated Siphon Pylon viewer jewel-crystal colors. */
export const AXIOM_PYLON_CRYSTAL = {
  coreColor: '#dcffff',
  midColor: '#0e9ae4',
  edgeColor: '#053e88',
  ridgeColor: '#a8f0ff',
  coreBoost: 1.55,
} as const;

export function createAxiomPylonCrystalAuraTexture(): THREE.CanvasTexture {
  const canvas = document.createElement('canvas');
  canvas.width = 256;
  canvas.height = 256;
  const ctx = canvas.getContext('2d')!;
  const gradient = ctx.createRadialGradient(128, 128, 4, 128, 128, 124);
  gradient.addColorStop(0.0, 'rgba(55, 225, 255, 0.26)');
  gradient.addColorStop(0.35, 'rgba(36, 215, 255, 0.16)');
  gradient.addColorStop(0.70, 'rgba(18, 165, 230, 0.05)');
  gradient.addColorStop(1.0, 'rgba(0, 100, 180, 0.0)');
  ctx.fillStyle = gradient;
  ctx.fillRect(0, 0, 256, 256);
  const tex = new THREE.CanvasTexture(canvas);
  tex.colorSpace = THREE.SRGBColorSpace;
  return tex;
}

export function createAxiomPylonCrystalLayers(crystalNode: THREE.Object3D, auraTex: THREE.CanvasTexture): void {
  const backMat = new THREE.ShaderMaterial({
    transparent: true,
    depthWrite: false,
    fog: false,
    side: THREE.BackSide,
    uniforms: {
      uDeepColor: { value: new THREE.Color(AXIOM_PYLON_CRYSTAL.edgeColor) },
      uMidColor: { value: new THREE.Color(AXIOM_PYLON_CRYSTAL.midColor) },
      uRidgeColor: { value: new THREE.Color(AXIOM_PYLON_CRYSTAL.ridgeColor) },
    },
    vertexShader: `
      attribute vec3 aBary;
      varying vec3 vBary;
      varying vec3 vWorldPos;
      void main() {
        vBary = aBary;
        vec4 wp = modelMatrix * vec4(position, 1.0);
        vWorldPos = wp.xyz;
        gl_Position = projectionMatrix * viewMatrix * wp;
      }
    `,
    fragmentShader: `
      uniform vec3 uDeepColor;
      uniform vec3 uMidColor;
      uniform vec3 uRidgeColor;
      varying vec3 vBary;
      varying vec3 vWorldPos;
      void main() {
        vec3 rawN = cross(dFdx(vWorldPos), dFdy(vWorldPos));
        vec3 N = dot(rawN, rawN) > 1e-12 ? normalize(rawN) : vec3(0.0, 1.0, 0.0);
        vec3 V = normalize(cameraPosition - vWorldPos);
        float ndv = clamp(abs(dot(N, V)), 0.0, 1.0);
        vec3 d = fwidth(vBary);
        vec3 a3 = smoothstep(vec3(0.0), max(d * 1.4, vec3(1e-5)), vBary);
        float edge = 1.0 - min(min(a3.x, a3.y), a3.z);
        vec3 col = mix(uDeepColor, uMidColor, 0.30 + 0.55 * ndv);
        col = mix(col, uRidgeColor, edge * 0.45);
        gl_FragColor = vec4(col, 0.42);
      }
    `,
  });

  const frontMat = new THREE.ShaderMaterial({
    transparent: true,
    depthWrite: false,
    fog: false,
    side: THREE.FrontSide,
    uniforms: {
      uCoreColor: { value: new THREE.Color(AXIOM_PYLON_CRYSTAL.coreColor) },
      uMidColor: { value: new THREE.Color(AXIOM_PYLON_CRYSTAL.midColor) },
      uEdgeColor: { value: new THREE.Color(AXIOM_PYLON_CRYSTAL.edgeColor) },
      uRidgeColor: { value: new THREE.Color(AXIOM_PYLON_CRYSTAL.ridgeColor) },
      uCoreBoost: { value: AXIOM_PYLON_CRYSTAL.coreBoost },
    },
    vertexShader: `
      attribute vec3 aBary;
      varying vec3 vBary;
      varying vec3 vWorldPos;
      varying vec3 vLocalPos;
      void main() {
        vBary = aBary;
        vLocalPos = position;
        vec4 wp = modelMatrix * vec4(position, 1.0);
        vWorldPos = wp.xyz;
        gl_Position = projectionMatrix * viewMatrix * wp;
      }
    `,
    fragmentShader: `
      uniform vec3 uCoreColor;
      uniform vec3 uMidColor;
      uniform vec3 uEdgeColor;
      uniform vec3 uRidgeColor;
      uniform float uCoreBoost;
      varying vec3 vBary;
      varying vec3 vWorldPos;
      varying vec3 vLocalPos;
      void main() {
        vec3 rawN = cross(dFdx(vWorldPos), dFdy(vWorldPos));
        vec3 N = dot(rawN, rawN) > 1e-12 ? normalize(rawN) : vec3(0.0, 1.0, 0.0);
        vec3 V = normalize(cameraPosition - vWorldPos);
        float ndv = clamp(abs(dot(N, V)), 0.0, 1.0);
        float fres = pow(1.0 - ndv, 2.0);

        vec3 d = fwidth(vBary);
        vec3 a3 = smoothstep(vec3(0.0), max(d * 1.7, vec3(1e-5)), vBary);
        float ridge = 1.0 - min(min(a3.x, a3.y), a3.z);

        vec3 localV = V;
        vec3 perp = vLocalPos - localV * dot(vLocalPos, localV);
        float rRay = length(vec3(perp.x * 1.12, perp.y * 0.88, perp.z * 1.12));
        float core = exp(-rRay * rRay * 265.0);
        float midCore = exp(-rRay * rRay * 44.0);

        float fLight1 = clamp(dot(N, normalize(vec3(-0.45, 0.70, 0.55))), 0.0, 1.0);
        float fLight2 = clamp(dot(N, normalize(vec3(0.60, 0.35, 0.70))), 0.0, 1.0);
        float facetShade = 0.20 + 0.55 * fLight1 + 0.25 * fLight2;

        float vein1 = abs(sin(vLocalPos.x * 64.0 + vLocalPos.y * 42.0 + vLocalPos.z * 31.0));
        float vein2 = abs(cos(vLocalPos.x * 38.0 - vLocalPos.y * 56.0 + vLocalPos.z * 48.0));
        float sparkle = pow(vein1 * vein2, 1.4);

        vec3 col = mix(uEdgeColor, uMidColor, clamp(facetShade + 0.32 * sparkle, 0.0, 1.0));
        col = mix(col, uMidColor * 1.45, midCore * 0.65);
        col = mix(col, uCoreColor * uCoreBoost, clamp(core * 0.98, 0.0, 1.0));
        col += uMidColor * fres * 0.24;
        col = mix(col, uRidgeColor * 1.35, ridge * 0.55);

        float alpha = clamp(0.88 + 0.08 * fres + 0.12 * core, 0.0, 0.99);
        gl_FragColor = vec4(col, alpha);
      }
    `,
  });

  const meshes: THREE.Mesh[] = [];
  crystalNode.traverse((child) => {
    if ((child as THREE.Mesh).isMesh) meshes.push(child as THREE.Mesh);
  });
  for (const cm of meshes) {
    const baryGeom = addBarycentricCoords(cm.geometry);
    cm.geometry = baryGeom;
    cm.material = frontMat;
    cm.castShadow = false;
    cm.receiveShadow = false;
    cm.renderOrder = 2;
    cm.userData.axiomPylonOwned = true;

    const backMesh = new THREE.Mesh(baryGeom, backMat);
    backMesh.renderOrder = 1;
    backMesh.userData.axiomPylonOwned = true;
    cm.add(backMesh);

    const auraSprite = new THREE.Sprite(
      new THREE.SpriteMaterial({
        map: auraTex,
        transparent: true,
        blending: THREE.AdditiveBlending,
        depthWrite: false,
        depthTest: true,
        fog: false,
      }),
    );
    auraSprite.scale.set(0.46, 0.58, 1.0);
    auraSprite.renderOrder = 3;
    auraSprite.userData.axiomPylonOwned = true;
    cm.add(auraSprite);
  }
}

