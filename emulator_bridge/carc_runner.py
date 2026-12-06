"""Run one resumable Cobaya MCMC chain and checkpoint on Slurm advance notice."""

import argparse
import signal
import sys
from pathlib import Path

_stop_requested = False
_stopped_early = False


def request_stop(signum, frame):
    global _stop_requested
    _stop_requested = True
    print("Slurm stop notice received; waiting for a safe sampling point.", flush=True)


def check_stop(sampler):
    """Called after accepted samples, outside signal handlers and file writes."""
    global _stopped_early
    if _stop_requested and not sampler.converged:
        sampler.collection.out_update()
        sampler.write_checkpoint()
        sampler.max_samples = sampler.n()
        _stopped_early = True
        print("Samples and checkpoint saved; stopping for resubmission.", flush=True)


def write_covmat(root, params, path):
    """Weighted covariance of the sampled parameters in <root>.*.txt (Cobaya format)."""
    import glob

    import numpy as np

    files = sorted(glob.glob(f"{root}.[0-9]*.txt"))
    if not files:
        print(f"No chains at {root}; using the config proposal widths.", flush=True)
        return None
    with open(files[0]) as f:
        header = f.readline().lstrip("#").split()
    data = np.vstack([np.loadtxt(f, ndmin=2) for f in files])
    sampled = [p for p, v in params.items() if isinstance(v, dict) and "prior" in v]
    names = [p for p in sampled if p in header]
    x = data[:, [header.index(p) for p in names]]
    cov = np.atleast_2d(np.cov(x, rowvar=False, aweights=data[:, header.index("weight")]))
    Path(path).parent.mkdir(parents=True, exist_ok=True)
    np.savetxt(path, cov, header=" ".join(names))
    print(f"Proposal covariance from {len(files)} file(s) of {root}: {path}", flush=True)
    return str(path)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("config", type=Path)
    parser.add_argument("--output", required=True)
    parser.add_argument("--packages-path", required=True)
    parser.add_argument("--models-path")
    parser.add_argument("--emulator-path")
    parser.add_argument("--seed", type=int)
    parser.add_argument("--class-dir", help="class_public folder with a classy built for this env")
    parser.add_argument("--covmat-from", help="Chain root (e.g. an emulator run) whose posterior "
                        "covariance seeds the MCMC proposal; ignored if its files are missing")
    args = parser.parse_args()
    signal.signal(signal.SIGUSR1, request_stop)

    from cobaya.run import run
    from cobaya.yaml import yaml_load_file

    info = yaml_load_file(str(args.config))
    if set(info.get("sampler", {})) != {"mcmc"}:
        parser.error("This runner supports only the single-process mcmc sampler")
    options = info["sampler"]["mcmc"] or {}
    if options.get("callback_function"):
        parser.error("An existing callback_function cannot be replaced safely")
    options.update(callback_every=1, output_every="30s",
                   callback_function='import_module("emulator_bridge.carc_runner").check_stop')
    if args.seed is not None:
        options["seed"] = args.seed
    info["sampler"]["mcmc"] = options
    for name, settings in info.get("theory", {}).items():
        if name.endswith("SegmentedEmulator"):
            settings = settings or {}
            if args.models_path:
                settings["models_path"] = args.models_path
            if args.emulator_path:
                settings["emulator_path"] = args.emulator_path
            info["theory"][name] = settings
        if name.endswith("CosmoClass") and args.class_dir:
            info["theory"][name] = {**(settings or {}), "class_dir": args.class_dir}
    if args.covmat_from and not options.get("covmat"):
        covmat = write_covmat(args.covmat_from, info["params"], args.output + ".proposal.covmat")
        if covmat:
            options["covmat"] = covmat
    _, sampler = run(info, output=args.output, packages_path=args.packages_path,
                     resume=True, no_mpi=True)
    # A final checkpoint also records convergence or completed burn-in correctly.
    sampler.collection.out_update()
    sampler.write_checkpoint()
    return 75 if _stopped_early and not sampler.converged else 0


if __name__ == "__main__":
    # The callback is imported by module name; share its state with the handler.
    from emulator_bridge.carc_runner import main as run_main

    sys.exit(run_main())
