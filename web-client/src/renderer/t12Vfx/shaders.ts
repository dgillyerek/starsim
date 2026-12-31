import * as THREE from 'three';

const VERT_WORLD = /* glsl */ `
  varying vec3 vWorldPos;
  varying vec3 vNormalW;
  varying vec3 vViewDir;
  varying vec2 vUv;
  void main() {
    vUv = uv;
    vec4 world = modelMatrix * vec4(position, 1.0);
    vWorldPos = world.xyz;
    vNormalW = normalize(mat3(modelMatrix) * normal);
    vViewDir = normalize(cameraPosition - world.xyz);
    gl_Position = projectionMatrix * viewMatrix * world;
  }
`;

export function createLightningBeamMaterial(core: boolean): THREE.ShaderMaterial {
  return new THREE.ShaderMaterial({
    transparent: true,
    depthWrite: false,
    blending: THREE.AdditiveBlending,
    side: THREE.DoubleSide,
    uniforms: {
      uTime: { value: 0 },
      uOpacity: { value: 1 },
      uCore: { value: core ? 1 : 0 },
      uSeed: { value: 0 },
      uColor: { value: new THREE.Color(core ? 0xe8ffff : 0x3ad8ff) },
    },
    vertexShader: /* glsl */ `
      uniform float uTime;
      uniform float uSeed;
      uniform float uCore;
      varying vec2 vUv;
      varying vec3 vNormalW;
      varying vec3 vViewDir;
      void main() {
        vUv = uv;
        vec3 p = position;
        float jag = (1.0 - uCore) * 0.085;
        p.x += sin(uv.y * 38.0 + uTime * 42.0 + uSeed) * jag;
        p.z += cos(uv.y * 31.0 - uTime * 36.0 + uSeed * 1.7) * jag;
        vec4 world = modelMatrix * vec4(p, 1.0);
        vNormalW = normalize(mat3(modelMatrix) * normal);
        vViewDir = normalize(cameraPosition - world.xyz);
        gl_Position = projectionMatrix * viewMatrix * world;
      }
    `,
    fragmentShader: /* glsl */ `
      uniform float uTime;
      uniform float uOpacity;
      uniform float uCore;
      uniform float uSeed;
      uniform vec3 uColor;
      varying vec2 vUv;
      varying vec3 vNormalW;
      varying vec3 vViewDir;
      void main() {
        float lat = abs(vUv.x - 0.5) * 2.0;
        float jag = 0.12 * sin(vUv.y * 54.0 + uTime * 48.0 + uSeed);
        float body = smoothstep(1.0, 0.08 + jag * (1.0 - uCore), lat);
        float core = pow(1.0 - lat, uCore > 0.5 ? 1.15 : 2.4);
        float flicker = 0.82 + 0.18 * sin(uTime * 52.0 + vUv.y * 28.0 + uSeed);
        float branch = smoothstep(0.92, 1.0, sin(vUv.y * 17.0 + uSeed * 3.1)) * (1.0 - uCore);
        vec3 col = mix(uColor, vec3(0.92, 0.99, 1.0), core * 0.82) * flicker;
        float fres = pow(1.0 - abs(dot(normalize(vNormalW), normalize(vViewDir))), 1.35);
        col += uColor * (fres * 0.45 + branch * 0.8);
        float alpha = uOpacity * body * (uCore > 0.5 ? 0.98 : 0.7);
        gl_FragColor = vec4(col, alpha);
      }
    `,
  });
}

