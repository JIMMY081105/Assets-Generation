"""Reflect -> Retrieve -> Retry -> Verify with immutable per-round artifacts.

Callback contracts:
reconstruct_fn(context, strategy, round_dir) -> artifact dictionary
visual_gate_fn(artifacts, context, round_dir) -> visual gate dictionary
downstream_physics_fn(artifacts, context, round_dir) -> independent engine results
The downstream callback must run the existing frozen export, decomposition and both
engines. This module never changes their criteria. A boolean is evidence supplied by
that adapter, not a substitute for executing the engines.
"""
from contextlib import contextmanager
from copy import deepcopy
from dataclasses import asdict, dataclass, field
import hashlib
import json
import os
from pathlib import Path
import time
import uuid

from real2sim.rsi.rsi_common import ROOT, atomic_json, finite_number, guard_text, load_json, output_path
from real2sim.rsi.vlm_visual_gate import mask_views

FROZEN_POLICY = {"coacd": {"threshold": .03, "max_hulls": 48, "timeout_s": 180, "seed": 0},
                 "downstream_thresholds": "unchanged", "support_adjust": "unchanged",
                 "force_hollowing": False, "false_carve_fraction_max": 0}
SIGNATURES = {"border_truncation", "low_mask_quality", "squashed_or_flattened", "missing_parts_or_handle",
              "high_genus", "fragmented_mesh", "degenerate_mesh", "holes_or_floating_artifacts",
              "texture_blur", "texture_inconsistent", "washed_out_graphics", "no_free_space", "no_accepted_recess",
              "rest_displacement", "rest_tilt", "rest_penetration", "rest_instability", "missed_rim", "through_bottom",
              "hull_penetration", "cavity_blocked", "drop_clearance", "geometry_incomplete", "vlm_unverified", "dual_engine_unverified"}


@dataclass
class ReflectionReport:
    needs_retry: bool
    trigger_stage: str
    defect_tags: list
    severity: str
    summary: str
    telemetry: dict = field(default_factory=dict)


@dataclass
class StrategyPlan:
    rule_id: str
    action_type: str
    params: dict

    @property
    def key(self):
        return json.dumps(asdict(self), sort_keys=True)


