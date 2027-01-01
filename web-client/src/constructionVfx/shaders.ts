import * as THREE from 'three';
import { getSharedCache } from './sharedAssets';

// ============================================================================
// Custom Shaders
// ============================================================================

export function createProgressArcShader(
  activeColor: THREE.Color,
  hotCoreColor: THREE.Color,
  trackColor: THREE.Color,
  startAngle: number,
  innerR: number,
  outerR: number,
): THREE.ShaderMaterial {
  return new THREE.ShaderMaterial({
    transparent: true,
    depthWrite: false,
    side: THREE.DoubleSide,
    uniforms: {
      uProgress: { value: 0.2 },
      uTime: { value: 0 },
      uActiveColor: { value: activeColor },
      uHotColor: { value: hotCoreColor },
      uTrackColor: { value: trackColor },
      uStartAngle: { value: startAngle },
      uInnerR: { value: innerR },
      uOuterR: { value: outerR },
    },
    vertexShader: /* glsl */ `
      varying vec3 vLocalPos;
      void main() {
        vLocalPos = position;
        gl_Position = projectionMatrix * modelViewMatrix * vec4(position, 1.0);
      }
    `,
    fragmentShader: /* glsl */ `
      uniform float uProgress;
      uniform float uTime;
      uniform vec3 uActiveColor;
      uniform vec3 uHotColor;
      uniform vec3 uTrackColor;
      uniform float uStartAngle;
      uniform float uInnerR;
      uniform float uOuterR;
      varying vec3 vLocalPos;

      const float TWO_PI = 6.28318530718;

      void main() {
        float ang = atan(vLocalPos.y, vLocalPos.x);
        float rel = mod(uStartAngle - ang, TWO_PI) / TWO_PI;

        float r = length(vLocalPos.xy);
        float rNorm = clamp((r - uInnerR) / max(0.001, uOuterR - uInnerR), 0.0, 1.0);
        float coreBand = exp(-pow((rNorm - 0.5) * 4.2, 2.0));

        float isLit = 1.0 - smoothstep(uProgress - 0.006, uProgress + 0.006, rel);
        float pulse = 0.95 + 0.05 * sin(uTime * 5.0);

        float headDist = abs(rel - uProgress);
        float headGlow = exp(-pow(headDist * 32.0, 2.0)) * step(0.01, uProgress) * step(uProgress, 0.99);

        // Rich saturated glow without washing out to white
        vec3 litCol = uActiveColor * (1.20 * pulse) + uHotColor * (coreBand * 0.34 + headGlow * 0.65);
        vec3 col = mix(uTrackColor, litCol, isLit);

        float readyBoost = smoothstep(0.94, 0.99, uProgress);
        col += uHotColor * readyBoost * coreBand * 0.16;

        float alpha = mix(0.72, 0.98, isLit);
        gl_FragColor = vec4(col, alpha);
      }
    `,
  });
}

export function createVanguardWeldFlashSprite(): THREE.Sprite {
  const cache = getSharedCache();
  const mat = new THREE.SpriteMaterial({
    map: cache.starburstTex,
    color: 0xffc870,
    transparent: true,
    opacity: 0.96,
    depthWrite: false,
    blending: THREE.AdditiveBlending,
  });
  const sp = new THREE.Sprite(mat);
  sp.scale.setScalar(0.24);
  sp.visible = false;
  return sp;
}

export function createRectProgressStripShader(halfX: number, halfZ: number): THREE.ShaderMaterial {
  return new THREE.ShaderMaterial({
    transparent: true,
    depthWrite: false,
    side: THREE.DoubleSide,
    uniforms: {
      uProgress: { value: 0.0 },
      uTime: { value: 0.0 },
      uHalfX: { value: halfX },
      uHalfZ: { value: halfZ },
      uColorStart: { value: new THREE.Color(0xff8414) },
      uColorEnd: { value: new THREE.Color(0xffdf82) },
      uTrackColor: { value: new THREE.Color(0x161c24) },
    },
    vertexShader: `
      varying vec2 vLocal;
      void main() {
        vLocal = position.xy;
        gl_Position = projectionMatrix * modelViewMatrix * vec4(position, 1.0);
      }
    `,
    fragmentShader: `
      uniform float uProgress;
      uniform float uTime;
      uniform float uHalfX;
      uniform float uHalfZ;
      uniform vec3 uColorStart;
      uniform vec3 uColorEnd;
      uniform vec3 uTrackColor;
      varying vec2 vLocal;

      void main() {
        vec2 d = abs(vLocal) - vec2(uHalfX, uHalfZ);
        float sdf = length(max(d, 0.0)) + min(max(d.x, d.y), 0.0);
        // Sleek perimeter strip hugging the rectangular steel grate curb
        float band = 1.0 - smoothstep(0.018, 0.036, abs(sdf));
        if (band < 0.02) discard;

        // Compute normalized clockwise perimeter parameter t in [0, 1] starting from front-center
        float perim = 4.0 * (uHalfX + uHalfZ);
        float dist = 0.0;
        if (abs(vLocal.y - (-uHalfZ)) <= abs(vLocal.x - uHalfX) && vLocal.y <= 0.0 && abs(vLocal.x) <= uHalfX + 0.05) {
          // Front edge (y = -halfZ), moving left-to-right from x=0
          dist = (vLocal.x >= 0.0) ? vLocal.x : (perim + vLocal.x);
        } else if (vLocal.x > 0.0 && abs(vLocal.y) <= uHalfZ + 0.05) {
          // Right edge
          dist = uHalfX + (vLocal.y + uHalfZ);
        } else if (vLocal.y > 0.0 && abs(vLocal.x) <= uHalfX + 0.05) {
          // Back edge
          dist = uHalfX + 2.0 * uHalfZ + (uHalfX - vLocal.x);
        } else {
          // Left edge
          dist = 3.0 * uHalfX + 2.0 * uHalfZ + (uHalfZ - vLocal.y);
        }
        float t = clamp(dist / perim, 0.0, 1.0);
        float p = clamp(uProgress, 0.0, 1.0);

        float filled = smoothstep(p + 0.008, p - 0.008, t);
        float head = exp(-abs(t - p) * 48.0) * step(0.02, p) * step(p, 0.995);
        float pulse = 0.90 + 0.10 * sin(uTime * 5.0 + t * 22.0);

        // Subtle segmented industrial tick marks along the rail
        float ticks = 0.84 + 0.16 * smoothstep(0.35, 0.65, sin(t * 96.0 * 3.14159));

        vec3 fillCol = mix(uColorStart, uColorEnd, t) * (1.28 * pulse * ticks);
        vec3 col = mix(uTrackColor * 0.9, fillCol, filled) + vec3(1.0, 0.95, 0.78) * head * 1.45;
        float alpha = band * mix(0.38, 0.92, filled) + band * head * 0.4;
        gl_FragColor = vec4(col, clamp(alpha, 0.0, 1.0));
      }
    `,
  });
}

