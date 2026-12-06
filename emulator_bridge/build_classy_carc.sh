#!/usr/bin/env bash
# Build the CosmoCLASS (CLASS-PT, self-interacting neutrino) Python extension for the
# Cobaya environment, in a private copy so the CosmoCLASS data-generation tree and its
# multinest build are left untouched.
#
# Usage (from the Cobaya root, with the cobaya env active):
#   export COSMOCLASS_DIR=/scratch1/mengxiwu/CosmoCLASS
#   bash emulator_bridge/build_classy_carc.sh
# Result: emulator_bridge/class_build/class_public/python/classy*.so
set -eo pipefail
COBAYA_DIR="$(cd -- "$(dirname -- "${BASH_SOURCE[0]}")/.." && pwd)"
SRC="${COSMOCLASS_DIR:-/scratch1/mengxiwu/CosmoCLASS}/class_public"
DEST="${CLASS_DIR:-$COBAYA_DIR/emulator_bridge/class_build/class_public}"
if [[ ! -f "$SRC/Makefile" || ! -f "$SRC/python/classy.pyx" ]]; then
    echo "No CLASS source at $SRC; set COSMOCLASS_DIR to the CosmoCLASS root." >&2
    exit 2
fi
if [[ -z "${CONDA_PREFIX:-}" ]]; then
    source "${CONDA_SH:-$(conda info --base)/etc/profile.d/conda.sh}"
    conda activate "${COBAYA_CONDA_ENV:-cobaya-emulator}"
fi
PY="${COBAYA_PYTHON:-$CONDA_PREFIX/bin/python}"
echo "Environment: $CONDA_PREFIX; Python: $PY"
echo "Source: $SRC"
echo "Build copy: $DEST"

# OpenBLAS (CLASS-PT links it) and an old-style Cython for this classy.pyx.
conda install -y --override-channels -c conda-forge openblas 'cython<3'
CC="${CC:-$(command -v x86_64-conda-linux-gnu-gcc || command -v gcc)}"
OPENBLAS="$CONDA_PREFIX/lib/libopenblas.so"
[[ -f "$OPENBLAS" ]] || { echo "Missing $OPENBLAS" >&2; exit 2; }

set -u
mkdir -p -- "$DEST"
# Copy sources only; build products from the original machine must not be reused.
rsync -a --delete --exclude build/ --exclude '*.o' --exclude '*.so' --exclude libclass.a \
    --exclude class.dSYM/ --exclude 'python/classy.c' --exclude 'python/build/' \
    -- "$SRC/" "$DEST/"
# Point the hard-coded multinest paths at this environment.
sed -i "s|/home1/mengxiwu/.conda/envs/multinest|$CONDA_PREFIX|g" "$DEST/python/setup.py"

cd -- "$DEST"
make clean
# __CLASSDIR__ is compiled in, so build in the final location.
make -j "${SLURM_CPUS_PER_TASK:-8}" libclass.a CC="$CC" OPENBLAS="$OPENBLAS" PYTHON="$PY"
cd python
CC="$CC" LDSHARED="$CC -shared" "$PY" setup.py build_ext --inplace --force
cd -- "$COBAYA_DIR"
"$PY" - "$DEST/python" <<'EOF'
import sys
from pathlib import Path
sys.path.insert(0, sys.argv[1])
import classy
assert Path(classy.__file__).resolve().parent == Path(sys.argv[1]).resolve(), classy.__file__
print("classy OK:", classy.__file__)
EOF
echo "Done. Submit with: bash emulator_bridge/submit_class_carc.sh planck"
