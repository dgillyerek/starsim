# Xenovir Spine, round R4

Started from the R3 master (headline 98.21) and R3 web (headline 93.36).

## Result

| copy | tris | hero IoU | L1_fg | L1_all | SSIM | headline | harsh | turnaround mean IoU | turnaround mean L1_fg |
|---|---|---|---|---|---|---|---|---|---|
| R3 master | 62,999 | 0.9303 | 26.25 | 18.04 | 0.7499 | 98.21 | 86.45 | 0.7692 | 42.85 |
| R4 master | 62,999 | 0.9303 | 25.25 | 17.82 | 0.7552 | 99.55 | 86.75 | 0.7692 | 42.14 |
| R1 web | 13,999 | 0.7760 | 27.09 | | 0.7285 | 90.73 | | | |
| R3 web | 14,151 | 0.8462 | 27.26 | 18.39 | 0.7343 | 93.36 | 82.90 | 0.7662 | |
| R4 web | 14,148 | 0.8736 | 26.20 | 18.02 | 0.7437 | 95.94 | 84.29 | 0.7728 | 42.34 |

## Muzzle

Spine shots are spawned in web-client/src/renderer/simEventVfx.ts (ShotFired, TURRET_SHOT_SPINE):
  vfx.t12.spawnSpineShot(x, y, z0), with x, y the building's sim position and z0 the terrain height.
  vfx.triggerLight(x, z0 + 1.76, y, ...)
spawnSpineShot in web-client/src/renderer/t12Vfx/t12VfxSystem.ts places the flash at (x, z + 1.78, y) and particles at z + 1.71.
The preview page calls vfx.spawnSpineShot(spine.x, spine.z, 0.0).
Nothing reads the mesh bounds, TurretPitch, or a muzzle node to place the shot. buildingVisuals.ts looks up TurretPitch only to aim it, and scales the model by the building radius.
So the R3 front-extent change (1.085 to 1.045) does not move where Spine shots spawn. No geometry or config change is needed.
Also, the front-most point is a base root, not the head: on the shipped model Base reaches x 1.085 at height 0.10, while TurretPitch reaches x 1.021 at height 1.77, which matches the hardcoded 1.78 muzzle height. On the R4 master, TurretPitch reaches x 0.962.

## Web speckles

The speckles were tube fragments. R3 decimated the added tubes to 15% with collapse, which broke them into bits.
R4 rebuilds the tubes on the R1 web mesh at low density instead: 3-sided rings spaced 10 px along the skeleton, never collapse-decimated. Tubes are 1,960 tris. The body is lightly decimated (ratio 0.937) to reach 14,148 tris. Tubes are joined into Base, TurretYaw and TurretPitch.
Head tendrils and roots are continuous again in the hero and 4-angle views. A few tiny bits remain near the roots.
Welding near-duplicate vertices (0.0005) and recomputing normals was tried: headline 93.77 -> 93.52, so it was not kept. The speckles were not UV-seam texture bleed.

## Colour

The pale streaks on the dorsal plates and horns are on the original body, not the added tubes: they remain when the tubes are removed. They are specular highlights. Setting roughness to 1 (ORM roughness channel to 255) removed most of them: master headline 98.21 -> 98.67, L1_fg 25.94.
Emission strength: 1.0 gave 98.37, 0.6 gave 98.36, 0.0 gave 97.38, 1.9 gave 97.78, against 98.21 at 1.45. With roughness 1, lowering emission did not help (1.0 gave 98.55). Emission stayed at 1.45.
A de-lit reprojection pass (strength 0.35) on top of roughness 1 brought the master to 99.55. Strengths 0.25, 0.5 and 0.65 gave 99.47, 99.51 and 99.29. A second pass dropped it to 98.96.
Top band L1 (intersection) 47.49 -> 45.07. It is still the worst band.
Tube UVs: the added tubes still take UVs from the nearest host vertex. Giving them their own UV charts was not done, because the streaks were not caused by the tubes.

## Geometry

No per-part moves of dorsal spines or horns were made this round. The master geometry is the R3 master. Its hero IoU of 0.9303 already saturates the IoU term (cap 0.93), so the gain to 99.55 came from colour and SSIM.

## Rig and bounds

- Master and web: nodes Base, TurretYaw, TurretPitch; animations Idle and Attack.
- Master bounds min [-1.204, 0, -1.113], max [1.045, 2.354, 1.070]. Y=0.
- Web bounds min [-1.205, -0.007, -1.114], max [1.046, 2.350, 1.031]. y_min -0.007, same as R1 web.
- 4-angle in-game views are coherent. Floater component lists are unchanged from R3 on the master; the web list is smaller than R3 web at most angles.

Repo pulled: already at deadb8c, clean. Nothing pushed. assets/concept/ untouched. HF not used.