export function createUnderGrateGlowShader(): THREE.ShaderMaterial {
  return new THREE.ShaderMaterial({
    transparent: true,
    depthWrite: false,
    blending: THREE.AdditiveBlending,
    side: THREE.DoubleSide,
    uniforms: {
      uTime: { value: 0.0 },
      uIntensity: { value: 0.0 },
      uAmber: { value: new THREE.Color(0xff8a24) },
      uHot: { value: new THREE.Color(0xffd27a) },
    },
    vertexShader: `
      varying vec2 vUv;
      void main() {
        vUv = uv;
        gl_Position = projectionMatrix * modelViewMatrix * vec4(position, 1.0);
      }
    `,
    fragmentShader: `
      uniform float uTime;
      uniform float uIntensity;
      uniform vec3 uAmber;
      uniform vec3 uHot;
      varying vec2 vUv;

      void main() {
        vec2 c = (vUv - 0.5) * 2.0;
        float edgeX = smoothstep(1.0, 0.68, abs(c.x));
        float edgeY = smoothstep(1.0, 0.68, abs(c.y));
        float rectMask = edgeX * edgeY;
        float centerRad = length(c * vec2(1.0, 0.92));
        float core = exp(-centerRad * centerRad * 2.1);
        float scan = 0.85 + 0.15 * sin(uTime * 3.8 - centerRad * 8.0);
        vec3 col = mix(uAmber * 0.78, uHot * 0.92, 0.22 + 0.18 * sin(uTime * 1.9)) * core * scan;
        float alpha = rectMask * core * uIntensity * 0.52;
        if (alpha < 0.004) discard;
        gl_FragColor = vec4(col, alpha);
      }
    `,
  });
}

export function createVanguardPrimerFrameShader(upperClipPlane: THREE.Plane): THREE.MeshStandardMaterial {
  const uSeamY = { value: 0 };
  const uTime = { value: 0 };
  const mat = new THREE.MeshStandardMaterial({
    color: 0x262b33,
    roughness: 0.86,
    metalness: 0.18,
    clippingPlanes: [upperClipPlane],
    clipShadows: true,
  });
  mat.userData.uSeamY = uSeamY;
  mat.userData.uTime = uTime;
  mat.onBeforeCompile = (shader) => {
    shader.uniforms.uSeamY = uSeamY;
    shader.uniforms.uTime = uTime;
    shader.vertexShader = shader.vertexShader
      .replace('#include <common>', '#include <common>\nvarying vec3 vPrimerWorldPos;\nvarying vec3 vPrimerWorldNormal;')
      .replace(
        '#include <worldpos_vertex>',
        `#include <worldpos_vertex>
         vPrimerWorldPos = (modelMatrix * vec4(transformed, 1.0)).xyz;
         vPrimerWorldNormal = normalize(mat3(modelMatrix) * objectNormal);`,
      );
    shader.fragmentShader = shader.fragmentShader
      .replace(
        '#include <common>',
        `#include <common>
         varying vec3 vPrimerWorldPos;
         varying vec3 vPrimerWorldNormal;
         uniform float uSeamY;
         uniform float uTime;
         float primerGridLine(vec2 coord, float scale, float width) {
           vec2 g = abs(fract(coord * scale - 0.5) - 0.5) / max(fwidth(coord * scale), vec2(0.001));
           float line = min(g.x, g.y);
           return 1.0 - smoothstep(0.0, width, line);
         }`,
      )
      .replace(
        '#include <color_fragment>',
        `#include <color_fragment>
         vec3 pn = normalize(vPrimerWorldNormal);
         vec3 pw = pow(abs(pn), vec3(4.0));
         pw /= max(0.001, pw.x + pw.y + pw.z);
         float panelGroove =
           primerGridLine(vPrimerWorldPos.yz, 5.8, 1.05) * pw.x +
           primerGridLine(vPrimerWorldPos.xz, 5.8, 1.05) * pw.y +
           primerGridLine(vPrimerWorldPos.xy, 5.8, 1.05) * pw.z;
         vec3 gunmetalShadow = vec3(0.072, 0.082, 0.098);
         vec3 primerMid = vec3(0.168, 0.188, 0.216);
         float hemi = pn.y * 0.5 + 0.5;
         vec3 primerCol = mix(gunmetalShadow, primerMid, clamp(0.22 + hemi * 0.48, 0.0, 1.0));
         primerCol *= (1.0 - panelGroove * 0.42);
         diffuseColor.rgb = primerCol;`,
      )
      .replace(
        '#include <emissivemap_fragment>',
        `#include <emissivemap_fragment>
         float seamDist = abs(vPrimerWorldPos.y - uSeamY);
         float seamHeat = exp(-seamDist * 16.0);
         float seamCore = exp(-seamDist * 46.0);
         float weldPulse = 0.94 + 0.06 * sin(uTime * 11.0);
         totalEmissiveRadiance += vec3(1.15, 0.40, 0.06) * seamHeat * 0.18 * weldPulse;
         totalEmissiveRadiance += vec3(1.55, 1.22, 0.68) * seamCore * 0.42;`,
      );
  };
  mat.customProgramCacheKey = () => 'vanguard-primer-frame-v4';
  return mat;
}

