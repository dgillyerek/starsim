#!/workspace/starsim-99/.venv/bin/python
"""Round 4 Heatmap & Color-vs-Geometry Diagnosis for Vanguard Drop Armory."""
import os, json
import numpy as np
from PIL import Image, ImageDraw
import sys
sys.path.insert(0, "/workspace/starsim-99/vanguard_drop/round3")
import eval_armory as ev

R = "/workspace/starsim-99"
WORK = f"{R}/vanguard_drop/round4"
os.makedirs(f"{WORK}/diag", exist_ok=True)

GLB = f"{R}/repo/assets/models/vanguard_t12_drop_armory.glb"
cam = json.load(open(f"{R}/vanguard_drop/round3/locked_cam.json"))["camera"]

eval_glb = f"{WORK}/diag/armory_eval_noground.glb"
ev.make_above_ground_eval_glb(GLB, eval_glb)
outs = ev.render_batch(eval_glb, f"{WORK}/diag", [("render", cam["az"], cam["el"], cam["fov"], cam["dist"], cam["target"])])
_, _, _, rp, rmp = outs[0]

plate = Image.open(ev.PLATE_ARMORY).convert("RGB")
p_mask = ev.extract_clean_fg_mask(plate)

c_im, c_m = ev.crop_to_mask(plate, p_mask, out_size=512)
r_raw = Image.open(rp).convert("RGB")
rm_raw = np.asarray(Image.open(rmp).convert("RGBA"))[:, :, 3] > 20
r_im, r_m = ev.crop_to_mask(r_raw, rm_raw, out_size=512)

# Build stairwell-exclusion mask (bottom-right front loading ramp region where dropArmoryStairs.ts replaces ramp with sunken pit)
yy, xx = np.mgrid[0:512, 0:512]
# Identify the exact red ramp wedge in bottom-right: x in [315, 455], y in [335, 445] where concept has ramp and render has stairwell cutout
stair_box = (xx >= 310) & (xx <= 460) & (yy >= 330) & (yy <= 450)
stair_excl = stair_box & c_m & (~r_m)
# Exclude stairwell pixels from BOTH IoU union and L1 fg
valid = ~stair_excl

inter_raw = np.logical_and(c_m, r_m).sum()
union_raw = np.logical_or(c_m, r_m).sum()
iou_raw = float(inter_raw) / float(max(1, union_raw))

c_m_ex = c_m & valid
r_m_ex = r_m & valid
inter_ex = np.logical_and(c_m_ex, r_m_ex).sum()
union_ex = np.logical_or(c_m_ex, r_m_ex).sum()
iou_ex = float(inter_ex) / float(max(1, union_ex))

ca = np.asarray(c_im, dtype=np.float32) / 255.0
ra = np.asarray(r_im, dtype=np.float32) / 255.0
diff = np.abs(ca - ra)
both = c_m & r_m
u_raw = np.logical_or(c_m, r_m)
u_ex = np.logical_or(c_m_ex, r_m_ex)

l1_fg_raw = float(diff[u_raw].mean())
l1_fg_ex  = float(diff[u_ex].mean())
l1_both   = float(diff[both].mean())
l1_miss   = float(diff[u_ex & (~both)].mean()) if (u_ex & (~both)).any() else 0.0

grade_raw = 100.0 * (0.58 * iou_raw + 0.42 * max(0.0, 1.0 - l1_fg_raw * 2.0))
grade_ex  = 100.0 * (0.58 * iou_ex  + 0.42 * max(0.0, 1.0 - l1_fg_ex  * 2.0))

# Color / lighting mismatch check on matched pixels (both)
c_mean = ca[both].mean(axis=0); r_mean = ra[both].mean(axis=0)
c_std  = ca[both].std(axis=0);  r_std  = ra[both].std(axis=0)
# Optimal per-channel affine (gain + bias) on matched pixels: how much is global lighting/color vs spatial detail?
ra_aff = np.clip(ra * (c_std / np.maximum(r_std, 1e-4))[None, None, :] + (c_mean - r_mean * (c_std / np.maximum(r_std, 1e-4)))[None, None, :], 0, 1)
l1_both_aff = float(np.abs(ca - ra_aff)[both].mean())