class RSIMemoryStore:
    def __init__(self, path=ROOT / "experience_memory.json"):
        self.path = output_path(path)

    @staticmethod
    def validate(data):
        guard_text(data)
        if data.get("version") != "1.0" or not isinstance(data.get("rules"), list) or not 6 <= len(data["rules"]) <= 8:
            raise ValueError("Memory version or rule count invalid")
        required = {"rule_id", "trigger_stage", "trigger_signatures", "condition_thresholds", "action_strategy",
                    "historical_support_count", "historical_phase_coverage", "online_attempts", "online_verified_wins",
                    "confidence", "verified_episodes"}
        ids = set()
        for rule in data["rules"]:
            if set(rule) != required or rule["rule_id"] in ids:
                raise ValueError("Rule schema or uniqueness invalid")
            ids.add(rule["rule_id"])
            guard_text({k: rule[k] for k in ("rule_id", "trigger_signatures", "condition_thresholds", "action_strategy")}, decisions=True)
            if rule["trigger_stage"] not in ("L0", "L1", "L3") or not isinstance(rule["trigger_signatures"], list) or not set(rule["trigger_signatures"]) <= SIGNATURES:
                raise ValueError("Rule stage or signatures invalid")
            strategy = rule["action_strategy"]
            if not isinstance(rule["condition_thresholds"], dict) or set(strategy) != {"action_type", "params"}:
                raise ValueError("Action schema invalid")
            if strategy["action_type"] not in ("alternate_view", "reconstruct", "regenerate_pbr", "preserve_solid") or not isinstance(strategy["params"], dict):
                raise ValueError("Action type invalid")
            params = strategy["params"]
            allowed_params = {"ranking", "seed", "fallback", "clean_background_matte", "crop_padding_fraction",
                              "force_hollowing", "record_visibility_boundary", "frozen_downstream", "coacd"}
            if not set(params) <= allowed_params:
                raise ValueError("Unrecognized action parameter refused")
            if "coacd" in params and params["coacd"] != FROZEN_POLICY["coacd"]:
                raise ValueError("Frozen decomposition contract violated")
            if params.get("force_hollowing", False) is not False or params.get("frozen_downstream", True) is not True:
                raise ValueError("Downstream or visibility guard violated")
            if not isinstance(rule["historical_phase_coverage"], list) or any(not isinstance(p, str) for p in rule["historical_phase_coverage"]):
                raise ValueError("Phase coverage invalid")
            for key in ("historical_support_count", "online_attempts", "online_verified_wins"):
                if type(rule[key]) is not int or rule[key] < 0:
                    raise ValueError("Rule counter invalid")
            if not finite_number(rule["confidence"]) or not 0 <= rule["confidence"] <= 1:
                raise ValueError("Confidence invalid")
            episodes = rule["verified_episodes"]
            if not isinstance(episodes, list) or rule["online_verified_wins"] != len(episodes) or rule["online_attempts"] < len(episodes):
                raise ValueError("Verified episode accounting invalid")
            episode_ids = set()
            for episode in episodes:
                episode_fields = {"episode_id", "trigger_stage", "defect_tags_r1", "strategy_applied", "round1_metrics",
                                  "round2_metrics", "verified_dual_engine", "verification_mode"}
                if not isinstance(episode, dict) or set(episode) != episode_fields:
                    raise ValueError("Verified episode schema invalid")
                if episode.get("verified_dual_engine") is not True or episode.get("episode_id") in episode_ids:
                    raise ValueError("Unverified or duplicate episode refused")
                episode_ids.add(episode["episode_id"])
                for metrics in (episode["round1_metrics"], episode["round2_metrics"]):
                    if any(type(metrics.get(k)) is not bool for k in ("mujoco_pass", "physx_pass", "dual_engine_pass", "visual_gate_pass")):
                        raise ValueError("Episode verification metrics invalid")
                    if metrics["dual_engine_pass"] != (metrics["mujoco_pass"] and metrics["physx_pass"]):
                        raise ValueError("Inconsistent engine verification refused")
                    if type(metrics.get("drop_pass_count")) is not int or not 0 <= metrics["drop_pass_count"] <= 3:
                        raise ValueError("Episode drop count invalid")
                    if not finite_number(metrics.get("visual_score_sum")) or not 0 <= metrics["visual_score_sum"] <= 10:
                        raise ValueError("Episode visual score invalid")
                if not episode["round2_metrics"].get("dual_engine_pass") or rank_metrics(episode["round2_metrics"]) <= rank_metrics(episode["round1_metrics"]):
                    raise ValueError("Non-improving episode refused")
                guard_text(episode, decisions=True)

    def load(self):
        data = load_json(self.path)
        self.validate(data)
        return data

    @contextmanager
    def transaction(self):
        lock = self.path.with_suffix(".lock")
        deadline = time.monotonic() + 10
        while True:
            try:
                descriptor = os.open(lock, os.O_CREAT | os.O_EXCL | os.O_WRONLY)
                break
            except FileExistsError:
                if time.monotonic() > deadline:
                    raise RuntimeError("Memory is locked; manual recovery required after a crashed writer")
                time.sleep(.02)
        try:
            yield
        finally:
            os.close(descriptor)
            lock.unlink(missing_ok=True)

    def save(self, data):
        self.validate(data)
        with self.transaction():
            atomic_json(self.path, data, sanitize=True)

    def commit_win(self, rule_id, episode):
        with self.transaction():
            data = self.load()
            rule = next(r for r in data["rules"] if r["rule_id"] == rule_id)
            if any(e["episode_id"] == episode["episode_id"] for e in rule["verified_episodes"]):
                return False
            rule["online_attempts"] += 1
            rule["online_verified_wins"] += 1
            rule["confidence"] = (1 + rule["online_verified_wins"]) / (2 + rule["online_attempts"])
            rule["verified_episodes"].append(episode)
            self.validate(data)
            atomic_json(self.path, data, sanitize=True)
            return True


def rank_metrics(metrics):
    return (metrics["dual_engine_pass"] and metrics["visual_gate_pass"],
            metrics["dual_engine_pass"], metrics["drop_pass_count"], metrics["visual_gate_pass"], metrics["visual_score_sum"])


