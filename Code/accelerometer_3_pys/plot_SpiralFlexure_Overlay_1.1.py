"""Overlay four spiral-flexure sweeps in a four-panel comparison (version 1.1).

Install: py -m pip install numpy pandas matplotlib scipy
Run:     py plot_SpiralFlexure_Overlay_1.1.py
Folder:  py plot_SpiralFlexure_Overlay_1.1.py --folder "C:/data/flexures"
Files:   You can also pass four CSV paths directly. Keep the original filenames
         with their _120F_, _180F_, _270F_, and _360F_ angle tags.
Add --no-show to save without opening a window. No other plotting script needed.

With no paths, look beside this script, then in the working folder. Choose the
newest sweep timestamp per angle if multiple candidates exist; print the choices.
If no complete set is found, open a four-file picker. CSV_FILES below can pin
specific files instead of automatic selection. Original CSVs are never edited.

Output: PID/Spiral_Flexures_1g_10_17_2026_overlay_v1.1.png beside the input files,
or beside this script if the inputs are in different folders. --output overrides.

METHOD: bath planar = mean of the two INDIVIDUAL sensor magnitudes,
  [sqrt(var(X0)+var(Y0)) + sqrt(var(X2)+var(Y2))]/2, from BATH_PAIR only.
Shaker planar = sqrt(var(X4)+var(Z4)) from SHAKER_PAIR only, because its Y
axis is physical vertical. Variances use ddof=0, removing DC/gravity offsets.
This equals sqrt(mean((X-mean(X))**2 + (Y-mean(Y))**2)) for each bath sensor.
Bath 1 from SHAKER_PAIR is not pooled into the bath mean. There is no waveform
averaging or phase cancellation. Transmissibility = bath planar / shaker planar,
dimensionless, comparing sequential captures at the same commanded amplitude.
Both absolute-acceleration panels display sqrt(2) TIMES these RMS magnitudes:
SINE-EQUIVALENT PEAK acceleration in g, NOT RMS. This does not extract actual
waveform maxima: for nonsinusoidal or elliptical/circular motion the instantaneous
vector peak need not equal sqrt(2) times its RMS. Transmissibility is unchanged
by this common scaling. The lower-left panel repeats all eight curves at 0-0.2 g.
The 1 g in the title is TARGET PEAK VERTICAL acceleration.
Missing/invalid captures and weak denominators are gaps, never zero or invented
points. Multiple attempts/windows at one frequency are not averaged together.

Angle colors match across panels. In the acceleration panel each shaker curve
uses a lighter shade of its bath curve. All eight data curves are solid.

Bottom right: bath Z harmonic distortion H2-H5 (%) for each flexure, with the
same arm-angle colors. Fit fundamental and H2-H5 to raw device timestamps,
including DC and trend; fit f0 close to commanded frequency to limit leakage.
Average the TWO sensors' amplitudes separately AT EACH harmonic before computing
100*norm([H2,H3,H4,H5])/H1. Never average their time-domain signals, which could
cancel when out of phase. Same method as plot_1.5.1_A3Win.py, included here so
this script is standalone. THD excludes broadband noise and harmonics above H5.
THD is omitted if timing, record length, bandwidth or fundamental is unsuitable.
"""
import argparse
import datetime
from pathlib import Path
import re
import sys
import warnings

import numpy as np
import pandas as pd
from scipy.optimize import minimize_scalar
import matplotlib
if '--no-show' in sys.argv:
    matplotlib.use('Agg')
import matplotlib.pyplot as plt
from matplotlib.colors import to_rgb