export const createVanguardBlueprintShader = createVanguardPrimerFrameShader;

export function applyVanguardFinishedArmorTint(mat: THREE.Material, clipPlane: THREE.Plane): void {
  const std = mat as THREE.MeshStandardMaterial;
  std.clippingPlanes = [clipPlane];
  std.clipShadows = true;
  std.onBeforeCompile = (shader) => {
    shader.fragmentShader = shader.fragmentShader.replace(
      '#include <color_fragment>',
      `#include <color_fragment>
       vec3 srcArmor = diffuseColor.rgb;
       float armorLum = dot(srcArmor, vec3(0.2126, 0.7152, 0.0722));
       float cobaltMask = smoothstep(0.010, 0.060, srcArmor.b - max(srcArmor.r * 0.92, srcArmor.g * 0.78));
       vec3 ceramic = vec3(0.847, 0.863, 0.878);
       vec3 cobalt = vec3(0.220, 0.408, 0.659);
       vec3 joint = vec3(0.145, 0.157, 0.176);
       float plate = smoothstep(0.025, 0.16, armorLum);
       vec3 finished = mix(joint, ceramic, plate);
       finished = mix(finished, cobalt, cobaltMask);
       finished *= 0.92 + 0.16 * armorLum;
       diffuseColor.rgb = mix(srcArmor, finished, 0.97);`,
    );
  };
  std.customProgramCacheKey = () => 'vanguard-finished-armor-v4';
  std.needsUpdate = true;
}

export function createVanguardFinishedArmorWarmupMaterial(clipPlane: THREE.Plane): THREE.MeshStandardMaterial {
  const mat = new THREE.MeshStandardMaterial({
    color: 0x3a4048,
    roughness: 0.55,
    metalness: 0.35,
  });
  applyVanguardFinishedArmorTint(mat, clipPlane);
  return mat;
}

export function applyVanguardDropPodHullPanels(mat: THREE.MeshStandardMaterial): void {
  mat.onBeforeCompile = (shader) => {
    shader.vertexShader = shader.vertexShader
      .replace('#include <common>', '#include <common>\nvarying vec3 vPodLocal;')
      .replace('#include <begin_vertex>', '#include <begin_vertex>\nvPodLocal = position;');
    shader.fragmentShader = shader.fragmentShader
      .replace(
        '#include <common>',
        `#include <common>
         varying vec3 vPodLocal;
         float podSeam(float v, float scale) {
           float g = abs(fract(v * scale - 0.5) - 0.5);
           return 1.0 - smoothstep(0.0, 0.045, g);
         }`,
      )
      .replace(
        '#include <color_fragment>',
        `#include <color_fragment>
         float seam = max(podSeam(vPodLocal.y, 8.4), podSeam(atan(vPodLocal.z, vPodLocal.x), 1.27));
         float hatch = smoothstep(0.10, 0.16, vPodLocal.z) * (1.0 - smoothstep(0.02, 0.08, abs(vPodLocal.x))) * smoothstep(-0.02, 0.06, vPodLocal.y);
         diffuseColor.rgb *= 1.0 - seam * 0.36 - hatch * 0.10;`,
      );
  };
  mat.customProgramCacheKey = () => 'vanguard-drop-pod-hull-v2';
}

export function setVanguardPrimerUniforms(mat: THREE.Material | undefined, seamY: number, time: number): void {
  if (!mat) return;
  const shaderMat = mat as THREE.ShaderMaterial;
  if (shaderMat.uniforms?.uSeamY) {
    shaderMat.uniforms.uSeamY.value = seamY;
    if (shaderMat.uniforms.uTime) shaderMat.uniforms.uTime.value = time;
    return;
  }
  const uSeamY = mat.userData.uSeamY as { value: number } | undefined;
  const uTime = mat.userData.uTime as { value: number } | undefined;
  if (uSeamY) uSeamY.value = seamY;
  if (uTime) uTime.value = time;
}

