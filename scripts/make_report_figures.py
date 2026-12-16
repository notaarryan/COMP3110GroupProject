#!/usr/bin/env python3
"""Build the report tables and figures from the evaluation results.

Run from anywhere:

    py scripts/make_report_figures.py [--output results/report]

It scores LHDiff (the production defaults) and a plain-diff baseline on
dataset/provided and dataset/new, then writes into the output folder:

  tables (CSV and Markdown)
    table_overall            Total / Correct / Incorrect / Accuracy, tool vs diff
    table_by_change_type     accuracy per change type (our dataset only)
    table_error_breakdown    change / spurious / eliminate counts
    table_worst_files        the 10 files with the most incorrect lines

  figures (PDF for the report, PNG for a quick look), one IEEE column wide
    fig_tool_vs_diff, fig_accuracy_by_type, fig_error_breakdown,
    fig_accuracy_vs_threshold

"Diff" is the plain-diff baseline from scripts/evaluate.py (difflib on the
raw lines): identical lines are mapped, everything else counts as deleted.
It is the same baseline as results/summary.json and the README. "Tool" is the full
pipeline with the defaults in the code, scored by scorer.py. Everything
is recomputed on each run, so rerun it if the numbers change. The threshold
chart reads results/tuning_trials.csv (Nand's sweep). The tool numbers are
also checked against results/final.csv and a warning is printed if they differ.

Needs matplotlib (the only third-party dependency): py -m pip install matplotlib
"""
from __future__ import annotations

import argparse
import csv
import re
import sys
from pathlib import Path
from typing import TYPE_CHECKING, Optional, Sequence

if TYPE_CHECKING:
    from matplotlib.axes import Axes
    from matplotlib.figure import Figure

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(ROOT / 'scripts'))

try:
    import matplotlib
    matplotlib.use('Agg')
    import matplotlib.pyplot as plt
except ImportError:
    sys.exit('matplotlib is required: py -m pip install matplotlib')

from evaluate import baseline_method
from tuning_eval import Evaluator, Settings
from scorer import Score, score_mapping

DATASETS = [('Provided', ROOT / 'dataset/provided'), ('New', ROOT / 'dataset/new')]
TYPE_NAMES = {'datastruct': 'Data struct.', 'rename': 'Rename', 'reorder': 'Reorder',
              'split': 'Split', 'wrap': 'Wrap'}
BLUE, ORANGE = '#0072B2', '#E69F00'          # tool, diff
ERROR_COLORS = {'change': '#D55E00', 'spurious': '#CC79A7', 'eliminate': '#009E73'}
COLUMN = 3.45                                 # IEEE column width in inches

#: (dataset label, "<xml>:v<N>" key, method "Tool" or "Diff", score)
ScoreRow = tuple[str, str, str, Score]


# ---------------------------------------------------------------- scoring

def score_all() -> tuple[list[ScoreRow], Settings]:
    """Return rows: dict(dataset, file, method, Score) for tool and diff."""
    settings = Settings()
    engine = Evaluator('difflib', max_k=settings.k, cache=False)
    rows: list[ScoreRow] = []
    for label, root in DATASETS:
        tool = {r['file']: r for r in engine.evaluate(root, settings)}
        for key, pair, _ in engine.prepare(root):
            t = tool[key]
            rows.append((label, key, 'Tool',
                         Score(t['correct'], t['change'], t['spurious'], t['eliminate'])))
            rows.append((label, key, 'Diff', score_mapping(
                pair.expected, baseline_method(pair.old_path, pair.new_path))))
    return rows, settings


def total(rows: list[ScoreRow], method: str, datasets: Optional[Sequence[str]] = None,
          types: Optional[Sequence[str]] = None) -> Score:
    """Sum the scores of one method, optionally limited to datasets and change types."""
    out = Score()
    for label, key, m, score in rows:
        if m != method:
            continue
        if datasets and label not in datasets:
            continue
        if types and change_type(key) not in types:
            continue
        out += score
    return out