export function createCyanStarburstMaterial(): THREE.ShaderMaterial {
  return new THREE.ShaderMaterial({
    transparent: true,
    depthWrite: false,
    blending: THREE.AdditiveBlending,
    side: THREE.DoubleSide,
    uniforms: {
      uTime: { value: 0 },
      uOpacity: { value: 1 },
      uColor: { value: new THREE.Color(0x6af4ff) },
      uCrack: { value: 1 },
    },
    vertexShader: /* glsl */ `
      varying vec2 vUv;
      void main() {
        vUv = uv;
        gl_Position = projectionMatrix * modelViewMatrix * vec4(position, 1.0);
      }
    `,
    fragmentShader: /* glsl */ `
      uniform float uTime;
      uniform float uOpacity;
      uniform vec3 uColor;
      uniform float uCrack;
      varying vec2 vUv;
      void main() {
        vec2 p = vUv * 2.0 - 1.0;
        float r = length(p);
        float ang = atan(p.y, p.x);
        float rays = 0.0;
        float fringe = 0.0;
        for (int i = 0; i < 36; i++) {
          float id = float(i);
          float ha = fract(sin(id * 12.9898) * 43758.5453);
          float hb = fract(sin(id * 78.233) * 23421.631);
          float rayAng = (id / 36.0) * 6.2831853 + ha * 0.11;
          float dAng = abs(atan(sin(ang - rayAng), cos(ang - rayAng)));
          float len = 0.38 + hb * 0.6;
          float width = mix(0.034, 0.008, hb);
          float ray = smoothstep(width, 0.0, dAng) * smoothstep(len, len * 0.05, r) * smoothstep(0.008, 0.05, r);
          rays += ray;
          fringe += smoothstep(width * 2.4, 0.0, abs(dAng - 0.018)) * ray;
        }
        float core = exp(-r * r * 64.0);
        float cracks = 0.0;
        for (int i = 0; i < 16; i++) {
          float ca = float(i) * 0.393 + 0.11;
          vec2 dir = vec2(cos(ca), sin(ca));
          vec2 q = p + 0.038 * vec2(sin(p.y * 20.0 + float(i)), cos(p.x * 16.0 - float(i)));
          float d = abs(dot(q, vec2(-dir.y, dir.x)));
          float along = dot(q, dir);
          float clen = 0.44 + fract(sin(float(i) * 19.1) * 43758.5) * 0.5;
          cracks += smoothstep(0.013, 0.0, d) * smoothstep(0.035, 0.11, along) * smoothstep(clen, clen * 0.3, along);
          float ba = ca + 0.34;
          vec2 bdir = vec2(cos(ba), sin(ba));
          vec2 bq = q - dir * 0.2;
          float bd = abs(dot(bq, vec2(-bdir.y, bdir.x)));
          float balong = dot(bq, bdir);
          cracks += 0.55 * smoothstep(0.011, 0.0, bd) * smoothstep(0.0, 0.04, balong) * smoothstep(0.24, 0.07, balong);
        }
        float pulse = 0.92 + 0.08 * sin(uTime * 18.0);
        vec3 prism = vec3(0.55 + fringe * 0.55, 0.94, 1.0);
        vec3 col = uColor * (core * 0.62 + rays * 1.28 + cracks * 1.28 * uCrack) * pulse + prism * fringe * 0.42;
        float alpha = uOpacity * clamp(core * 0.28 + rays * 0.95 + cracks * 1.02 * uCrack + fringe * 0.26, 0.0, 0.93);
        if (r > 1.0) alpha = 0.0;
        gl_FragColor = vec4(col, alpha);
      }
    `,
  });
}

export function createLightningRingMaterial(): THREE.ShaderMaterial {
  return new THREE.ShaderMaterial({
    transparent: true,
    depthWrite: false,
    blending: THREE.AdditiveBlending,
    side: THREE.DoubleSide,
    uniforms: {
      uTime: { value: 0 },
      uOpacity: { value: 1 },
    },
    vertexShader: /* glsl */ `
      varying vec2 vUv;
      void main() {
        vUv = uv;
        gl_Position = projectionMatrix * modelViewMatrix * vec4(position, 1.0);
      }
    `,
    fragmentShader: /* glsl */ `
      uniform float uTime;
      uniform float uOpacity;
      varying vec2 vUv;
      void main() {
        vec2 p = vUv * 2.0 - 1.0;
        float r = length(p);
        float ang = atan(p.y, p.x);
        float jag = 0.035 * sin(ang * 18.0 + uTime * 9.0) + 0.02 * sin(ang * 41.0 - uTime * 13.0);
        float ring = exp(-pow((r - 0.78 - jag) * 22.0, 2.0));
        float glow = exp(-pow((r - 0.78) * 11.0, 2.0));
        float bolts = 0.0;
        for (int i = 0; i < 10; i++) {
          float a = float(i) * 0.628 + 0.2 * sin(uTime * 3.0 + float(i));
          vec2 dir = vec2(cos(a), sin(a));
          float d = abs(dot(p, vec2(-dir.y, dir.x)));
          float along = dot(p, dir);
          bolts += smoothstep(0.028, 0.0, d) * smoothstep(0.42, 0.55, along) * smoothstep(0.98, 0.72, along);
        }
        float sparks = pow(max(0.0, sin(ang * 27.0 + uTime * 11.0)), 18.0) * ring;
        vec3 col = vec3(0.16, 0.72, 0.98) * (ring * 1.45 + glow * 0.1 + bolts * 1.05 + sparks * 0.85);
        col += vec3(0.42, 0.88, 1.0) * ring * 0.22;
        float alpha = uOpacity * clamp(ring * 0.88 + glow * 0.05 + bolts * 0.62, 0.0, 0.9);
        if (r > 1.0) alpha = 0.0;
        gl_FragColor = vec4(col, alpha);
      }
    `,
  });
}

