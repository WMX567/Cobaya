# Run on CARC

Run everything from the `home directory of the project`.

## 1. Install (once)

```bash
bash emulator_bridge/create_env_carc.sh            # add --resume if interrupted
```

This creates the `cobaya-emulator` env and builds serial PolyChord 1.20.1 with
four format-string fixes needed by newer gfortran (the build prints
`Patched PolyChord runtime formats (4 fixes ...)`). Then, after step 2, install
the likelihood data once:

```bash
bash emulator_bridge/install_data_carc.sh
```

## 2. Set up each terminal

```bash
unset LD_PRELOAD
conda activate cobaya-emulator
export COBAYA_CONDA_ENV=cobaya-emulator
export COBAYA_PYTHON="$CONDA_PREFIX/bin/python"
export COBAYA_SAMPLER=polychord
export COBAYA_MODELS=/real/path/to/models     # not a placeholder
```

`$COBAYA_MODELS` must contain `{TT,EE,TE,PhiPhi}/{0_3000,3000_6000,6000_9000}/best.pt`:

```bash
ls "$COBAYA_MODELS"/{TT,EE,TE,PhiPhi}/{0_3000,3000_6000,6000_9000}/best.pt
```

The Emulator project is expected at `../Emulator`; otherwise set `EMULATOR_DIR`.

## 3. Rebuild PolyChord (after updating the install script)

```bash
export POLYCHORD_CC=$CC POLYCHORD_CXX=$CXX POLYCHORD_FC=$FC
bash emulator_bridge/install_polychord_carc.sh
```

## 4. Submit

```bash
bash emulator_bridge/submit_carc.sh all        # planck, act, act_planck
# bash emulator_bridge/submit_carc.sh all --account=YOUR_ACCOUNT
```

Each dataset runs as its own 10-hour job. Replace `all` with `planck`, `act`
or `act_planck` to submit one. Sampler settings live in
`emulator_bridge/configs/<dataset>_polychord.yaml`.

## 5. Monitor, resume, restart

```bash
squeue --me
tail -f emulator_bridge/logs/<dataset>-JOBID.out
```

Results go to `emulator_bridge/chains/<dataset>_polychord*`.

- **Resume** after a timeout: resubmit the same command with the same
  `COBAYA_MODELS` and `EMULATOR_DIR`. Changing either gives
  `Old and new run information not compatible!`.
- **Restart from scratch** (cancel running jobs first):

  ```bash
  rm -rf emulator_bridge/chains/{planck,act,act_planck}_polychord*
  ```

- Or keep old results and write to a new prefix: `export COBAYA_RUN_TAG=v2`.

`low EE multipole out of range, rejecting point` warnings are expected for
extreme prior draws (high `tau_reio` / `A_s`) and are harmless.

## 6. CLASS chains (exact spectra, for comparison with the emulator)

The `CLASS` branch replaces the emulator with CLASS-PT from CosmoCLASS, using the
same settings as `CosmoCLASS/call_class.py` (only `l_max_scalars` is lowered to
the likelihood's lmax + 500). Set up each terminal as in step 2, then:

```bash
# Build classy for this env once (a private copy in emulator_bridge/class_build;
# CosmoCLASS itself is not modified):
COSMOCLASS_DIR=/scratch1/mengxiwu/CosmoCLASS bash emulator_bridge/build_classy_carc.sh

# Submit: 4 independent MCMC chains (job array), 16 threads each, auto-requeue
# every 48 h until R-1 < 0.02:
bash emulator_bridge/submit_class_carc.sh planck
```

- The MCMC proposal starts from the emulator posterior covariance in
  `emulator_bridge/chains/<dataset>_polychord.1.txt`. Copy the emulator chains
  there first (or set `COBAYA_COVMAT_FROM=<chain root>`).
- Output: `emulator_bridge/chains/<dataset>_class_mcmc_c{1..4}.*`; logs
  `emulator_bridge/logs/class-<dataset>-JOB_TASK.out`.
- Options: `COBAYA_NCHAINS` (4), `COBAYA_CLASS_CPUS` (16),
  `COBAYA_SAMPLER=polychord` (single serial PolyChord job; usually too slow with CLASS).
- Plot (CLASS is overlaid automatically as dashed red lines):
  `python emulator_bridge/plot_triangle.py --chains emulator_bridge/chains --datasets planck`
