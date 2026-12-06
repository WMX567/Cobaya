"""Triangle plots of the emulator PolyChord chains (getdist).

Usage:
    python emulator_bridge/plot_triangle.py --chains path/to/chains --out emulator_bridge/plots
    # CLASS chains (<dataset>_class_mcmc_c*.1.txt or <dataset>_class_polychord.1.txt)
    # found in --chains (or --class-chains) are overlaid as dashed red lines.
"""

import argparse
import glob
from pathlib import Path

import numpy as np

import matplotlib
matplotlib.use("Agg")
from getdist import MCSamples, loadMCSamples, plots

PARAMS = ["omega_b", "omega_cdm", "h", "tau_reio", "n_s", "ln_A_s_1e10",
          "m_ncdm", "N_ur", "log10_G_eff_nu"]
LABELS = {
    "omega_b": r"\Omega_b h^2", "omega_cdm": r"\Omega_c h^2", "h": "h",
    "tau_reio": r"\tau", "n_s": "n_s", "ln_A_s_1e10": r"\log(10^{10} A_s)",
    "m_ncdm": r"m_\nu\,[\mathrm{eV}]", "N_ur": r"N_\mathrm{ur}",
    "log10_G_eff_nu": r"\log_{10} G_\mathrm{eff}",
}
# Prior ranges (make_configs.py) so KDEs treat the prior edges correctly.
RANGES = {"omega_b": (0.015, 0.03), "omega_cdm": (0.09, 0.15), "h": (0.4, 1.0),
          "tau_reio": (0.02, 0.2), "n_s": (0.85, 1.05), "ln_A_s_1e10": (2.5, 3.5),
          "m_ncdm": (0.0001, 1.5), "N_ur": (1.0, 4.0), "log10_G_eff_nu": (-7.0, -0.5)}
DATASETS = {"planck": "Planck 2018", "act": "ACT DR6"}
COLORS = {"planck": "#1f3fbf", "act": "#d62728", "class": "#d62728"}


def load(root, label):
    s = loadMCSamples(str(root), settings={"ignore_rows": 0, "smooth_scale_2D": 0.4,
                                           "smooth_scale_1D": 0.4})
    for p, lab in LABELS.items():
        if s.paramNames.parWithName(p):
            s.paramNames.parWithName(p).label = lab
    s.label = label
    return s


def load_class(folder, dataset, label):
    """CLASS run: independent MCMC chains (30% burn-in each) or a PolyChord run."""
    files = sorted(glob.glob(str(folder / f"{dataset}_class_mcmc_c*.1.txt")))
    if not files:
        root = folder / f"{dataset}_class_polychord"
        return load(root, label) if Path(f"{root}.1.txt").exists() else None
    with open(files[0]) as f:
        header = f.readline().lstrip("#").split()
    chains = [np.loadtxt(f, ndmin=2) for f in files]
    names = [p for p in PARAMS if p in header]
    s = MCSamples(samples=[c[:, [header.index(p) for p in names]] for c in chains],
                  weights=[c[:, 0] for c in chains], loglikes=[c[:, 1] for c in chains],
                  names=names, labels=[LABELS[p] for p in names], label=label,
                  ranges={p: RANGES[p] for p in names},
                  ignore_rows=0.3, settings={"smooth_scale_2D": 0.4, "smooth_scale_1D": 0.4})
    print(f"{label}: {len(files)} chains, R-1 = {s.getGelmanRubin():.3f}")
    return s


def triangle(samples, colors, styles, title, out, params=PARAMS):
    g = plots.get_subplot_plotter(width_inch=9)
    g.settings.legend_fontsize = 13
    g.settings.axes_labelsize = 13
    g.settings.alpha_filled_add = 0.85
    filled = [st == "filled" for st in styles]
    g.triangle_plot(samples, params, filled=filled, contour_colors=colors,
                    contour_ls=["-" if f else "--" for f in filled],
                    contour_lws=[1.2 if f else 1.6 for f in filled],
                    legend_loc="upper right")
    g.fig.suptitle(title, fontsize=16, y=1.03)
    g.fig.savefig(str(out), bbox_inches="tight", dpi=150)
    print("wrote", out)


def main():
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--chains", type=Path, required=True, help="Directory with <dataset>_polychord.1.txt")
    ap.add_argument("--class-chains", type=Path, help="Optional directory with CLASS chains, same roots")
    ap.add_argument("--datasets", nargs="+", default=list(DATASETS), choices=list(DATASETS))
    ap.add_argument("--out", type=Path, default=Path("emulator_bridge/plots"))
    args = ap.parse_args()
    args.out.mkdir(parents=True, exist_ok=True)

    emu = {}
    for ds in args.datasets:
        name = DATASETS[ds]
        root = args.chains / f"{ds}_polychord"
        if not Path(f"{root}.1.txt").exists():
            print("skip", ds, "(no chain)")
            continue
        emu[ds] = load(root, f"Emulator ({name})")
        samples, colors, styles = [emu[ds]], [COLORS[ds] if ds == "planck" else "#1f3fbf"], ["filled"]
        exact = load_class(args.class_chains or args.chains, ds, f"CLASS ({name})")
        if exact is not None:
            samples.append(exact)
            colors.append(COLORS["class"])
            styles.append("line")
        triangle(samples, colors, styles, name, args.out / f"triangle_{ds}.pdf")
        triangle(samples, colors, styles, name, args.out / f"triangle_{ds}.png")
        print(emu[ds].getTable(limit=1, paramList=PARAMS).tableTex())

    if len(emu) > 1:
        ss = list(emu.values())
        for ext in ("pdf", "png"):
            triangle(ss, [COLORS[d] for d in emu], ["filled"] * len(ss),
                     "Emulator: Planck vs ACT", args.out / f"triangle_planck_vs_act.{ext}")


if __name__ == "__main__":
    main()
