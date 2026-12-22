"""CPU-only synthetic tests of L2 validation. Never a benchmark input."""
from contextlib import chdir
from copy import deepcopy
import shutil
import real2sim.eval.audit as audit
import json
from pathlib import Path
from tempfile import TemporaryDirectory

import numpy as np
from PIL import Image
import trimesh
import real2sim.stages.l2_physics_p6 as p


def rejects(call, reason=None):
    try:
        call()
    except ValueError as exc:
        if reason and reason not in str(exc):
            raise
    else:
        raise AssertionError("gate accepted " + str(reason))


def prediction(state="solid"):
    f, bulk = {"solid": (.5, 1000.), "hollow_empty": (0, 0), "open_shell": (0, 0),
               "filled_liquid": (.9, 1000), "filled_granular_or_dry": (.8, 200)}[state]
    return dict(category="synthetic", material="test", internal_state=state,
                wall_density_kg_m3=1000, wall_thickness_mm=1., fill_fraction=f,
                content_density_kg_m3=bulk, density_min_kg_m3=900, density_max_kg_m3=1100,
                mu_dynamic=.4, mu_static=.6, rationale="Synthetic validation fixture.")


def fixture(n, response):
    d = p.folder(n)
    (d / "hulls").mkdir(parents=True)
    crop = Path("inputs") / n / "crop.png"
    crop.parent.mkdir(parents=True)
    Image.new("RGB", (24, 24), (45, 89, 162)).save(crop)
    (d / "vlm_input.png").write_bytes(crop.read_bytes())
    m = trimesh.creation.box([.1, .08, .06])
    m.apply_translation([0, 0, .03])
    m.visual.vertex_colors = np.tile([45, 89, 162, 255], (len(m.vertices), 1))
    m.export(d / "visual.ply")
    m = trimesh.load(d / "visual.ply", process=False, force="mesh")
    m.export(d / "hulls" / "000.obj")
    g = dict(dimensions_m=m.extents.tolist(), dimensions_pre_adjust_m=m.extents.tolist(),
             volume_m3=float(m.volume), hull_count=1, cavity=None, is_container=False,
             aperture_screen=dict(detected=False))
    p.dump(d/"geometry.json", g)
    r = dict(attempts=[dict(prompt=p.request(g), raw=json.dumps(response))],
             model=Path(p.MODEL).name, model_path=p.MODEL, gpu="synthetic A100 metadata",
             model_class="Qwen3_5ForConditionalGeneration", counterface="dry smooth wood",
             pixel_shape=[1], image_grid_thw=[[1,1,1]], units=dict(density="kg/m^3",friction="dimensionless"),
             source=crop.as_posix(), input="vlm_input.png",
             generation=p.GENERATION, prompt_template_sha256=p._TEMPLATE_SHA,
             input_sha256=p.sha(d / "vlm_input.png"), geometry_sha256=p.sha(d / "geometry.json"),
             source_sha256=p.sha(crop), elapsed_s=.1)
    p.dump(d / "vlm.json", r)
    p.vlm(n)  # only parse the synthetic response saved before this call
    return d, g, m


def formula():
    v, a = .1*.08*.06, 2*(.1*.08+.1*.06+.08*.06)
    for state, rule, mass in [("solid","D",500*v), ("hollow_empty","B",a),
                              ("open_shell","B",a), ("filled_liquid","C",a+900*(v-a*.001)),
                              ("filled_granular_or_dry","C",a+160*(v-a*.001))]:
        raw = prediction(state)
        q = p.mass_model(v,a,False,raw)
        assert q["mass_rule"] == rule and abs(q["mass_kg"]-mass) < 1e-12
        assert abs(q["effective_density_kg_m3"] - mass/v) < 1e-10
        assert q["mass_range_kg"][0] <= mass <= q["mass_range_kg"][1]
        q = p.mass_model(v,a,True,raw)
        assert q["mass_rule"] == "A" and q["content_mass_kg"] == 0 and q["mass_kg"] == 1000*v
    for t in (.3,15):
        raw = dict(prediction("filled_liquid"),wall_thickness_mm=t)
        q = p.mass_model(v,2.,False,p.parse(json.dumps(raw)))
        assert q["inner_volume_m3"] == 0 and q["mass_kg"] == 1000*v
    print("PASS analytic A/B/C/D, all states, both thickness limits and saturation")


def malformed():
    for text in ("bad", "[]", '{"a":1,"a":2}', 'null', "{}{}"):
        rejects(lambda: p.parse(text))
    for key, value in [("mu_dynamic",.7), ("mu_static",2), ("wall_density_kg_m3",True),
                       ("density_min_kg_m3",1001), ("density_max_kg_m3",10001),
                       ("wall_thickness_mm",.299), ("wall_thickness_mm",15.01),
                       ("fill_fraction",0), ("fill_fraction",1.01), ("fill_fraction",float("nan")),
                       ("content_density_kg_m3",999), ("category"," "), ("internal_state","?"),
                       ("effective_density_kg_m3",500)]:
        rejects(lambda: p.parse(json.dumps(dict(prediction(), **{key:value}))))
    for state, key, value in [("hollow_empty","fill_fraction",.01), ("open_shell","content_density_kg_m3",1),
                              ("filled_liquid","content_density_kg_m3",699),
                              ("filled_granular_or_dry","content_density_kg_m3",1201)]:
        rejects(lambda: p.parse(json.dumps(dict(prediction(state), **{key:value}))))
    d, _, _ = fixture("invalid",dict(prediction(), fill_fraction=.001))
    rejects(lambda: p.export(d.name),"physics_effective_density")
    assert not p.read(d/"audit.json")["pass"] and not list(d.glob("*.usd"))
    fenced = "```json\n" + json.dumps(prediction("filled_liquid")) + "\n```"
    assert p.parse(fenced)["internal_state"] == "filled_liquid"
    print("PASS 23 schema violations, fenced JSON positive, and subminimum effective density")


