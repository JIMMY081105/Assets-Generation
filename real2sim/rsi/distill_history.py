"""Reproducible aggregate-only distillation; no historical source is written."""
import argparse
from collections import Counter, defaultdict
import csv
import hashlib
from pathlib import Path

from real2sim.rsi.rsi_common import ROOT, atomic_json, guard_text, load_json, output_path

STAGES = ["L0", "L1_mesh_topology", "L1_scale_pose", "L1_coacd_cavity", "L2_vlm_physics",
          "L3_mujoco_rest", "L3_physx_rest", "L3_container_drop"]
CLUSTERS = ["view_occlusion_or_border_truncation", "aspect_collapse_or_topology_genus",
            "scale_depth_underfit", "cavity_visibility_boundary", "rest_base_instability",
            "drop_clearance_or_rim_failure", "appearance_vertex_color_blur"]


def stage_for(stage, reason):
    if stage == "L0":
        return "L0"
    if stage == "L2":
        return "L2_vlm_physics"
    if stage == "L1":
        if any(s in reason for s in ("scale", "pose", "depth")):
            return "L1_scale_pose"
        if any(s in reason for s in ("coacd", "container", "cavity", "aperture")):
            return "L1_coacd_cavity"
        return "L1_mesh_topology"
    if stage == "L3":
        if "drop" in reason:
            return "L3_container_drop"
        if "mujoco_rest" in reason:
            return "L3_mujoco_rest"
        if "physx_rest" in reason:
            return "L3_physx_rest"
    return None


def read_csv(path):
    if not path.exists():
        return []
    with path.open(encoding="utf-8-sig", newline="") as stream:
        return list(csv.DictReader(stream))


def taxonomy(documents):
    """One membership per candidate per run. Signals are observations, not causes."""
    tags = set()
    l0 = documents.get("l0.json", {})
    primary = l0.get("crop_idx")
    if any(v.get("frame") == primary and v.get("border") is True for v in l0.get("views", [])):
        tags.add(CLUSTERS[0])
    attempts = documents.get("triposg.json", {}).get("attempts", [])
    if any((a.get("genus") or 0) > 10 or a.get("lg_frac", 1) < .85 for a in attempts):
        tags.add(CLUSTERS[1])
    pose = documents.get("pose.json", {})
    selected = pose.get("selected", {})
    if selected.get("largest_frac", 1) < .85 or (selected.get("watertight") is True and (2 - selected.get("euler_number", 2)) / 2 > 10):
        tags.add(CLUSTERS[1])
    refine = pose.get("scale_refine", {}).get("raw", {})
    if refine.get("used") is True and refine.get("factor", 1) > 1:
        tags.add(CLUSTERS[2])
    if pose.get("depth_carve", {}).get("reason") in ("no_free_space", "no_accepted_recess"):
        tags.add(CLUSTERS[3])
    for filename in ("tests.json", "physx.json"):
        doc = documents.get(filename, {})
        rest = doc.get("rest", {})
        if rest.get("pass") is False:
            tags.add(CLUSTERS[4])
        if rest.get("pass") is True and doc.get("drops") and any(d.get("pass") is False for d in doc["drops"]):
            tags.add(CLUSTERS[5])
    return tags


