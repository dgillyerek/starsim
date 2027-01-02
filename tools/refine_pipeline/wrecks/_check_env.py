
import os, json
import numpy as np
from PIL import Image, ImageDraw

REPO = "/workspace/starsim-99/repo"
OUT = "/workspace/starsim-99/wrecks"

# Check available segmentation libs
for pkg in ["rembg", "cv2", "scipy", "skimage"]:
    try:
        __import__(pkg)
        print("HAS_PKG:", pkg)
    except Exception:
        print("NO_PKG:", pkg)

plates = {
    "axiom": (f"{REPO}/assets/concept/vfx/axiom_unit_wrecks.jpg", ["axiom_vector", "axiom_tessera", "axiom_weaver"]),
    "vanguard": (f"{REPO}/assets/concept/vfx/vanguard_unit_wrecks.jpg", ["vanguard_ranger", "vanguard_aegis", "vanguard_valkyrie"]),
    "xenovir": (f"{REPO}/assets/concept/vfx/xenovir_unit_wrecks.jpg", ["xenovir_nyx", "xenovir_vesper", "xenovir_maw"]),
}

for fac, (path, units) in plates.items():
    im = Image.open(path).convert("RGB")
    print(f"PLATE {fac}: {im.size}")