def tamper(d, g, mesh, stats):
    def check(record=stats):
        audit.mass_audit(d,mesh,record,g)
    for key in ("mass_kg","volume_m3","effective_density_kg_m3","wall_density_kg_m3","surface_area_m2",
                "wall_mass_kg","content_mass_kg","wall_volume_m3","inner_volume_m3","filled_volume_m3",
                "wall_thickness_mm","fill_fraction","content_density_kg_m3","mu_dynamic","density_min_kg_m3",
                "mass_range_kg","effective_density_range_kg_m3","principal_kg_m2","inertia_tensor_kg_m2",
                "axes_columns","axes_wxyz","com_m"):
        rejects(lambda: check(dict(stats, **{key:(np.array(stats[key])+.01).tolist()})))
    for field in (dict(is_container=True),dict(mass_rule="D"),dict(valid=False),
                  dict(checks=dict(stats["checks"],effective_density=False))):
        rejects(lambda: check(dict(stats,**field)))
    r = p.read(d/"vlm.json")
    for key in ("source_sha256","geometry_sha256","input_sha256","prompt_template_sha256","model_path",
                "model","model_class","gpu","source","counterface","generation","attempts","prompt","raw","result"):
        bad = deepcopy(r)
        if key=="generation":
            bad[key]["do_sample"] = True
        elif key=="attempts":
            bad[key] *= 2
        elif key=="prompt":
            bad["attempts"][0]["prompt"] += "!"
        elif key=="raw":
            bad["attempts"][0]["raw"] = '{"fill_fraction":0.8,' + bad["attempts"][0]["raw"][1:]
        elif key=="result":
            bad[key]["fill_fraction"] = .2
        else:
            bad[key] = "altered"
        p.dump(d/"vlm.json",bad)
        rejects(check)
        if key in ("attempts","prompt","model","generation","raw","input_sha256"):
            rejects(lambda: p.checked_response(d.name,bad))
    p.dump(d/"vlm.json", r)
    src = Path("real2sim/stages/l2_physics_p6.py")
    src.write_text(src.read_text(encoding="utf8").replace("Inspect the single","Alter the single"),encoding="utf8")
    rejects(check,"template SHA")
    shutil.copyfile(p.__file__,src)
    xml = d/(d.name+".xml")
    data = xml.read_bytes()
    xml.write_bytes(data.replace(f'mass="{stats["mass_kg"]}"'.encode(), b'mass="2.0"'))
    rejects(lambda: p.verify(d.resolve()),"XML mass")
    rejects(check,"XML mass")
    xml.write_bytes(data)
    from pxr import Usd, UsdPhysics
    s = Usd.Stage.Open(str((d/(d.name+".usd")).resolve()))
    UsdPhysics.MassAPI(s.GetDefaultPrim()).GetMassAttr().Set(1.)
    s.GetRootLayer().Save()
    del s
    rejects(lambda: p.verify(d.resolve()),"USD mass")
    rejects(check,"USD mass")
    print("PASS altered physics (26), protocol (15), AST, XML and USD")


def test():
    Path("real2sim/stages").mkdir(parents=True)
    shutil.copyfile(p.__file__, "real2sim/stages/l2_physics_p6.py")
    p.dump(Path("run_config.json"), dict(l2=dict(
        model=Path(p.MODEL).name, model_path=p.MODEL, greedy_calls=1,
        max_new_tokens=320, method="shell_fill_v1", dimensions="dimensions_pre_adjust_m",
        prompt_template_sha256=p._TEMPLATE_SHA)))
    formula()
    malformed()
    for state in ("solid","open_shell","filled_liquid","filled_granular_or_dry"):
        d, g, mesh = fixture(state, prediction(state))
        p.export(d.name)
        stats = p.read(d / "physics.json")
        meta = p.read(d / "audit.json")
        assert meta["pass"] and meta["pid"] != meta["export_pid"]
        mass = audit.mass_audit(d,mesh,stats,g)
        p.near(stats["com_m"], [0,0,.03], "box center")
        p.near(stats["principal_kg_m2"], mass*np.array([.01,.0136,.0164])/12, "box inertia")
        if state=="solid":
            assert abs(mass-.24) < 1e-7
            p.near(stats["effective_density_kg_m3"],500.,"box density")
        print("PASS export, independent reload and tensor integration",state)
    tamper(d,g,mesh,stats)


if __name__ == "__main__":
    with TemporaryDirectory(prefix="c_test_") as tmp, chdir(tmp):
        test()
