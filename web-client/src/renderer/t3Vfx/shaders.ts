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

export function createHexDomeMaterial(fill: THREE.Color, edge: THREE.Color): THREE.ShaderMaterial {
  return new THREE.ShaderMaterial({
    transparent: true,
    depthWrite: false,
    side: THREE.DoubleSide,
    blending: THREE.AdditiveBlending,
    uniforms: {
      uTime: { value: 0 },
      uOpacity: { value: 1 },
      uFill: { value: fill },
      uEdge: { value: edge },
      uScale: { value: 2.55 },
    },
    vertexShader: VERT_WORLD,
    fragmentShader: /* glsl */ `
      uniform float uTime;
      uniform float uOpacity;
      uniform vec3 uFill;
      uniform vec3 uEdge;
      uniform float uScale;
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
        float d = hexDist(gv);
        return vec3(gv, d);
      }

      void main() {
        vec3 n = normalize(vNormalW);
        float fres = pow(1.0 - abs(dot(n, normalize(vViewDir))), 2.05);
        vec2 uv = vUv * vec2(10.5, 7.4);
        vec3 hg = hexGrid(uv);
        float edge = smoothstep(0.40, 0.485, hg.z);
        float inner = 1.0 - smoothstep(0.0, 0.40, hg.z);
        float pulse = 0.92 + 0.08 * sin(uTime * 3.4 + vWorldPos.y * 2.0);
        float scan = 0.5 + 0.5 * sin(vWorldPos.y * 9.0 - uTime * 4.2);
        vec3 col = uFill * (0.03 + fres * 0.22 + inner * 0.015) * pulse;
        col += uEdge * edge * (1.15 + scan * 0.12);
        col += vec3(0.28, 0.82, 1.0) * fres * 0.42;
        float alpha = uOpacity * (0.015 + fres * 0.38 + edge * 0.62);
        if (vWorldPos.y < 0.02) alpha *= 0.15;
        gl_FragColor = vec4(col, alpha);
      }
    `,
  });
}

