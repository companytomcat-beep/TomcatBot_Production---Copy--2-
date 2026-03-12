"""Build rolling digest from trade_execution_audit.csv across backtest runs."""

from __future__ import annotations

import argparse
from pathlib import Path
from typing import List

import pandas as pd
from pandas.errors import EmptyDataError


def collect_audit_files(output_root: Path, limit_runs: int) -> List[Path]:
    run_dirs = [p for p in output_root.iterdir() if p.is_dir()]
    run_dirs = sorted(run_dirs, key=lambda p: p.stat().st_mtime, reverse=True)
    files: List[Path] = []
    for run in run_dirs[: max(1, limit_runs)]:
        f = run / "trade_execution_audit.csv"
        if f.exists():
            files.append(f)
    return files


def build_digest(files: List[Path]) -> pd.DataFrame:
    if not files:
        return pd.DataFrame()
    parts = []
    for f in files:
        try:
            df = pd.read_csv(f)
        except EmptyDataError:
            continue
        except Exception:
            continue
        if df.empty:
            continue
        df["run_id"] = f.parent.name
        parts.append(df)
    if not parts:
        return pd.DataFrame()
    return pd.concat(parts, ignore_index=True)


def render_md(df: pd.DataFrame) -> str:
    if df.empty:
        return "# Execution Audit Digest\n\nNo trade_execution_audit.csv files found.\n"

    out = ["# Execution Audit Digest", ""]
    total = len(df)
    out.append(f"- Total audited trades: {total}")
    if "symbol" in df.columns:
        out.append(f"- Symbols covered: {df['symbol'].nunique()}")
    out.append("")

    if "sl_distance_pips" in df.columns and "spread_at_entry" in df.columns:
        sl = pd.to_numeric(df["sl_distance_pips"], errors="coerce")
        spread = pd.to_numeric(df["spread_at_entry"], errors="coerce")
        ratio = spread / sl.replace(0, pd.NA)
        out.append("## SL/Spread Health")
        out.append("")
        out.append(f"- Mean SL distance (pips): {sl.mean(skipna=True):.4f}")
        out.append(f"- Mean spread at entry: {spread.mean(skipna=True):.6f}")
        out.append(f"- Spread >= 30% of SL: {(ratio >= 0.30).mean(skipna=True) * 100:.2f}%")
        out.append(f"- SL < 2x spread: {(sl < (spread * 2)).mean(skipna=True) * 100:.2f}%")
        out.append("")

    if "reason_codes" in df.columns:
        out.append("## Top Reason Codes")
        out.append("")
        reasons = (
            df["reason_codes"]
            .astype(str)
            .str.split("|")
            .explode()
            .str.strip()
            .replace("", pd.NA)
            .dropna()
            .value_counts()
            .head(20)
        )
        out.append("| Reason | Count |")
        out.append("|---|---:|")
        for reason, count in reasons.items():
            out.append(f"| {reason} | {int(count)} |")
        out.append("")

    return "\n".join(out)


def main() -> int:
    parser = argparse.ArgumentParser(description="Build execution audit digest")
    parser.add_argument("--output-root", default="backtest/output", help="Backtest output root directory")
    parser.add_argument("--runs", type=int, default=20, help="Number of latest runs to scan")
    parser.add_argument("--out-dir", default="runtime/reports", help="Digest output directory")
    args = parser.parse_args()

    output_root = Path(args.output_root)
    out_dir = Path(args.out_dir)
    out_dir.mkdir(parents=True, exist_ok=True)

    files = collect_audit_files(output_root, limit_runs=max(1, args.runs))
    df = build_digest(files)

    csv_path = out_dir / "execution_audit_digest_latest.csv"
    md_path = out_dir / "execution_audit_digest_latest.md"
    df.to_csv(csv_path, index=False, encoding="utf-8")
    md_path.write_text(render_md(df), encoding="utf-8")

    print(f"Digest CSV: {csv_path}")
    print(f"Digest MD:  {md_path}")
    print(f"Rows: {len(df)}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