def distill(base=None, config_path=None):
    base = Path(base) if base else ROOT.parents[1]
    config = load_json(config_path or ROOT / "runtime_config.json")
    if not config.get("history_sources"):
        raise ValueError("Raw history requires configured history_sources; use --evidence explicitly for snapshot replay")
    runs, missing = [], []
    distributions = {name: Counter() for name in CLUSTERS}
    for spec in config["history_sources"]:
        roots = sorted(base.glob(spec["glob"]))
        label = spec["phase"] + "/" + spec["dataset"]
        if not roots:
            missing.append(label)
        for index, root in enumerate(roots):
            run_label = label + "/run" + str(index + 1)
            rows = read_csv(root / "results.csv")
            scored = load_json(root / "scored.json") if (root / "scored.json").exists() else []
            breakdown = read_csv(root / "failure_breakdown.csv")
            counts, unmapped = Counter(), Counter()
            row_reasons = Counter()
            for row in rows:
                stage, reason = row.get("first_failure", ""), row.get("reason", "")
                if stage:
                    row_reasons[(stage, reason)] += 1
                    mapped = stage_for(stage, reason)
                    if mapped:
                        counts[mapped] += 1
                    else:
                        unmapped[stage] += 1
            expected = Counter({(r["stage"], r["reason"]): int(r["count"]) for r in breakdown})
            scored_counts = Counter((r.get("first_failure"), r.get("reason", "")) for r in scored if r.get("first_failure"))
            docs = defaultdict(dict)
            available = Counter()
            digests = defaultdict(list)
            for folder, names in (("objects", ("audit.json", "tests.json", "physx.json", "geometry.json")),
                                  ("inputs", ("pose.json", "triposg.json", "l0.json"))):
                for filename in names:
                    for path in sorted(root.glob(folder + "/*/" + filename)):
                        if path.is_symlink():
                            raise ValueError("Historical symbolic link refused")
                        docs[path.parent.name][filename] = load_json(path)
                        available[filename] += 1
                        digests[filename].append(hashlib.sha256(path.read_bytes()).hexdigest())
            for filename in ("results.csv", "failure_breakdown.csv", "scored.json"):
                path = root / filename
                if path.exists():
                    available[filename] += 1
                    digests[filename].append(hashlib.sha256(path.read_bytes()).hexdigest())
            signals = Counter()
            audit_failed = 0
            for documents in docs.values():
                signals.update(taxonomy(documents))
                audit_failed += documents.get("audit.json", {}).get("pass") is False
            for name, count in signals.items():
                distributions[name][label] += count
            runs.append({"label": run_label, "phase": spec["phase"], "dataset": spec["dataset"],
                         "locked_evaluations": len(rows), "locked_failures": sum(row_reasons.values()),
                         "failure_counts_by_stage": {s: counts[s] for s in STAGES},
                         "unmapped_failure_count": sum(unmapped.values()),
                         "candidate_instances": len(docs), "candidate_diagnostic_counts": {s: signals[s] for s in CLUSTERS},
                         "failed_export_audits": audit_failed,
                         "available_artifact_counts": dict(sorted(available.items())),
                         "artifact_content_digests": {k: hashlib.sha256("".join(sorted(v)).encode()).hexdigest() for k, v in sorted(digests.items())},
                         "cross_checks": {"breakdown_matches_results": expected == row_reasons if breakdown else None,
                                          "scored_matches_results": scored_counts == row_reasons if scored else None},
                         "missing_artifact_types": [n for n in ("l0.json", "triposg.json", "pose.json", "geometry.json", "audit.json", "tests.json", "physx.json") if not available[n]]})
    clusters = {}
    definitions = ["Primary selected L0 frame explicitly has border=true; poor evaluation overlap alone is not attributed to occlusion.",
                   "At least one reconstruction attempt has genus>10 or largest fraction<0.85; also includes selected closed meshes with genus>10.",
                   "Accepted sensor-depth scale correction factor>1. This is observed enlargement, not proof of ground-truth scale error.",
                   "Depth-carve reason equals no_free_space or no_accepted_recess. Does not establish oblique camera angle or a true cavity.",
                   "At least one recorded engine rest pass=false; instability does not establish base warping as its cause.",
                   "At least one recorded failed drop in an engine whose rest passed; one membership even with multiple failed drops.",
                   "No direct appearance gate measurements in the requested historical artifact schema; support remains zero."]
    for name, definition in zip(CLUSTERS, definitions):
        dist = distributions[name]
        clusters[name] = {"historical_instance_count": sum(dist.values()), "phase_dataset_distribution": dict(sorted(dist.items())), "definition": definition}
    evidence = {"version": "1.0", "counting_unit": "run/candidate; repeated candidates across phases are separate historical observations",
                "stage_counting_unit": "first_failure per locked evaluation; skipped downstream stages are not failures",
                "limitations": ["Diagnostic clusters overlap and include candidates outside locked evaluations.",
                                "No appearance support is inferred from low color coverage.",
                                "Historical evaluation summaries are used offline only; their overlap scores and reference labels never enter online rules.",
                                "Historical frequency is not a verified intervention success probability."],
                "runs": runs, "missing_sources": missing, "taxonomy_clusters": clusters,
                "totals": {"locked_evaluations": sum(r["locked_evaluations"] for r in runs),
                           "locked_failures": sum(r["locked_failures"] for r in runs),
                           "candidate_instances": sum(r["candidate_instances"] for r in runs),
                           "failure_counts_by_stage": {s: sum(r["failure_counts_by_stage"][s] for r in runs) for s in STAGES}}}
    guard_text(evidence)
    return evidence