export function createSlashRibbonMaterial(cyan: boolean): THREE.ShaderMaterial {
  return new THREE.ShaderMaterial({
    transparent: true,
    depthWrite: false,
    blending: THREE.AdditiveBlending,
    side: THREE.DoubleSide,
    uniforms: {
      uTime: { value: 0 },
      uOpacity: { value: 1 },
      uCyan: { value: cyan ? 1 : 0 },
    },
    vertexShader: /* glsl */ `
      varying vec2 vUv;
      void main() {
        vUv = uv;
        gl_Position = projectionMatrix * modelViewMatrix * vec4(position, 1.0);
      }
    `,
    fragmentShader: /* glsl */ `
      uniform float uTime;
      uniform float uOpacity;
      uniform float uCyan;
      varying vec2 vUv;
      void main() {
        float lat = abs(vUv.y - 0.5) * 2.0;
        float along = vUv.x;
        float taper = smoothstep(0.0, 0.08, along) * smoothstep(1.0, 0.72, along);
        float core = pow(1.0 - lat, 1.7) * taper;
        float edge = smoothstep(1.0, 0.22, lat) * taper;
        float streak = 0.75 + 0.25 * sin(along * 28.0 - uTime * 16.0);
        vec3 cyan = vec3(0.28, 0.95, 1.0);
        vec3 mag = vec3(0.95, 0.28, 0.92);
        vec3 base = mix(mag, cyan, uCyan);
        vec3 col = mix(base, vec3(0.9, 1.0, 1.0), core) * streak;
        float alpha = uOpacity * clamp(edge * 0.85 + core * 0.7, 0.0, 0.98);
        gl_FragColor = vec4(col, alpha);
      }
    `,
  });
}

export function createPlasmaGlobMaterial(cyan: boolean): THREE.ShaderMaterial {
  return new THREE.ShaderMaterial({
    transparent: true,
    depthWrite: false,
    blending: THREE.AdditiveBlending,
    uniforms: {
      uTime: { value: 0 },
      uOpacity: { value: 1 },
      uCyan: { value: cyan ? 1 : 0 },
    },
    vertexShader: VERT_WORLD,
    fragmentShader: /* glsl */ `
      uniform float uTime;
      uniform float uOpacity;
      uniform float uCyan;
      varying vec3 vWorldPos;
      varying vec3 vNormalW;
      varying vec3 vViewDir;
      void main() {
        vec3 n = normalize(vNormalW);
        float fres = pow(1.0 - abs(dot(n, normalize(vViewDir))), 1.55);
        float pulse = 0.84 + 0.16 * sin(uTime * 16.0 + vWorldPos.x * 7.0);
        vec3 cyanCore = vec3(0.08, 0.78, 0.98);
        vec3 cyanRim = vec3(0.04, 0.52, 0.86);
        vec3 magCore = vec3(1.0, 0.72, 0.95);
        vec3 magRim = vec3(0.95, 0.22, 0.82);
        vec3 core = mix(magCore, cyanCore, uCyan);
        vec3 rim = mix(magRim, cyanRim, uCyan);
        vec3 col = mix(rim, core, 0.42 + fres * 0.4) * pulse * 0.88;
        float alpha = uOpacity * (0.58 + fres * 0.34);
        gl_FragColor = vec4(col, alpha);
      }
    `,
  });
}

