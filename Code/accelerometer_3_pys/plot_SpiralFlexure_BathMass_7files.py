"""Compare seven bath masses for the 180-degree flexure. Put this file beside the CSVs.

Install: py -m pip install numpy pandas scipy matplotlib
Run:     py plot_SpiralFlexure_BathMass.py
Other runs: pass seven CSV paths in quotes as positional arguments.
"""
import argparse
from pathlib import Path
import re
import warnings

import numpy as np
import pandas as pd
from scipy.optimize import minimize_scalar
import matplotlib.pyplot as plt
from matplotlib.colors import to_rgb

RUNS = {
    '0.0516': '2026-11-09_16-50-40',
    '0.0567': '2026-11-09_17-06-34',
    '0.0791': '2026-11-09_17-44-23',
    '0.0949': '2026-11-09_17-30-35',
    '0.105': '2026-11-09_17-57-57',
    '0.2898': '2026-11-03_16-23-18',
    '0.4866': '2026-11-03_16-37-39',
}
COLORS = ('#005EA8', '#AF4B00', '#007965', '#783D9B', '#A52C49', '#555555', '#806500')
FREQUENCY_STEP_HZ = 5
ZOOM_G = 0.5


def spectrum(block, freq):
    t = block.Timestamp.to_numpy(dtype=float, copy=True)
    t -= t[0]
    z = block.Z.to_numpy(dtype=float)
    duration = t[-1]
    dt = np.diff(t)
    bad = np.full(5, np.nan)
    if len(t) < 100 or duration * freq < 10 or dt.max() > 1.5*np.median(dt):
        return bad
    span = max(.5, .01*freq)
    lo, hi = max(.01, freq-span), freq+span
    if 5*hi >= .95*(len(t)-1)/(2*duration):
        return bad
    regular = np.linspace(0, duration, len(t))
    bins = np.fft.rfftfreq(len(t), duration/(len(t)-1))
    candidates = np.flatnonzero((bins >= lo) & (bins <= hi))
    if not len(candidates):
        return bad
    fft = np.abs(np.fft.rfft(np.interp(regular, t, z-z.mean())*np.hanning(len(t))))
    seed = bins[candidates[np.argmax(fft[candidates])]]
    t -= duration/2
    baseline = [np.ones(len(t)), t/duration]

    def design(f, count):
        phase = 2*np.pi*f*t[:, None]*np.arange(1, count+1)
        return np.column_stack([*baseline, np.sin(phase), np.cos(phase)])

    def loss(f):
        matrix = design(f, 1)
        residual = z-matrix@np.linalg.lstsq(matrix, z, rcond=None)[0]
        return residual@residual

    fit = minimize_scalar(loss, bounds=(max(lo, seed-.7/duration),
                                         min(hi, seed+.7/duration)), method='bounded')
    if not fit.success:
        return bad
    coefficients, _, rank, _ = np.linalg.lstsq(design(fit.x, 5), z, rcond=None)
    return np.hypot(coefficients[2:7], coefficients[7:12])/np.sqrt(2) if rank == 12 else bad


