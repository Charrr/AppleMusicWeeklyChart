"""Read the batched snapshots produced by PlayCountExporter.scpt."""

import csv
import re
from pathlib import Path


def read_ids_and_played_counts_from_csv(file_path, id_col="ID", play_col="Played Count"):
    counts = {}
    with open(file_path, encoding="utf-8-sig", newline="") as file:
        rows = csv.DictReader(file, strict=True)
        if not {id_col, play_col}.issubset(rows.fieldnames or []):
            raise ValueError(f"{file_path}: expected columns {id_col!r} and {play_col!r}")
        for row in rows:
            pid = row[id_col]
            try:
                plays = int(row[play_col])
            except (TypeError, ValueError) as exc:
                raise ValueError(f"{file_path}:{rows.line_num}: invalid play count") from exc
            if not pid or plays < 0 or None in row:
                raise ValueError(f"{file_path}:{rows.line_num}: invalid play-count row")
            counts[pid] = plays
    return counts


def read_ids_and_played_counts_from_csv_batches(batch_dir, *, progress=None):
    directory = Path(batch_dir)
    if not directory.is_dir():
        raise FileNotFoundError(f"Missing export directory: {directory}")
    if (directory / ".incomplete").exists():
        raise ValueError(f"Export in progress or interrupted: {directory}")

    batches = sorted(directory.rglob("*.csv"))
    if progress:
        progress(f"Reading {directory.name}...")
    # A missing baseline batch would turn every affected lifetime count into new plays.
    numbered = {path.name for path in batches if re.fullmatch(r"export_\d+\.csv", path.name)}
    for index in range(1, len(numbered) + 1):
        if f"export_{index}.csv" not in numbered:
            raise ValueError(f"{directory}: missing export_{index}.csv")

    counts = {}
    for index, path in enumerate(batches, 1):
        batch = read_ids_and_played_counts_from_csv(path)
        # The exporter writes an empty final batch for exact multiples of 500.
        if not batch and path.name in numbered and path.name != f"export_{len(numbered)}.csv":
            raise ValueError(f"Empty export batch: {path}")
        counts.update(batch)
        if progress:
            unit = "track" if len(counts) == 1 else "tracks"
            progress(f"  [{index}/{len(batches)}] Read {path.name} ({len(counts):,} {unit} so far)")
    if not counts:
        raise ValueError(f"No play-count data in {directory}")
    return counts


def read_removed_duplicates(path, *, old_to_new=False):
    """Map replacements to originals for counts, or originals to replacements for Music."""
    path = Path(path)
    if not path.exists():
        return {}
    mapping = {}
    with path.open(encoding="utf-8-sig", newline="") as file:
        rows = csv.reader(file, strict=True)
        next(rows, None)  # Old ID,New ID, ... (optional notes)
        for row in rows:
            if not row:
                continue
            if len(row) < 2 or not row[0] or not row[1]:
                raise ValueError(f"{path}:{rows.line_num}: expected old and new IDs")
            old, new = row[:2]
            if old_to_new:
                mapping.setdefault(old, new)
            else:
                mapping.setdefault(new, old)
    return mapping


def track_candidates(pid, replacements):
    """Try the exported ID first, then follow replacements without revisiting an ID."""
    seen = set()
    while pid not in seen:
        yield pid
        seen.add(pid)
        if pid not in replacements:
            return
        pid = replacements[pid]


def get_delta_played_counts(new_export_dir, old_export_dir, pids=None, *, progress=None):
    old = read_ids_and_played_counts_from_csv_batches(old_export_dir, progress=progress)
    new = read_ids_and_played_counts_from_csv_batches(new_export_dir, progress=progress)
    originals = read_removed_duplicates(Path(new_export_dir).parent / "removed-duplicates.csv")
    if progress:
        progress(f"Comparing track counts ({len(old):,} earlier, {len(new):,} now)...")

    deltas = {}
    if pids is None:
        pids = new.keys()
    for pid in pids:
        if pid not in new:
            continue
        # A mapping only applies across the export where the original ID disappeared.
        # Earlier snapshots can contain both IDs as separate, independently played tracks.
        original = originals.get(pid)
        baseline = original if original in old and original not in new else pid
        delta = new[pid] - old.get(baseline, 0)
        if delta or baseline not in old:
            deltas[pid] = delta
    return deltas