def change_type(key: str) -> Optional[str]:
    """The change type of one of our tests from its key (split03.xml:v2 -> split)."""
    match = re.match(r'([a-z]+)\d+\.xml', key)
    return match.group(1) if match else None


def check_against_final(rows: list[ScoreRow]) -> None:
    """Warn if the tool's per-pair counts differ from results/final.csv."""
    path = ROOT / 'results/final.csv'
    if not path.exists():
        return
    saved: dict[tuple[str, str], tuple[int, ...]] = {}
    with path.open() as handle:
        for r in csv.DictReader(handle):
            if r['file'] != 'TOTAL':
                saved[(r['dataset'].split('/')[-1].capitalize(), r['file'])] = tuple(
                    int(r[c]) for c in ('correct', 'change', 'spurious', 'eliminate'))
    live = {(l, k): (s.correct, s.change, s.spurious, s.eliminate)
            for l, k, m, s in rows if m == 'Tool'}
    bad = [k for k in live if saved.get(k) != live[k]]
    if bad or set(saved) != set(live):
        print(f'WARNING: tool results differ from results/final.csv in {len(bad)} rows '
              '(final.csv may be out of date)')
    else:
        print(f'Tool results match results/final.csv ({len(live)} rows).')


# ----------------------------------------------------------------- tables

def pct(score: Score) -> str:
    """Accuracy as a string with two decimals."""
    return f'{score.percent_correct:.2f}'


def write_table(out: Path, name: str, header: list[str], body: list[list[object]]) -> None:
    """Write one table as CSV and as a Markdown table."""
    with (out / f'{name}.csv').open('w', newline='') as handle:
        writer = csv.writer(handle)
        writer.writerow(header)
        writer.writerows(body)
    lines = ['| ' + ' | '.join(header) + ' |', '|' + '|'.join('---' for _ in header) + '|']
    lines += ['| ' + ' | '.join(str(c) for c in row) + ' |' for row in body]
    (out / f'{name}.md').write_text('\n'.join(lines) + '\n')


def tables(rows: list[ScoreRow], out: Path) -> None:
    """Write the four report tables."""
    groups = [('Provided', ['Provided']), ('New', ['New']), ('Combined', ['Provided', 'New'])]
    body: list[list[object]] = []
    for name, sets in groups:
        row: list[object] = [name]
        for method in ('Tool', 'Diff'):
            s = total(rows, method, sets)
            row += [s.total, s.correct, s.total - s.correct, pct(s)]
        body.append(row)
    write_table(out, 'table_overall',
                ['Dataset', 'Tool total', 'Tool correct', 'Tool incorrect', 'Tool accuracy (%)',
                 'Diff total', 'Diff correct', 'Diff incorrect', 'Diff accuracy (%)'], body)

    body = []
    for key, name in TYPE_NAMES.items():
        t, d = total(rows, 'Tool', ['New'], [key]), total(rows, 'Diff', ['New'], [key])
        body.append([name, t.total, t.correct, pct(t), d.correct, pct(d)])
    write_table(out, 'table_by_change_type',
                ['Change type', 'Labeled lines', 'Tool correct', 'Tool accuracy (%)',
                 'Diff correct', 'Diff accuracy (%)'], body)

    body = []
    for name, sets in groups:
        for method in ('Tool', 'Diff'):
            s = total(rows, method, sets)
            body.append([name, method, s.total, s.change, s.spurious, s.eliminate,
                         s.total - s.correct])
    write_table(out, 'table_error_breakdown',
                ['Dataset', 'Method', 'Labeled lines', 'Change', 'Spurious', 'Eliminate',
                 'Incorrect'], body)

    tool = sorted(((l, k, s) for l, k, m, s in rows if m == 'Tool'),
                  key=lambda r: (-(r[2].total - r[2].correct), r[2].percent_correct, r[1]))
    body = [[i, l, k.replace('.xml:v', ' v'), s.total, s.total - s.correct, pct(s),
             s.change, s.spurious, s.eliminate] for i, (l, k, s) in enumerate(tool[:10], 1)]
    write_table(out, 'table_worst_files',
                ['Rank', 'Dataset', 'File and version', 'Labeled lines', 'Incorrect',
                 'Accuracy (%)', 'Change', 'Spurious', 'Eliminate'], body)