export function createFaradayDomeMaterial(): THREE.ShaderMaterial {
  return new THREE.ShaderMaterial({
    transparent: true,
    depthWrite: false,
    side: THREE.DoubleSide,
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
      void main() {
        vec3 n = normalize(vNormalW);
        float ndv = abs(dot(n, normalize(vViewDir)));
        float fres = pow(1.0 - ndv, 2.6);
        float pulse = 0.95 + 0.05 * sin(uTime * 4.0);
        vec3 rim = vec3(1.0, 0.416, 0.165);
        float hex = 0.55 + 0.45 * sin(vWorldPos.x * 14.0) * sin(vWorldPos.y * 12.0);
        vec3 col = rim * (fres * 2.4 + hex * 0.28) * pulse;
        float alpha = uOpacity * (0.04 + fres * 0.72 + hex * 0.12);
        if (vWorldPos.y < 0.02) alpha *= 0.12;
        gl_FragColor = vec4(col, alpha);
      }
    `,
  });
}

export function createBeamMaterial(core: boolean): THREE.ShaderMaterial {
  return new THREE.ShaderMaterial({
    transparent: true,
    depthWrite: false,
    blending: THREE.AdditiveBlending,
    side: THREE.DoubleSide,
    uniforms: {
      uTime: { value: 0 },
      uOpacity: { value: 1 },
      uCore: { value: core ? 1 : 0 },
      uColor: { value: new THREE.Color(core ? 0xe8ffff : 0x4af0ff) },
    },
    vertexShader: /* glsl */ `
      varying vec2 vUv;
      varying vec3 vNormalW;
      varying vec3 vViewDir;
      void main() {
        vUv = uv;
        vec4 world = modelMatrix * vec4(position, 1.0);
        vNormalW = normalize(mat3(modelMatrix) * normal);
        vViewDir = normalize(cameraPosition - world.xyz);
        gl_Position = projectionMatrix * viewMatrix * world;
      }
    `,
    fragmentShader: /* glsl */ `
      uniform float uTime;
      uniform float uOpacity;
      uniform float uCore;
      uniform vec3 uColor;
      varying vec2 vUv;
      varying vec3 vNormalW;
      varying vec3 vViewDir;
      void main() {
        float lat = abs(vUv.x - 0.5) * 2.0;
        float core = pow(1.0 - lat, uCore > 0.5 ? 1.4 : 2.6);
        float flicker = 0.88 + 0.12 * sin(uTime * 38.0 + vUv.y * 22.0);
        float jag = 0.08 * sin(vUv.y * 46.0 + uTime * 27.0) * (1.0 - uCore);
        float body = smoothstep(1.0, 0.12 + jag, lat);
        vec3 col = mix(uColor, vec3(0.72, 0.96, 1.0), core * 0.42) * flicker;
        float fres = pow(1.0 - abs(dot(normalize(vNormalW), normalize(vViewDir))), 1.4);
        col += uColor * fres * 0.35;
        float alpha = uOpacity * body * (uCore > 0.5 ? 0.98 : 0.62);
        gl_FragColor = vec4(col, alpha);
      }
    `,
  });
}

export function createStarburstMaterial(): THREE.ShaderMaterial {
  return new THREE.ShaderMaterial({
    transparent: true,
    depthWrite: false,
    blending: THREE.AdditiveBlending,
    side: THREE.DoubleSide,
    uniforms: {
      uTime: { value: 0 },
      uOpacity: { value: 1 },
      uColor: { value: new THREE.Color(0x7af6ff) },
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
      varying vec2 vUv;
      void main() {
        vec2 p = vUv * 2.0 - 1.0;
        float r = length(p);
        float ang = atan(p.y, p.x);
        float nAng = sin(ang * 7.0 + uTime * 1.4) * 0.04 + sin(ang * 19.0 - 0.7) * 0.02;
        float a = ang + nAng;
        float rays = 0.0;
        float fringeR = 0.0;
        float fringeB = 0.0;
        for (int i = 0; i < 32; i++) {
          float id = float(i);
          float ha = fract(sin(id * 12.9898) * 43758.5453);
          float hb = fract(sin(id * 78.233) * 23421.631);
          float rayAng = (id / 32.0) * 6.2831853 + ha * 0.09;
          float dAng = abs(atan(sin(a - rayAng), cos(a - rayAng)));
          float len = 0.42 + hb * 0.55;
          float width = mix(0.036, 0.01, hb);
          float ray = smoothstep(width, 0.0, dAng) * smoothstep(len, len * 0.06, r) * smoothstep(0.01, 0.06, r);
          rays += ray;
          fringeR += smoothstep(width * 2.2, 0.0, abs(dAng - 0.016)) * ray;
          fringeB += smoothstep(width * 2.2, 0.0, abs(dAng + 0.016)) * ray;
        }
        float core = exp(-r * r * 48.0);
        float cracks = 0.0;
        for (int i = 0; i < 13; i++) {
          float ca = float(i) * 0.483 + 0.17;
          vec2 dir = vec2(cos(ca), sin(ca));
          vec2 q = p + 0.025 * vec2(sin(p.y * 16.0 + float(i)), cos(p.x * 13.0 - float(i)));
          float d = abs(dot(q, vec2(-dir.y, dir.x)));
          float along = dot(q, dir);
          float clen = 0.42 + fract(sin(float(i) * 19.1) * 43758.5) * 0.5;
          cracks += smoothstep(0.012, 0.0, d) * smoothstep(0.03, 0.12, along) * smoothstep(clen, clen * 0.35, along);
        }
        vec3 prism = vec3(0.55 + fringeR * 0.7, 0.92, 1.0) + vec3(0.15, 0.35, 0.85) * fringeB;
        vec3 col = uColor * (core * 0.5 + rays * 1.25 + cracks * 0.78) + prism * (fringeR + fringeB) * 0.55;
        float alpha = uOpacity * clamp(core * 0.38 + rays * 0.98 + cracks * 0.68 + (fringeR + fringeB) * 0.3, 0.0, 0.96);
        if (r > 1.0) alpha = 0.0;
        gl_FragColor = vec4(col, alpha);
      }
    `,
  });
}

