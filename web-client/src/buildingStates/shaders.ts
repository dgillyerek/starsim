import * as THREE from 'three';
import { Faction } from '../simBridge';

export function createBuildingHologramShader(faction: number): THREE.ShaderMaterial {
  const vanguard = faction === Faction.Vanguard;
  const axiom = faction === Faction.Axiom;
  return new THREE.ShaderMaterial({
    transparent: true,
    depthWrite: false,
    blending: THREE.NormalBlending,
    side: THREE.DoubleSide,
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

        vec3 deep = ${vanguard ? 'vec3(0.05, 0.24, 0.46)' : axiom ? 'vec3(0.04, 0.28, 0.42)' : 'vec3(0.10, 0.28, 0.34)'};
        vec3 line = ${vanguard ? 'vec3(0.32, 0.82, 1.05)' : axiom ? 'vec3(0.38, 0.92, 1.08)' : 'vec3(0.28, 0.95, 0.88)'};
        vec3 rim = ${vanguard ? 'vec3(0.50, 0.90, 1.10)' : axiom ? 'vec3(0.62, 0.96, 1.12)' : 'vec3(0.72, 0.42, 1.05)'};
        vec3 hot = ${axiom ? 'vec3(1.15, 0.92, 0.42)' : 'vec3(1.55, 0.72, 0.18)'};

        vec3 col = deep * (0.55 + 0.38 * ndv);
        col = mix(col, line, clamp(fine * 0.42 + major * 0.78, 0.0, 1.0));
        col += rim * fresnel * 0.78;
        col *= scan;
        col = mix(col, hot, clamp(seam * 0.85, 0.0, 1.0));

        float alpha = clamp(0.28 + fresnel * 0.55 + fine * 0.24 + major * 0.42 + seam * 0.42, 0.0, 0.95) * uOpacity;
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