# ---------------------------------------------------------------- figures

def style() -> None:
    """The figures' shared matplotlib style (serif, small fonts, no top/right spines)."""
    plt.rcParams.update({
        'font.family': 'serif', 'font.serif': ['STIXGeneral', 'Times New Roman', 'DejaVu Serif'],
        'mathtext.fontset': 'stix', 'font.size': 7, 'axes.labelsize': 7.5,
        'axes.titlesize': 7.5, 'xtick.labelsize': 6.5, 'ytick.labelsize': 6.5,
        'legend.fontsize': 6.5, 'axes.linewidth': 0.6, 'xtick.major.width': 0.6,
        'ytick.major.width': 0.6, 'axes.spines.top': False, 'axes.spines.right': False,
        'pdf.fonttype': 42, 'ps.fonttype': 42, 'savefig.dpi': 300,
    })


def save(fig: Figure, out: Path, name: str) -> None:
    """Save `fig` as out/name.pdf and out/name.png, then close it."""
    fig.savefig(out / f'{name}.pdf', bbox_inches='tight', pad_inches=0.02)
    fig.savefig(out / f'{name}.png', bbox_inches='tight', pad_inches=0.02)
    plt.close(fig)


def grouped_bars(ax: Axes, categories: list[str],
                 series: list[tuple[str, list[float], str]], labels_fmt: str = '{:.1f}') -> None:
    """Two bar series side by side per category, labelled with their values."""
    width = 0.38
    for i, (name, values, color) in enumerate(series):
        xs = [x + (i - 0.5) * width for x in range(len(categories))]
        bars = ax.bar(xs, values, width, label=name, color=color, linewidth=0)
        for bar, value in zip(bars, values):
            ax.text(bar.get_x() + bar.get_width() / 2, value + 1, labels_fmt.format(value),
                    ha='center', va='bottom', fontsize=5.5)
    ax.set_xticks(range(len(categories)), categories)
    ax.set_ylim(0, 112)
    ax.set_yticks(range(0, 101, 20))
    ax.set_ylabel('Accuracy (%)')
    ax.legend(frameon=False, loc='lower left', ncol=2, bbox_to_anchor=(0, 1.0),
              handlelength=1, columnspacing=1, borderaxespad=0.2)


def fig_tool_vs_diff(rows: list[ScoreRow], out: Path) -> None:
    """Accuracy of the tool and plain diff per dataset."""
    groups = [('Provided', ['Provided']), ('New', ['New']), ('Combined', ['Provided', 'New'])]
    fig, ax = plt.subplots(figsize=(COLUMN, 1.9))
    grouped_bars(ax, [g for g, _ in groups], [
        ('Tool (LHDiff)', [total(rows, 'Tool', s).percent_correct for _, s in groups], BLUE),
        ('Diff only', [total(rows, 'Diff', s).percent_correct for _, s in groups], ORANGE)])
    save(fig, out, 'fig_tool_vs_diff')


def fig_accuracy_by_type(rows: list[ScoreRow], out: Path) -> None:
    """Accuracy per change type of our dataset, tool vs diff."""
    keys = list(TYPE_NAMES)
    fig, ax = plt.subplots(figsize=(COLUMN, 1.9))
    grouped_bars(ax, [TYPE_NAMES[k] for k in keys], [
        ('Tool (LHDiff)', [total(rows, 'Tool', ['New'], [k]).percent_correct for k in keys], BLUE),
        ('Diff only', [total(rows, 'Diff', ['New'], [k]).percent_correct for k in keys], ORANGE)])
    save(fig, out, 'fig_accuracy_by_type')