export function createHexShieldMaterial(): THREE.ShaderMaterial {
  return new THREE.ShaderMaterial({
    transparent: true,
    depthWrite: false,
    side: THREE.FrontSide,
    blending: THREE.AdditiveBlending,
    uniforms: {
      uTime: { value: 0 },
      uOpacity: { value: 1 },
    },
    vertexShader: VERT_WORLD,
    fragmentShader: /* glsl */ `
      uniform float uTime;
      uniform float uOpacity;
      varying vec3 vWorldPos;
      varying vec3 vNormalW;
      varying vec3 vViewDir;
      varying vec2 vUv;
      float hexDist(vec2 p) {
        p = abs(p);
        return max(dot(p, normalize(vec2(1.0, 1.7320508))), p.x);
      }
      vec3 hexGrid(vec2 uv) {
        vec2 r = vec2(1.0, 1.7320508);
        vec2 h = r * 0.5;
        vec2 a = mod(uv, r) - h;
        vec2 b = mod(uv - h, r) - h;
        vec2 gv = dot(a, a) < dot(b, b) ? a : b;
        return vec3(gv, hexDist(gv));
      }
      void main() {
        vec3 n = normalize(vNormalW);
        float fres = pow(1.0 - abs(dot(n, normalize(vViewDir))), 1.55);
        vec2 uv = vUv * vec2(12.5, 9.4);
        vec3 hg = hexGrid(uv);
        float edge = smoothstep(0.42, 0.49, hg.z);
        float pulse = 0.88 + 0.12 * sin(uTime * 3.6 + vUv.y * 8.0);
        vec3 fill = vec3(0.04, 0.28, 0.62);
        vec3 rim = vec3(0.18, 0.72, 0.95);
        vec3 col = fill * (0.06 + fres * 0.22) * pulse + rim * edge * 0.72;
        col += rim * fres * 0.45;
        float alpha = uOpacity * (0.03 + fres * 0.26 + edge * 0.58);
        if (vWorldPos.y < 0.02) alpha *= 0.18;
        gl_FragColor = vec4(col, alpha);
      }
    `,
  });
}

/** Brighter hex used only while a phalanx or pulse is active. Passive shields keep the toned material. */
export function createActiveHexShieldMaterial(): THREE.ShaderMaterial {
  const mat = createHexShieldMaterial();
  mat.side = THREE.DoubleSide;
  mat.fragmentShader = /* glsl */ `
    uniform float uTime;
    uniform float uOpacity;
    varying vec3 vWorldPos;
    varying vec3 vNormalW;
    varying vec3 vViewDir;
    varying vec2 vUv;
    float hexDist(vec2 p) {
      p = abs(p);
      return max(dot(p, normalize(vec2(1.0, 1.7320508))), p.x);
    }
    vec3 hexGrid(vec2 uv) {
      vec2 r = vec2(1.0, 1.7320508);
      vec2 h = r * 0.5;
      vec2 a = mod(uv, r) - h;
      vec2 b = mod(uv - h, r) - h;
      vec2 gv = dot(a, a) < dot(b, b) ? a : b;
      return vec3(gv, hexDist(gv));
    }
    void main() {
      vec3 n = normalize(vNormalW);
      float fres = pow(1.0 - abs(dot(n, normalize(vViewDir))), 1.55);
      vec2 uv = vUv * vec2(12.5, 9.4);
      vec3 hg = hexGrid(uv);
      float edge = smoothstep(0.42, 0.49, hg.z);
      float pulse = 0.88 + 0.12 * sin(uTime * 3.6 + vUv.y * 8.0);
      vec3 fill = vec3(0.06, 0.38, 0.78);
      vec3 rim = vec3(0.28, 0.84, 1.0);
      vec3 col = fill * (0.03 + fres * 0.16) * pulse + rim * edge * 1.7;
      col += rim * fres * 0.82;
      float alpha = uOpacity * (0.015 + fres * 0.34 + edge * 0.72);
      if (vWorldPos.y < 0.02) alpha *= 0.18;
      gl_FragColor = vec4(col, alpha);
    }
  `;
  return mat;
}

