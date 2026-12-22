"""Offline only. Evaluate all sealed targets, retaining non-passes as missing."""
import argparse
import os
import csv
import hashlib
import json
import math
import statistics
from collections import Counter
from pathlib import Path

BASE = Path(os.environ.get("R2S_BASELINE_DIR", "./results/baseline"))
SOURCES = {
    "mass_g": "Calli et al., 2015, Table II and continuation, https://doi.org/10.1109/MRA.2015.2448951",
    "crosscheck": "Calli et al., 2017, Table 1, https://doi.org/10.1177/0278364917700714",
    "id_order": "https://github.com/NVlabs/PoseCNN-PyTorch/blob/main/lib/datasets/dex_ycb.py",
    "dataset": "https://bop.felk.cvut.cz/datasets/",
}
# BOP YCB-Video ID -> original YCB identifier and mass in g, Calli Table II.
REFERENCE = {
    1: ("002_master_chef_can", 414),
    2: ("003_cracker_box", 411),
    3: ("004_sugar_box", 514),
    4: ("005_tomato_soup_can", 349),
    5: ("006_mustard_bottle", 603),
    6: ("007_tuna_fish_can", 171),
    7: ("008_pudding_box", 187),
    8: ("009_gelatin_box", 97),
    9: ("010_potted_meat_can", 370),
    10: ("011_banana", 66),
    11: ("019_pitcher_base", 178),
    12: ("021_bleach_cleanser", 1131),
    13: ("024_bowl", 147),
    14: ("025_mug", 118),
    15: ("035_power_drill", 895),
    16: ("036_wood_block", 729),
    17: ("037_scissors", 82),
    18: ("040_large_marker", 15.8),
    19: ("051_large_clamp", 125),
    20: ("052_extra_large_clamp", 202),
}


def read(p):
    return json.loads(p.read_text(encoding="utf-8-sig"))


def sha(p):
    return hashlib.sha256(p.read_bytes()).hexdigest()


def check(ok, msg):
    if not ok:
        raise ValueError(msg)


def evaluate(root):
    sealed = read(root / "scored.json")
    locked = read(root / "dev_set_manifest.json")
    with (root / "results.csv").open(encoding="utf-8-sig", newline="") as f:
        results = list(csv.DictReader(f))
    ids = list(range(1, 21))
    check(locked["count"] == 20 and sorted(REFERENCE) == ids and
          sorted(r["id"] for r in sealed) == ids and
          sorted(int(r["id"]) for r in results) == ids, "roster changed")
    scores = {r["id"]: r for r in sealed}
    output = []
    for r in sorted(results, key=lambda x: int(x["id"])):
        i = int(r["id"])
        ref, grams = REFERENCE[i]
        check(all(r[k] == scores[i][k] for k in ("scene", "name", "L0", "L1", "L2", "L3")),
              f"target {i} differs from scored.json")
        accepted = all(r[k] == "PASS" for k in ("L0", "L1", "L2", "L3"))
        check(r["accepted"] == str(accepted) and accepted == (r["L3"] == "PASS"),
              f"target {i} acceptance")
        row = dict(id=i, ycb_name=ref, track=r["name"], L2=r["L2"], L3=r["L3"],
                   accepted=accepted, volume_cm3=None, effective_density_kg_m3=None,
                   pred_mass_g=None, ycb_mass_g=grams, abs_err_g=None, ape_pct=None,
                   vlm_material=None, vlm_internal_state=None)
        if r["L2"] == "PASS":
            check(r["L0"] == r["L1"] == "PASS", "invalid L2 population")
            mass = float(r["mass_kg"]) * 1000
            volume = float(r["volume_m3"]) * 1e6
            rho = float(r["effective_density_kg_m3"])
            check(0 < mass <= 10000 and 10 <= rho <= 10000 and volume > 0
                  and math.isclose(volume * rho / 1000, mass, rel_tol=1e-8),
                  f"target {i} missing or inconsistent prediction")
            pred = read(root / "objects" / r["name"] / "vlm.json")["result"]
            check(pred["material"] == r["material"], f"target {i} VLM material")
            err = abs(mass - grams)
            row.update(volume_cm3=volume, effective_density_kg_m3=rho, pred_mass_g=mass,
                       abs_err_g=err, ape_pct=100 * err / grams, vlm_material=pred["material"],
                       vlm_internal_state=pred.get("internal_state"))
        output.append(row)
    return output


def stats(rows):
    vals = [r["ape_pct"] for r in rows]
    counts = Counter(round(r["pred_mass_g"], 6) for r in rows)
    hits = sum(v <= 20. for v in vals)
    return dict(n=len(vals), ids=[r["id"] for r in rows],
                within_20pct_count=hits, within_20pct_rate=hits/len(vals) if vals else None,
                mape_pct=statistics.fmean(vals) if vals else None,
                median_ape_pct=statistics.median(vals) if vals else None,
                max_ape_pct=max(vals, default=None), unique_mass_g=len(counts),
                mass_g_counts=dict(sorted(counts.items())),
                unique_density=len({round(r["effective_density_kg_m3"], 6) for r in rows}))


def summarize(root, rows):
    return dict(denominator=20, scored_sha256=sha(root / "scored.json"),
                results_sha256=sha(root / "results.csv"),
                L2=stats([r for r in rows if r["L2"] == "PASS"]),
                L3=stats([r for r in rows if r["accepted"]]))


def paired(before, after, stage):
    common = {r["id"] for r in before if r[stage] == "PASS"} & {
        r["id"] for r in after if r[stage] == "PASS"}
    return {name: stats([r for r in rows if r["id"] in common])
            for name, rows in (("baseline", before), ("current", after))}


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--baseline", type=Path, default=BASE)
    parser.add_argument("--baseline-only", action="store_true")
    parser.add_argument("--out", type=Path, default=Path("scores"))
    args = parser.parse_args()
    base = args.baseline.resolve()
    root = base if args.baseline_only else Path.cwd().resolve()
    out = args.out.resolve()
    check(not out.is_relative_to(base), "refuse to write in frozen baseline")
    original = evaluate(base)
    info = dict(sources=SOURCES, reference_g=REFERENCE,
                method="Mean of 100 * abs(pred_g-ref_g)/ref_g for each passing set. "
                       "Within 20 percent is inclusive on the same passing set. Counts rounded to 6 decimals.",
                baseline=summarize(base, original))
    rows = original
    if not args.baseline_only:
        a, b = (read(p / "dev_set_manifest.json") for p in (base, root))
        check(all(a[k] == b[k] for k in ("scenes", "count", "source_sha256", "targets_sha256")),
              "incomparable rosters")
        rows = evaluate(root)
        info["current"] = summarize(root, rows)
        info["paired"] = {stage: paired(original, rows, stage) for stage in ("L2", "L3")}
    out.mkdir(parents=True, exist_ok=True)
    with (out / "mass_error.csv").open("x", encoding="utf-8", newline="") as f:
        writer = csv.DictWriter(f, fieldnames=list(rows[0]), lineterminator="\n")
        writer.writeheader()
        writer.writerows(rows)
    with (out / "mass_error_summary.json").open("x", encoding="utf-8", newline="\n") as f:
        json.dump(info, f, indent=2, allow_nan=False)
        f.write("\n")
    print(json.dumps(info.get("current", info["baseline"]), allow_nan=False))


if __name__ == "__main__":
    main()