# -------------------------- USER SETTINGS --------------------------
ARM_ANGLES = (120, 180, 270, 360)
# Leave blank to find files automatically. To pin a run, enter its filename
# or full Windows path, e.g. 120: r'C:\data\..._120F_...csv'.
CSV_FILES = {120: '', 180: '', 270: '', 360: ''}
TARGET_PEAK_G = 1.0
TEST_DATE_LABEL = '11_3_2026 0.30kg'   # Label requested for this comparison image.
FREQUENCY_STEP_HZ = 5.0         # Set to the frequency increment of your sweeps.
SHAKER_VERTICAL_AXIS = 'Y'      # Wall-facing shaker: planar X/Z; bath planar X/Y.
MIN_SAMPLES = 20
MIN_SHAKER_PLANAR_G = 0.001     # Omit ratios below this denominator; never clamp.
DRIVE_TOLERANCE = 1e-7
SHAKER_LIGHTENING = 0.40        # Mix source color with 40% white.
DPI = 240
ZOOM_MAX_G = 0.6
RMS_TO_SINE_PEAK = np.sqrt(2.0)
THD_MAX_HARMONIC = 5
THD_MAX_GAP_FACTOR = 1.5
THD_MIN_FUNDAMENTAL_RMS_G = 0.001
COLORS = {120: '#005EA8', 180: '#C05700', 270: '#007D70', 360: '#7B3FA1'}
# -------------------------------------------------------------------


def angle_from_filename(path):
    match = re.search(r'_(120|180|270|360)F_', Path(path).name, re.I)
    if not match:
        raise ValueError(f'Cannot read arm angle from {Path(path).name}; '
                         'keep its _120F_, _180F_, _270F_, or _360F_ tag.')
    return int(match.group(1))


def group_files(paths):
    result = {}
    for item in paths:
        path = Path(item).expanduser().resolve()
        if not path.is_file():
            raise ValueError(f'CSV not found: {path}')
        angle = angle_from_filename(path)
        if angle in result:
            raise ValueError(f'Two files were selected for {angle} degrees. Select one per angle.')
        result[angle] = path
    missing = set(ARM_ANGLES)-set(result)
    if missing:
        raise ValueError(f'Missing CSVs for arm angles {sorted(missing)}.')
    return result


def run_timestamp(path):
    try:
        stamp = datetime.datetime.strptime(path.name[:19], '%Y-%m-%d_%H-%M-%S').timestamp()
    except ValueError:
        stamp = path.stat().st_mtime
    return stamp, path.stat().st_mtime_ns, path.name


def find_in_folder(folder):
    folder = Path(folder).expanduser().resolve()
    if not folder.is_dir():
        raise ValueError(f'Input folder does not exist: {folder}')
    chosen = {}
    for angle in ARM_ANGLES:
        if CSV_FILES.get(angle):
            path = Path(CSV_FILES[angle]).expanduser()
            chosen[angle] = path if path.is_absolute() else folder/path
            continue
        candidates = [p for p in folder.glob('*.csv')
                      if re.search(rf'_{angle}F_', p.name, re.I) and '_vibecheck_sweep_' in p.name]
        if candidates:
            chosen[angle] = max(candidates, key=run_timestamp)
            if len(candidates) > 1:
                print(f'{angle} degrees: {len(candidates)} candidates; using newest run timestamp.')
    return group_files(chosen.values()) if len(chosen)==len(ARM_ANGLES) else None


def resolve_files(args):
    if args.csvs and args.folder:
        raise ValueError('Use four CSV paths or --folder, rather than both.')
    if args.csvs:
        return group_files(args.csvs)
    folders = [args.folder] if args.folder else [Path(__file__).resolve().parent, Path.cwd()]
    for folder in dict.fromkeys(folders):
        found = find_in_folder(folder)
        if found is not None:
            return found
    if args.folder or args.no_show:
        raise ValueError('No complete set found. Put one CSV per angle in the input folder, '
                         'or supply four CSV paths.')
    import tkinter as tk
    from tkinter import filedialog
    root = tk.Tk()
    root.withdraw()
    try:
        paths = filedialog.askopenfilenames(title='Select four spiral-flexure CSVs: 120, 180, 270, 360 degrees',
                                          filetypes=[('CSV files', '*.csv')])
    finally:
        root.destroy()
    if not paths:
        raise ValueError('No CSVs selected.')
    return group_files(paths)