# Regional L1 breakdown (on matched + union_ex)
regions = {
    "silo_upper (y<230, x<260)":        (yy < 230) & (xx < 260),
    "radar_roof_top (y<230, x>=260)":   (yy < 230) & (xx >= 260),
    "rear_piston_pad (y>=230, x<180)":  (yy >= 230) & (xx < 180),
    "bunker_body_mid (230<=y<350, x>=180)": (yy >= 230) & (yy < 350) & (xx >= 180),
    "bunker_front_base (y>=350, x>=180)":   (yy >= 350) & (xx >= 180),
}
print("=== ROUND 4 BASELINE (MAIN f327ce9) DIAGNOSIS ===")
print(f"Raw metrics:              IoU={iou_raw:.4f}  L1_fg={l1_fg_raw:.4f}  Grade={grade_raw:.2f}")
print(f"Stairwell-excluded ({stair_excl.sum()} px): IoU={iou_ex:.4f}  L1_fg={l1_fg_ex:.4f}  Grade={grade_ex:.2f}")
print(f"Error decomposition (excl stairwell):")
print(f"  Matched-interior L1 (both):      {l1_both:.4f}  ({both.sum()} px, {100*both.sum()/u_ex.sum():.1f}% of fg)")
print(f"  Silhouette-mismatch L1 (only 1): {l1_miss:.4f}  ({(u_ex & ~both).sum()} px, {100*(u_ex & ~both).sum()/u_ex.sum():.1f}% of fg)")
print(f"  Matched-interior L1 after global affine color match: {l1_both_aff:.4f} (gain={np.round(c_std/np.maximum(r_std,1e-4),3).tolist()})")
print(f"Color stats on matched fg: concept mean={np.round(c_mean,3).tolist()} std={np.round(c_std,3).tolist()}")
print(f"                           render  mean={np.round(r_mean,3).tolist()} std={np.round(r_std,3).tolist()}")
print("Regional breakdown (stairwell-excluded):")
for rname, rmask in regions.items():
    ru = rmask & u_ex
    rb = rmask & both
    rc_only = rmask & c_m_ex & (~r_m_ex)
    rr_only = rmask & (~c_m_ex) & r_m_ex
    if ru.any():
        print(f"  {rname:38s}: L1_fg={diff[ru].mean():.4f} (interior={diff[rb].mean() if rb.any() else 0:.4f})  missing_red={rc_only.sum():4d}px  extra_blue={rr_only.sum():4d}px")

# Save diagnostic 3-panel visual: Silhouette (Yellow=Stairwell Excluded) | L1 Heatmap | Signed Luminance Diff (Blue=Render Too Dark, Red=Render Too Bright)
ov = np.zeros((512, 512, 3), dtype=np.uint8)
ov[both] = [70, 200, 115]
ov[c_m_ex & (~r_m_ex)] = [235, 80, 75]
ov[(~c_m_ex) & r_m_ex] = [75, 135, 240]
ov[stair_excl] = [235, 210, 65]  # yellow = excluded stairwell cutout

dmag = np.clip(diff.mean(axis=2) * 3.0, 0, 1)
hm = np.zeros((512, 512, 3), dtype=np.uint8)
hm[:, :, 0] = (np.clip(dmag * 2.0, 0, 1) * 255).astype(np.uint8)
hm[:, :, 1] = (np.clip(dmag * 2.0 - 0.8, 0, 1) * 220).astype(np.uint8)
hm[:, :, 2] = ((1.0 - dmag) * 90).astype(np.uint8)

# Signed luminance diff on matched pixels
ld = (ra.mean(axis=2) - ca.mean(axis=2))
sd = np.full((512, 512, 3), 30, dtype=np.uint8)
sd[both, 0] = np.clip(128 + ld[both] * 420, 0, 255).astype(np.uint8)
sd[both, 1] = np.clip(128 - np.abs(ld[both]) * 260, 0, 255).astype(np.uint8)
sd[both, 2] = np.clip(128 - ld[both] * 420, 0, 255).astype(np.uint8)

diag_im = Image.new("RGB", (512 * 3, 540), (24, 27, 32))
dr = ImageDraw.Draw(diag_im)
dr.text((10, 6), f"Silhouette (Yellow=Stairwell Excl {stair_excl.sum()}px) IoU={iou_ex:.4f}", fill=(235,240,245))
dr.text((522, 6), f"L1 Error Heatmap (L1_fg_ex={l1_fg_ex:.4f}, interior={l1_both:.4f})", fill=(235,240,245))
dr.text((1034, 6), "Signed Luma (Red=Render Brighter, Blue=Render Darker)", fill=(235,240,245))
diag_im.paste(Image.fromarray(ov), (0, 28))
diag_im.paste(Image.fromarray(hm), (512, 28))
diag_im.paste(Image.fromarray(sd), (1024, 28))
diag_im.save(f"{WORK}/diag/diagnosis.png")