def round_metrics(visual, physics):
    def engine_pass(name):
        engine = physics.get(name, {})
        passed = physics.get(name + "_pass", engine.get("pass")) is True
        if engine.get("rest", {}).get("pass") is False or any(d.get("pass") is not True for d in engine.get("drops", [])):
            return False
        if physics.get("open_vessel") is True and physics.get("drop_pass_count", 3) < 3:
            return False
        return passed
    success = []
    for name in ("mujoco", "physx"):
        engine = physics.get(name, {})
        if engine.get("drops"):
            success.append(sum(d.get("pass") is True for d in engine["drops"]))
    drops = min(success) if success else physics.get("drop_pass_count", 0)
    if type(drops) is not int or not 0 <= drops <= 3:
        raise ValueError("Drop count invalid")
    scores = [visual.get("metrics", {}).get(k, 0) for k in ("geometry_score", "texture_score")]
    if any(not finite_number(s) or not 0 <= s <= 5 for s in scores):
        raise ValueError("Visual score invalid")
    return {"mujoco_pass": engine_pass("mujoco"), "physx_pass": engine_pass("physx"),
            "dual_engine_pass": engine_pass("mujoco") and engine_pass("physx"),
            "drop_pass_count": drops, "visual_gate_pass": visual.get("pass") is True, "visual_score_sum": sum(scores)}


def prepare_views(telemetry):
    views = deepcopy(telemetry.get("views", []))
    if telemetry.get("masks_path"):
        masks = mask_views(telemetry["masks_path"])
        by_frame = {v["view_index"]: v for v in views}
        quality = dict(zip(telemetry.get("indices", []), telemetry.get("quality", [])))
        views = [{**by_frame.get(v["view_index"], {}), **v} for v in masks]
        for v in views:
            if v["view_index"] in quality:
                v["quality"] = quality[v["view_index"]]
    valid = []
    for v in views:
        if type(v.get("view_index")) is not int or not finite_number(v.get("quality")) or not finite_number(v.get("border_touch_ratio")):
            continue
        if v["quality"] < 0 or not 0 <= v["border_touch_ratio"] <= 1 or v.get("foreground_pixels", 1) <= 0:
            continue
        valid.append({k: v[k] for k in ("view_index", "quality", "border_touch_ratio", "occluded", "sharpness", "opening_visibility") if k in v})
    if len({v["view_index"] for v in valid}) != len(valid):
        raise ValueError("Duplicate frame index")
    return valid


