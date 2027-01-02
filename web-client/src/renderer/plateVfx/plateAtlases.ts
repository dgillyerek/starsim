import * as THREE from 'three';

export type PlateAtlasId = 'vanguard' | 'axiom_t3' | 'turrets' | 'vanguard_t3';

interface AtlasFrame {
  atlas: PlateAtlasId;
  x: number;
  y: number;
  w: number;
  h: number;
}

interface AtlasManifestEntry {
  atlas: string;
  size: number;
  frames: Record<string, [number, number, number, number]>;
}

/**
 * Packed concept-plate cuts. Each requested frame is copied out of its 1024
 * atlas into a small canvas texture so billboards and beam quads sample the
 * cut directly.
 */
export class PlateAtlasCache {
  private readonly loader = new THREE.TextureLoader();
  private readonly atlases = new Map<PlateAtlasId, THREE.Texture>();
  private readonly frames = new Map<string, AtlasFrame>();
  private readonly views = new Map<string, THREE.Texture>();
  private ready = false;
  private pending: Promise<void> | null = null;

  load(): Promise<void> {
    if (this.pending) return this.pending;
    this.pending = fetch('/assets/vfx/atlases/atlases.json')
      .then((res) => (res.ok ? res.json() : Promise.reject(new Error('atlas manifest missing'))))
      .then(async (manifest: Record<string, AtlasManifestEntry>) => {
        const ids = Object.keys(manifest) as PlateAtlasId[];
        await Promise.all(ids.map((id) => this.loadAtlas(id, manifest[id])));
        this.ready = this.atlases.size > 0;
      })
      .catch(() => {
        this.ready = false;
      });
    return this.pending;
  }

  get(atlas: PlateAtlasId, frame: string): THREE.Texture | undefined {
    const key = `${atlas}:${frame}`;
    const cached = this.views.get(key);
    if (cached) return cached;
    const info = this.frames.get(key);
    const source = this.atlases.get(atlas);
    if (!info || !source) return undefined;
    const image = source.image as CanvasImageSource | undefined;
    if (!image) return undefined;
    const canvas = document.createElement('canvas');
    canvas.width = Math.max(1, info.w);
    canvas.height = Math.max(1, info.h);
    const ctx = canvas.getContext('2d');
    if (!ctx) return undefined;
    ctx.drawImage(image, info.x, info.y, info.w, info.h, 0, 0, info.w, info.h);
    const view = new THREE.CanvasTexture(canvas);
    view.colorSpace = THREE.SRGBColorSpace;
    view.wrapS = view.wrapT = THREE.ClampToEdgeWrapping;
    view.needsUpdate = true;
    this.views.set(key, view);
    return view;
  }

  isReady(): boolean {
    return this.ready;
  }

  private loadAtlas(id: PlateAtlasId, entry: AtlasManifestEntry): Promise<void> {
    for (const [name, rect] of Object.entries(entry.frames)) {
      this.frames.set(`${id}:${name}`, { atlas: id, x: rect[0], y: rect[1], w: rect[2], h: rect[3] });
    }
    return new Promise((resolve) => {
      this.loader.load(
        entry.atlas,
        (tex) => {
          tex.colorSpace = THREE.SRGBColorSpace;
          tex.wrapS = tex.wrapT = THREE.ClampToEdgeWrapping;
          tex.needsUpdate = true;
          this.atlases.set(id, tex);
          resolve();
        },
        undefined,
        () => resolve(),
      );
    });
  }
}

let shared: PlateAtlasCache | null = null;

export function getPlateAtlases(): PlateAtlasCache {
  if (!shared) {
    shared = new PlateAtlasCache();
    void shared.load();
  }
  return shared;
}