def summarize(path):
    cols = ['Timestamp_us', 'Freq', 'Drive_Amp', 'Channel', 'X', 'Y', 'Z',
            'Phase', 'Window_Start_us', 'Window_End_us']
    data = pd.read_csv(path, usecols=cols, encoding='utf-8-sig')
    if data.empty or not np.isfinite(data.drop(columns='Phase').to_numpy(dtype=float)).all():
        raise ValueError(f'{path.name}: empty file or invalid numeric data.')
    rows = []
    for freq, group in data.groupby('Freq'):
        values = {}
        valid = True
        for phase, channels in [('BATH_PAIR', (0, 2)), ('SHAKER_PAIR', (0, 4))]:
            block = group[group.Phase.eq(phase)]
            starts, ends = block.Window_Start_us.unique(), block.Window_End_us.unique()
            if (set(block.Channel) != set(channels) or len(starts) != 1 or len(ends) != 1
                    or not block.Timestamp_us.between(starts[0], ends[0], inclusive='left').all()
                    or np.ptp(block.Drive_Amp.to_numpy()) > 1e-7):
                valid = False
                break
            for channel in channels:
                sensor = block[block.Channel.eq(channel)].copy()
                if len(sensor) < 20 or (np.diff(sensor.Timestamp_us) <= 0).any():
                    valid = False
                    break
                sensor['Timestamp'] = sensor.Timestamp_us/1e6
                values[phase, channel] = sensor
        if not valid:
            warnings.warn(f'{path.name[:19]}: incomplete or invalid capture at {freq:g} Hz.')
            rows.append((freq, np.nan, np.nan, np.nan, np.nan))
            continue
        baths = [values['BATH_PAIR', ch] for ch in (0, 2)]
        shaker = values['SHAKER_PAIR', 4]
        bath = np.mean([np.linalg.norm(b[['X', 'Y']].std(ddof=0)) for b in baths])
        base = np.linalg.norm(shaker[['X', 'Z']].std(ddof=0))
        ratio = bath/base if base >= .001 and np.ptp(group.Drive_Amp.to_numpy()) <= 1e-7 else np.nan
        harmonics = np.mean([spectrum(b, freq) for b in baths], axis=0)
        thd = 100*np.linalg.norm(harmonics[1:])/harmonics[0] if harmonics[0] >= .001 else np.nan
        rows.append((freq, np.sqrt(2)*bath, np.sqrt(2)*base, ratio, thd))
    return pd.DataFrame(rows, columns=['Frequency', 'Bath', 'Shaker', 'Ratio', 'THD']).set_index('Frequency')


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('csv', nargs='*', type=Path)
    parser.add_argument('--no-show', action='store_true')
    args = parser.parse_args()
    paths = args.csv
    if not paths:
        folder = Path(__file__).resolve().parent
        for mass, run in RUNS.items():
            matches = list(folder.glob(f'{run}*_1.0G_180F_{mass}kg_*.csv'))
            if len(matches) != 1:
                parser.error(f'Expected one {mass} kg CSV starting with {run} beside the script. '
                             f'You can also pass all {len(RUNS)} CSV paths explicitly.')
            paths.append(matches[0])
    if len(paths) != len(RUNS):
        parser.error(f'Provide exactly {len(RUNS)} CSV paths.')
    by_mass = {}
    for path in paths:
        path = path.resolve()
        match = re.search(r'_1(?:\.0+)?G_180F_([0-9]+(?:\.[0-9]+)?)kg_', path.name, re.I)
        if not match:
            parser.error(f'Expected a 1 g, 180-degree CSV with a mass tag: {path.name}')
        mass = float(match.group(1))
        if mass <= 0 or mass in by_mass:
            parser.error(f'Expected one run per positive bath mass: {path.name}')
        by_mass[mass] = path
    masses = sorted(by_mass)
    paths = [by_mass[mass] for mass in masses]
    dates = {path.name[:10] for path in paths}
    title = 'Spiral flexure bath mass comparison | 180° | 1 g target'
    if all(re.fullmatch(r'\d{4}-\d{2}-\d{2}', date) for date in dates):
        title += ' | ' + ' & '.join(sorted(dates))
    datasets = []
    for path in paths:
        print(f'Loading {path.name}', flush=True)
        datasets.append(summarize(path))
    observed = np.unique(np.concatenate([s.index.to_numpy() for s in datasets]))
    grid = np.unique(np.r_[observed, np.arange(observed.min(), observed.max()+.001, FREQUENCY_STEP_HZ)])
    fig, axs = plt.subplots(2, 2, figsize=(18, 11))
    full, transfer, zoom, distortion = axs.flat
    for path, mass, data, color in zip(paths, masses, datasets, COLORS):
        label = f'{mass:g} kg'
        data = data.reindex(grid)
        if mass == 0.2898 and path.name.startswith('2026-11-03_16-23-18'):
            # Omit the bad shaker readings and the ratios that depend on them.
            data.loc[data.index.isin([155, 160]), ['Shaker', 'Ratio']] = np.nan
        if mass == 0.4866 and path.name.startswith('2026-11-03_16-37-39'):
            data.loc[data.index == 270, ['Shaker', 'Ratio']] = np.nan
        shade = tuple(.60*np.array(to_rgb(color))+.40)
        style = dict(marker='o', markersize=3, linewidth=1.8)
        for ax in (full, zoom):
            ax.plot(grid, data.Bath, color=color, label=f'{label} bath mean', **style)
            ax.plot(grid, data.Shaker, color=shade, label=f'{label} base shaker', **style)
        transfer.plot(grid, data.Ratio.where(data.Ratio > 0), color=color, label=label, **style)
        distortion.plot(grid, data.THD.where(data.THD > 0), color=color, label=label, **style)
    for ax in (full, zoom):
        ax.set_ylabel('Planar sine-equivalent peak (g)')
        ax.set_ylim(bottom=0)
    full.set_ylim(0, 3)
    zoom.set_ylim(0, ZOOM_G)
    full.set_title('Absolute planar acceleration')
    zoom.set_title(f'Absolute planar acceleration | 0–{ZOOM_G:g} g')
    transfer.set_title('Planar transmissibility')
    transfer.set_ylabel('Mean bath planar / shaker planar')
    distortion.set_title('Bath Z harmonic distortion (H2–H5)')
    distortion.set_ylabel('THD (%)')
    for ax in (transfer, distortion):
        ax.set_yscale('log')
    for ax in axs.flat:
        ax.set_xlabel('Frequency (Hz)')
        ax.grid(True, which='both', alpha=.22)
        handles, labels = ax.get_legend_handles_labels()
        if ax in (full, zoom):
            # Matplotlib fills columns top to bottom. Group the alternating
            # bath/shaker entries by source while retaining mass order.
            handles = handles[::2] + handles[1::2]
            labels = labels[::2] + labels[1::2]
        ax.legend(handles, labels, loc='upper center', bbox_to_anchor=(.5, -.20),
                  ncol=2 if ax in (full, zoom) else 3, fontsize=9, frameon=False)
    fig.suptitle(title, fontsize=19, weight='bold')
    fig.text(.5, .032, 'Planar sine-equivalent peak = √2 × AC RMS. Bath uses X/Y; shaker uses X/Z. '
             'Lighter shades are shaker curves.\n'
             'THD uses the two bath Z spectra averaged by harmonic amplitude. '
             'Transmissibility compares sequential captures at fixed drive.',
             ha='center', fontsize=10)
    fig.subplots_adjust(top=.89, bottom=.21, hspace=.95, wspace=.24)
    output = paths[0].parent/'PID'/'Spiral_Flexure_BathMass_180deg.png'
    output.parent.mkdir(exist_ok=True)
    fig.savefig(output, dpi=220, bbox_inches='tight')
    print(f'Saved {output}')
    if not args.no_show:
        plt.show()


if __name__ == '__main__':
    main()
