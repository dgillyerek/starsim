import * as THREE from 'three';

const RING_VERT = /* glsl */ `
varying vec2 vUv;
void main() {
  vUv = uv;
  gl_Position = projectionMatrix * modelViewMatrix * vec4(position, 1.0);
}
`;

const RING_FRAG = /* glsl */ `
varying vec2 vUv;
uniform vec3 uColor;
uniform float uOpacity;
uniform float uTime;
uniform float uDiamond;
void main() {
  vec2 p = vUv * 2.0 - 1.0;
  float d = mix(length(p), abs(p.x) + abs(p.y), uDiamond);
  float ring = smoothstep(0.98, 0.86, d) * smoothstep(0.62, 0.74, d);
  float core = smoothstep(0.28, 0.0, d);
  float pulse = 0.78 + 0.22 * sin(uTime * 5.4);
  float alpha = (ring * 0.95 + core * 0.55) * uOpacity * pulse;
  if (alpha < 0.01) discard;
  gl_FragColor = vec4(uColor * (1.15 + core * 0.8), alpha);
}
`;

export function createWorldMarkerRingMaterial(
  color: THREE.ColorRepresentation,
  diamond = false,
): THREE.ShaderMaterial {
  return new THREE.ShaderMaterial({
    uniforms: {
      uColor: { value: new THREE.Color(color) },
      uOpacity: { value: 0.9 },
      uTime: { value: 0 },
      uDiamond: { value: diamond ? 1 : 0 },
    },
    vertexShader: RING_VERT,
    fragmentShader: RING_FRAG,
    transparent: true,
    depthWrite: false,
    blending: THREE.AdditiveBlending,
    side: THREE.DoubleSide,
    toneMapped: false,
  });
}

export function createWorldMarkerSpriteMaterial(map: THREE.Texture | null): THREE.MeshBasicMaterial {
  return new THREE.MeshBasicMaterial({
    map: map ?? undefined,
    transparent: true,
    opacity: 1,
    depthWrite: false,
    blending: THREE.AdditiveBlending,
    side: THREE.DoubleSide,
    toneMapped: false,
  });
}

export function createWorldMarkerBillboardMaterial(map: THREE.Texture | null): THREE.SpriteMaterial {
  return new THREE.SpriteMaterial({
    map: map ?? undefined,
    transparent: true,
    opacity: 1,
    depthWrite: false,
    blending: THREE.NormalBlending,
    toneMapped: false,
  });
}