export function createMuzzleFlashMaterial(warm: boolean): THREE.ShaderMaterial {
  return new THREE.ShaderMaterial({
    transparent: true,
    depthWrite: false,
    blending: THREE.AdditiveBlending,
    side: THREE.DoubleSide,
    uniforms: {
      uTime: { value: 0 },
      uOpacity: { value: 1 },
      uWarm: { value: warm ? 1 : 0 },
    },
    vertexShader: /* glsl */ `
      varying vec2 vUv;
      void main() {
        vUv = uv;
        gl_Position = projectionMatrix * modelViewMatrix * vec4(position, 1.0);
      }
    `,
    fragmentShader: /* glsl */ `
      uniform float uTime;
      uniform float uOpacity;
      uniform float uWarm;
      varying vec2 vUv;
      void main() {
        vec2 p = vUv * 2.0 - 1.0;
        float r = length(p);
        float ang = atan(p.y, p.x);
        float star = 0.0;
        for (int i = 0; i < 8; i++) {
          float a = float(i) * 0.785 + uTime * 1.4;
          float d = abs(atan(sin(ang - a), cos(ang - a)));
          float width = mix(0.22, 0.07, float(i % 2));
          star += smoothstep(width, 0.0, d) * smoothstep(0.98, 0.08, r);
        }
        float core = exp(-r * r * 14.0);
        vec3 warm = vec3(1.0, 0.72, 0.22);
        vec3 cyan = vec3(0.42, 0.92, 1.0);
        vec3 col = mix(cyan, warm, uWarm) * (core * 2.4 + star * 1.55);
        col += vec3(1.0, 0.96, 0.82) * core * 0.95;
        float alpha = uOpacity * clamp(core * 1.0 + star * 0.9, 0.0, 1.0);
        if (r > 1.0) alpha = 0.0;
        gl_FragColor = vec4(col, alpha);
      }
    `,
  });
}

export function createEnergyArcMaterial(): THREE.ShaderMaterial {
  return new THREE.ShaderMaterial({
    transparent: true,
    depthWrite: false,
    blending: THREE.AdditiveBlending,
    side: THREE.DoubleSide,
    uniforms: {
      uTime: { value: 0 },
      uOpacity: { value: 1 },
      uSeed: { value: 0 },
    },
    vertexShader: /* glsl */ `
      uniform float uTime;
      uniform float uSeed;
      varying vec2 vUv;
      void main() {
        vUv = uv;
        vec3 p = position;
        p.x += sin(uv.y * 22.0 + uTime * 18.0 + uSeed) * 0.04;
        gl_Position = projectionMatrix * modelViewMatrix * vec4(p, 1.0);
      }
    `,
    fragmentShader: /* glsl */ `
      uniform float uTime;
      uniform float uOpacity;
      uniform float uSeed;
      varying vec2 vUv;
      void main() {
        float lat = abs(vUv.x - 0.5) * 2.0;
        float body = smoothstep(1.0, 0.15, lat);
        float flicker = 0.7 + 0.3 * sin(uTime * 24.0 + vUv.y * 16.0 + uSeed);
        vec3 col = vec3(0.35, 0.9, 1.0) * flicker + vec3(0.8, 0.98, 1.0) * (1.0 - lat);
        gl_FragColor = vec4(col, uOpacity * body * 0.9);
      }
    `,
  });
}

export function createGoldOrbitMaterial(): THREE.ShaderMaterial {
  return new THREE.ShaderMaterial({
    transparent: true,
    depthWrite: false,
    blending: THREE.AdditiveBlending,
    side: THREE.DoubleSide,
    uniforms: {
      uTime: { value: 0 },
      uOpacity: { value: 1 },
    },
    vertexShader: /* glsl */ `
      varying vec2 vUv;
      void main() {
        vUv = uv;
        gl_Position = projectionMatrix * modelViewMatrix * vec4(position, 1.0);
      }
    `,
    fragmentShader: /* glsl */ `
      uniform float uTime;
      uniform float uOpacity;
      varying vec2 vUv;
      void main() {
        float lat = abs(vUv.y - 0.5) * 2.0;
        float band = smoothstep(0.72, 0.04, lat);
        float ticks = 0.78 + 0.22 * sin(vUv.x * 40.0 + uTime * 2.2);
        vec3 col = vec3(1.0, 0.82, 0.32) * band * ticks * 1.25;
        col += vec3(1.0, 0.94, 0.58) * band * 0.28;
        gl_FragColor = vec4(col, uOpacity * band * 0.92);
      }
    `,
  });
}

