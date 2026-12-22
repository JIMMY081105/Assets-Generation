"""Local CPU tests; all generated fixtures and temporary copies stay in this workspace."""
from concurrent.futures import ThreadPoolExecutor
from contextlib import nullcontext
from copy import deepcopy
import hashlib
import json
from pathlib import Path
import subprocess
import sys
import tempfile
import atexit
import time
from types import SimpleNamespace
import unittest
from unittest.mock import patch

import numpy as np
from PIL import Image, ImageDraw, ImageFont
import trimesh

from real2sim.rsi.distill_history import CLUSTERS, STAGES, distill, seed_memory, stage_for, taxonomy
from real2sim.rsi.render_4view import BACKGROUND, bilinear_sample, load_render_data, render_sheet, render_view
from real2sim.rsi.rsi_common import POLICY, ROOT, atomic_json, guard_text, input_path, load_json, output_path
from real2sim.rsi.rsi_loop import FROZEN_POLICY, RSIEngine, RSIMemoryStore, ReflectionReport, round_metrics
from real2sim.rsi.vlm_visual_gate import border_touch_ratio, diagnostics, evaluate, mask_views, mock_response, parse_vlm

_FIXTURES = tempfile.TemporaryDirectory(prefix="validation_", dir=ROOT)
atexit.register(_FIXTURES.cleanup)
VALIDATION = Path(_FIXTURES.name)
MEASUREMENTS = {}


def prism_fixture(destination, thin=False, textured=True):
    destination.mkdir(parents=True, exist_ok=True)
    image = Image.new("RGB", (512, 512), "white")
    draw = ImageDraw.Draw(image)
    draw.rectangle((0, 0, 255, 255), fill=(240, 35, 30))
    draw.rectangle((256, 0, 511, 255), fill=(30, 210, 45))
    draw.rectangle((0, 256, 255, 511), fill=(25, 55, 230))
    draw.rectangle((256, 256, 511, 511), fill=(240, 205, 30))
    try:
        font = ImageFont.truetype("DejaVuSans.ttf", 40)
    except OSError:
        font = ImageFont.load_default(size=40)
    draw.text((44, 55), "TOP 123", font=font, fill="white")
    draw.text((34, 370), "BASE 789", font=font, fill="white")
    image.save(destination / "base_color.png")
    image.save(destination / "crop.png")
    corners = np.array([[-1,-1,-1],[1,-1,-1],[1,-1,1],[-1,-1,1],
                        [-1,1,-1],[1,1,-1],[1,1,1],[-1,1,1]], float)
    if thin:
        corners[:, 2] *= .01
    quads = [[0,1,2,3],[5,4,7,6],[1,5,6,2],[4,0,3,7],[3,2,6,7],[4,5,1,0]]
    vertices, faces, uv = [], [], []
    for quad in quads:
        start = len(vertices)
        vertices.extend(corners[quad])
        faces.extend([[start,start+1,start+2],[start,start+2,start+3]])
        uv.extend([[0,0],[1,0],[1,1],[0,1]])
    mesh = trimesh.Trimesh(vertices=vertices, faces=faces, process=False)
    if textured:
        mesh.visual = trimesh.visual.TextureVisuals(uv=uv, material=trimesh.visual.material.PBRMaterial(baseColorTexture=image, baseColorFactor=[255,255,255,255]))
        path = destination / "mesh_pbr.glb"
    else:
        mesh.visual.vertex_colors = np.tile([30, 160, 210, 255], (len(vertices), 1))
        path = destination / "visual.ply"
    mesh.export(path)
    return path


def good_visual(passed=True, tags=None):
    return {"pass": passed, "defect_tags": tags or [], "metrics": {"geometry_score": 5 if passed else 1, "texture_score": 5}}


def engine_result(passed=True, reason="", open_vessel=False, drops=3):
    rest = {"pass": passed, "reason": reason}
    return {"mujoco": {"pass": passed, "rest": deepcopy(rest)},
            "physx": {"pass": passed, "rest": deepcopy(rest)},
            "reason": reason, "open_vessel": open_vessel, "drop_pass_count": drops if open_vessel else 0}