export function createRingBandMaterial(color: THREE.Color, gold: boolean): THREE.ShaderMaterial {
  return new THREE.ShaderMaterial({
    transparent: true,
    depthWrite: false,
    blending: THREE.AdditiveBlending,
    side: THREE.DoubleSide,
    uniforms: {
      uTime: { value: 0 },
      uOpacity: { value: 1 },
      uColor: { value: color },
      uGold: { value: gold ? 1 : 0 },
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
      uniform float uGold;
      varying vec2 vUv;
      void main() {
        vec2 p = vUv * 2.0 - 1.0;
        float r = length(p);
        float band = smoothstep(0.045, 0.0, abs(r - 0.82));
        float glow = exp(-pow((r - 0.82) * 16.0, 2.0));
        float ticks = 0.82 + 0.18 * sin(atan(p.y, p.x) * 18.0 + uTime * 1.4);
        vec3 gold = vec3(1.0, 0.84, 0.36);
        vec3 col = mix(uColor, gold, uGold) * (band * 1.7 + glow * 0.45) * ticks;
        float alpha = uOpacity * (band * 0.98 + glow * 0.28);
        if (r > 1.0) alpha = 0.0;
        gl_FragColor = vec4(col, alpha);
      }
    `,
  });
}

export function createTendrilMaterial(magenta: boolean, veins = false): THREE.ShaderMaterial {
  return new THREE.ShaderMaterial({
    transparent: true,
    depthWrite: false,
    blending: THREE.AdditiveBlending,
    side: THREE.DoubleSide,
    uniforms: {
      uTime: { value: 0 },
      uOpacity: { value: 1 },
      uMagenta: { value: magenta ? 1 : 0 },
      uVeins: { value: veins ? 1 : 0 },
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
      uniform float uMagenta;
      uniform float uVeins;
      varying vec2 vUv;
      void main() {
        vec2 p = vUv * 2.0 - 1.0;
        float r = length(p);
        float ang = atan(p.y, p.x);
        float veins = 0.0;
        for (int i = 0; i < 11; i++) {
          float a = float(i) * 0.571 + 0.17;
          float wobble = 0.18 * sin(float(i) * 2.3 + uTime * 1.6);
          vec2 dir = vec2(cos(a + wobble), sin(a + wobble));
          float d = abs(dot(p, vec2(-dir.y, dir.x)));
          float along = dot(p, dir);
          float width = mix(0.085, 0.018, clamp(along, 0.0, 1.0));
          veins += smoothstep(width, 0.0, d) * smoothstep(0.03, 0.14, along) * smoothstep(0.99, 0.38, along);
          float branchA = a + 0.42;
          vec2 bdir = vec2(cos(branchA), sin(branchA));
          vec2 origin = dir * 0.38;
          vec2 q = p - origin;
          float bd = abs(dot(q, vec2(-bdir.y, bdir.x)));
          float balong = dot(q, bdir);
          veins += 0.7 * smoothstep(0.028, 0.0, bd) * smoothstep(0.0, 0.08, balong) * smoothstep(0.34, 0.12, balong);
        }
        float pool = exp(-r * r * 3.8);
        float core = exp(-r * r * 28.0);
        vec3 mag = vec3(0.92, 0.16, 0.72);
        vec3 cyan = vec3(0.22, 0.86, 0.84);
        vec3 hot = mix(vec3(0.28, 0.82, 0.8), vec3(0.95, 0.22, 0.74), uMagenta);
        vec3 col = hot * core * 0.22 + mag * pool * 0.42;
        float alpha = uOpacity * clamp(core * 0.28 + pool * 0.55, 0.0, 0.72);
        if (uVeins > 0.5) {
          vec3 veinCol = mix(cyan, mag, 0.5 + 0.5 * sin(ang * 2.0));
          col = hot * core * 0.18 + veinCol * min(veins, 1.35) * 0.95 + mix(cyan, mag, 0.45) * pool * 0.16;
          alpha = uOpacity * clamp(core * 0.16 + pool * 0.2 + min(veins, 1.25) * 0.62, 0.0, 0.86);
        }
        col = min(col, mix(vec3(0.32, 0.82, 0.8), vec3(0.88, 0.22, 0.7), uMagenta));
        if (r > 1.0) alpha = 0.0;
        gl_FragColor = vec4(col, alpha);
      }
    `,
  });
}

export function createChoirRingMaterial(inner: boolean): THREE.ShaderMaterial {
  return new THREE.ShaderMaterial({
    transparent: true,
    depthWrite: false,
    blending: THREE.AdditiveBlending,
    side: THREE.DoubleSide,
    uniforms: {
      uTime: { value: 0 },
      uOpacity: { value: 1 },
      uInner: { value: inner ? 1 : 0 },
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
      uniform float uInner;
      varying vec2 vUv;
      void main() {
        vec2 p = vUv * 2.0 - 1.0;
        float r = length(p);
        float ang = atan(p.y, p.x);
        float wave = 0.5 + 0.5 * sin(ang * 9.0 - uTime * 3.4);
        float wobble = 0.018 * sin(ang * 7.0 + uTime * 2.2);
        float gap = 0.28 + 0.72 * smoothstep(0.05, 0.55, abs(sin(ang * 2.0 + uInner * 0.8)));
        float band = smoothstep(0.058, 0.008, abs(r - 0.86 - wobble)) * gap;
        float glow = exp(-pow((r - 0.86) * 12.0, 2.0)) * gap;
        float tendril = 0.0;
        for (int i = 0; i < 8; i++) {
          float a = float(i) * 0.785 + 0.15 * sin(uTime * 1.6 + float(i));
          vec2 dir = vec2(cos(a), sin(a));
          float d = abs(dot(p, vec2(-dir.y, dir.x)));
          float along = dot(p, dir);
          tendril += smoothstep(0.02, 0.0, d) * smoothstep(0.78, 0.86, along) * smoothstep(1.0, 0.9, along);
        }
        vec3 cyan = vec3(0.35, 0.95, 1.0);
        vec3 mag = vec3(0.95, 0.32, 0.95);
        vec3 col = mix(mag, cyan, uInner) * (band * 1.55 + glow * 0.35 + tendril * 0.7) * (0.7 + wave * 0.4);
        float alpha = uOpacity * clamp(band * 0.96 + glow * 0.22 + tendril * 0.4, 0.0, 0.96);
        if (r > 1.0) alpha = 0.0;
        gl_FragColor = vec4(col, alpha);
      }
    `,
  });
}

export function createCrackDecalMaterial(): THREE.ShaderMaterial {
  return new THREE.ShaderMaterial({
    transparent: true,
    depthWrite: false,
    side: THREE.DoubleSide,
    uniforms: {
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
        float ang = atan(p.y, p.x);
        float n = sin(p.x * 17.0 + p.y * 9.0) * 0.5 + sin(p.x * 7.0 - p.y * 13.0) * 0.5;
        float n2 = sin(p.x * 23.0 - p.y * 19.0 + 1.7) * 0.5 + sin(p.y * 11.0 + p.x * 5.0) * 0.5;
        vec2 q = p + 0.07 * vec2(n, n2);
        float cracks = 0.0;
        for (int i = 0; i < 8; i++) {
          float a = float(i) * 0.79 + 0.31 + n * 0.18;
          vec2 dir = vec2(cos(a), sin(a));
          vec2 origin = dir * (0.08 + 0.05 * float(i % 3));
          vec2 w = q - origin;
          float d = abs(dot(w, vec2(-dir.y, dir.x)) + 0.03 * sin(dot(w, dir) * 18.0 + float(i)));
          float along = dot(w, dir);
          float jag = 0.012 + 0.01 * abs(sin(along * 27.0 + float(i) * 2.1));
          cracks += smoothstep(jag, 0.0, d) * smoothstep(-0.02, 0.08, along) * smoothstep(0.78, 0.22, along);
          float ba = a + 0.55;
          vec2 bdir = vec2(cos(ba), sin(ba));
          vec2 bq = q - dir * 0.28;
          float bd = abs(dot(bq, vec2(-bdir.y, bdir.x)));
          float balong = dot(bq, bdir);
          cracks += 0.7 * smoothstep(0.014, 0.0, bd) * smoothstep(0.0, 0.06, balong) * smoothstep(0.28, 0.08, balong);
        }
        float irregular = 0.22 + 0.18 * n + 0.12 * n2;
        float crater = smoothstep(0.42 + irregular * 0.2, 0.04, r);
        float scorch = exp(-dot(q, q) * (2.1 + n * 0.6));
        float ember = cracks * smoothstep(0.12, 0.9, uOpacity);
        vec3 col = mix(vec3(0.035, 0.028, 0.022), vec3(0.09, 0.055, 0.035), scorch);
        col += vec3(0.85, 0.28, 0.05) * ember * 0.55;
        float alpha = uOpacity * clamp(scorch * 0.92 + crater * 0.75 + cracks * 0.55, 0.0, 0.94);
        if (r > 1.0) alpha = 0.0;
        gl_FragColor = vec4(col, alpha);
      }
    `,
  });
}

export function createBladeMaterial(): THREE.ShaderMaterial {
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
      varying vec3 vNormalW;
      varying vec3 vViewDir;
      void main() {
        vUv = uv;
        vec4 world = modelMatrix * vec4(position, 1.0);
        vNormalW = normalize(mat3(modelMatrix) * normal);
        vViewDir = normalize(cameraPosition - world.xyz);
        gl_Position = projectionMatrix * viewMatrix * world;
      }
    `,
    fragmentShader: /* glsl */ `
      uniform float uTime;
      uniform float uOpacity;
      varying vec2 vUv;
      varying vec3 vNormalW;
      varying vec3 vViewDir;
      void main() {
        float lat = abs(vUv.x - 0.5) * 2.0;
        float taper = smoothstep(0.0, 0.12, vUv.y) * smoothstep(1.0, 0.78, vUv.y);
        float core = pow(1.0 - lat, 1.6) * taper;
        float edge = smoothstep(0.95, 0.35, lat) * taper;
        float flicker = 0.9 + 0.1 * sin(uTime * 30.0 + vUv.y * 18.0);
        vec3 col = mix(vec3(0.22, 0.88, 1.0), vec3(0.75, 0.98, 1.0), core) * flicker;
        float fres = pow(1.0 - abs(dot(normalize(vNormalW), normalize(vViewDir))), 1.8);
        col += vec3(0.65, 0.98, 1.0) * (fres * 0.85 + edge * 0.55);
        float alpha = uOpacity * clamp(edge * 0.7 + fres * 0.45, 0.0, 1.0);
        gl_FragColor = vec4(col, alpha);
      }
    `,
  });
}

export function createPlasmaGlobMaterial(): THREE.ShaderMaterial {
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
      varying vec3 vWorldPos;
      varying vec3 vNormalW;
      varying vec3 vViewDir;
      void main() {
        vec3 n = normalize(vNormalW);
        float fres = pow(1.0 - abs(dot(n, normalize(vViewDir))), 1.6);
        float pulse = 0.85 + 0.15 * sin(uTime * 14.0 + vWorldPos.x * 6.0);
        vec3 core = vec3(1.0, 0.72, 0.95);
        vec3 rim = vec3(0.95, 0.22, 0.82);
        vec3 col = mix(rim, core, 0.55 + fres * 0.45) * pulse;
        float alpha = uOpacity * (0.55 + fres * 0.4);
        gl_FragColor = vec4(col, alpha);
      }
    `,
  });
}