def load_csv(path):
    required = ['Timestamp', 'Freq', 'Drive_Amp', 'Channel', 'X', 'Y', 'Z', 'Phase']
    optional = ['Step', 'Timestamp_us', 'Window_Start_us', 'Window_End_us']
    data = pd.read_csv(path, usecols=lambda c: c.strip() in required+optional,
                       encoding='utf-8-sig')
    data.columns = data.columns.str.strip()
    missing = set(required)-set(data.columns)
    if missing or data.empty:
        raise ValueError(f'{path.name}: empty CSV or missing columns {sorted(missing)}.')
    for col in data.columns.difference(['Phase']):
        data[col] = pd.to_numeric(data[col], errors='raise')
        if not np.isfinite(data[col]).all():
            raise ValueError(f'{path.name}: non-finite values in {col}.')
    if (data.Freq <= 0).any() or (data.Channel % 1 != 0).any():
        raise ValueError(f'{path.name}: invalid frequency/channel values.')
    valid = ((data.Phase.eq('BATH_PAIR') & data.Channel.isin([0, 2])) |
             (data.Phase.eq('SHAKER_PAIR') & data.Channel.isin([0, 4])))
    if not valid.all():
        raise ValueError(f'{path.name}: unexpected channel or phase; paired-capture CSVs are required.')
    if 'Timestamp_us' in data:
        if not np.allclose(data.Timestamp, data.Timestamp_us/1e6, rtol=0, atol=1e-6):
            raise ValueError(f'{path.name}: Timestamp and Timestamp_us disagree.')
        data['Timestamp'] = data.Timestamp_us/1e6
    return data


def validate_frequency(group):
    for phase, pair in [('BATH_PAIR', {0, 2}), ('SHAKER_PAIR', {0, 4})]:
        block = group[group.Phase.eq(phase)]
        if set(block.Channel) != pair:
            return f'{phase} missing a sensor'
        for col in ('Step', 'Window_Start_us', 'Window_End_us'):
            if col in block and block[col].nunique() != 1:
                return f'multiple {col} values; refusing to pool attempts'
        if block.Drive_Amp.max()-block.Drive_Amp.min() > DRIVE_TOLERANCE:
            return f'drive changed within {phase}'
        for ch, sensor in block.groupby('Channel', sort=False):
            if len(sensor) < MIN_SAMPLES:
                return f'{phase} channel {ch:g} has too few samples'
            if (np.diff(sensor.Timestamp.to_numpy()) <= 0).any():
                return f'{phase} channel {ch:g} has repeated/backward timestamps'
        if {'Window_Start_us','Window_End_us'} <= set(block.columns):
            start, end = block.Window_Start_us.iloc[0], block.Window_End_us.iloc[0]
            us = block.Timestamp.to_numpy()*1e6
            if end <= start or (us < start-.01).any() or (us >= end+.01).any():
                return f'{phase} has invalid capture bounds'
    return ''


def planar_rms(sensor, axes):
    # ddof=0 matches the PID and individual-sweep plotting scripts.
    return float(np.linalg.norm(sensor[list(axes)].std(ddof=0).to_numpy()))