def fig_error_breakdown(rows: list[ScoreRow], out: Path) -> None:
    """Incorrect lines by error type, tool vs diff, per dataset."""
    groups = [('Provided', ['Provided']), ('New', ['New']), ('Combined', ['Provided', 'New'])]
    fig, ax = plt.subplots(figsize=(COLUMN, 2.0))
    xs: list[int] = []
    labels: list[str] = []
    for gi, (name, sets) in enumerate(groups):
        for mi, method in enumerate(('Tool', 'Diff')):
            x = gi * 3 + mi
            s = total(rows, method, sets)
            bottom = 0.0
            for kind in ('change', 'spurious', 'eliminate'):
                value = 100.0 * getattr(s, kind) / s.total
                ax.bar(x, value, 0.8, bottom=bottom, color=ERROR_COLORS[kind],
                       label=kind.capitalize() if (gi, mi) == (0, 0) else None, linewidth=0)
                bottom += value
            ax.text(x, bottom + 0.4, f'{bottom:.1f}', ha='center', va='bottom', fontsize=5.5)
            xs.append(x)
            labels.append(method)
        ax.text(gi * 3 + 0.5, -0.17, name, ha='center', va='top', fontsize=6.5,
                transform=ax.get_xaxis_transform())
    ax.set_xticks(xs, labels)
    ax.tick_params(axis='x', length=2)
    ax.set_ylabel('Incorrect lines (% of labeled)')
    ax.set_ylim(0, ax.get_ylim()[1] * 1.08)
    ax.legend(frameon=False, loc='lower left', ncol=3, bbox_to_anchor=(0, 1.0),
              handlelength=1, columnspacing=1, borderaxespad=0.2)
    save(fig, out, 'fig_error_breakdown')


def fig_threshold(out: Path) -> None:
    """Accuracy on the provided set against the match threshold (tuning sweep)."""
    path = ROOT / 'results/tuning_trials.csv'
    points: list[tuple[float, float]] = []
    with path.open() as handle:
        for r in csv.DictReader(handle):
            if r['stage'] == 'sensitivity' and r['axis'] == 'threshold' and r['file'] == 'TOTAL':
                points.append((float(r['threshold']), float(r['accuracy'])))
    points.sort()
    xs, ys = zip(*points)
    best = max(points, key=lambda p: p[1])
    fig, ax = plt.subplots(figsize=(COLUMN, 1.9))
    ax.plot(xs, ys, color=BLUE, marker='o', markersize=3, linewidth=1)
    ax.axvline(0.45, color='0.45', linestyle='--', linewidth=0.7)
    ax.annotate('kept: 0.45', (0.45, min(ys)), xytext=(0.43, min(ys) + 1.5), ha='right',
                fontsize=6, color='0.3')
    ax.annotate(f'best: {best[0]:.2f}', best, xytext=(best[0] + 0.03, best[1] + 0.6),
                fontsize=6, color='0.3')
    ax.set_xlabel('Match threshold')
    ax.set_ylabel('Accuracy on provided (%)')
    ax.set_ylim(min(ys) - 3, max(ys) + 3)
    save(fig, out, 'fig_accuracy_vs_threshold')


# ------------------------------------------------------------------- main

def main() -> None:
    """Score everything, check against final.csv, write the tables and figures."""
    parser = argparse.ArgumentParser(description=__doc__.split('\n\n')[0])
    parser.add_argument('--output', type=Path, default=ROOT / 'results/report')
    args = parser.parse_args()
    out = args.output
    out.mkdir(parents=True, exist_ok=True)

    rows, settings = score_all()
    check_against_final(rows)
    style()
    tables(rows, out)
    fig_tool_vs_diff(rows, out)
    fig_accuracy_by_type(rows, out)
    fig_error_breakdown(rows, out)
    fig_threshold(out)

    print(f'Settings: {settings}')
    for method in ('Tool', 'Diff'):
        for name, sets in (('Provided', ['Provided']), ('New', ['New']),
                           ('Combined', ['Provided', 'New'])):
            s = total(rows, method, sets)
            print(f'{method:4} {name:9} {s.correct}/{s.total} ({s.percent_correct:.2f}%)')
    print(f'Wrote tables and figures to {out}')


if __name__ == '__main__':
    main()
