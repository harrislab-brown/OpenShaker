"""Compare acceleration sweeps normalized by measured vertical acceleration.

Keep plot_SpiralFlexure_Acceleration.py beside this script.

Run:
    py plot_SpiralFlexure_Acceleration_Normalized.py
    py plot_SpiralFlexure_Acceleration_Normalized.py --no-show
"""
import argparse
from pathlib import Path

import numpy as np
import pandas as pd
import matplotlib.pyplot as plt

import plot_SpiralFlexure_Acceleration as original


def normalized_summary(path):
    summary = original.summarize(path)

    raw = pd.read_csv(
        path,
        usecols=["Freq", "Phase", "Channel", "Y", "Z"],
        encoding="utf-8-sig",
    )

    bath = raw[
        raw.Phase.eq("BATH_PAIR") & raw.Channel.isin([0, 2])
    ]
    # Mean of individual sensor RMS amplitudes, matching the planar mean.
    bath_vertical = (
        bath.groupby(["Freq", "Channel"]).Z.std(ddof=0)
        .unstack("Channel")
        .reindex(columns=[0, 2])
        .mean(axis=1, skipna=False)
    )

    shaker = raw[
        raw.Phase.eq("SHAKER_PAIR") & raw.Channel.eq(4)
    ]
    shaker_vertical = shaker.groupby("Freq").Y.std(ddof=0)

    # Original planar columns are sqrt(2) * RMS. Convert the measured
    # vertical RMS to the same convention before dividing.
    bath_denominator = np.sqrt(2) * bath_vertical.where(
        bath_vertical >= 0.001
    )
    shaker_denominator = np.sqrt(2) * shaker_vertical.where(
        shaker_vertical >= 0.001
    )

    summary["Bath_Normalized"] = summary.Bath / bath_denominator
    summary["Shaker_Normalized"] = summary.Shaker / shaker_denominator
    return summary


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--no-show", action="store_true")
    args = parser.parse_args()

    folder = Path(__file__).resolve().parent
    datasets = []

    for target, timestamp in original.RUNS.items():
        matches = list(folder.glob(
            f"{timestamp}*_{target}G_180F_0.0516kg_*.csv"
        ))
        if len(matches) != 1:
            parser.error(
                f"Expected one {target} g CSV starting with "
                f"{timestamp} beside this script."
            )
        print(f"Loading {matches[0].name}", flush=True)
        datasets.append((
            float(target),
            normalized_summary(matches[0]),
        ))

    datasets.sort(key=lambda item: item[0])
    observed = np.unique(np.concatenate([
        data.index.to_numpy() for _, data in datasets
    ]))
    grid = np.unique(np.r_[
        observed,
        np.arange(
            observed.min(),
            observed.max() + 0.001,
            original.FREQUENCY_STEP_HZ,
        ),
    ])

    fig, axes = plt.subplots(2, 2, figsize=(18, 11))
    full, transfer, zoom, distortion = axes.flat

    for (target, data), color in zip(datasets, original.COLORS):
        data = data.reindex(grid)
        label = f"{target:g} g target"
        rgb = np.array(plt.matplotlib.colors.to_rgb(color))
        shade = tuple(0.60 * rgb + 0.40)
        style = dict(marker="o", markersize=3, linewidth=1.8)

        for ax in (full, zoom):
            ax.plot(
                grid, data.Bath_Normalized,
                color=color, label=f"{label} bath", **style,
            )
            ax.plot(
                grid, data.Shaker_Normalized,
                color=shade, label=f"{label} shaker", **style,
            )

        transfer.plot(
            grid, data.Ratio.where(data.Ratio > 0),
            color=color, label=label, **style,
        )
        distortion.plot(
            grid, data.THD.where(data.THD > 0),
            color=color, label=label, **style,
        )

    full.set_title("Planar / measured vertical acceleration")
    zoom.set_title("Planar / measured vertical acceleration | 0–0.5")
    for ax in (full, zoom):
        ax.set_ylabel("Planar / vertical acceleration (dimensionless)")
        ax.set_ylim(bottom=0)
    zoom.set_ylim(0, 0.5)

    transfer.set_title("Planar transmissibility")
    transfer.set_ylabel("Mean bath planar / shaker planar")
    distortion.set_title("Bath Z harmonic distortion (H2–H5)")
    distortion.set_ylabel("THD (%)")
    for ax in (transfer, distortion):
        ax.set_yscale("log")

    for ax in axes.flat:
        ax.set_xlabel("Frequency (Hz)")
        ax.grid(True, which="both", alpha=0.22)
        handles, labels = ax.get_legend_handles_labels()
        if ax in (full, zoom):
            handles = handles[::2] + handles[1::2]
            labels = labels[::2] + labels[1::2]
        ax.legend(
            handles, labels, loc="upper center",
            bbox_to_anchor=(0.5, -0.20),
            ncol=2 if ax in (full, zoom) else 3,
            fontsize=9, frameon=False,
        )

    fig.suptitle(
        "Spiral flexure acceleration collapse | 180° | 0.0516 kg",
        fontsize=19, weight="bold",
    )
    fig.text(
        0.5, 0.032,
        "Bath normalization: mean bath planar / mean bath Z. "
        "Shaker normalization: shaker planar / shaker Y.\n"
        "Measured AC amplitudes are used; the RMS-to-peak factors cancel. "
        "Transmissibility and THD retain their original definitions.",
        ha="center", fontsize=10,
    )
    fig.subplots_adjust(
        top=0.89, bottom=0.21, hspace=0.95, wspace=0.24
    )

    output = folder / "PID" / "Spiral_Flexure_Acceleration_Normalized.png"
    output.parent.mkdir(exist_ok=True)
    fig.savefig(output, dpi=220, bbox_inches="tight")
    print(f"Saved {output}")
    if not args.no_show:
        plt.show()
    plt.close(fig)


if __name__ == "__main__":
    main()