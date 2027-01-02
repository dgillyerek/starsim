import numpy as np
from PIL import Image
from scipy import ndimage

# Axiom S1 physical part: lower half of the 1024x1024 crop (y > 515) excluding translucent cyan hologram above base
for name, y_cut in [
    ("axiom_t12_chassis_compiler_construct_s1", 515),
    ("axiom_t12_chassis_compiler_construct_s2", 345),
]:
    cpath = f"/workspace/starsim-99/building_states/axiom/{name}/concept_crop.png"
    mpath = f"/workspace/starsim-99/building_states/axiom/{name}/renders/concept_mask.png"
    outp  = f"/workspace/starsim-99/building_states/axiom/{name}/renders/physical_mask.png"
    arr = np.array(Image.open(cpath).convert("RGB"), dtype=np.float32)
    cm = np.array(Image.open(mpath).convert("RGBA"))[:, :, 3] > 32
    H, W = cm.shape
    yy, xx = np.mgrid[0:H, 0:W]
    # Pure hologram pixels are strongly cyan-blue (B - R > 45 and G - R > 25)
    is_holo = ((arr[:,:,2] - arr[:,:,0]) > 42) & ((arr[:,:,1] - arr[:,:,0]) > 22)
    if "s1" in name:
        phys = cm & (yy > 505) & (~is_holo | (yy > 640))
    else:
        phys = cm & (yy > 340) & (~(is_holo & (yy < 520)))
    phys = ndimage.binary_closing(phys, iterations=3)
    phys = ndimage.binary_fill_holes(phys)
    rgba = np.zeros((H, W, 4), dtype=np.uint8)
    rgba[:,:,:3] = 255
    rgba[:,:,3] = (phys.astype(np.uint8) * 255)
    Image.fromarray(rgba, mode="RGBA").save(outp)
    print("Saved physical mask:", outp, f"fg={phys.mean()*100:.1f}%")