export function createVanguardWeldSeamShader(): THREE.ShaderMaterial {
  return new THREE.ShaderMaterial({
    transparent: true,
    depthWrite: false,
    blending: THREE.AdditiveBlending,
    side: THREE.DoubleSide,
    uniforms: {
      uTime: { value: 0 },
      uIntensity: { value: 1.0 },
    },
    vertexShader: /* glsl */ `
      varying vec3 vLocalPos;
      void main() {
        vLocalPos = position;
        gl_Position = projectionMatrix * modelViewMatrix * vec4(position, 1.0);
      }
    `,
    fragmentShader: /* glsl */ `
      uniform float uTime;
      uniform float uIntensity;
      varying vec3 vLocalPos;
      void main() {
        float ang = atan(vLocalPos.z, vLocalPos.x);
        float shimmer = 0.85 + 0.15 * sin(ang * 10.0 + uTime * 11.0);
        float h1 = exp(-pow(sin((ang - 0.5) * 0.5), 2.0) * 16.0);
        float h2 = exp(-pow(sin((ang - 2.6) * 0.5), 2.0) * 16.0);
        float hot = clamp(h1 + h2, 0.0, 1.0);
        vec3 orange = vec3(1.05, 0.48, 0.08);
        vec3 whiteHot = vec3(1.35, 1.18, 0.72);
        vec3 col = mix(orange, whiteHot, hot * 0.78) * shimmer * uIntensity;
        gl_FragColor = vec4(col, 0.92 * uIntensity);
      }
    `,
  });
}

export function createAxiomVoronoiShader(upperClipPlane: THREE.Plane): THREE.ShaderMaterial {
  return new THREE.ShaderMaterial({
    transparent: true,
    depthWrite: false,
    blending: THREE.NormalBlending,
    side: THREE.FrontSide,
    clipping: true,
    clippingPlanes: [upperClipPlane],
    uniforms: {
      uSeamY: { value: 0 },
      uTime: { value: 0 },
    },
    vertexShader: /* glsl */ `
      #include <clipping_planes_pars_vertex>
      varying vec3 vWorldPos;
      varying vec3 vWorldNormal;
      void main() {
        vec4 wp = modelMatrix * vec4(position, 1.0);
        vWorldPos = wp.xyz;
        vWorldNormal = normalize(mat3(modelMatrix) * normal);
        vec4 mvPosition = viewMatrix * wp;
        #include <clipping_planes_vertex>
        gl_Position = projectionMatrix * mvPosition;
      }
    `,
    fragmentShader: /* glsl */ `
      #include <clipping_planes_pars_fragment>
      uniform float uSeamY;
      uniform float uTime;
      varying vec3 vWorldPos;
      varying vec3 vWorldNormal;

      vec3 hash33(vec3 p) {
        p = fract(p * vec3(0.1031, 0.1030, 0.0973));
        p += dot(p, p.yxz + 33.33);
        return fract((p.xxy + p.yxx) * p.zyx);
      }

      float voronoiEdge(vec3 x) {
        vec3 n = floor(x);
        vec3 f = fract(x);
        float d1 = 8.0;
        float d2 = 8.0;
        for (int k = -1; k <= 1; k++) {
          for (int j = -1; j <= 1; j++) {
            for (int i = -1; i <= 1; i++) {
              vec3 g = vec3(float(i), float(j), float(k));
              vec3 o = hash33(n + g);
              o = 0.5 + 0.36 * sin(uTime * 0.7 + 6.2831 * o);
              vec3 r = g + o - f;
              float d = dot(r, r);
              if (d < d1) {
                d2 = d1;
                d1 = d;
              } else if (d < d2) {
                d2 = d;
              }
            }
          }
        }
        return sqrt(d2) - sqrt(d1);
      }

      void main() {
        #include <clipping_planes_fragment>
        vec3 n = normalize(vWorldNormal);
        vec3 viewDir = normalize(cameraPosition - vWorldPos);
        float ndv = abs(dot(n, viewDir));
        float fresnel = pow(1.0 - clamp(ndv, 0.0, 1.0), 1.80);

        // Razor-sharp crystalline Voronoi wireframe lattice
        float edgeDist = voronoiEdge(vWorldPos * 9.5);
        float lattice = 1.0 - smoothstep(0.015, 0.085, edgeDist);
        float seamDist = abs(vWorldPos.y - uSeamY);
        float seamBand = exp(-seamDist * 22.0);

        vec3 deepCrystal = vec3(0.02, 0.15, 0.28);
        vec3 cyanLattice = vec3(0.22, 0.84, 1.05);
        vec3 rimCyan = vec3(0.34, 0.92, 1.10);
        vec3 goldSeam = vec3(1.32, 1.02, 0.42);

        vec3 col = deepCrystal * (0.55 + 0.35 * ndv);
        col = mix(col, cyanLattice, clamp(lattice * 0.92, 0.0, 1.0));
        col += rimCyan * fresnel * 0.65;
        col = mix(col, goldSeam, clamp(seamBand * 0.88, 0.0, 1.0));

        float alpha = clamp(0.24 + fresnel * 0.46 + lattice * 0.50 + seamBand * 0.42, 0.0, 0.92);
        gl_FragColor = vec4(col, alpha);
      }
    `,
  });
}