export function createMagentaRingMaterial(): THREE.ShaderMaterial {
  return new THREE.ShaderMaterial({
    transparent: true,
    depthWrite: false,
    blending: THREE.AdditiveBlending,
    side: THREE.DoubleSide,
    uniforms: {
      uTime: { value: 0 },
      uOpacity: { value: 1 },
    },
    vertexShader: /* glsl */ `
      varying vec2 vUv;
      void main() {
        vUv = uv;
        gl_Position = projectionMatrix * modelViewMatrix * vec4(position, 1.0);
      }
    `,
    fragmentShader: /* glsl */ `
      uniform float uTime;
      uniform float uOpacity;
      varying vec2 vUv;
      void main() {
        vec2 p = vUv * 2.0 - 1.0;
        float r = length(p);
        float ang = atan(p.y, p.x);
        float jag = 0.02 * sin(ang * 14.0 + uTime * 6.0);
        float ring = exp(-pow((r - 0.82 - jag) * 16.0, 2.0));
        float glow = exp(-pow((r - 0.82) * 6.5, 2.0));
        float ticks = 0.7 + 0.3 * sin(ang * 24.0 - uTime * 4.0);
        vec3 col = vec3(0.98, 0.28, 0.92) * (ring * 1.7 + glow * 0.5) * ticks;
        col += vec3(1.0, 0.7, 0.95) * ring * 0.4;
        float alpha = uOpacity * clamp(ring * 0.95 + glow * 0.3, 0.0, 0.96);
        if (r > 1.0) alpha = 0.0;
        gl_FragColor = vec4(col, alpha);
      }
    `,
  });
}

/** Thick magenta halo used only by the Maw ground ring. Spine impacts keep the thin ring. */
export function createMawHaloMaterial(): THREE.ShaderMaterial {
  const mat = createMagentaRingMaterial();
  mat.fragmentShader = /* glsl */ `
    uniform float uTime;
    uniform float uOpacity;
    varying vec2 vUv;
    void main() {
      vec2 p = vUv * 2.0 - 1.0;
      float r = length(p);
      float ang = atan(p.y, p.x);
      float jag = 0.024 * sin(ang * 16.0 + uTime * 6.0) + 0.012 * sin(ang * 37.0 - uTime * 9.0);
      float ring = exp(-pow((r - 0.8 - jag) * 9.2, 2.0));
      float glow = exp(-pow((r - 0.8) * 4.6, 2.0));
      float ticks = 0.72 + 0.28 * sin(ang * 22.0 - uTime * 4.0);
      float shards = 0.0;
      for (int i = 0; i < 12; i++) {
        float a = float(i) * 0.5236 + 0.18;
        vec2 dir = vec2(cos(a), sin(a));
        float d = abs(dot(p, vec2(-dir.y, dir.x)));
        float along = dot(p, dir);
        shards += smoothstep(0.028, 0.0, d) * smoothstep(0.46, 0.6, along) * smoothstep(0.84, 0.68, along);
      }
      vec3 col = vec3(0.98, 0.28, 0.92) * (ring * 1.65 + glow * 0.42 + shards * 0.7) * ticks;
      col += vec3(1.0, 0.7, 0.95) * (ring * 0.38 + shards * 0.2);
      float alpha = uOpacity * clamp(ring * 0.94 + glow * 0.26 + shards * 0.42, 0.0, 0.96);
      if (r > 1.0) alpha = 0.0;
      gl_FragColor = vec4(col, alpha);
    }
  `;
  return mat;
}

