import * as THREE from 'three';
import { Faction } from '../simBridge';

export interface BurnUniforms {
  uBurn: { value: number };
  uBurnTime: { value: number };
  uImpact0: { value: THREE.Vector3 };
  uImpact1: { value: THREE.Vector3 };
  uImpact2: { value: THREE.Vector3 };
  uImpactRadius: { value: number };
}

export function applyBuildingBurnShader(mat: THREE.Material): BurnUniforms | null {
  const std = mat as THREE.MeshStandardMaterial;
  if (!std.isMeshStandardMaterial) return null;
  const uniforms: BurnUniforms = {
    uBurn: { value: 0 },
    uBurnTime: { value: 0 },
    uImpact0: { value: new THREE.Vector3() },
    uImpact1: { value: new THREE.Vector3() },
    uImpact2: { value: new THREE.Vector3() },
    uImpactRadius: { value: 0.8 },
  };
  std.onBeforeCompile = (shader) => {
    shader.uniforms.uBurn = uniforms.uBurn;
    shader.uniforms.uBurnTime = uniforms.uBurnTime;
    shader.uniforms.uImpact0 = uniforms.uImpact0;
    shader.uniforms.uImpact1 = uniforms.uImpact1;
    shader.uniforms.uImpact2 = uniforms.uImpact2;
    shader.uniforms.uImpactRadius = uniforms.uImpactRadius;
    shader.vertexShader = shader.vertexShader
      .replace('#include <common>', '#include <common>\nvarying vec3 vBurnWorldPos;')
      .replace(
        '#include <project_vertex>',
        '#include <project_vertex>\nvBurnWorldPos = (modelMatrix * vec4(transformed, 1.0)).xyz;',
      );
    shader.fragmentShader = shader.fragmentShader
      .replace(
        '#include <common>',
        `#include <common>
         varying vec3 vBurnWorldPos;
         uniform float uBurn;
         uniform float uBurnTime;
         uniform vec3 uImpact0;
         uniform vec3 uImpact1;
         uniform vec3 uImpact2;
         uniform float uImpactRadius;
         float impactBlotch(vec3 p, vec3 c, float r) {
           float d = distance(p, c);
           return 1.0 - smoothstep(r * 0.28, r, d);
         }
         float burnHash(vec3 p) {
           return fract(sin(dot(p, vec3(127.1, 311.7, 74.7))) * 43758.5453);
         }
         float burnNoise(vec3 p) {
           vec3 i = floor(p);
           vec3 f = fract(p);
           f = f * f * (3.0 - 2.0 * f);
           float n000 = burnHash(i);
           float n100 = burnHash(i + vec3(1.0, 0.0, 0.0));
           float n010 = burnHash(i + vec3(0.0, 1.0, 0.0));
           float n110 = burnHash(i + vec3(1.0, 1.0, 0.0));
           float n001 = burnHash(i + vec3(0.0, 0.0, 1.0));
           float n101 = burnHash(i + vec3(1.0, 0.0, 1.0));
           float n011 = burnHash(i + vec3(0.0, 1.0, 1.0));
           float n111 = burnHash(i + vec3(1.0, 1.0, 1.0));
           float nx00 = mix(n000, n100, f.x);
           float nx10 = mix(n010, n110, f.x);
           float nx01 = mix(n001, n101, f.x);
           float nx11 = mix(n011, n111, f.x);
           return mix(mix(nx00, nx10, f.y), mix(nx01, nx11, f.y), f.z);
         }`,
      )
      .replace(
        '#include <map_fragment>',
        `#include <map_fragment>
         float bn = burnNoise(vBurnWorldPos * 2.4) * 0.65 + burnNoise(vBurnWorldPos * 6.1) * 0.35;
         float blotch = max(impactBlotch(vBurnWorldPos, uImpact0, uImpactRadius),
                        max(impactBlotch(vBurnWorldPos, uImpact1, uImpactRadius * 0.82),
                            impactBlotch(vBurnWorldPos, uImpact2, uImpactRadius * 0.7)));
         float noisePatch = smoothstep(0.70, 0.84, bn);
         float charMask = clamp(max(blotch, noisePatch * 0.85) * uBurn, 0.0, 1.0);
         diffuseColor.rgb = mix(diffuseColor.rgb, vec3(0.10, 0.08, 0.07), charMask * 0.82);
         float crack = smoothstep(0.55, 0.9, blotch) * uBurn;`,
      )
      .replace(
        '#include <emissivemap_fragment>',
        `#include <emissivemap_fragment>
         float emberPulse = 0.65 + 0.35 * sin(uBurnTime * 7.0 + vBurnWorldPos.y * 9.0);
         totalEmissiveRadiance += vec3(1.35, 0.38, 0.06) * crack * emberPulse;`,
      )
      .replace(
        '#include <metalnessmap_fragment>',
        `#include <metalnessmap_fragment>
         metalnessFactor *= (1.0 - charMask * 0.72);`,
      )
      .replace(
        '#include <roughnessmap_fragment>',
        `#include <roughnessmap_fragment>
         roughnessFactor = mix(roughnessFactor, 0.92, charMask);`,
      );
  };
  std.customProgramCacheKey = () => 'building-burn-v3';
  std.needsUpdate = true;
  return uniforms;
}

