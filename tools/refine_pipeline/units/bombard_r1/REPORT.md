# Xenovir Bombard R1

Source: repo assets/models/xenovir_bombard.glb at 33ed262 (3.45 MB, 38,720 tris). The web-client copy is a decimated 8,981-tri version and was not used as the start.
Concept: assets/concept/units/xenovir_bombard.png (hero) and assets/concept/units/turnarounds/xenovir_bombard_turnaround.jpg (front TL, side TR, back BL, top BR). Read only.
Masks: rembg u2net, masks/.
Cameras: locked_cameras.json. The automatic lock put the hero on the rear three-quarter (az 305) and the top view 180 degrees off (az 90). Both were relocked by eye and refined: hero az 123.5 el 32, top az 270.

## Scores (studio renderer, shared compare.py)

| stage | hero IoU | hero L1 | turn IoU | turn L1 |
|---|---|---|---|---|
| baseline | 0.7186 | 35.05 | 0.7872 | 34.58 |
| roughness 1 (hull ORM + sac) | 0.7186 | 33.29 | 0.7872 | 32.56 |
| reprojection 0.35 | 0.7186 | 26.26 | 0.7872 | 27.63 |
| reprojection 0.5 | 0.7186 | 23.83 | 0.7872 | 26.03 |
| reprojection 0.6 | 0.7186 | 22.55 | 0.7872 | 25.16 |
| + trim, dilate 3 px, 3+ views | 0.7194 | 22.54 | 0.7872 | 25.19 |
| + trim, dilate 6 px, 3+ views (output) | 0.7191 | 22.53 | 0.7874 | 25.17 |

Output views: hero 0.7191 / 22.53, front 0.7793 / 25.80, side 0.7892 / 25.07, back 0.8546 / 21.11, top 0.7264 / 28.70.

## Recipe

1. Roughness 1: hull ORM roughness channel set to 1, sac roughness 0.25 -> 1. Metallic untouched.
2. One de-lit multi-view reprojection at 0.6 (best of 0.35, 0.5, 0.6).
3. Both materials are textured, so there was no untextured accent to set directly. Emissive textures were left as they were.
4. Trim: 35 hull faces removed where the visible face was outside the mask dilated by 6 px in 3+ views.
5. Skeleton tubes: added after the first pass (see below). Earlier note: A visual-hull search for voxels that fall in the missing region (concept mask minus render mask, dilated 2 px) in 3+ views found 591 voxels in 36 small clusters. They are scattered around the legs, claws and shell edges, and the median distance from a candidate to the mesh is 0.22 (max 1.06). They do not form consistent tubes, and adding them risked floaters. This is the main unfinished step.

## Checks

- Bounds: baseline min [-2.0804, 0, -2.5337] max [2.1696, 3.2669, 2.5284]; output min [-2.0804, 0, -2.5335] max [2.1696, 3.2669, 2.5284]. Change under 0.01%. Y min 0. Front view (camera on +X) shows the face, so +X is forward.
- Tris 38,720 -> 38,685.
- Joints Root, Body, SacBone and clips Attack, Idle, Walk preserved.
- Posed checks: Blender Workbench, checks/ vs checks/baseline. 4 rest angles plus Walk and Attack frames. Walk and Attack animate (frame difference 5.4 and 8.8). Candidate vs baseline mean pixel difference 0.12-0.21. No floaters seen. The studio capture page has no animation setting, so posed frames are not studio renders.
- Muzzle: web-client simEventVfx.ts calls spawnBombardShot(x, y, z0) at the unit sim position; t3VfxSystem places the burst at height z + 0.95 and the arc at z + 0.85. It does not read mesh bounds, and bounds did not change, so the shot origin is unchanged.
- Output GLB is 10.4 MB because the Blender reprojection export stored colour textures as PNG. scripts/optimize_web_assets.py converts opaque PNGs to JPEG on the web copy.

## Promotion

IoU rose slightly (hero +0.0005, turnaround +0.0002) and L1 fell a lot (hero -12.5, turnaround -9.4). Colour is closer to the plates. The silhouette gaps on legs, claws and shell spikes remain. Grade stays 93 unless the colour gain is judged worth a grade; not recommended for promotion until the tube/silhouette pass is done.


## Skeleton tubes (added on the before-stop check)

Miss voxels: points that project into the missing region (concept mask minus render mask dilated 2 px) in 3+ views, ignoring voxels below y=0. Clusters of at least 8 voxels within 0.45 of the hull became tubes from the nearest hull vertex to the far end of the cluster. Skin weights, joints and UV source vertex: nearest hull vertex, but UV set to a dark hull texel so the tubes are not pale. Tube tips were pulled back so bounds stay unchanged.

8 tubes, 192 tris. Output is now tubes_c.

| output with tubes | hero IoU | hero L1 | turn IoU | turn L1 |
|---|---|---|---|---|
| tubes_c | 0.7255 | 22.61 | 0.7929 | 25.19 |

Views: hero 0.7255 / 22.61, front 0.7861 / 25.92, side 0.7968 / 25.08, back 0.8589 / 21.19, top 0.7299 / 28.56.

Bounds unchanged vs baseline: min [-2.0804, 0, -2.5335], max [2.1696, 3.2669, 2.5284]. Tris 38,720 -> 38,877. Clips and skin preserved.
Posed Workbench checks vs baseline: mean pixel difference 0.27-0.73; no detached tubes seen in rest, Walk or Attack frames. The tubes are short and only partly fill the missing claws and leg edges; large green misses remain.

Promotion vs baseline: hero IoU +0.0069, turnaround IoU +0.0057, hero L1 -12.4, turnaround L1 -9.4. Numeric rule passes. Grade: colour is closer and the silhouette is slightly fuller, but the legs, claws and shell spikes still differ from the plates, so grade 94 at most. Recommend promotion only if that is judged a grade up.