export function createTendrilTubeMaterial(magenta: boolean): THREE.ShaderMaterial {
  return new THREE.ShaderMaterial({
    transparent: true,
    depthWrite: false,
    blending: THREE.AdditiveBlending,
    uniforms: {
      uTime: { value: 0 },
      uOpacity: { value: 1 },
      uMagenta: { value: magenta ? 1 : 0 },
      uGrow: { value: 1 },
    },
    vertexShader: /* glsl */ `
      uniform float uTime;
      uniform float uGrow;
      attribute vec3 aCenter;
      varying vec2 vUv;
      varying vec3 vNormalW;
      varying vec3 vViewDir;
      void main() {
        vUv = uv;
        float vis = smoothstep(uGrow + 0.03, uGrow - 0.08, uv.y);
        float taper = mix(1.0, 0.18, uv.y);
        vec3 local = (position - aCenter) * vis * taper;
        float writhe = sin(uv.y * 16.0 + uTime * 5.6 + uv.x * 6.2831) * 0.07
          + sin(uv.y * 7.0 - uTime * 3.1) * 0.04;
        vec3 displaced = aCenter + local + normal * writhe * vis;
        vec4 world = modelMatrix * vec4(displaced, 1.0);
        vNormalW = normalize(mat3(modelMatrix) * normal);
        vViewDir = normalize(cameraPosition - world.xyz);
        gl_Position = projectionMatrix * viewMatrix * world;
      }
    `,
    fragmentShader: /* glsl */ `
      uniform float uTime;
      uniform float uOpacity;
      uniform float uMagenta;
      uniform float uGrow;
      varying vec2 vUv;
      varying vec3 vNormalW;
      varying vec3 vViewDir;
      void main() {
        if (vUv.y > uGrow) discard;
        float along = vUv.y;
        float taper = smoothstep(0.0, 0.06, along) * smoothstep(1.0, 0.78, along);
        float ndv = abs(dot(normalize(vNormalW), normalize(vViewDir)));
        float fres = pow(1.0 - ndv, 1.8);
        float sss = pow(ndv, 0.55) * 0.35;
        float pulse = 0.82 + 0.18 * sin(uTime * 6.0 + along * 10.0);
        vec3 mag = vec3(0.94, 0.18, 0.74);
        vec3 cyan = vec3(0.22, 0.88, 0.86);
        vec3 base = mix(cyan, mag, uMagenta);
        vec3 col = base * (0.48 + fres * 0.85 + sss) * pulse;
        col = min(col, mix(vec3(0.4, 0.92, 0.9), vec3(0.98, 0.34, 0.82), uMagenta));
        float alpha = uOpacity * taper * (0.5 + fres * 0.48);
        gl_FragColor = vec4(col, alpha);
      }
    `,
  });
}