export function createBuildingHologramShader(faction: number): THREE.ShaderMaterial {
  const vanguard = faction === Faction.Vanguard;
  const axiom = faction === Faction.Axiom;
  return new THREE.ShaderMaterial({
    transparent: true,
    depthWrite: vanguard,
    blending: THREE.NormalBlending,
    side: vanguard ? THREE.FrontSide : THREE.DoubleSide,
    clipping: true,
    uniforms: {
      uTime: { value: 0 },
      uOpacity: { value: 0.85 },
      uReveal: { value: 1 },
      uMinY: { value: 0 },
      uMaxY: { value: 2 },
    },
    vertexShader: /* glsl */ `
      #include <clipping_planes_pars_vertex>
      varying vec3 vWorldPos;
      varying vec3 vWorldNormal;
      varying vec3 vLocalPos;
      void main() {
        vLocalPos = position;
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
      uniform float uTime;
      uniform float uOpacity;
      uniform float uReveal;
      uniform float uMinY;
      uniform float uMaxY;
      varying vec3 vWorldPos;
      varying vec3 vWorldNormal;
      varying vec3 vLocalPos;

      float gridLine(vec2 coord, float scale, float width) {
        vec2 g = abs(fract(coord * scale - 0.5) - 0.5) / max(fwidth(coord * scale), vec2(0.001));
        float line = min(g.x, g.y);
        return 1.0 - smoothstep(0.0, width, line);
      }

      void main() {
        #include <clipping_planes_fragment>
        float h = clamp((vWorldPos.y - uMinY) / max(0.001, uMaxY - uMinY), 0.0, 1.0);
        if (h > uReveal + 0.02) discard;

        vec3 n = normalize(vWorldNormal);
        vec3 viewDir = normalize(cameraPosition - vWorldPos);
        float ndv = abs(dot(n, viewDir));
        float fresnel = pow(1.0 - clamp(ndv, 0.0, 1.0), 1.55);

        vec3 w = pow(abs(n), vec3(4.0));
        w /= max(0.001, w.x + w.y + w.z);
        float fine =
          gridLine(vWorldPos.yz, 11.0, 1.05) * w.x +
          gridLine(vWorldPos.xz, 11.0, 1.05) * w.y +
          gridLine(vWorldPos.xy, 11.0, 1.05) * w.z;
        float major =
          gridLine(vWorldPos.yz, 3.4, 1.25) * w.x +
          gridLine(vWorldPos.xz, 3.4, 1.25) * w.y +
          gridLine(vWorldPos.xy, 3.4, 1.25) * w.z;
        float scan = 0.88 + 0.12 * sin(vWorldPos.y * 48.0 - uTime * 4.2);
        float seam = exp(-abs(h - uReveal) * 28.0);

        vec3 deep = ${vanguard ? 'vec3(0.149, 0.169, 0.200)' : axiom ? 'vec3(0.04, 0.28, 0.42)' : 'vec3(0.10, 0.28, 0.34)'};
        vec3 line = ${vanguard ? 'vec3(0.302, 0.333, 0.376)' : axiom ? 'vec3(0.38, 0.92, 1.08)' : 'vec3(0.28, 0.95, 0.88)'};
        vec3 rim = ${vanguard ? 'vec3(0.42, 0.46, 0.51)' : axiom ? 'vec3(0.62, 0.96, 1.12)' : 'vec3(0.72, 0.42, 1.05)'};
        vec3 hot = ${axiom ? 'vec3(1.15, 0.92, 0.42)' : 'vec3(1.55, 0.72, 0.18)'};

        vec3 col = deep * (0.55 + 0.38 * ndv);
        col = mix(col, line, clamp(fine * 0.42 + major * 0.78, 0.0, 1.0));
        col += rim * fresnel * ${vanguard ? '0.28' : '0.78'};
        col *= ${vanguard ? '1.0' : 'scan'};
        col = mix(col, hot, clamp(seam * 0.85, 0.0, 1.0));

        float alpha = ${vanguard
          ? 'uOpacity'
          : 'clamp(0.28 + fresnel * 0.55 + fine * 0.24 + major * 0.42 + seam * 0.42, 0.0, 0.95) * uOpacity'};
        if (alpha < 0.02) discard;
        gl_FragColor = vec4(col, alpha);
      }
    `,
  });
}

export function createGrowthPulseShader(): THREE.ShaderMaterial {
  return new THREE.ShaderMaterial({
    transparent: true,
    depthWrite: false,
    blending: THREE.AdditiveBlending,
    uniforms: {
      uTime: { value: 0 },
      uColor: { value: new THREE.Color(0x3cf0d8) },
      uOpacity: { value: 0.7 },
    },
    vertexShader: /* glsl */ `
      varying vec3 vN;
      varying vec3 vP;
      void main() {
        vN = normalize(normalMatrix * normal);
        vP = position;
        gl_Position = projectionMatrix * modelViewMatrix * vec4(position, 1.0);
      }
    `,
    fragmentShader: /* glsl */ `
      uniform float uTime;
      uniform vec3 uColor;
      uniform float uOpacity;
      varying vec3 vN;
      varying vec3 vP;
      void main() {
        float fres = pow(1.0 - abs(vN.z), 1.6);
        float pulse = 0.72 + 0.28 * sin(uTime * 3.4 + vP.y * 6.0);
        gl_FragColor = vec4(uColor * pulse, (0.18 + fres * 0.62) * uOpacity);
      }
    `,
  });
}