export function createCyanCrackMaterial(): THREE.ShaderMaterial {
  return new THREE.ShaderMaterial({
    transparent: true,
    depthWrite: false,
    blending: THREE.AdditiveBlending,
    side: THREE.DoubleSide,
    uniforms: {
      uTime: { value: 0 },
      uOpacity: { value: 1 },
    },
    vertexShader: /* glsl */ `
      varying vec2 vUv;
      void main() {
        vUv = uv;
        gl_Position = projectionMatrix * modelViewMatrix * vec4(position, 1.0);
      }
    `,
    fragmentShader: /* glsl */ `
      uniform float uTime;
      uniform float uOpacity;
      varying vec2 vUv;
      void main() {
        vec2 p = vUv * 2.0 - 1.0;
        float r = length(p);
        float cracks = 0.0;
        vec2 f = fract(p * 4.6) - 0.5;
        float tile = 1.0 - smoothstep(0.42, 0.5, max(abs(f.x), abs(f.y)));
        for (int i = 0; i < 6; i++) {
          float a = float(i) * 1.047 + 0.27;
          vec2 dir = vec2(cos(a), sin(a));
          vec2 q = p + 0.07 * vec2(sin(p.y * 8.0 + float(i) * 1.6), cos(p.x * 7.0 - float(i)));
          float along = dot(q, dir);
          float jag = 0.018 + 0.012 * abs(sin(along * 14.0 + float(i) * 2.4));
          float len = 0.24 + fract(sin(float(i) * 11.9) * 43758.5) * 0.28;
          float bend = 0.13 * sin(along * 5.2 + float(i) * 1.5);
          float d2 = abs(dot(q, vec2(-dir.y, dir.x)) - bend);
          cracks += smoothstep(jag, 0.0, d2) * smoothstep(0.04, 0.12, along) * smoothstep(len, len * 0.48, along);
        }
        cracks += (1.0 - tile) * 0.18 * smoothstep(0.92, 0.2, r);
        float core = exp(-r * r * 62.0);
        float glow = exp(-r * r * 8.0) * 0.16;
        vec3 col = vec3(0.2, 0.82, 1.0) * (min(cracks, 1.4) * 1.55 + core * 1.25 + glow);
        col += vec3(0.7, 0.95, 1.0) * core * 0.5;
        float alpha = uOpacity * clamp(min(cracks, 1.25) * 0.95 + core * 0.58 + glow * 0.32, 0.0, 0.9);
        if (r > 1.0) alpha = 0.0;
        gl_FragColor = vec4(col, alpha);
      }
    `,
  });
}

export function createClawTrailMaterial(): THREE.ShaderMaterial {
  return new THREE.ShaderMaterial({
    transparent: true,
    depthWrite: false,
    blending: THREE.AdditiveBlending,
    side: THREE.DoubleSide,
    uniforms: {
      uTime: { value: 0 },
      uOpacity: { value: 1 },
    },
    vertexShader: VERT_WORLD,
    fragmentShader: /* glsl */ `
      uniform float uTime;
      uniform float uOpacity;
      varying vec3 vNormalW;
      varying vec3 vViewDir;
      varying vec2 vUv;
      void main() {
        float fres = pow(1.0 - abs(dot(normalize(vNormalW), normalize(vViewDir))), 1.2);
        float lead = smoothstep(0.62, 1.0, vUv.y);
        float taper = smoothstep(0.0, 0.06, vUv.y) * (0.12 + 0.88 * lead);
        float lat = abs(vUv.x - 0.5) * 2.0;
        float core = pow(1.0 - lat, 1.55);
        float edge = smoothstep(0.42, 0.98, lat);
        float flicker = 0.88 + 0.12 * sin(uTime * 18.0 + vUv.y * 14.0);
        vec3 col = mix(vec3(0.08, 0.62, 0.92), vec3(0.42, 0.96, 1.0), core) * flicker;
        col += vec3(0.22, 0.9, 1.0) * (fres * 0.35 + edge * 0.7 + lead * 0.55);
        float alpha = uOpacity * taper * (0.18 + core * 0.38 + edge * 0.52 + lead * 0.42);
        gl_FragColor = vec4(col, alpha);
      }
    `,
  });
}

export function createWrapArcMaterial(): THREE.ShaderMaterial {
  return new THREE.ShaderMaterial({
    transparent: true,
    depthWrite: false,
    blending: THREE.AdditiveBlending,
    side: THREE.DoubleSide,
    uniforms: {
      uTime: { value: 0 },
      uOpacity: { value: 1 },
      uSeed: { value: 0 },
    },
    vertexShader: /* glsl */ `
      uniform float uTime;
      uniform float uSeed;
      varying vec2 vUv;
      varying vec3 vNormalW;
      varying vec3 vViewDir;
      void main() {
        vUv = uv;
        vec3 p = position;
        float jag = sin(uv.x * 28.0 + uTime * 16.0 + uSeed) * 0.035;
        p += normal * jag;
        vec4 world = modelMatrix * vec4(p, 1.0);
        vNormalW = normalize(mat3(modelMatrix) * normal);
        vViewDir = normalize(cameraPosition - world.xyz);
        gl_Position = projectionMatrix * viewMatrix * world;
      }
    `,
    fragmentShader: /* glsl */ `
      uniform float uTime;
      uniform float uOpacity;
      uniform float uSeed;
      varying vec2 vUv;
      varying vec3 vNormalW;
      varying vec3 vViewDir;
      void main() {
        float lat = abs(vUv.y - 0.5) * 2.0;
        float body = smoothstep(0.62, 0.04, lat);
        float flicker = 0.74 + 0.26 * sin(uTime * 22.0 + vUv.x * 18.0 + uSeed);
        float fres = pow(1.0 - abs(dot(normalize(vNormalW), normalize(vViewDir))), 1.35);
        vec3 col = vec3(0.12, 0.62, 0.88) * flicker + vec3(0.28, 0.78, 0.95) * (1.0 - lat) * 0.45;
        col += vec3(0.2, 0.7, 0.92) * fres * 0.3;
        gl_FragColor = vec4(col, uOpacity * body * 0.65);
      }
    `,
  });
}

