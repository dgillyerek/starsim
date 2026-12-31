#!/usr/bin/env python3
"""Rebuild env_preserve_dome_and_gate from the included generated mesh.
Run with Python (numpy, Pillow, scipy): python build_env_preserve_dome_and_gate.py [--out path.glb]
Blender 4.2 must be on PATH or set BLENDER=/path/to/blender.
"""
import os,sys,json,subprocess,shutil,tempfile,argparse,runpy
A="env_preserve_dome_and_gate"
HERE=os.path.dirname(os.path.abspath(__file__))
ap=argparse.ArgumentParser()
ap.add_argument("--out",default=os.path.join(HERE,A+".glb"))
args=ap.parse_args()
work=tempfile.mkdtemp(prefix=A+"_build_")
try:
 srcdir=os.path.join(HERE,A+"_source")
 if not os.path.isdir(srcdir):
  alt=os.path.join(HERE,"..","assets","models",A+"_source")
  raise SystemExit("Missing source directory: "+srcdir+". Extract the complete "+A+"_bundle.tar.gz.")
 root=os.path.join(work,"root")
 n=os.path.join(root,"night_gen");d=os.path.join(root,A,"night_gen")
 os.makedirs(n);os.makedirs(d)
 for f in os.listdir(os.path.join(srcdir,"pipeline")):
  shutil.copy2(os.path.join(srcdir,"pipeline",f),os.path.join(n,f))
 # Compile the small rasterizer used for texture selection.
 subprocess.run(["gcc","-O3","-shared","-fPIC",os.path.join(n,"raster.c"),"-o",os.path.join(n,"libraster.so"),"-lm"],check=True)
 common=os.path.join(n,"common.py")
 text=open(common).read().replace('R="/workspace/starsim-99"',"R="+repr(root))
 open(common,"w").write(text)
 os.makedirs(os.path.join(root,A,"candidates"))
 source=os.path.join(root,A,"candidates","trellis2_1024_s42.glb")
 shutil.copy2(os.path.join(srcdir,A+"_generated.glb"),source)
 cfg=json.load(open(os.path.join(srcdir,"build_config.json")))
 cfg.update(source=source,output=os.path.join(d,"clean_blender.glb"),ao_path=os.path.join(d,"ao.png"),reuse_ao=False)
 cp=os.path.join(d,"build_config.json");json.dump(cfg,open(cp,"w"))
 blender=os.environ.get("BLENDER") or shutil.which("blender") or "/workspace/tools/blender-4.2.3-linux-x64/blender"
 subprocess.run([blender,"-b","--threads","2","--python-exit-code","1","--python",os.path.join(n,"blender_clean.py"),"--",cp],check=True)
 os.makedirs(os.path.join(root,"props_w3"),exist_ok=True)
 shutil.copy2(os.path.join(srcdir,"scale.json"),os.path.join(root,"props_w3_checkpoint.json"))
 # place.py uses a fixed outer-script root, so redirect it to this temporary build.
 place=os.path.join(n,"place.py")
 sys.path.insert(0,n)
 import place as placement
 placement.R=root
 camera=json.load(open(os.path.join(srcdir,"camera.json")))
 placement.place(A,camera)
 import regrade
 regrade.R=root
 regraded=regrade.regrade(A)
 from tidy import tidy as _unused
 projected_dir=os.path.join(srcdir,"projected_textures")
 if os.path.isdir(projected_dir):
  from common import read_glb,get_views,write_glb,tex_image_index
  pj,pb=read_glb(regraded);pv=get_views(pj,pb)
  pm=pj["materials"][0]
  for filename,info in [("albedo.jpg",pm["pbrMetallicRoughness"]["baseColorTexture"]),("emissive.jpg",pm["emissiveTexture"])]:
   pv[pj["images"][tex_image_index(pj,info)]["bufferView"]]=open(os.path.join(projected_dir,filename),"rb").read()
  write_glb(regraded,pj,pv)
 from tidy import tidy
 tidy(regraded,os.path.abspath(args.out))
 print("Built",os.path.abspath(args.out))
finally:
 shutil.rmtree(work,ignore_errors=True)
