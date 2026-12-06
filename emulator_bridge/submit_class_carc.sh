#!/usr/bin/env bash
# Submit chains that use exact CLASS-PT spectra (CosmoCLASS) instead of the emulator.
#
# Usage: bash emulator_bridge/submit_class_carc.sh [planck|act|act_planck|all] [sbatch options...]
#
# Default: one serial PolyChord job with COBAYA_CLASS_CPUS (4) OpenMP threads for
#   CLASS, 48 h per allocation; resubmit the same command to resume from the native
#   resume files. Output: emulator_bridge/chains/<dataset>_class_polychord.*
# COBAYA_SAMPLER=mcmc: COBAYA_NCHAINS (4) independent MCMC chains as a Slurm job
#   array (same CPUs each), automatic checkpoint + requeue until R-1 < 0.02. The
#   proposal starts from the emulator posterior covariance
#   (emulator_bridge/chains/<dataset>_polychord).
#   Output: emulator_bridge/chains/<dataset>_class_mcmc_c{1..N}.*
set -euo pipefail
PROJECT_DIR="$(cd -- "$(dirname -- "${BASH_SOURCE[0]}")/.." && pwd)"
export COBAYA_DIR="$PROJECT_DIR"
export COBAYA_THEORY=class
export COBAYA_CONDA_ENV="${COBAYA_CONDA_ENV:-cobaya-emulator}"
export CLASS_DIR="${CLASS_DIR:-$PROJECT_DIR/emulator_bridge/class_build/class_public}"
if ! compgen -G "$CLASS_DIR/python/classy*.so" >/dev/null; then
    echo "No classy built in $CLASS_DIR/python. Run first:" >&2
    echo "  COSMOCLASS_DIR=/scratch1/mengxiwu/CosmoCLASS bash emulator_bridge/build_classy_carc.sh" >&2
    exit 2
fi
DATASET="${1:-planck}"
if (( $# )); then shift; fi
case "$DATASET" in
    planck|act|act_planck) DATASETS=("$DATASET") ;;
    all) DATASETS=(planck act act_planck) ;;
    *) echo "Usage: bash emulator_bridge/submit_class_carc.sh [planck|act|act_planck|all] [sbatch options...]" >&2; exit 2 ;;
esac
SAMPLER="${COBAYA_SAMPLER:-polychord}"
CPUS="${COBAYA_CLASS_CPUS:-4}"
NCHAINS="${COBAYA_NCHAINS:-4}"
mkdir -p -- "$PROJECT_DIR/emulator_bridge/logs"
for dataset in "${DATASETS[@]}"; do
    case "$SAMPLER" in
        mcmc)
            # Earlier notice than the emulator run: one CLASS point can take minutes.
            JOB_ID="$(sbatch --parsable --chdir="$PROJECT_DIR" --export=ALL,COBAYA_STOP_GRACE_SECONDS=840 \
                --job-name="class-$dataset" --array="1-$NCHAINS" \
                --cpus-per-task="$CPUS" --mem=16G --time=48:00:00 --signal=B:USR1@900 \
                --output="$PROJECT_DIR/emulator_bridge/logs/class-${dataset}-%A_%a.out" \
                "$@" "$PROJECT_DIR/emulator_bridge/run_carc.sh" "$dataset")" ;;
        polychord)
            JOB_ID="$(sbatch --parsable --chdir="$PROJECT_DIR" --export=ALL \
                --job-name="class-pc-$dataset" \
                --cpus-per-task="$CPUS" --mem=16G --time=48:00:00 \
                --output="$PROJECT_DIR/emulator_bridge/logs/class-pc-${dataset}-%j.out" \
                "$@" "$PROJECT_DIR/emulator_bridge/run_polychord_carc.sh" "$dataset")" ;;
        *) echo "COBAYA_SAMPLER must be mcmc or polychord" >&2; exit 2 ;;
    esac
    echo "$dataset ($SAMPLER, CLASS): job $JOB_ID"
done