class HistoricalTests(unittest.TestCase):
    def test_cli_published_snapshot_reproducible(self):
        with tempfile.TemporaryDirectory(dir=VALIDATION) as directory:
            result = subprocess.run([sys.executable, "-B", "-m", "real2sim.rsi.distill_history",
                "--evidence", str(ROOT/"historical_failure_evidence.json"), "--out-dir", directory],
                capture_output=True, text=True, timeout=180)
            self.assertEqual(result.returncode, 0, result.stderr)
            evidence = load_json(Path(directory)/"historical_failure_evidence.json")
            self.assertEqual(evidence, load_json(ROOT/"historical_failure_evidence.json"))
            self.assertEqual(len(evidence["runs"]), 15)
            self.assertEqual({r["phase"] for r in evidence["runs"]}, {"phase4", "phase5a", "phase5b", "phase6a", "phase6ab"})
            self.assertEqual(evidence["totals"]["locked_evaluations"], 300)
            self.assertEqual(evidence["totals"]["locked_failures"], 140)
            self.assertTrue(all(all(r["cross_checks"].values()) for r in evidence["runs"]))
            memory = load_json(Path(directory)/"experience_memory.json")
            RSIMemoryStore.validate(memory)
            self.assertEqual(memory, seed_memory(evidence))
            self.assertEqual(memory["rules"][2]["historical_support_count"], 0)
            self.assertTrue(all(not r["verified_episodes"] for r in memory["rules"]))

    def test_redline_audit_and_negative_controls(self):
        paths = list(ROOT.rglob("*.py")) + [ROOT/"historical_failure_evidence.json", ROOT/"experience_memory.json"]
        for path in paths:
            with self.subTest(file=path.name):
                guard_text(path.read_text(encoding="utf-8"))
        for forbidden in POLICY["forbidden_terms"] + POLICY["historical_dataset_labels"]:
            with self.assertRaises(ValueError):
                guard_text({"condition": forbidden}, decisions=True)
        with self.assertRaises(ValueError):
            guard_text(str(ROOT))
        with self.assertRaises(ValueError):
            output_path(ROOT.parent/"must_not_write.json")
        for label in POLICY["forbidden_input_parts"]:
            with self.assertRaises(ValueError):
                input_path(ROOT/label/"input.json")

    def test_deduplication_and_scope(self):
        documents = {"triposg.json": {"attempts": [{"genus": 20}, {"genus": 30}]},
                     "tests.json": {"rest": {"pass": True}, "drops": [{"pass": False}]*3},
                     "physx.json": {"rest": {"pass": True}, "drops": [{"pass": False}]*3}}
        self.assertEqual(taxonomy(documents), {CLUSTERS[1], CLUSTERS[5]})
        self.assertEqual(taxonomy({"l0.json": {"crop_idx": 2, "views": [{"frame": 0, "border": True}, {"frame": 2, "border": False}]}}), set())
        self.assertEqual(stage_for("L3", "mujoco_drop_through_bottom"), "L3_container_drop")
        self.assertEqual(stage_for("unknown", "unknown"), None)


class RendererTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.mesh_path = prism_fixture(VALIDATION/"uv_fixture")

    def test_bilinear_known_values(self):
        texture = np.array([[[200,0,0],[0,200,0]],[[0,0,200],[200,200,0]]], np.float32)
        samples = bilinear_sample(texture, [[0,1],[0,0],[1,1],[.5,.5]])
        np.testing.assert_allclose(samples, [[200,0,0],[0,0,200],[0,200,0],[100,100,50]], atol=1e-5)

    def test_uv_render_orientation_and_crispness(self):
        data = load_render_data(self.mesh_path)
        view = np.asarray(render_view(data, 0, 0))
        self.assertGreater(view[155,155,0], 3*int(view[155,155,2]))
        self.assertGreater(view[355,155,2], 3*int(view[355,155,0]))
        self.assertGreater(view[155,355,1], 3*int(view[155,355,0]))
        # Spatial contrast inside the printed text patch must survive texture interpolation.
        self.assertGreater(float(view[145:205,145:330].astype(float).std()), 40)
        result = render_sheet(self.mesh_path, VALIDATION/"uv_render", VALIDATION/"uv_fixture"/"crop.png")
        self.assertEqual(Image.open(result["sheet_path"]).size, (1024,1024))
        self.assertEqual(Image.open(result["composite_path"]).size, (2048,1024))
        self.assertLess(result["elapsed_s"], 3)
        MEASUREMENTS["uv_sheet_seconds"] = result["elapsed_s"]
        metric = diagnostics(data)
        self.assertTrue(metric["watertight"])
        self.assertEqual(metric["genus"], 0)
        self.assertTrue(metric["uv_present"])

    def test_real_mesh_and_30k_speed(self):
        source = Path(__file__).resolve().parent / "fixtures" / "real_visual.ply"
        before = hashlib.sha256(source.read_bytes()).hexdigest()
        result = render_sheet(source, VALIDATION/"real_render")
        self.assertEqual(before, hashlib.sha256(source.read_bytes()).hexdigest())
        self.assertLess(result["elapsed_s"], 3)
        pixels = np.asarray(Image.open(result["sheet_path"]))
        for y,x in ((0,0),(0,512),(512,0),(512,512)):
            self.assertGreater(np.count_nonzero(np.any(pixels[y+40:y+490,x+20:x+490] != BACKGROUND, axis=2)), 5000)
        u, v = np.meshgrid(np.arange(100)*2*np.pi/100,np.arange(150)*2*np.pi/150,indexing="ij")
        vertices = np.stack([(2+.5*np.cos(v))*np.cos(u),(2+.5*np.cos(v))*np.sin(u),.5*np.sin(v)],axis=-1).reshape(-1,3)
        i,j = np.meshgrid(np.arange(100),np.arange(150),indexing="ij")
        a,b,c,d = i*150+j,((i+1)%100)*150+j,((i+1)%100)*150+(j+1)%150,i*150+(j+1)%150
        faces = np.stack([np.stack([a,b,c],axis=-1),np.stack([a,c,d],axis=-1)],axis=-2).reshape(-1,3)
        benchmark = trimesh.Trimesh(vertices, faces, process=False)
        benchmark.visual.vertex_colors = np.tile([60,130,220,255], (len(vertices),1))
        benchmark_path = VALIDATION/"benchmark.ply"
        benchmark.export(benchmark_path)
        measured = render_sheet(benchmark_path, VALIDATION/"benchmark_render")
        self.assertEqual(measured["faces"], 30000)
        self.assertLess(measured["elapsed_s"], 2.5)
        MEASUREMENTS.update({"real_faces": result["faces"], "real_seconds": result["elapsed_s"],
                             "real_source_sha256": before, "benchmark_faces": measured["faces"], "benchmark_seconds": measured["elapsed_s"]})

    def test_occlusion_zbuffer(self):
        vertices = [[-1,-1,-1],[1,-1,-1],[0,-1,1],[-1,0,-1],[1,0,-1],[0,0,1]]
        mesh = trimesh.Trimesh(vertices=vertices, faces=[[0,1,2],[3,4,5]], process=False)
        mesh.visual.vertex_colors = [[240,0,0,255]]*3 + [[0,0,240,255]]*3
        path = VALIDATION/"occlusion.ply"
        mesh.export(path)
        view = np.asarray(render_view(load_render_data(path),0,0,sample_budget=10000))
        self.assertGreater(view[256,256,0], 4*int(view[256,256,2]))

    def test_external_texture(self):
        with tempfile.TemporaryDirectory(dir=VALIDATION) as directory:
            destination = Path(directory)
            image = Image.open(VALIDATION/"uv_fixture"/"base_color.png")
            image.save(destination/"base_color.png")
            # OBJ with UV coordinates but no material image exercises external base color.
            path = destination/"surface.obj"
            path.write_text("v -1 -1 -1\nv 1 -1 -1\nv 1 -1 1\nv -1 -1 1\nvt 0 0\nvt 1 0\nvt 1 1\nvt 0 1\nf 1/1 2/2 3/3\nf 1/1 3/3 4/4\n")
            data = load_render_data(path)
            self.assertIsNotNone(data.textures[0])
            self.assertGreater(np.asarray(render_view(data,0,0))[155,155,0], 100)