class RSIEngine:
    def __init__(self, memory_store=None):
        self.memory = memory_store or RSIMemoryStore()

    def reflect(self, stage, visual_gate_res, physics_res, l0_telemetry):
        tags = set(visual_gate_res.get("defect_tags", [])) & SIGNATURES
        if physics_res.get("geometry_error"):
            tags.add("geometry_incomplete")
        metrics = visual_gate_res.get("metrics", {})
        if finite_number(metrics.get("genus")) and metrics["genus"] > 10:
            tags.add("high_genus")
        if metrics.get("largest_component_frac", 1) < .85:
            tags.add("fragmented_mesh")
        views = prepare_views(l0_telemetry)
        primary = l0_telemetry.get("primary_view_index", l0_telemetry.get("crop_idx", 0))
        current = next((v for v in views if v["view_index"] == primary), {})
        if current.get("border_touch_ratio", 0) > 0:
            tags.add("border_truncation")
        mask_quality = l0_telemetry.get("mask_quality")
        if l0_telemetry.get("low_mask_quality") is True or (finite_number(mask_quality) and mask_quality < .5):
            tags.add("low_mask_quality")
        rest_pass = physics_res.get("rest_pass") is True
        rest_states = []
        for name in ("mujoco", "physx"):
            rest = physics_res.get(name, {}).get("rest", {})
            if "pass" in rest:
                rest_states.append(rest["pass"] is True)
            if rest.get("pass") is False:
                tags.add("rest_instability")
                for suffix, signature in (("displacement", "rest_displacement"), ("tilt", "rest_tilt"), ("penetration", "rest_penetration")):
                    if suffix in rest.get("reason", "") or any(suffix in k and v is False for k, v in rest.get("gates", {}).items()):
                        tags.add(signature)
        if len(rest_states) == 2:
            rest_pass = all(rest_states)
        for signature in ("rest_displacement", "rest_tilt", "rest_penetration", "missed_rim", "through_bottom", "hull_penetration", "cavity_blocked"):
            if signature in physics_res.get("reason", ""):
                tags.add(signature)
        for signature in ("no_free_space", "no_accepted_recess"):
            if l0_telemetry.get("depth_carve_reason") == signature:
                tags.add(signature)
        measures = round_metrics(visual_gate_res, physics_res)
        open_vessel = physics_res.get("open_vessel") is True
        if open_vessel and rest_pass and measures["drop_pass_count"] < 3:
            tags.add("drop_clearance")
        if not measures["dual_engine_pass"]:
            tags.add("dual_engine_unverified")
        if tags & {"rest_displacement", "rest_tilt", "rest_penetration", "rest_instability", "drop_clearance"}:
            stage = "L3"
        elif tags & {"border_truncation", "low_mask_quality"} and visual_gate_res.get("pass") is True:
            stage = "L0"
        elif tags:
            stage = "L1"
        boundary_only = bool(tags) and tags <= {"no_free_space", "no_accepted_recess"}
        retry = not boundary_only and bool(tags or visual_gate_res.get("pass") is not True)
        catastrophic = bool(tags & {"degenerate_mesh", "squashed_or_flattened", "missing_parts_or_handle"})
        return ReflectionReport(retry, stage, sorted(tags), "high" if catastrophic else "moderate" if retry else "none",
                                "Observed diagnostics require retrieval." if retry else "Visibility boundary recorded; preserve solid geometry." if boundary_only else "All available gates passed.",
                                {"views": views, "primary_view_index": primary, "used_view_indices": l0_telemetry.get("used_view_indices", [primary]),
                                 "rest_pass": rest_pass, "open_vessel": open_vessel, "drop_pass_count": measures["drop_pass_count"]})

    def retrieve(self, reflection, tried_strategies):
        candidates = []
        for rule in self.memory.load()["rules"]:
            overlap = len(set(rule["trigger_signatures"]) & set(reflection.defect_tags))
            if not overlap or rule["trigger_stage"] != reflection.trigger_stage:
                continue
            thresholds = rule["condition_thresholds"]
            if thresholds.get("rest_pass_required") and not reflection.telemetry.get("rest_pass"):
                continue
            if thresholds.get("open_vessel_required") and not reflection.telemetry.get("open_vessel"):
                continue
            if "drop_pass_count_lt" in thresholds and reflection.telemetry.get("drop_pass_count", 3) >= thresholds["drop_pass_count_lt"]:
                continue
            action = rule["action_strategy"]
            params = deepcopy(action["params"])
            if action["action_type"] != "preserve_solid":
                views = [v for v in reflection.telemetry.get("views", [])
                         if v["view_index"] not in reflection.telemetry.get("used_view_indices", []) and v.get("occluded") is not True]
                score_field = {"sharpest_unoccluded": "sharpness", "opening_visibility": "opening_visibility"}.get(params.get("ranking"))
                if score_field:
                    views = [v for v in views if finite_number(v.get(score_field))]
                def score(v):
                    standard = v["quality"] * (1 - v["border_touch_ratio"])
                    return (v[score_field] if score_field else standard, standard, -v["view_index"])
                views.sort(key=score, reverse=True)
                if views:
                    params["view_index"] = views[0]["view_index"]
                    params["view_selection_score"] = views[0]["quality"] * (1-views[0]["border_touch_ratio"])
                elif params.get("fallback") == "multi_view":
                    params["view_index"] = reflection.telemetry["primary_view_index"]
                    params["conditioning_views"] = [v["view_index"] for v in reflection.telemetry.get("views", []) if v.get("occluded") is not True]
                    if not params["conditioning_views"]:
                        continue
                else:
                    continue
            alternatives = views if action["action_type"] != "preserve_solid" and views else [None]
            for alternative in alternatives:
                candidate_params = deepcopy(params)
                if alternative is not None:
                    candidate_params["view_index"] = alternative["view_index"]
                    candidate_params["view_selection_score"] = alternative["quality"] * (1-alternative["border_touch_ratio"])
                plan = StrategyPlan(rule["rule_id"], action["action_type"], candidate_params)
                if plan.key not in tried_strategies and plan.rule_id not in tried_strategies:
                    candidates.append(((overlap, rule["confidence"], rule["historical_support_count"]), plan))
        candidates.sort(key=lambda pair: pair[0], reverse=True)
        return candidates[0][1] if candidates else None

    def run_object_loop(self, track_ctx, reconstruct_fn, visual_gate_fn, downstream_physics_fn, max_rounds=2):
        if type(max_rounds) is not int or not 1 <= max_rounds <= 2:
            raise ValueError("Only paired rounds are supported for attributable verified updates")
        context = deepcopy(track_ctx)
        destination = output_path(Path(context["out_dir"]) / "rsi_trace.json")
        destination.parent.mkdir(parents=True, exist_ok=True)
        if destination.exists():
            raise ValueError("Use a fresh episode directory to preserve earlier evidence")
        context["frozen_policy"] = deepcopy(FROZEN_POLICY)
        l0 = deepcopy(context.get("l0_telemetry", {}))
        primary = l0.get("primary_view_index", l0.get("crop_idx", 0))
        l0["primary_view_index"] = primary
        l0["used_view_indices"] = [primary]
        plan = StrategyPlan("primary", "reconstruct", {"view_index": primary, "seed": 0})
        trace = {"episode_id": uuid.uuid4().hex, "rounds": [], "reflections": [], "retrieved_rules": [],
                 "final_selection": None, "memory_committed": False, "frozen_policy": deepcopy(FROZEN_POLICY),
                 "verification_mode": context.get("verification_mode", "adapter"), "status": "running"}
        tried = set()
        try:
            for round_index in range(1, max_rounds+1):
                round_dir = output_path(destination.parent / ("round" + str(round_index)) / "round.json").parent
                record = {"round": round_index, "strategy": asdict(plan), "status": "started"}
                trace["rounds"].append(record)
                atomic_json(destination, trace)
                try:
                    artifacts = reconstruct_fn(context, deepcopy(plan), round_dir)
                    record["reconstruction"] = artifacts
                    visual = visual_gate_fn(artifacts, context, round_dir)
                    record["visual_gate"] = visual
                    if visual.get("mode") == "mock":
                        trace["verification_mode"] = "mock"
                    # Full baseline physics remains observable even after catastrophic visual defects.
                    physics = downstream_physics_fn(artifacts, context, round_dir)
                    record["physics"] = physics
                    if physics.get("mode") == "mock":
                        trace["verification_mode"] = "mock"
                    if context["frozen_policy"] != FROZEN_POLICY:
                        raise ValueError("Downstream contract mutation refused")
                    record["metrics"] = round_metrics(visual, physics)
                    record["status"] = "complete"
                except Exception as exc:
                    record["status"] = "failed"
                    record["error_type"] = type(exc).__name__
                    record["error"] = str(exc)
                    record["metrics"] = {"mujoco_pass": False, "physx_pass": False, "dual_engine_pass": False,
                                         "drop_pass_count": 0, "visual_gate_pass": False, "visual_score_sum": 0}
                    raise
                finally:
                    atomic_json(round_dir / "round.json", record)
                    atomic_json(destination, trace)
                reflection = self.reflect("L1", visual, physics, l0)
                trace["reflections"].append(asdict(reflection))
                if not reflection.needs_retry:
                    if set(reflection.defect_tags) & {"no_free_space", "no_accepted_recess"}:
                        guard_plan = self.retrieve(reflection, tried)
                        if guard_plan:
                            trace["retrieved_rules"].append(asdict(guard_plan))
                    break
                if round_index == max_rounds:
                    break
                plan = self.retrieve(reflection, tried)
                if plan is None:
                    trace["retry_unavailable"] = True
                    break
                plan.params["seed"] = 1
                trace["retrieved_rules"].append(asdict(plan))
                if plan.action_type == "preserve_solid":
                    break
                tried.add(plan.key)
                l0["primary_view_index"] = plan.params["view_index"]
                l0["used_view_indices"].append(plan.params["view_index"])
            trace["status"] = "complete"
        except Exception as exc:
            trace["status"] = "failed"
            trace["error_type"] = type(exc).__name__
            trace["error"] = str(exc)
        finally:
            completed = [r for r in trace["rounds"] if r["status"] == "complete"]
            if completed:
                best = max(completed, key=lambda r: rank_metrics(r["metrics"]))
                trace["final_selection"] = {"round": best["round"], "artifact_directory": "round" + str(best["round"]),
                                            "metrics": best["metrics"], "ranking": list(rank_metrics(best["metrics"]))}
                if len(completed) == 2 and trace["status"] == "complete":
                    first, second = completed
                    if second["metrics"]["dual_engine_pass"] and rank_metrics(second["metrics"]) > rank_metrics(first["metrics"]):
                        episode = {"episode_id": trace["episode_id"], "trigger_stage": trace["reflections"][0]["trigger_stage"],
                                   "defect_tags_r1": trace["reflections"][0]["defect_tags"], "strategy_applied": second["strategy"],
                                   "round1_metrics": first["metrics"], "round2_metrics": second["metrics"],
                                   "verified_dual_engine": True, "verification_mode": trace["verification_mode"]}
                        try:
                            if trace["verification_mode"] == "mock" and self.memory.path == ROOT / "experience_memory.json":
                                raise ValueError("Offline mock episodes require a separate memory copy")
                            trace["memory_committed"] = self.memory.commit_win(second["strategy"]["rule_id"], episode)
                        except Exception as exc:
                            trace["memory_error_type"] = type(exc).__name__
                            trace["status"] = "memory_commit_failed"
            atomic_json(destination, trace)
        return trace