export function createAxiomHexScanShader(): THREE.ShaderMaterial {
  return new THREE.ShaderMaterial({
    transparent: true,
    depthWrite: false,
    blending: THREE.NormalBlending,
    side: THREE.DoubleSide,
    uniforms: {
      uTime: { value: 0 },
      uOpacity: { value: 0.9 },
    },
    vertexShader: /* glsl */ `
      varying vec2 vPos;
      void main() {
        vPos = (uv - 0.5) * 2.0;
        gl_Position = projectionMatrix * modelViewMatrix * vec4(position, 1.0);
      }
    `,
    fragmentShader: /* glsl */ `
      uniform float uTime;
      uniform float uOpacity;
      varying vec2 vPos;

      float hexDist(vec2 p) {
        p = abs(p);
        float c = dot(p, normalize(vec2(1.0, 1.7320508)));
        return max(c, p.x);
      }

      float hexGrid(vec2 uv, float scale) {
        uv *= scale;
        vec2 r = vec2(1.0, 1.7320508);
        vec2 h = r * 0.5;
        vec2 a = mod(uv, r) - h;
        vec2 b = mod(uv - h, r) - h;
        vec2 gv = dot(a, a) < dot(b, b) ? a : b;
        float d = 0.5 - hexDist(gv);
        return 1.0 - smoothstep(0.012, 0.048, d);
      }

      void main() {
        float dist = length(vPos);
        if (dist > 1.0) discard;

        float c = cos(uTime * 0.35);
        float s = sin(uTime * 0.35);
        vec2 rp = mat2(c, -s, s, c) * vPos;

        float hex = hexGrid(rp, 5.4);
        float outerRing = smoothstep(0.92, 0.97, dist) * (1.0 - smoothstep(0.97, 1.0, dist));

        // Sleek antique-gold + electric-cyan translucent hex grid
        vec3 gold = vec3(1.18, 0.88, 0.38);
        vec3 cyan = vec3(0.24, 0.88, 1.08);
        vec3 col = mix(cyan, gold, clamp(hex * 0.82 + outerRing * 0.65, 0.0, 1.0));

        float edgeFade = 1.0 - smoothstep(0.95, 1.0, dist);
        float alpha = clamp((0.03 + hex * 0.52 + outerRing * 0.88) * edgeFade * uOpacity, 0.0, 0.82);
        gl_FragColor = vec4(col, alpha);
      }
    `,
  });
}

export function createXenovirChrysalisShader(): THREE.ShaderMaterial {
  return new THREE.ShaderMaterial({
    transparent: true,
    depthWrite: false,
    side: THREE.FrontSide,
    uniforms: {
      uTime: { value: 0 },
      uProgress: { value: 0.2 },
      uOpacity: { value: 0.92 },
      uTear: { value: 0.0 },
      uCrack: { value: 0.0 },
    },
    vertexShader: /* glsl */ `
      uniform float uTime;
      uniform float uProgress;
      uniform float uTear;
      uniform float uCrack;
      varying vec3 vWorldPos;
      varying vec3 vWorldNormal;
      varying vec3 vLocalPos;
      void main() {
        vec3 p = position;
        float pulse = sin(uTime * 3.8 + p.y * 4.5 + p.x * 2.8) * (0.012 + uProgress * 0.010);
        // Physical top-down peel: flare & curl vertices outward near the retreating tear rim
        float tearLine = 1.12 - uTear * 2.30;
        float distBelow = tearLine - p.y;
        float rimBand = uTear > 0.001
          ? exp(-max(0.0, distBelow) * 6.5) * smoothstep(0.0, 0.14, uTear)
          : 0.0;
        float rimCurl = rimBand * (0.35 + uTear * 0.35);
        p.xz *= 1.0 + rimCurl * 0.45 + uCrack * 0.03 * smoothstep(0.0, 1.0, p.y);
        p.y += rimBand * 0.06;
        p += normal * (pulse + uTear * 0.04 * smoothstep(-0.2, 1.0, p.y));
        vLocalPos = p;
        vec4 wp = modelMatrix * vec4(p, 1.0);
        vWorldPos = wp.xyz;
        vWorldNormal = normalize(mat3(modelMatrix) * normal);
        gl_Position = projectionMatrix * viewMatrix * wp;
      }
    `,
    fragmentShader: /* glsl */ `
      uniform float uTime;
      uniform float uProgress;
      uniform float uOpacity;
      uniform float uTear;
      uniform float uCrack;
      varying vec3 vWorldPos;
      varying vec3 vWorldNormal;
      varying vec3 vLocalPos;

      float hash31(vec3 p) {
        p = fract(p * 0.1031);
        p += dot(p, p.yzx + 33.33);
        return fract((p.x + p.y) * p.z);
      }

      float noise3(vec3 x) {
        vec3 i = floor(x);
        vec3 f = fract(x);
        f = f * f * (3.0 - 2.0 * f);
        return mix(
          mix(mix(hash31(i + vec3(0,0,0)), hash31(i + vec3(1,0,0)), f.x),
              mix(hash31(i + vec3(0,1,0)), hash31(i + vec3(1,1,0)), f.x), f.y),
          mix(mix(hash31(i + vec3(0,0,1)), hash31(i + vec3(1,0,1)), f.x),
              mix(hash31(i + vec3(0,1,1)), hash31(i + vec3(1,1,1)), f.x), f.y),
          f.z
        );
      }

      float ridgedVein(vec3 p) {
        float v = 0.0;
        float amp = 0.65;
        for (int i = 0; i < 3; i++) {
          float n = noise3(p);
          float r = 1.0 - abs(n * 2.0 - 1.0);
          v += pow(r, 6.0) * amp;
          p = p * 2.15 + vec3(1.7, 3.1, 2.3);
          amp *= 0.48;
        }
        return clamp(v, 0.0, 1.0);
      }

      void main() {
        // Normalized vertical coordinate: -1 bottom, +1 crown
        float hNorm = clamp(vLocalPos.y, -1.0, 1.0);

        // Smooth top-down tear peel when popping
        float tearNoise = noise3(vLocalPos * 4.5 + vec3(0.0, uTime * 0.16, 0.0)) * 0.24;
        float tearLine = 1.12 - uTear * 2.30 + tearNoise;
        if (uTear > 0.001 && hNorm > tearLine) {
          discard;
        }
        float tearEdge = uTear > 0.001
          ? smoothstep(tearLine - 0.16, tearLine, hNorm)
          : 0.0;

        vec3 n = normalize(vWorldNormal);
        vec3 viewDir = normalize(cameraPosition - vWorldPos);
        float ndv = abs(dot(n, viewDir));
        float fresnel = pow(1.0 - clamp(ndv, 0.0, 1.0), 1.65);

        vec3 q = vLocalPos * vec3(4.2, 2.5, 4.2) + vec3(0.0, -uTime * 0.10, 0.0);
        float veinA = ridgedVein(q);
        float veinB = ridgedVein(q * 1.65 + vec3(3.9, uTime * 0.10, 1.7));
        float veins = smoothstep(0.32, 0.80, veinA + veinB * 0.45);
        // Pre-pop branching crown fracture glow
        float crownCrack = uCrack * smoothstep(0.15, 0.95, hNorm) * smoothstep(0.28, 0.72, veinA + veinB * 0.6);

        // Pool-reflected magenta at the bottom transitioning to opalescent aqua-cyan upward
        float bottomPool = smoothstep(0.15, -0.88, hNorm);
        float topCrown = smoothstep(-0.1, 0.92, hNorm);
        vec3 aquaCyan = vec3(0.30, 0.92, 1.04);
        vec3 paleOpalescent = vec3(0.62, 0.95, 1.05);
        vec3 poolMagenta = vec3(0.95, 0.28, 0.96);
        vec3 lavenderVeins = vec3(0.84, 0.56, 1.02);

        vec3 baseTint = mix(vec3(0.10, 0.22, 0.28), vec3(0.26, 0.09, 0.30), bottomPool * 0.65);
        vec3 rimCol = mix(aquaCyan, mix(aquaCyan, poolMagenta, 0.55), bottomPool * 0.72);
        vec3 veinCol = mix(aquaCyan, lavenderVeins, bottomPool * 0.70 + veinB * 0.30);

        // Keep center very clear so the unit inside reads crisply
        float centerWindow = mix(0.22, 1.0, fresnel);
        float lowerVeinBoost = smoothstep(0.25, -0.85, hNorm) * 0.75;

        // Glossy wet studio specular highlights on upper-left crown
        vec3 keyLightDir = normalize(vec3(-0.52, 0.72, 0.52));
        vec3 rimLightDir = normalize(vec3(0.65, 0.45, -0.35));
        float specKey = pow(max(0.0, dot(reflect(-keyLightDir, n), viewDir)), 42.0) * 1.15;
        float specBroad = pow(max(0.0, dot(reflect(-keyLightDir, n), viewDir)), 9.0) * 0.24 * topCrown;
        float specRim = pow(max(0.0, dot(reflect(-rimLightDir, n), viewDir)), 24.0) * 0.42;

        vec3 col = baseTint * (0.48 + 0.35 * ndv)
          + rimCol * fresnel * 1.18
          + veinCol * veins * (0.58 * centerWindow + lowerVeinBoost * 0.45)
          + paleOpalescent * (specKey + specBroad)
          + poolMagenta * bottomPool * 0.38 * (0.35 + fresnel * 0.65)
          + vec3(0.75, 0.98, 1.0) * specRim
          + vec3(0.86, 1.0, 1.0) * (crownCrack * 1.35 + tearEdge * 1.60);

        float baseAlpha = 0.08 + fresnel * 0.72 + veins * (0.20 * centerWindow + lowerVeinBoost * 0.26);
        float alpha = clamp((baseAlpha + specKey * 0.65 + bottomPool * 0.22 + crownCrack * 0.55 + tearEdge * 0.88) * uOpacity, 0.0, 0.92);
        gl_FragColor = vec4(col, alpha);
      }
    `,
  });
}

