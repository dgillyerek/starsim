#!/bin/bash
# eval_one.sh glb outdir [extra eval flags]
R3=/workspace/starsim-99/turrets/round_r4/xenovir_turret_spine
cd /workspace/starsim-99
.venv/bin/python $R3/eval_turret_r2.py xenovir_turret_spine "$1" "$2" $3 2>&1 | grep -E "HERO|TURN|RIG|Error|Trace"
