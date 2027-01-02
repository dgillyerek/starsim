p = "add_spines_lod_r4.py"
s = open(p).read()
old = "sides = int(argv[6]) if len(argv) > 6 else 7"
assert old in s
s = s.replace(old, old + "\nspacing = float(argv[7]) if len(argv) > 7 else 3.0")
old2 = ">= 3.0 or i == len(poly)-1"
assert old2 in s
s = s.replace(old2, ">= spacing or i == len(poly)-1")
open(p, "w").write(s)
print("patched")