export function createXenovirSplashCrownShader(): THREE.ShaderMaterial {
  return new THREE.ShaderMaterial({
    transparent: true,
    depthWrite: false,
    side: THREE.DoubleSide,
    uniforms: {
      uTime: { value: 0 },
      uOpacity: { value: 0.94 },
      uPhase: { value: 0.5 },
    },
    vertexShader: /* glsl */ `
      varying vec2 vUv;
      varying vec3 vWorldNormal;
      varying vec3 vWorldPos;
      void main() {
        vUv = uv;
        vec4 wp = modelMatrix * vec4(position, 1.0);
        vWorldPos = wp.xyz;
        vWorldNormal = normalize(mat3(modelMatrix) * normal);
        gl_Position = projectionMatrix * viewMatrix * wp;
      }
    `,
    fragmentShader: /* glsl */ `
      uniform float uTime;
      uniform float uOpacity;
      uniform float uPhase;
      varying vec2 vUv;
      varying vec3 vWorldNormal;
      varying vec3 vWorldPos;

      float hash21(vec2 p) {
        p = fract(p * vec2(234.34, 435.345));
        p += dot(p, p + 34.23);
        return fract(p.x * p.y);
      }

      float noise2(vec2 p) {
        vec2 i = floor(p);
        vec2 f = fract(p);
        f = f * f * (3.0 - 2.0 * f);
        return mix(
          mix(hash21(i), hash21(i + vec2(1.0, 0.0)), f.x),
          mix(hash21(i + vec2(0.0, 1.0)), hash21(i + vec2(1.0, 1.0)), f.x),
          f.y
        );
      }

      void main() {
        vec3 n = normalize(vWorldNormal);
        vec3 viewDir = normalize(cameraPosition - vWorldPos);
        float fresnel = pow(1.0 - abs(dot(n, viewDir)), 1.65);

        // Organic curving liquid splash crown (connected wavy collar, not rigid icicles)
        float wrapU = vUv.x * 6.2831853;
        float spikeA = pow(0.5 + 0.5 * sin(wrapU * 10.0 + 0.25), 1.45);
        float spikeB = pow(0.5 + 0.5 * sin(wrapU * 16.0 - 1.15), 1.35);
        float spikeC = 0.5 + 0.5 * sin(wrapU * 24.0 + 2.0);
        float crest = 0.38 + spikeA * 0.26 + spikeB * 0.16 + spikeC * 0.08;
        float distFromEdge = crest - vUv.y;
        if (distFromEdge < 0.0) discard;

        // Thin crisp glossy white-cyan liquid meniscus rim
        float rimMask = 1.0 - smoothstep(0.0, 0.036, distFromEdge);
        float subRim = 1.0 - smoothstep(0.02, 0.12, distFromEdge);

        // Lacy wet stretching liquid filaments running pool -> tip
        float nA = noise2(vec2(sin(wrapU * 5.0) * 5.5 + cos(wrapU * 4.0) * 5.5, vUv.y * 5.2 - uTime * 0.6));
        float nB = noise2(vec2(cos(wrapU * 9.0) * 6.5 + sin(wrapU * 7.0) * 6.5, vUv.y * 10.0 + 1.4));
        float ridge = 1.0 - abs(nA * 2.0 - 1.0);
        float lace = pow(clamp(ridge, 0.0, 1.0), 4.8) * 0.95 + pow(nB, 3.2) * 0.45;

        // Vivid pink-magenta pool glow across lower 65% -> translucent violet -> electric aqua-cyan -> wet rim
        vec3 baseMagenta = vec3(1.02, 0.28, 1.00);
        vec3 midLavender = vec3(0.68, 0.40, 1.02);
        vec3 outerAqua = vec3(0.26, 0.94, 1.05);
        vec3 wetRim = vec3(0.92, 1.00, 1.06);

        float hRatio = clamp(vUv.y / max(0.18, crest), 0.0, 1.0);
        vec3 col = mix(baseMagenta, midLavender, smoothstep(0.28, 0.72, hRatio));
        col = mix(col, outerAqua, smoothstep(0.56, 0.90, hRatio));
        col = mix(col, wetRim, rimMask * 0.86 + lace * 0.38);

        // Sharp wet specular sheen
        vec3 keyDir = normalize(vec3(-0.48, 0.78, 0.48));
        float spec = pow(max(0.0, dot(reflect(-keyDir, n), viewDir)), 40.0) * 1.25;
        col += vec3(0.94, 1.0, 1.0) * (spec + fresnel * 0.44);

        // Gossamer transparent interior film catching vivid magenta-violet pool glow
        float baseSoft = smoothstep(0.0, 0.08, vUv.y);
        float lowerGlow = (1.0 - smoothstep(0.0, 0.65, hRatio)) * 0.26;
        float sheetAlpha = 0.12 + lowerGlow + fresnel * 0.24 + lace * 0.36 + subRim * 0.18 + rimMask * 0.66;
        float alpha = clamp(sheetAlpha * baseSoft * uOpacity, 0.0, 0.86);
        if (alpha < 0.012) discard;
        gl_FragColor = vec4(col, alpha);
      }
    `,
  });
}

