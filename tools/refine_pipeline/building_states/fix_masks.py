import os, json
import numpy as np
from PIL import Image
from scipy import ndimage

ROOT = "/workspace/starsim-99/building_states"
with open(os.path.join(ROOT, "crops_manifest.json")) as f:
    manifest = json.load(f)

for item in manifest:
    mp = item["mask_path"]
    m_l = np.array(Image.open(mp).convert("L"))
    # Convert L mask to RGBA where alpha = mask
    rgba = np.zeros((m_l.shape[0], m_l.shape[1], 4), dtype=np.uint8)
    rgba[:, :, :3] = 255
    rgba[:, :, 3] = m_l
    Image.fromarray(rgba, mode="RGBA").save(mp)
print("Converted all 12 concept_mask.png to RGBA alpha masks.")