export function createScorchDecalMaterial(): THREE.ShaderMaterial {
  return new THREE.ShaderMaterial({
    transparent: true,
    depthWrite: false,
    blending: THREE.NormalBlending,
    side: THREE.DoubleSide,
    uniforms: {
      uTime: { value: 0 },
      uOpacity: { value: 1 },
    },
    vertexShader: /* glsl */ `
      varying vec2 vUv;
      void main() {
        vUv = uv;
        gl_Position = projectionMatrix * modelViewMatrix * vec4(position, 1.0);
      }
    `,
    fragmentShader: /* glsl */ `
      uniform float uOpacity;
      varying vec2 vUv;
      void main() {
        vec2 p = vUv * 2.0 - 1.0;
        float r = length(p);
        float cracks = 0.0;
        vec2 f = fract(p * 4.6) - 0.5;
        float tile = 1.0 - smoothstep(0.4, 0.5, max(abs(f.x), abs(f.y)));
        for (int i = 0; i < 6; i++) {
          float a = float(i) * 1.047 + 0.27;
          vec2 dir = vec2(cos(a), sin(a));
          vec2 q = p + 0.07 * vec2(sin(p.y * 8.0 + float(i) * 1.6), cos(p.x * 7.0 - float(i)));
          float along = dot(q, dir);
          float jag = 0.032 + 0.016 * abs(sin(along * 12.0 + float(i)));
          float len = 0.26 + fract(sin(float(i) * 11.9) * 43758.5) * 0.3;
          float bend = 0.13 * sin(along * 5.2 + float(i) * 1.5);
          float d2 = abs(dot(q, vec2(-dir.y, dir.x)) - bend);
          cracks += smoothstep(jag, 0.0, d2) * smoothstep(0.03, 0.1, along) * smoothstep(len, len * 0.42, along);
        }
        cracks += (1.0 - tile) * 0.22 * smoothstep(0.95, 0.18, r);
        float scorch = exp(-r * r * 2.0) * 0.82;
        float alpha = uOpacity * clamp(cracks * 0.98 + scorch, 0.0, 0.9);
        if (r > 1.0) alpha = 0.0;
        gl_FragColor = vec4(vec3(0.03, 0.045, 0.06), alpha);
      }
    `,
  });
}

export function createThrusterMaterial(): THREE.ShaderMaterial {
  return new THREE.ShaderMaterial({
    transparent: true,
    depthWrite: false,
    blending: THREE.AdditiveBlending,
    uniforms: {
      uTime: { value: 0 },
      uOpacity: { value: 1 },
    },
    vertexShader: VERT_WORLD,
    fragmentShader: /* glsl */ `
      uniform float uTime;
      uniform float uOpacity;
      varying vec3 vNormalW;
      varying vec3 vViewDir;
      varying vec2 vUv;
      void main() {
        float fres = pow(1.0 - abs(dot(normalize(vNormalW), normalize(vViewDir))), 1.25);
        float plume = smoothstep(0.0, 0.12, vUv.y) * smoothstep(1.0, 0.28, vUv.y);
        float flicker = 0.82 + 0.18 * sin(uTime * 28.0 + vUv.y * 12.0);
        vec3 col = mix(vec3(0.18, 0.48, 1.0), vec3(0.62, 0.9, 1.0), fres) * flicker;
        col += vec3(0.35, 0.7, 1.0) * plume * 0.35;
        float alpha = uOpacity * plume * (0.62 + fres * 0.38);
        gl_FragColor = vec4(col, alpha);
      }
    `,
  });
}