export function createXenovirSplashJetShader(): THREE.ShaderMaterial {
  return new THREE.ShaderMaterial({
    transparent: true,
    depthWrite: false,
    side: THREE.DoubleSide,
    uniforms: {
      uOpacity: { value: 0.90 },
    },
    vertexShader: /* glsl */ `
      varying vec2 vUv;
      varying vec3 vWorldNormal;
      varying vec3 vWorldPos;
      void main() {
        vUv = uv;
        vec4 wp = modelMatrix * vec4(position, 1.0);
        vWorldPos = wp.xyz;
        vWorldNormal = normalize(mat3(modelMatrix) * normal);
        gl_Position = projectionMatrix * viewMatrix * wp;
      }
    `,
    fragmentShader: /* glsl */ `
      uniform float uOpacity;
      varying vec2 vUv;
      varying vec3 vWorldNormal;
      varying vec3 vWorldPos;
      void main() {
        vec3 n = normalize(vWorldNormal);
        vec3 viewDir = normalize(cameraPosition - vWorldPos);
        float fresnel = pow(1.0 - abs(dot(n, viewDir)), 1.3);
        vec3 baseMag = vec3(0.98, 0.32, 1.0);
        vec3 midAqua = vec3(0.32, 0.92, 1.04);
        vec3 tipWhite = vec3(0.92, 1.0, 1.06);
        vec3 col = mix(baseMag, midAqua, smoothstep(0.05, 0.52, vUv.y));
        col = mix(col, tipWhite, smoothstep(0.55, 0.98, vUv.y) * 0.72 + fresnel * 0.35);
        float endFade = smoothstep(0.0, 0.14, vUv.y) * smoothstep(1.0, 0.68, vUv.y);
        float alpha = clamp((0.38 + fresnel * 0.34) * endFade * uOpacity, 0.0, 0.62);
        gl_FragColor = vec4(col, alpha);
      }
    `,
  });
}

