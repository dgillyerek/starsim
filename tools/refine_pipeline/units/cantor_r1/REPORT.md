# Xenovir Cantor (Veil Cantor), unit round R1

The attached bundle contained `xenovir_cantor.glb`, `baseline.glb`, `locked_cameras.json`, and per-stage `eval/*/summary.json`. It did not include pipeline `.py` scripts or a written report. Scores below are copied from those summaries.

Grade stays 93. Recolour plus skeleton tubes. Hero IoU 0.742 → 0.746. Hero L1_fg 43.12 → 38.70.

Skin joints: Root, CoilBase, Spine1, Spine2, Chest, Neck, Head, DorsalUpper, DorsalLower. Clips: Attack, Idle, Walk. Output tris 33,613.

## Scores

| stage | hero IoU | hero L1_fg | turn IoU | turn L1_fg |
|---|---|---|---|---|
| baseline_locked | 0.7423 | 43.12 | 0.7533 | 40.86 |
| rough | 0.7423 | 43.50 | 0.7533 | 40.67 |
| reproj | 0.7423 | 39.36 | 0.7533 | 37.13 |
| accent2 | 0.7423 | 38.78 | 0.7533 | 36.73 |
| trim | 0.7427 | 38.79 | 0.7538 | 36.73 |
| tubes / final | 0.7461 | 38.70 | 0.7588 | 36.68 |

Final views [IoU, L1_fg]: hero [0.7461, 38.70], front [0.8085, 37.46], side [0.8222, 40.23], back [0.7615, 37.04], top [0.6428, 31.99].
