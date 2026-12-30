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
        vec2 uv = vWorldPos.xz * uScale + vec2(vWorldPos.y * 0.55, -vWorldPos.y * 0.32);
        vec3 hg = hexGrid(uv);
        float edge = smoothstep(0.40, 0.485, hg.z);
        float inner = 1.0 - smoothstep(0.0, 0.40, hg.z);
        float pulse = 0.92 + 0.08 * sin(uTime * 3.4 + vWorldPos.y * 2.0);
        float scan = 0.5 + 0.5 * sin(vWorldPos.y * 9.0 - uTime * 4.2);
        vec3 col = uFill * (0.06 + fres * 0.38 + inner * 0.03) * pulse;
        col += uEdge * edge * (1.25 + scan * 0.16);
        col += vec3(0.42, 0.88, 1.0) * fres * 0.16;
        float alpha = uOpacity * (0.035 + fres * 0.28 + edge * 0.78);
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
        float fres = pow(1.0 - ndv, 3.4);
        float pulse = 0.92 + 0.08 * sin(uTime * 4.0);
        vec3 rim = vec3(1.0, 0.58, 0.16);
        vec3 tint = vec3(1.0, 0.72, 0.32);
        vec3 col = rim * fres * 1.55 * pulse + tint * 0.08;
        float alpha = uOpacity * (0.025 + fres * 0.92);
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
        float rays = pow(abs(sin(ang * 8.0 + 0.2)), 10.0) * smoothstep(1.0, 0.08, r);
        float spokes = pow(abs(sin(ang * 16.0)), 18.0) * smoothstep(0.95, 0.05, r);
        float core = exp(-r * r * 18.0);
        float cracks = 0.0;
        for (int i = 0; i < 7; i++) {
          float a = float(i) * 0.897 + 0.3;
          vec2 dir = vec2(cos(a), sin(a));
          float d = abs(dot(p, vec2(-dir.y, dir.x)));
          float along = dot(p, dir);
          cracks += smoothstep(0.035, 0.0, d) * smoothstep(0.02, 0.18, along) * smoothstep(0.92, 0.28, along);
        }
        float ring = smoothstep(0.08, 0.0, abs(r - 0.22 - uTime * 0.15));
        vec3 col = uColor * (core * 1.05 + rays * 0.85 + spokes * 0.4 + cracks * 0.7 + ring * 0.25);
        float alpha = uOpacity * clamp(core * 0.85 + rays * 0.7 + spokes * 0.35 + cracks * 0.6 + ring * 0.2, 0.0, 1.0);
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
        float band = smoothstep(0.07, 0.0, abs(r - 0.8));
        float glow = exp(-pow((r - 0.8) * 10.0, 2.0));
        float ticks = 0.82 + 0.18 * sin(atan(p.y, p.x) * 18.0 + uTime * 1.4);
        vec3 gold = vec3(1.0, 0.82, 0.38);
        vec3 col = mix(uColor, gold, uGold) * (band * 1.4 + glow * 0.7) * ticks;
        float alpha = uOpacity * (band * 0.95 + glow * 0.45);
        if (r > 1.0) alpha = 0.0;
        gl_FragColor = vec4(col, alpha);
      }
    `,
  });
}

export function createTendrilMaterial(magenta: boolean): THREE.ShaderMaterial {
  return new THREE.ShaderMaterial({
    transparent: true,
    depthWrite: false,
    blending: THREE.AdditiveBlending,
    side: THREE.DoubleSide,
    uniforms: {
      uTime: { value: 0 },
      uOpacity: { value: 1 },
      uMagenta: { value: magenta ? 1 : 0 },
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
        float pool = exp(-r * r * 3.4);
        float core = exp(-r * r * 16.0);
        vec3 mag = vec3(1.0, 0.28, 0.82);
        vec3 cyan = vec3(0.28, 0.95, 0.92);
        vec3 veinCol = mix(cyan, mag, uMagenta);
        vec3 col = mag * core * 0.95 + mag * pool * 0.62 + veinCol * veins * 1.75;
        float alpha = uOpacity * clamp(core * 0.85 + pool * 0.48 + veins * 0.95, 0.0, 1.0);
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
        float band = smoothstep(0.038, 0.0, abs(r - 0.84));
        float glow = exp(-pow((r - 0.84) * 13.0, 2.0));
        vec3 cyan = vec3(0.35, 0.95, 1.0);
        vec3 mag = vec3(0.95, 0.32, 0.95);
        vec3 col = mix(mag, cyan, uInner) * (band * 1.35 + glow * 0.65) * (0.7 + wave * 0.4);
        float alpha = uOpacity * (band * 0.92 + glow * 0.4);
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
        float cracks = 0.0;
        for (int i = 0; i < 14; i++) {
          float a = float(i) * 0.449 + 0.07;
          vec2 dir = vec2(cos(a), sin(a));
          float d = abs(dot(p, vec2(-dir.y, dir.x)));
          float along = abs(dot(p, dir));
          float jag = 0.012 * sin(along * 28.0 + float(i));
          cracks += smoothstep(0.012 + jag, 0.0, d) * smoothstep(0.08, 0.18, along) * smoothstep(0.72, 0.22, along);
          float ba = a + 0.38;
          vec2 bdir = vec2(cos(ba), sin(ba));
          vec2 q = p - dir * 0.34;
          float bd = abs(dot(q, vec2(-bdir.y, bdir.x)));
          float balong = dot(q, bdir);
          cracks += 0.7 * smoothstep(0.014, 0.0, bd) * smoothstep(0.0, 0.05, balong) * smoothstep(0.28, 0.08, balong);
        }
        float crater = smoothstep(0.28, 0.04, r);
        float scorch = exp(-r * r * 4.5);
        vec3 col = mix(vec3(0.07, 0.05, 0.04), vec3(0.18, 0.10, 0.06), scorch);
        col += vec3(0.28, 0.14, 0.06) * cracks;
        float alpha = uOpacity * clamp(scorch * 0.7 + crater * 0.4 + cracks * 0.9, 0.0, 0.88);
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
        float fres = pow(1.0 - abs(dot(normalize(vNormalW), normalize(vViewDir))), 1.5);
        col += vec3(0.55, 0.95, 1.0) * fres * 0.4;
        float alpha = uOpacity * edge * 0.78;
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
      uniform float uMagenta;
      varying vec2 vUv;
      varying vec3 vNormalW;
      varying vec3 vViewDir;
      void main() {
        float along = vUv.y;
        float taper = smoothstep(0.0, 0.08, along) * smoothstep(1.0, 0.72, along);
        float fres = pow(1.0 - abs(dot(normalize(vNormalW), normalize(vViewDir))), 1.4);
        float pulse = 0.8 + 0.2 * sin(uTime * 6.0 + along * 10.0);
        vec3 mag = vec3(1.0, 0.28, 0.85);
        vec3 cyan = vec3(0.28, 0.95, 0.95);
        vec3 col = mix(cyan, mag, uMagenta) * (0.7 + fres * 0.6) * pulse;
        col += vec3(1.0, 0.85, 1.0) * fres * 0.25;
        float alpha = uOpacity * taper * (0.55 + fres * 0.4);
        gl_FragColor = vec4(col, alpha);
      }
    `,
  });
}
