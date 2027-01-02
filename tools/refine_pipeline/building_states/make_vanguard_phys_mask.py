import numpy as np
from PIL import Image
from scipy import ndimage

cpath = "/workspace/starsim-99/building_states/vanguard/vanguard_t12_drop_armory_construct_s2/concept_crop.png"
mpath = "/workspace/starsim-99/building_states/vanguard/vanguard_t12_drop_armory_construct_s2/renders/concept_mask.png"
outp  = "/workspace/starsim-99/building_states/vanguard/vanguard_t12_drop_armory_construct_s2/renders/physical_mask.png"
arr = np.array(Image.open(cpath).convert("RGB"), dtype=np.float32)
cm = np.array(Image.open(mpath).convert("RGBA"))[:, :, 3] > 32
H, W = cm.shape
yy, xx = np.mgrid[0:H, 0:W]
# Exclude translucent cyan hologram pixels on upper roof & rear drop-pod tower
is_holo = ((arr[:,:,2] - arr[:,:,0]) > 42) & ((arr[:,:,1] - arr[:,:,0]) > 22) & (yy < 540)
phys = cm & (~is_holo)
phys = ndimage.binary_closing(phys, iterations=3)
phys = ndimage.binary_fill_holes(phys)
rgba = np.zeros((H, W, 4), dtype=np.uint8)
rgba[:,:,:3] = 255
rgba[:,:,3] = (phys.astype(np.uint8) * 255)
Image.fromarray(rgba, mode="RGBA").save(outp)
print("Saved Vanguard S2 physical mask:", outp, f"fg={phys.mean()*100:.1f}%")
