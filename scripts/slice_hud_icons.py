"""Slice StarSim HUD icon concept sheets into clean 96x96 PNG icons
under web-client/public/assets/icons/.
"""

import os
from PIL import Image

REPO_ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
UI_DIR = os.path.join(REPO_ROOT, "assets", "concept", "ui")
OUT_DIR = os.path.join(REPO_ROOT, "web-client", "public", "assets", "icons")
os.makedirs(OUT_DIR, exist_ok=True)


def slice_grid(src_name, cols, rows, names, inset_pct=0.06, out_size=96):
    src_path = os.path.join(UI_DIR, src_name)
    img = Image.open(src_path).convert("RGBA")
    w, h = img.size
    cell_w = w / cols
    cell_h = h / rows
    print(f"[slice] {src_name} ({w}x{h}) -> {cols}x{rows}")
    idx = 0
    for r in range(rows):
        for c in range(cols):
            if idx >= len(names):
                break
            x0 = int(c * cell_w + cell_w * inset_pct)
            y0 = int(r * cell_h + cell_h * inset_pct)
            x1 = int((c + 1) * cell_w - cell_w * inset_pct)
            y1 = int((r + 1) * cell_h - cell_h * inset_pct)
            # Make square centered inside the cell box
            bw = x1 - x0
            bh = y1 - y0
            side = min(bw, bh)
            cx = (x0 + x1) // 2
            cy = (y0 + y1) // 2
            sq = img.crop((cx - side // 2, cy - side // 2, cx + side // 2, cy + side // 2))
            sq = sq.resize((out_size, out_size), Image.Resampling.LANCZOS)
            out_path = os.path.join(OUT_DIR, f"{names[idx]}.png")
            sq.save(out_path, "PNG")
            print(f"  -> {names[idx]}.png")
            idx += 1


def main():
    slice_grid(
        "hud_upgrades_and_commands_sheet.jpg",
        cols=4,
        rows=2,
        names=[
            "upg_weapons",
            "upg_armor",
            "upg_overdrive",
            "upg_harvester",
            "cmd_attack",
            "cmd_move",
            "cmd_stop",
            "cmd_patrol",
        ],
        inset_pct=0.055,
    )
    slice_grid(
        "hud_abilities_sheet.jpg",
        cols=3,
        rows=3,
        names=[
            "ab_ranger",
            "ab_aegis",
            "ab_valkyrie",
            "ab_vector",
            "ab_tessera",
            "ab_weaver",
            "ab_nyx",
            "ab_vesper",
            "ab_maw",
        ],
        inset_pct=0.055,
    )
    slice_grid(
        "hud_units_sheet.jpg",
        cols=4,
        rows=3,
        names=[
            "unit_scavenger",
            "unit_ranger",
            "unit_aegis",
            "unit_valkyrie",
            "unit_fabricator",
            "unit_vector",
            "unit_weaver",
            "unit_tessera",
            "unit_forager",
            "unit_nyx",
            "unit_vesper",
            "unit_maw",
        ],
        inset_pct=0.045,
    )
    slice_grid(
        "hud_buildings_sheet.jpg",
        cols=4,
        rows=3,
        names=[
            "bldg_vanguard_hq",
            "bldg_drop_armory",
            "bldg_strider_gantry",
            "bldg_supply_depot",
            "bldg_axiom_hq",
            "bldg_chassis_compiler",
            "bldg_singularity_forge",
            "bldg_siphon_pylon",
            "bldg_xenovir_hq",
            "bldg_gestation_polyp",
            "bldg_chrysalis_pit",
            "bldg_bloom_tendril",
        ],
        inset_pct=0.045,
    )
    slice_grid(
        "hud_resources_sheet.jpg",
        cols=3,
        rows=1,
        names=[
            "res_alloy",
            "res_flux",
            "res_resonance",
        ],
        inset_pct=0.08,
    )
    print(f"[slice] Done! Saved icons to {OUT_DIR}")


if __name__ == "__main__":
    main()