class VisualGateTests(unittest.TestCase):
    def test_mock_gate_and_malformed_vlm_fail_closed(self):
        with tempfile.TemporaryDirectory(dir=VALIDATION) as directory:
            dest = Path(directory)
            path = prism_fixture(dest/"good")
            result = evaluate(path,dest/"good"/"crop.png",dest/"passed",mock_vlm=True)
            self.assertTrue(result["pass"])
            flat = prism_fixture(dest/"flat",thin=True)
            result = evaluate(flat,dest/"flat"/"crop.png",dest/"failed",mock_vlm=True)
            self.assertFalse(result["pass"])
            self.assertIn("squashed_or_flattened",result["defect_tags"])
            invalid = evaluate(path,dest/"good"/"crop.png",dest/"invalid",query_fn=lambda _: '{"overall_pass":"true"}')
            self.assertFalse(invalid["pass"])
            self.assertIn("vlm_unverified",invalid["defect_tags"])
            raw = json.loads(mock_response(result["metrics"]))
            raw["geometry_score"] = True
            with self.assertRaises(ValueError):
                parse_vlm(json.dumps(raw))

    def test_mask_frame_indices_and_alpha(self):
        masks = np.zeros((2,12,12),bool)
        masks[0,0:8,2:8] = True
        masks[1,2:10,2:10] = True
        with tempfile.TemporaryDirectory(dir=VALIDATION) as directory:
            dest = Path(directory)
            path = dest/"masks.npz"
            np.savez(path,mask=masks,indices=[7,19],quality=[.9,.8])
            views = mask_views(path)
            self.assertEqual([v["view_index"] for v in views],[7,19])
            self.assertGreater(views[0]["border_touch_ratio"],0)
            self.assertEqual(views[1]["border_touch_ratio"],0)
            self.assertEqual(border_touch_ratio(np.zeros((5,5))),0)

    def test_local_backend_cache_fallback_and_determinism(self):
        import real2sim.rsi.vlm_visual_gate as gate
        with tempfile.TemporaryDirectory(dir=VALIDATION) as directory:
            destination = Path(directory)
            first, second = destination/"primary", destination/"fallback"
            first.mkdir()
            second.mkdir()
            image_path = destination/"sheet.png"
            Image.new("RGB",(10,10)).save(image_path)
            calls = []
            class Batch(dict):
                def to(self,device):
                    return self
            class Processor:
                def apply_chat_template(self,messages,**kwargs):
                    calls.append(("template",kwargs))
                    return Batch(input_ids=np.array([[1,2,3]]))
                def batch_decode(self,value,**kwargs):
                    return ["{}"]
            class Model:
                device = "cpu"
                def eval(self):
                    return self
                def generate(self,**kwargs):
                    calls.append(("generate",kwargs["do_sample"]))
                    return np.array([[1,2,3,4]])
            def load_model(candidate,**kwargs):
                calls.append(("load",candidate))
                self.assertTrue(kwargs["local_files_only"])
                if candidate == str(first):
                    raise ValueError("Unavailable checkpoint")
                return Model()
            fake_transformers = SimpleNamespace(AutoProcessor=SimpleNamespace(from_pretrained=lambda *a,**k:Processor()),
                AutoModelForImageTextToText=SimpleNamespace(from_pretrained=load_model),set_seed=lambda seed:calls.append(("seed",seed)))
            fake_torch = SimpleNamespace(inference_mode=nullcontext)
            with patch.dict(sys.modules,{"torch":fake_torch,"transformers":fake_transformers}), \
                 patch.object(gate,"load_json",return_value={"model_candidates":[str(first),str(second)]}), \
                 patch.dict(gate._MODEL_CACHE,{},clear=True), patch.dict("os.environ",{"RSI_VLM_MODEL":str(first)}):
                self.assertEqual(gate.local_vlm(image_path),"{}")
                self.assertEqual(gate.local_vlm(image_path),"{}")
            self.assertEqual(sum(c == ("load",str(second)) for c in calls),1)
            self.assertTrue(all(c[1]["enable_thinking"] is False for c in calls if c[0] == "template"))
            self.assertEqual([c[1] for c in calls if c[0] == "seed"],[0,0])
            self.assertEqual([c[1] for c in calls if c[0] == "generate"],[False,False])