const VOLUME_NOISE = /* glsl */ `
  float hash13(vec3 p) {
    p = fract(p * 0.3183099 + vec3(0.1, 0.2, 0.3));
    p *= 17.0;
    return fract(p.x * p.y * p.z * (p.x + p.y + p.z));
  }
  float noise3(vec3 x) {
    vec3 i = floor(x);
    vec3 f = fract(x);
    f = f * f * (3.0 - 2.0 * f);
    return mix(
      mix(mix(hash13(i), hash13(i + vec3(1,0,0)), f.x), mix(hash13(i + vec3(0,1,0)), hash13(i + vec3(1,1,0)), f.x), f.y),
      mix(mix(hash13(i + vec3(0,0,1)), hash13(i + vec3(1,0,1)), f.x), mix(hash13(i + vec3(0,1,1)), hash13(i + vec3(1,1,1)), f.x), f.y),
      f.z
    );
  }
  float fbm3(vec3 p) {
    float v = 0.0;
    float a = 0.5;
    for (int i = 0; i < 3; i++) {
      v += a * noise3(p);
      p = p * 2.07 + vec3(1.7, 9.2, 3.1);
      a *= 0.5;
    }
    return v;
  }
  vec3 warp3(vec3 p) {
    return vec3(fbm3(p), fbm3(p + 17.2), fbm3(p + 9.1)) - 0.5;
  }
`;

