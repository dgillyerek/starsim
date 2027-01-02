# Axiom Mite (RazorMite), unit round r2

Repo pulled: already at deadb8c, clean. Reused units/round_r1/axiom_mite locked cameras, rembg masks and baseline GLB.

## Metrics (shared compare.py, locked cameras, honest rembg masks)

| copy | hero IoU | hero L1_fg | turnaround mean IoU | turnaround mean L1_fg |
|---|---|---|---|---|
| baseline | 0.7849 | 52.80 | 0.7966 | 49.07 |
| r1 sculpt candidate (not promoted) | 0.7976 | 51.81 | 0.8062 | 47.99 |
| hull roughness 1 | 0.7849 | 48.86 | 0.7966 | 46.28 |
| + multi-view reprojection 0.6 | 0.7849 | 42.98 | 0.7966 | 39.55 |
| + crystal cyan | 0.7849 | 41.14 | 0.7966 | 37.68 |
| r1 sculpt + same material recipe (final) | 0.7976 | 40.33 | 0.8062 | 36.89 |

Baseline re-measured here: hero 0.7849 / 52.80, turnaround 0.7966 / 49.07 (r1 notes: 0.782 / 52.6 and 0.794 / 48.6).

Final per view [IoU, L1_fg]: hero [0.7976, 40.33], front [0.8596, 33.79], side [0.7994, 36.01], back [0.7964, 30.27], top [0.7693, 47.48].

## What was done

- Roughness/metallic sweep: hull ORM roughness set to 1 lowered hero L1_fg 52.80 -> 48.86. Roughness x1.3 gave 49.51. Roughness 1 with metallic 0 made it worse (58.31). Crystal/visor roughness 1 changed nothing.
- One multi-view de-lit reprojection (strength 0.6) from hero, front, side, back and top onto base colour and emission: hero L1_fg 42.98.
- Crystal: the reprojection's untextured-material update is clamped at ratio 0.45 and left the crystal pale. Set Mite_FacetedCrystal base colour to [0.02, 0.35, 0.75] and emission strength to 0. The crystal now reads cyan instead of pale white. Hero L1_fg 41.14 on the baseline geometry.
- Geometry: started from the r1 multi-view silhouette sculpt (units/round_r1/axiom_mite/work/sculpt1.glb), which keeps skin and clips, then applied the same material recipe. No face trimming, skeleton tubes or per-bone moves were added this round.
- Feet: 3 hull vertices were at y -0.0015; clamped to 0. No metric change.

## Checks

- Rig: 1 skin, 2 joints (Root, Body), clips Attack, Idle, Walk, 36,276 tris (unchanged).
- Posed renders from Walk and Attack (3 frames each) and 4 rest angles: candidate matches baseline pose for pose, no spikes or tearing. work/pose_cmp.png.
- Bounds (glTF local): baseline min [-0.5984, 0, -0.4924] max [0.5242, 0.7523, 0.4896]; final min [-0.5914, 0, -0.4906] max [0.5233, 0.7513, 0.4868].
- Muzzle: RazorMite shots in web-client/src/renderer/simEventVfx.ts spawn a lightning arc from (x, z0 + 0.35, y), the unit's sim position plus a fixed height. They do not read mesh bounds, so the shot origin is unchanged. Front extent +X 0.5242 -> 0.5233.
- Note: the instanced mite pool in unitVisuals.ts fits the model by its bounds (target width 0.42 / horizontal size), but it returns null when the prefab has skinned meshes, and this GLB is skinned. If another path uses the same fit, the horizontal size went from 1.1227 to 1.1147, a fit scale change of about +0.7%.

## Grade and promotion

Visual grade: baseline 94, candidate 95. The crystal is cyan now and the hull colour is closer, but the crystal is still a smooth pale-cyan dome rather than the concept's deep faceted cyan, and the leg and mandible silhouettes still differ (side and top overlays).
Promotion rule (IoU up, grade up, L1 <= previous + 1): hero IoU 0.7849 -> 0.7976, turnaround IoU 0.7966 -> 0.8062, grade 94 -> 95, L1 down. Passes. Recommend promotion.