def harmonic_spectrum(sensor, axis, commanded_frequency):
    """Return RMS amplitudes H1..H5 and fitted f0, or NaNs with a reason."""
    invalid = np.full(THD_MAX_HARMONIC, np.nan)
    if len(sensor) < 100:
        return invalid, np.nan, 'insufficient samples'
    t = sensor.Timestamp.to_numpy(dtype=float)
    t = t-t[0]
    y = sensor[axis].to_numpy(dtype=float)
    dt = np.diff(t)
    duration = t[-1]
    if duration*commanded_frequency < 10 or (dt <= 0).any():
        return invalid, np.nan, 'short or nonmonotonic record'
    if dt.max() > THD_MAX_GAP_FACTOR*np.median(dt):
        return invalid, np.nan, 'sample gap'
    measured_rate = (len(t)-1)/duration
    span = max(.5, commanded_frequency*.01)
    lo, hi = max(.01, commanded_frequency-span), commanded_frequency+span
    if THD_MAX_HARMONIC*hi >= .95*measured_rate/2:
        return invalid, np.nan, 'insufficient bandwidth for all five harmonics'
    # FFT interpolation supplies only a seed; fit the original sample timestamps.
    regular = np.linspace(0, duration, len(t))
    spectrum = np.abs(np.fft.rfft(np.interp(regular,t,y-y.mean())*np.hanning(len(t))))
    bins = np.fft.rfftfreq(len(t), d=duration/(len(t)-1))
    eligible = np.flatnonzero((bins >= lo) & (bins <= hi))
    if not len(eligible):
        return invalid, np.nan, 'no fundamental search bins'
    seed = bins[eligible[np.argmax(spectrum[eligible])]]
    centered = t-duration/2
    nuisance = np.column_stack((np.ones(len(t)), centered/duration))
    y0 = y-nuisance@np.linalg.lstsq(nuisance,y,rcond=None)[0]
    def objective(frequency):
        angle = 2*np.pi*frequency*centered
        design = np.column_stack((nuisance,np.sin(angle),np.cos(angle)))
        residual = y0-design@np.linalg.lstsq(design,y0,rcond=None)[0]
        return float(residual@residual)
    lower, upper = max(lo,seed-.7/duration), min(hi,seed+.7/duration)
    fit = minimize_scalar(objective,bounds=(lower,upper),method='bounded',
                          options={'xatol':1e-7})
    if not fit.success:
        return invalid, np.nan, 'fundamental fit failed'
    f0 = float(fit.x)
    columns = [nuisance[:,0],nuisance[:,1]]
    for harmonic in range(1,THD_MAX_HARMONIC+1):
        angle = 2*np.pi*harmonic*f0*centered
        columns.extend([np.sin(angle),np.cos(angle)])
    design = np.column_stack(columns)
    coefficients, _, rank, _ = np.linalg.lstsq(design,y,rcond=None)
    if rank != design.shape[1]:
        return invalid, f0, 'rank-deficient harmonic fit'
    amplitudes = np.hypot(coefficients[2::2],coefficients[3::2])/np.sqrt(2)
    if amplitudes[0] < THD_MIN_FUNDAMENTAL_RMS_G:
        return invalid, f0, 'weak fundamental'
    return amplitudes, f0, ''


def thd_percent(amplitudes):
    if not np.isfinite(amplitudes).all() or amplitudes[0] < THD_MIN_FUNDAMENTAL_RMS_G:
        return np.nan
    return float(100*np.linalg.norm(amplitudes[1:])/amplitudes[0])


def summarize(data, angle, shaker_vertical='Y'):
    rows = []
    shaker_axes = ''.join(axis for axis in 'XYZ' if axis != shaker_vertical)
    for freq, group in data.groupby('Freq', sort=True):
        row = dict(Freq=float(freq), Bath_Planar=np.nan, Shaker_Planar=np.nan,
                   Planar_Transmissibility=np.nan, Bath_THD_Pct=np.nan)
        error = validate_frequency(group)
        if error:
            warnings.warn(f'{angle} degrees, {freq:g} Hz omitted: {error}', stacklevel=2)
        else:
            bath = group[group.Phase.eq('BATH_PAIR')]
            shaker = group[group.Phase.eq('SHAKER_PAIR') & group.Channel.eq(4)]
            bath_rms = np.mean([planar_rms(bath[bath.Channel.eq(ch)], 'XY') for ch in (0,2)])
            shaker_rms = planar_rms(shaker, shaker_axes)
            row.update(Bath_Planar=bath_rms, Shaker_Planar=shaker_rms)
            if group.Drive_Amp.max()-group.Drive_Amp.min() > DRIVE_TOLERANCE:
                warnings.warn(f'{angle} degrees, {freq:g} Hz: unequal drive between captures; ratio omitted.', stacklevel=2)
            elif shaker_rms >= MIN_SHAKER_PLANAR_G:
                row['Planar_Transmissibility'] = bath_rms/shaker_rms
            spectra = []
            for ch in (0,2):
                amplitudes, _, reason = harmonic_spectrum(bath[bath.Channel.eq(ch)],'Z',freq)
                if reason:
                    warnings.warn(f'{angle} degrees, {freq:g} Hz, bath channel {ch}: '
                                  f'THD unavailable ({reason}).', stacklevel=2)
                spectra.append(amplitudes)
            row['Bath_THD_Pct'] = thd_percent(np.mean(spectra,axis=0))
        rows.append(row)
    return pd.DataFrame(rows).set_index('Freq')