export function createFireVolumeMaterial(): THREE.ShaderMaterial {
  return new THREE.ShaderMaterial({
    transparent: true,
    depthWrite: false,
    side: THREE.BackSide,
    blending: THREE.NormalBlending,
    uniforms: {
      uTime: { value: 0 },
      uOpacity: { value: 1 },
      uAge: { value: 0 },
      uCenter: { value: new THREE.Vector3() },
      uRadius: { value: 1.6 },
    },
    vertexShader: VERT_WORLD,
    fragmentShader: /* glsl */ `
      uniform float uTime;
      uniform float uOpacity;
      uniform float uAge;
      uniform vec3 uCenter;
      uniform float uRadius;
      varying vec3 vWorldPos;
      ${VOLUME_NOISE}
      vec3 fireRamp(float t) {
        vec3 smoke = vec3(0.22, 0.2, 0.18);
        vec3 dark = vec3(0.42, 0.07, 0.02);
        vec3 orange = vec3(1.0, 0.36, 0.05);
        vec3 yellow = vec3(1.0, 0.82, 0.28);
        vec3 white = vec3(1.0, 0.96, 0.86);
        if (t < 0.18) return mix(smoke, dark, t / 0.18);
        if (t < 0.42) return mix(dark, orange, (t - 0.18) / 0.24);
        if (t < 0.72) return mix(orange, yellow, (t - 0.42) / 0.3);
        return mix(yellow, white, (t - 0.72) / 0.28);
      }
      void main() {
        vec3 ro = cameraPosition;
        vec3 rd = normalize(vWorldPos - cameraPosition);
        vec3 oc = ro - uCenter;
        float b = dot(oc, rd);
        float disc = b * b - dot(oc, oc) + uRadius * uRadius;
        if (disc < 0.0) discard;
        float s = sqrt(disc);
        float t0 = max(-b - s, 0.0);
        float t1 = -b + s;
        if (t1 <= t0) discard;
        float steps = 16.0;
        float dt = (t1 - t0) / steps;
        vec3 col = vec3(0.0);
        float alpha = 0.0;
        float grow = mix(0.62, 1.05, smoothstep(0.0, 0.28, uAge));
        for (int i = 0; i < 16; i++) {
          float t = t0 + (float(i) + 0.5) * dt;
          vec3 p = ro + rd * t;
          vec3 q = (p - uCenter) / (uRadius * grow);
          q += warp3(q * 2.1 + vec3(0.0, -uTime * 0.7, uTime * 0.25)) * 0.55;
          float n = fbm3(q * 2.8 + vec3(uTime * 0.4, -uTime * 0.9, uTime * 0.18));
          float radial = (1.0 - length(q)) * (0.62 + 0.55 * n);
          float dens = smoothstep(0.22, 0.68, n) * pow(max(radial, 0.0), 1.2);
          dens *= 1.0 - uAge * 0.3;
          float temp = clamp(dens * (1.45 - length(q) * 0.55) * (1.2 - uAge * 0.45), 0.0, 1.0);
          vec3 c = fireRamp(temp);
          float a = dens * 0.5;
          col += (1.0 - alpha) * c * a * 3.4;
          alpha += (1.0 - alpha) * a;
          if (alpha > 0.95) break;
        }
        alpha *= uOpacity;
        if (alpha < 0.02) discard;
        gl_FragColor = vec4(col, alpha);
      }
    `,
  });
}