class LoopTests(unittest.TestCase):
    def setUp(self):
        self.temporary = tempfile.TemporaryDirectory(dir=VALIDATION)
        self.directory = Path(self.temporary.name)
        self.memory_path = self.directory/"memory.json"
        self.memory_path.write_bytes((ROOT/"experience_memory.json").read_bytes())
        self.engine = RSIEngine(RSIMemoryStore(self.memory_path))
        self.original = self.memory_path.read_bytes()
        self.calls = []
        self.context = {"out_dir": self.directory/"episode", "verification_mode": "mock", "l0_telemetry": {
            "primary_view_index": 7, "views": [{"view_index":7,"quality":.9,"border_touch_ratio":0},
                {"view_index":19,"quality":.85,"border_touch_ratio":0},
                {"view_index":31,"quality":.99,"border_touch_ratio":.8},
                {"view_index":43,"quality":1.,"border_touch_ratio":0,"occluded":True}]}}

    def tearDown(self):
        self.temporary.cleanup()

    def run_case(self, visual, physics):
        def reconstruction(ctx, strategy, directory):
            self.calls.append(("reconstruct",strategy.params["view_index"],strategy.params["seed"]))
            self.assertEqual(ctx["frozen_policy"],FROZEN_POLICY)
            return {"round":int(directory.name[-1])}
        def gate(artifact,ctx,directory):
            self.calls.append(("visual",artifact["round"]))
            return deepcopy(visual[artifact["round"]-1])
        def downstream(artifact,ctx,directory):
            self.calls.append(("physics",artifact["round"]))
            return deepcopy(physics[artifact["round"]-1])
        return self.engine.run_object_loop(self.context,reconstruction,gate,downstream)

    def test_case_a_pass_no_retry_no_mutation(self):
        trace = self.run_case([good_visual()],[engine_result()])
        self.assertEqual(len(trace["rounds"]),1)
        self.assertEqual(trace["final_selection"]["round"],1)
        self.assertEqual(self.original,self.memory_path.read_bytes())
        self.assertEqual([c[0] for c in self.calls],["reconstruct","visual","physics"])

    def test_case_b_visual_retry_verified_commit(self):
        trace = self.run_case([good_visual(False,["squashed_or_flattened"]),good_visual()],[engine_result(),engine_result()])
        self.assertEqual(trace["final_selection"]["round"],2)
        self.assertTrue(trace["memory_committed"])
        self.assertTrue(trace["retrieved_rules"][0]["rule_id"].startswith("R02"))
        self.assertEqual(self.calls[3],("reconstruct",19,1))
        rule = self.engine.memory.load()["rules"][1]
        self.assertEqual(rule["online_attempts"],1)
        self.assertEqual(rule["online_verified_wins"],1)
        self.assertTrue(rule["verified_episodes"][0]["verified_dual_engine"])
        self.assertEqual(rule["verified_episodes"][0]["verification_mode"],"mock")
        atomic_json(VALIDATION/"case_b_trace.json",trace)

    def test_case_b_rest_retry(self):
        trace = self.run_case([good_visual(),good_visual()],[engine_result(False,"rest_tilt"),engine_result()])
        self.assertTrue(trace["retrieved_rules"][0]["rule_id"].startswith("R05"))
        self.assertTrue(trace["memory_committed"])
        self.assertEqual(self.calls[3][1],19)

    def test_end_to_end_renderer_gate_and_loop(self):
        def reconstruct(ctx,plan,directory):
            mesh = prism_fixture(directory/"reconstruction",thin=plan.params["seed"] == 0)
            return {"mesh_path":mesh,"crop_path":mesh.parent/"crop.png"}
        def gate(artifact,ctx,directory):
            return evaluate(artifact["mesh_path"],artifact["crop_path"],directory,mock_vlm=True)
        def downstream(artifact,ctx,directory):
            self.assertTrue((directory/"visual_gate.json").exists())
            return engine_result()
        trace = self.engine.run_object_loop(self.context,reconstruct,gate,downstream)
        self.assertEqual(trace["status"],"complete")
        self.assertEqual(trace["final_selection"]["round"],2)
        self.assertTrue(trace["memory_committed"])
        self.assertEqual(trace["verification_mode"],"mock")
        for index in (1,2):
            self.assertTrue((self.directory/"episode"/str("round"+str(index))/"vlm_gate_sheet.png").is_file())

    def test_case_c_passing_baseline_retained(self):
        trace = self.run_case([good_visual(False,["squashed_or_flattened"]),good_visual()],[engine_result(),engine_result(False,"rest_tilt")])
        self.assertEqual(trace["final_selection"]["round"],1)
        self.assertFalse(trace["memory_committed"])
        self.assertEqual(self.original,self.memory_path.read_bytes())

    def test_improved_visual_without_dual_engine_never_commits(self):
        trace = self.run_case([good_visual(False,["squashed_or_flattened"]),good_visual()],[engine_result(False),engine_result(False)])
        self.assertFalse(trace["memory_committed"])
        self.assertEqual(self.original,self.memory_path.read_bytes())

    def test_exception_preserves_baseline_and_trace(self):
        def reconstruct(ctx,plan,directory):
            if directory.name == "round2":
                raise RuntimeError("Reconstruction failed")
            return {}
        trace = self.engine.run_object_loop(self.context,reconstruct,
            lambda *args: good_visual(False,["squashed_or_flattened"]),lambda *args:engine_result())
        self.assertEqual(trace["status"],"failed")
        self.assertEqual(trace["final_selection"]["round"],1)
        self.assertEqual(load_json(self.directory/"episode"/"rsi_trace.json"),trace)
        self.assertEqual(self.original,self.memory_path.read_bytes())

    def test_boundary_is_non_retry_and_solid_preserved(self):
        self.context["l0_telemetry"]["depth_carve_reason"] = "no_free_space"
        trace = self.run_case([good_visual()],[engine_result()])
        self.assertEqual(len(trace["rounds"]),1)
        self.assertEqual(trace["retrieved_rules"][0]["action_type"],"preserve_solid")
        self.assertFalse(trace["frozen_policy"]["force_hollowing"])
        self.assertEqual(self.original,self.memory_path.read_bytes())

    def test_drop_and_texture_view_ranking(self):
        telemetry = deepcopy(self.context["l0_telemetry"])
        telemetry["views"][1].update(opening_visibility=.2,sharpness=10)
        telemetry["views"][2].update(opening_visibility=.9,sharpness=100)
        physics = engine_result(True,open_vessel=True,drops=2)
        physics["physx"]["pass"] = False
        reflection = self.engine.reflect("L1",good_visual(),physics,telemetry)
        plan = self.engine.retrieve(reflection,set())
        self.assertTrue(plan.rule_id.startswith("R06"))
        self.assertEqual(plan.params["view_index"],31)
        self.assertEqual(plan.params["coacd"],FROZEN_POLICY["coacd"])
        reflection = self.engine.reflect("L1",good_visual(False,["texture_blur"]),engine_result(),telemetry)
        plan = self.engine.retrieve(reflection,set())
        self.assertTrue(plan.rule_id.startswith("R03"))
        self.assertEqual(plan.params["view_index"],31)
        next_plan = self.engine.retrieve(reflection,{plan.key})
        self.assertEqual(next_plan.params["view_index"],19)
        self.assertIsNone(self.engine.retrieve(reflection,{plan.rule_id}))
        missing_scores = self.engine.reflect("L1",good_visual(False,["texture_blur"]),engine_result(),self.context["l0_telemetry"])
        self.assertIsNone(self.engine.retrieve(missing_scores,set()))

    def test_r01_mask_indices_and_low_quality(self):
        telemetry = deepcopy(self.context["l0_telemetry"])
        telemetry["low_mask_quality"] = True
        reflection = self.engine.reflect("L0",good_visual(),engine_result(),telemetry)
        plan = self.engine.retrieve(reflection,set())
        self.assertTrue(plan.rule_id.startswith("R01"))
        self.assertEqual(plan.params["view_index"],19)

    def test_memory_rejects_redlines_and_bad_schema(self):
        for term in POLICY["forbidden_terms"] + POLICY["historical_dataset_labels"]:
            data = self.engine.memory.load()
            data["rules"][0]["condition_thresholds"]["identity"] = term
            with self.assertRaises(ValueError):
                self.engine.memory.save(data)
        data = self.engine.memory.load()
        data["rules"][0]["confidence"] = float("nan")
        with self.assertRaises(ValueError):
            self.engine.memory.save(data)
        data = self.engine.memory.load()
        data["rules"][0]["online_verified_wins"] = 1
        with self.assertRaises(ValueError):
            self.engine.memory.save(data)
        self.assertEqual(self.original,self.memory_path.read_bytes())
        self.assertFalse(self.memory_path.with_suffix(".json.part").exists())

    def test_atomic_replace_failure_leaves_original(self):
        data = self.engine.memory.load()
        with patch("real2sim.rsi.rsi_common.os.replace",side_effect=OSError("replace failure")):
            with self.assertRaises(OSError):
                self.engine.memory.save(data)
        self.assertEqual(self.original,self.memory_path.read_bytes())
        self.assertFalse(self.memory_path.with_suffix(".json.part").exists())

    def test_true_booleans_required(self):
        result = round_metrics(good_visual(),{"mujoco_pass":"true","physx_pass":True})
        self.assertFalse(result["dual_engine_pass"])

    def test_frozen_policy_rejection(self):
        data = self.engine.memory.load()
        data["rules"][5]["action_strategy"]["params"]["coacd"]["threshold"] = .1
        with self.assertRaises(ValueError):
            self.engine.memory.save(data)
        data = self.engine.memory.load()
        data["rules"][3]["action_strategy"]["params"]["force_hollowing"] = True
        with self.assertRaises(ValueError):
            self.engine.memory.save(data)

    def test_concurrent_verified_updates_and_idempotence(self):
        baseline = round_metrics(good_visual(False,["squashed_or_flattened"]),engine_result())
        improved = round_metrics(good_visual(),engine_result())
        rule_id = self.engine.memory.load()["rules"][1]["rule_id"]
        def commit(index):
            episode = {"episode_id":"fixture"+str(index),"verified_dual_engine":True,
                       "round1_metrics":baseline,"round2_metrics":improved,"trigger_stage":"L1",
                       "defect_tags_r1":["squashed_or_flattened"],"verification_mode":"mock",
                       "strategy_applied":{"rule_id":rule_id,"action_type":"reconstruct","params":{"view_index":19,"seed":1}}}
            return self.engine.memory.commit_win(rule_id,episode)
        with ThreadPoolExecutor(max_workers=3) as executor:
            self.assertTrue(all(executor.map(commit,range(3))))
        self.assertFalse(commit(0))
        self.assertEqual(self.engine.memory.load()["rules"][1]["online_verified_wins"],3)

    def test_multiview_fallback_and_drop_rest_guard(self):
        telemetry = deepcopy(self.context["l0_telemetry"])
        telemetry["views"] = telemetry["views"][:1]
        reflection = self.engine.reflect("L1",good_visual(False,["squashed_or_flattened"]),engine_result(),telemetry)
        plan = self.engine.retrieve(reflection,set())
        self.assertEqual(plan.params["conditioning_views"],[7])
        self.assertEqual(plan.params["seed"],1)
        reflection = ReflectionReport(True,"L3",["drop_clearance"],"moderate","Recorded drop failure.",
            {"rest_pass":False,"open_vessel":True,"drop_pass_count":2})
        self.assertIsNone(self.engine.retrieve(reflection,set()))


if __name__ == "__main__":
    started = time.perf_counter()
    suite = unittest.defaultTestLoader.loadTestsFromModule(sys.modules[__name__])
    result = unittest.TextTestRunner(verbosity=2).run(suite)
    atomic_json(VALIDATION/"test_results.json", {"tests_run": result.testsRun, "failures": len(result.failures),
                "errors": len(result.errors), "success": result.wasSuccessful(), "elapsed_s": time.perf_counter()-started,
                "measurements": MEASUREMENTS})
    sys.exit(0 if result.wasSuccessful() else 1)