def seed_memory(evidence):
    specs = [
        ("R01_border_truncation_view_switch", "L0", ["border_truncation", "low_mask_quality"],
         {"border_touch_ratio_gt": 0, "mask_quality_lt": .5}, "alternate_view", {"ranking": "quality_times_unoccluded", "seed": 0}, CLUSTERS[0]),
        ("R02_geometry_collapse_or_topology_retry", "L1", ["squashed_or_flattened", "missing_parts_or_handle", "high_genus", "fragmented_mesh", "degenerate_mesh", "holes_or_floating_artifacts", "geometry_incomplete"],
         {"genus_gt": 10, "lg_frac_lt": .85}, "reconstruct", {"ranking": "quality_times_unoccluded", "seed": 1, "fallback": "multi_view"}, CLUSTERS[1]),
        ("R03_texture_fidelity_or_blur_retry", "L1", ["texture_blur", "texture_inconsistent", "washed_out_graphics"],
         {}, "regenerate_pbr", {"ranking": "sharpest_unoccluded", "clean_background_matte": True, "crop_padding_fraction": .1, "seed": 1}, CLUSTERS[6]),
        ("R04_cavity_visibility_boundary_guard", "L1", ["no_free_space", "no_accepted_recess"],
         {"false_carve_fraction_max": 0}, "preserve_solid", {"force_hollowing": False, "record_visibility_boundary": True}, CLUSTERS[3]),
        ("R05_rest_instability_geometry_retry", "L3", ["rest_displacement", "rest_tilt", "rest_penetration", "rest_instability"],
         {}, "reconstruct", {"ranking": "quality_times_unoccluded", "seed": 1, "frozen_downstream": True}, CLUSTERS[4]),
        ("R06_container_drop_clearance_retry", "L3", ["missed_rim", "through_bottom", "hull_penetration", "cavity_blocked", "drop_clearance"],
         {"rest_pass_required": True, "open_vessel_required": True, "drop_pass_count_lt": 3}, "reconstruct",
         {"ranking": "opening_visibility", "seed": 1, "coacd": {"threshold": .03, "max_hulls": 48, "timeout_s": 180, "seed": 0}}, CLUSTERS[5])]
    rules = []
    for rid, stage, signatures, thresholds, action, params, cluster in specs:
        support = evidence["taxonomy_clusters"][cluster]
        count = support["historical_instance_count"]
        rules.append({"rule_id": rid, "trigger_stage": stage, "trigger_signatures": signatures,
                      "condition_thresholds": thresholds, "action_strategy": {"action_type": action, "params": params},
                      "historical_support_count": count, "historical_phase_coverage": sorted({k.split("/")[0] for k in support["phase_dataset_distribution"]}),
                      "online_attempts": 0, "online_verified_wins": 0, "confidence": .5 if count else 0.0,
                      "verified_episodes": []})
    return {"version": "1.0", "confidence_semantics": "Neutral prior for observed diagnostic support; zero for unsupported proposals. Online confidence uses a Beta(1,1) posterior over committed verified attempts only, not all attempted retries.",
            "rules": rules}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--out-dir", type=Path, default=ROOT)
    parser.add_argument("--base", type=Path, help="Read-only historical run root")
    parser.add_argument("--config", type=Path, help="Local history_sources configuration")
    parser.add_argument("--evidence", type=Path, help="Replay a published aggregate snapshot; does not reread raw runs")
    args = parser.parse_args()
    if args.evidence and (args.base or args.config):
        parser.error("--evidence cannot be combined with raw-history inputs")
    evidence = load_json(args.evidence) if args.evidence else distill(args.base, args.config)
    guard_text(evidence)
    if args.evidence:
        for key in ("locked_evaluations", "locked_failures", "candidate_instances"):
            if sum(run[key] for run in evidence["runs"]) != evidence["totals"][key]:
                raise ValueError("Snapshot aggregate mismatch")
    dest = output_path(args.out_dir / "historical_failure_evidence.json")
    atomic_json(dest, evidence, sanitize=True)
    memory_path = args.out_dir / "experience_memory.json"
    # Re-running distillation must never erase verified online experience.
    if memory_path.exists() and any(r["online_attempts"] for r in load_json(memory_path)["rules"]):
        raise ValueError("Existing online experience requires an explicit separate output directory")
    atomic_json(memory_path, seed_memory(load_json(dest)), sanitize=True)
    print({"mode": "snapshot_replay" if args.evidence else "raw_history", "totals": evidence["totals"]})


if __name__ == "__main__":
    main()
