import sys, numpy as np
from PIL import Image
d = sys.argv[1]
C = np.asarray(Image.open("/workspace/starsim-99/repo/assets/concept/buildings/xenovir_turret_spine.png").convert("RGB").resize((1024,1024)), float)
R = np.asarray(Image.open(d + "/hero_render.png").convert("RGB").resize((1024,1024)), float)
cm = np.asarray(Image.open("/workspace/starsim-99/turrets/round_r4/xenovir_turret_spine/concept_mask_rembg.png").convert("RGBA").resize((1024,1024)))[:, :, 3] > 32
rm = np.asarray(Image.open(d + "/hero_render_mask.png").convert("RGBA").resize((1024,1024)))[:, :, 3] > 16
both = cm & rm
diff = R - C
l1 = np.abs(diff).mean(2)
ys = np.where(cm.any(1))[0]; y0, y1 = ys.min(), ys.max()
print("fg both", both.sum(), "L1", l1[both].mean().round(2), "signed RGB", diff[both].mean(0).round(2))
for k in range(6):
    a = y0 + (y1 - y0) * k // 6; b = y0 + (y1 - y0) * (k + 1) // 6
    band = np.zeros_like(both); band[a:b] = True
    m = both & band
    print("band", k, a, b, "px", m.sum(), "L1", l1[m].mean().round(2), "signed", diff[m].mean(0).round(2), "C", C[m].mean(0).round(1), "R", R[m].mean(0).round(1))
# bright magenta regions in concept (emission)
mag = both & (C[:, :, 0] > 120) & (C[:, :, 2] > 120) & (C[:, :, 1] < C[:, :, 0] - 30)
print("magenta px", mag.sum(), "L1", l1[mag].mean().round(2) if mag.sum() else 0, "signed", diff[mag].mean(0).round(2) if mag.sum() else 0)
dark = both & (C.mean(2) < 50)
print("dark px", dark.sum(), "L1", l1[dark].mean().round(2), "signed", diff[dark].mean(0).round(2))
# edge band: within 6 px of concept boundary
from scipy import ndimage
inner = ndimage.binary_erosion(cm, iterations=6)
edge = both & ~inner
print("edge px", edge.sum(), "L1", l1[edge].mean().round(2), "signed", diff[edge].mean(0).round(2))
inter = both & inner
print("interior px", inter.sum(), "L1", l1[inter].mean().round(2), "signed", diff[inter].mean(0).round(2))
heat = np.zeros((1024, 1024, 3), np.uint8)
heat[..., 0] = np.clip(l1 * 3, 0, 255) * both
heat[..., 1] = 60 * cm
Image.fromarray(heat).save(d + "/l1_heat_r4.png")