export function createXenovirWebbingShader(): THREE.ShaderMaterial {
  return new THREE.ShaderMaterial({
    transparent: true,
    depthWrite: false,
    side: THREE.DoubleSide,
    uniforms: {
      uTime: { value: 0 },
      uOpacity: { value: 0.85 },
      uTintMix: { value: 0.0 },
    },
    vertexShader: /* glsl */ `
      varying vec2 vUv;
      varying vec3 vWorldNormal;
      varying vec3 vWorldPos;
      void main() {
        vUv = uv;
        vec4 wp = modelMatrix * vec4(position, 1.0);
        vWorldPos = wp.xyz;
        vWorldNormal = normalize(mat3(modelMatrix) * normal);
        gl_Position = projectionMatrix * viewMatrix * wp;
      }
    `,
    fragmentShader: /* glsl */ `
      uniform float uTime;
      uniform float uOpacity;
      uniform float uTintMix;
      varying vec2 vUv;
      varying vec3 vWorldNormal;
      varying vec3 vWorldPos;

      float hash21(vec2 p) {
        p = fract(p * vec2(127.1, 311.7));
        p += dot(p, p + 19.19);
        return fract(p.x * p.y);
      }

      float noise2(vec2 p) {
        vec2 i = floor(p);
        vec2 f = fract(p);
        f = f * f * (3.0 - 2.0 * f);
        return mix(
          mix(hash21(i), hash21(i + vec2(1.0, 0.0)), f.x),
          mix(hash21(i + vec2(0.0, 1.0)), hash21(i + vec2(1.0, 1.0)), f.x),
          f.y
        );
      }

      void main() {
        vec3 n = normalize(vWorldNormal);
        vec3 viewDir = normalize(cameraPosition - vWorldPos);
        float fresnel = pow(1.0 - abs(dot(n, viewDir)), 1.4);

        // Stretched fibrous sinews along vUv.y
        float fiber = noise2(vec2(vUv.x * 16.0, vUv.y * 4.0));
        float fine = noise2(vec2(vUv.x * 30.0 + 2.4, vUv.y * 8.0));
        float strand = pow(clamp(fiber * 0.65 + fine * 0.45, 0.0, 1.0), 1.6);

        // Stage 1 fleshy pink-lavender webbing -> Stage 3 glistening translucent cyan-lavender ribbons
        vec3 fleshyLavender = vec3(0.76, 0.52, 0.84);
        vec3 wetAquaPale = vec3(0.42, 0.86, 0.98);
        vec3 darkEdge = vec3(0.28, 0.12, 0.38);

        vec3 col = mix(fleshyLavender, wetAquaPale, uTintMix * 0.76 + vUv.y * 0.20);
        col = mix(darkEdge, col, 0.42 + 0.58 * strand);
        col += vec3(0.76, 0.98, 1.0) * fresnel * 0.58;

        vec3 keyDir = normalize(vec3(-0.45, 0.82, 0.45));
        float spec = pow(max(0.0, dot(reflect(-keyDir, n), viewDir)), 34.0) * 0.92;
        col += vec3(0.92, 0.99, 1.0) * spec;

        // Soft feathered edges on both U sides and ends
        float sideFade = smoothstep(0.0, 0.16, vUv.x) * smoothstep(1.0, 0.84, vUv.x);
        float endFade = smoothstep(0.0, 0.10, vUv.y) * smoothstep(1.0, 0.85, vUv.y);
        float alpha = clamp((0.22 + strand * 0.40 + fresnel * 0.36) * sideFade * endFade * uOpacity, 0.0, 0.72);
        if (alpha < 0.015) discard;
        gl_FragColor = vec4(col, alpha);
      }
    `,
  });
}

export function createXenovirPetalShader(): THREE.ShaderMaterial {
  return new THREE.ShaderMaterial({
    transparent: true,
    depthWrite: false,
    side: THREE.DoubleSide,
    uniforms: {
      uTime: { value: 0 },
      uOpacity: { value: 0.85 },
    },
    vertexShader: /* glsl */ `
      varying vec2 vUv;
      varying vec3 vWorldNormal;
      varying vec3 vWorldPos;
      void main() {
        vUv = uv;
        vec4 wp = modelMatrix * vec4(position, 1.0);
        vWorldPos = wp.xyz;
        vWorldNormal = normalize(mat3(modelMatrix) * normal);
        gl_Position = projectionMatrix * viewMatrix * wp;
      }
    `,
    fragmentShader: /* glsl */ `
      uniform float uTime;
      uniform float uOpacity;
      varying vec2 vUv;
      varying vec3 vWorldNormal;
      varying vec3 vWorldPos;
      void main() {
        vec3 n = normalize(vWorldNormal);
        vec3 viewDir = normalize(cameraPosition - vWorldPos);
        float fresnel = pow(1.0 - abs(dot(n, viewDir)), 1.55);

        // Organic branching vein streaks radiating out to torn membrane edge
        float vein = pow(0.5 + 0.5 * sin(vUv.x * 28.0 + sin(vUv.y * 9.0) * 2.0), 6.0);
        float edgeGlow = smoothstep(0.70, 0.98, vUv.y) + smoothstep(0.38, 0.5, abs(vUv.x - 0.5));

        // Gossamer translucent opalescent violet-cyan bio-membrane (strictly NO white blowout!)
        float cell = 0.5 + 0.5 * sin(vUv.x * 34.0 + vUv.y * 18.0) * cos(vUv.y * 22.0 - vUv.x * 16.0);
        vec3 deepViolet = vec3(0.16, 0.08, 0.32);
        vec3 cyanRim = vec3(0.22, 0.62, 0.82);
        vec3 magentaVein = vec3(0.74, 0.18, 0.82);

        vec3 col = mix(deepViolet, cyanRim * 0.70, vUv.y * 0.45 + fresnel * 0.42);
        col += mix(cyanRim, magentaVein, 0.58) * (vein * 0.44 + edgeGlow * 0.32);

        float tipFade = 1.0 - smoothstep(0.88, 1.0, vUv.y);
        float gossamer = 0.62 + 0.38 * cell;
        float alpha = clamp((0.14 + fresnel * 0.25 + vein * 0.22 + edgeGlow * 0.20) * gossamer * tipFade * uOpacity, 0.0, 0.56);
        gl_FragColor = vec4(col, alpha);
      }
    `,
  });
}