def frequency_grid(summaries, files):
    observed = np.unique(np.concatenate([s.index.to_numpy() for s in summaries.values()]))
    bounds = []
    for path in files.values():
        match = re.search(r'_sweep_([\d.]+)-([\d.]+)Hz_', path.name)
        if match:
            bounds.extend(float(x) for x in match.groups())
    low, high = min([observed.min(), *bounds]), max([observed.max(), *bounds])
    if FREQUENCY_STEP_HZ <= 0:
        raise ValueError('FREQUENCY_STEP_HZ must be positive.')
    regular = np.arange(low, high+FREQUENCY_STEP_HZ*.01, FREQUENCY_STEP_HZ)
    return np.unique(np.concatenate([regular, observed]))


def lighter(color):
    rgb = np.array(to_rgb(color))
    return tuple(rgb+(1-rgb)*SHAKER_LIGHTENING)


def create_figure(summaries, grid, shaker_vertical='Y'):
    fig, axes = plt.subplots(2,2,figsize=(20,15))
    full, transfer, zoom, thd = axes.flat
    fig.suptitle(f'Spiral flexures | {TARGET_PEAK_G:g} g acceleration | {TEST_DATE_LABEL}',
                 fontsize=23, weight='bold', y=.975)
    fig.text(.5,.94, 'Comparison of 120\N{DEGREE SIGN}, 180\N{DEGREE SIGN}, 270\N{DEGREE SIGN}, and 360\N{DEGREE SIGN} arms',
             ha='center', fontsize=13, color='#444444')
    handles = {full:([],[]), zoom:([],[])}
    for angle in ARM_ANGLES:
        values = summaries[angle].reindex(grid)
        style = dict(linestyle='-', marker='o', markersize=3, linewidth=2)
        bath_peak = RMS_TO_SINE_PEAK*values.Bath_Planar
        shaker_peak = RMS_TO_SINE_PEAK*values.Shaker_Planar
        for ax in (full,zoom):
            bath_lines,shaker_lines = handles[ax]
            bath_lines.append(ax.plot(grid,bath_peak,color=COLORS[angle],
                                      label=f'{angle}\N{DEGREE SIGN} bath mean',**style)[0])
            shaker_lines.append(ax.plot(grid,shaker_peak,color=lighter(COLORS[angle]),
                                        label=f'{angle}\N{DEGREE SIGN} base shaker',**style)[0])
        ratio = values.Planar_Transmissibility.where(values.Planar_Transmissibility > 0)
        transfer.plot(grid,ratio,color=COLORS[angle],label=f'{angle}\N{DEGREE SIGN} arms',**style)
        distortion = values.Bath_THD_Pct.where(values.Bath_THD_Pct > 0)
        thd.plot(grid,distortion,color=COLORS[angle],label=f'{angle}\N{DEGREE SIGN} arms',**style)
    full.set_title('Absolute planar acceleration — full range',fontsize=16,pad=14)
    zoom.set_title(f'Absolute planar acceleration — 0–{ZOOM_MAX_G:g} g',fontsize=16,pad=14)
    for ax in (full,zoom):
        ax.set_ylabel('Planar sine-equivalent peak acceleration (g)',fontsize=12)
        ax.set_ylim(bottom=0)
    zoom.set_ylim(0,ZOOM_MAX_G)
    transfer.set_title('Planar transmissibility',fontsize=16,pad=14)
    transfer.set_ylabel('Mean bath planar / base-shaker planar (log scale)',fontsize=12)
    transfer.set_yscale('log')
    thd.set_title(f'Bath Z harmonic distortion (H2–H{THD_MAX_HARMONIC})',fontsize=16,pad=14)
    thd.set_ylabel('THD (% of fundamental amplitude; log scale)',fontsize=12)
    thd.set_yscale('log')
    for ax in axes.flat:
        ax.set_xlabel('Frequency (Hz)', fontsize=12)
        ax.set_xlim(grid.min(), grid.max())
        ax.grid(True, which='major', color='#DDE2E6', linewidth=.7)
        ax.grid(True, which='minor', color='#EEF0F2', linewidth=.5)
        ax.tick_params(labelsize=11)
        for side in ('top','right'):
            ax.spines[side].set_visible(False)
    # Identical source/shade legends under both acceleration panels.
    for ax in (full,zoom):
        bath_lines,shaker_lines = handles[ax]
        ax.legend(handles=bath_lines+shaker_lines,loc='upper center',
                  bbox_to_anchor=(.5,-.16),ncol=2,fontsize=10.5,frameon=False,
                  handlelength=3,columnspacing=2.5)
    for ax in (transfer,thd):
        ax.legend(loc='upper center',bbox_to_anchor=(.5,-.16),ncol=2,
                  fontsize=10.5,frameon=False,handlelength=3,columnspacing=2.5)
    shaker_axes = '/'.join(a for a in 'XYZ' if a != shaker_vertical)
    fig.text(.5,.067,
             f'Planar acceleration is sine-equivalent peak = √2 × AC RMS, not RMS or measured waveform maximum. '
             f'The {TARGET_PEAK_G:g} g target is peak vertical acceleration.\n'
             f'Bath: mean of two X/Y planar magnitudes. Shaker: {shaker_axes} planar magnitude ({shaker_vertical} is vertical). '
             'Lighter curves show the base shaker.\n'
             f'Bath Z THD uses mean per-harmonic amplitudes from both sensors, H2–H{THD_MAX_HARMONIC} relative to H1; '
             'noise and higher harmonics excluded.\n'
             'Transmissibility compares sequential captures at fixed commanded drive. Missing/invalid frequencies are left as gaps.',
             ha='center',va='center',fontsize=10,color='#444444',linespacing=1.6)
    fig.subplots_adjust(left=.065,right=.98,top=.88,bottom=.24,wspace=.22,hspace=.80)
    return fig


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument('csvs', nargs='*', help='Four paired CSVs with arm-angle tags in their names.')
    parser.add_argument('--folder', type=Path, help='Folder containing the four sweeps.')
    parser.add_argument('--output', type=Path, help='Output PNG path.')
    parser.add_argument('--no-show', action='store_true')
    parser.add_argument('--shaker-vertical-axis', choices=list('XYZ'), default=SHAKER_VERTICAL_AXIS)
    args = parser.parse_args(argv)
    try:
        files = resolve_files(args)
        summaries = {}
        for angle in ARM_ANGLES:
            path = files[angle]
            target = re.search(r'_([\d.]+)G_', path.name)
            if target and not np.isclose(float(target.group(1)), TARGET_PEAK_G, rtol=0, atol=1e-8):
                raise ValueError(f'{path.name}: target does not match TARGET_PEAK_G={TARGET_PEAK_G:g}.')
            print(f'Loading {angle} degrees: {path}', flush=True)
            data = load_csv(path)
            summaries[angle] = summarize(data, angle, args.shaker_vertical_axis)
            del data   # Process large CSVs one at a time.
        grid = frequency_grid(summaries, files)
        for angle, summary in summaries.items():
            missing = grid[~np.isin(grid, summary.index[summary.Bath_Planar.notna()])]
            print(f'{angle} degrees: {summary.Bath_Planar.notna().sum()} valid frequencies'
                  + (f'; gaps at {", ".join(f"{x:g}" for x in missing)} Hz' if len(missing) else ''))
        parents = {p.parent for p in files.values()}
        folder = next(iter(parents)) if len(parents)==1 else Path(__file__).resolve().parent
        output = args.output or folder/'PID'/f'Spiral_Flexures_{TARGET_PEAK_G:g}g_{TEST_DATE_LABEL}_overlay_v1.1.png'
        output = output.expanduser().resolve()
        output.parent.mkdir(parents=True, exist_ok=True)
        fig = create_figure(summaries, grid, args.shaker_vertical_axis)
        fig.savefig(output, dpi=DPI, facecolor='white')
        print(f'Saved: {output}')
        if not args.no_show:
            plt.show()
        plt.close(fig)
        return 0
    except (OSError, ValueError, ImportError) as error:
        print(f'Error: {error}', file=sys.stderr)
        return 1


if __name__ == '__main__':
    sys.exit(main())