export function createSmokeVolumeMaterial(): THREE.ShaderMaterial {
  return new THREE.ShaderMaterial({
    transparent: true,
    depthWrite: false,
    side: THREE.BackSide,
    blending: THREE.NormalBlending,
    uniforms: {
      uTime: { value: 0 },
      uOpacity: { value: 1 },
      uAge: { value: 0 },
      uCenter: { value: new THREE.Vector3() },
      uRadius: { value: 1.4 },
      uHeight: { value: 2.6 },
    },
    vertexShader: VERT_WORLD,
    fragmentShader: /* glsl */ `
      uniform float uTime;
      uniform float uOpacity;
      uniform float uAge;
      uniform vec3 uCenter;
      uniform float uRadius;
      uniform float uHeight;
      varying vec3 vWorldPos;
      ${VOLUME_NOISE}
      void main() {
        vec3 ro = cameraPosition;
        vec3 rd = normalize(vWorldPos - cameraPosition);
        vec3 scale = vec3(uRadius * (0.7 + uAge * 0.7), uHeight * (0.55 + uAge * 0.7), uRadius * (0.7 + uAge * 0.7));
        vec3 oc = (ro - uCenter) / scale;
        vec3 rdn = rd / scale;
        float b = dot(oc, rdn);
        float disc = b * b - dot(oc, oc) + 1.0;
        if (disc < 0.0) discard;
        float s = sqrt(disc);
        float aLen = length(rdn);
        float t0 = max((-b - s) / aLen, 0.0);
        float t1 = (-b + s) / aLen;
        if (t1 <= t0) discard;
        float steps = 14.0;
        float dt = (t1 - t0) / steps;
        vec3 col = vec3(0.0);
        float alpha = 0.0;
        for (int i = 0; i < 14; i++) {
          float t = t0 + (float(i) + 0.5) * dt;
          vec3 p = ro + rd * t;
          vec3 q = (p - uCenter) / scale;
          q += warp3(q * 1.4 + vec3(uTime * 0.1, -uTime * 0.4, 0.0)) * 0.32;
          float n = fbm3(q * 2.2 + vec3(0.0, -uTime * 0.5, uTime * 0.08));
          float radial = 1.0 - length(vec3(q.x, q.y * 0.72, q.z));
          float dens = smoothstep(0.22, 0.7, n) * pow(max(radial, 0.0), 1.15);
          float light = 0.32 + 0.46 * clamp(q.y * 0.5 + 0.5, 0.0, 1.0);
          vec3 c = vec3(0.4, 0.38, 0.35) * light;
          float a = dens * 0.44;
          col += (1.0 - alpha) * c * a * 2.1;
          alpha += (1.0 - alpha) * a;
          if (alpha > 0.94) break;
        }
        alpha *= uOpacity * (1.0 - uAge * 0.25);
        if (alpha < 0.02) discard;
        gl_FragColor = vec4(col, alpha);
      }
    `,
  });
}
