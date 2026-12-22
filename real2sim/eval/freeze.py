import json,hashlib,datetime,sys,os
from pathlib import Path
import ast
def main():
    model_path = os.environ.get('R2S_VLM_MODEL', './checkpoints/Qwen3.5-2B')
    tree = ast.parse(Path('real2sim/stages/l2_physics_p6.py').read_text(encoding='utf8'))
    prompt = next(ast.literal_eval(node.value) for node in tree.body if isinstance(node, ast.Assign)
                  and any(getattr(t, 'id', '') == 'PROMPT' for t in node.targets))
    def sha(p):return hashlib.sha256(Path(p).read_bytes()).hexdigest()
    def put(p,x):
        with open(p,'x') as f:json.dump(x,f,indent=2)
    # Scoring roster is defined independently. The runtime only sees the public scene keys.
    targets=json.loads(Path('scoring_only/targets.json').read_text())
    assert sorted(i['id'] for i in targets)==list(range(1,21))
    ss=sorted(set(i['scene'] for i in targets))
    t=datetime.datetime.now(datetime.timezone.utc).isoformat()
    put('dev_set_manifest.json',dict(locked_utc=t,scenes=ss,targets_sha256=sha('scoring_only/targets.json'),source_sha256=sha('source_manifest.json'),count=20,
        dataset='YCB-Video BOP test. IDs 1..20, each in the earliest scene with the ID in all six sampled frames. IDs and visible masks are scoring-only. No replacement.',
        selection='Scene only. 11 equidistant RGB out of 75. 6 automatic masks every other sampled frame. First depth sensor grid for scale. All top-eight anonymous tracks run to completion independently of scoring.'))
    put('run_config.json',dict(locked_utc=t,old=os.environ['OLD'],seed=0,device='A100 80GB PCIe:0',quota_cores=32,quota_gib=50,shared=True,
        stages=['L0','L1','L2','L3'],units='m kg s, right-handed +Z up, bottom centre, wxyz',
        limits=dict(data=4,gpu_queue=1,vlm=1,pose=2,collision=3,threads_per_coacd=4,export=2,mujoco=2,physx=1,writer=1),
        pilot='first 2 anonymous tracks of first scene, retained. Single GPU lock throughout. 1 Hz cgroup sampling. Backpressure at 40 GiB non-file or GPU free below 14 GiB or disk free below 5 GiB or cpu>28 cores.',
        l0=dict(model='DA3-LARGE-1.1, SAM ViT-B automatic grid 24, DINOv2-Large',
            appearance=dict(path='sg-model/image_encoder_dinov2',dtype=os.environ.get('L0_DINO_DTYPE','fp16'),
                            weights_sha256=sha(Path(os.environ['UPSTREAM'])/'sg-model/image_encoder_dinov2/model.safetensors'),
                            input_hw=[392,518],grid_hw=[28,37],patch_size=14,dim=1024,pool='mask area weights, L2'),
            sam_light=dict(method='LAB L-only CLAHE; retain raw, add distinct proposals',clip_limit=2.5,tiles=[8,8],
                           trigger='valid < 16 and (gray std < 50 or gray mean < 110 or fraction gray < 48 exceeds .20)',
                           dedup_iou=.80),
            association=dict(appearance=.54,endpoint=.75,context=.25,radius=.125,area=.075,color=.04,
                             center_exp_bonus=.22,link_min=.45,link_max_gap=2,stitch_min=.47,
                             stitch_max_gap=5,stitch_median_radius_min=.60),
            rank='quality, DINO exterior ring contrast, capped height, fill, centrality, border contact, large area penalty, duration, appearance, area and radius stability',
            min_frames=3,min_area_px=400,match='Hungarian maximizes sum of six-frame mean visible IoU within each scene; each missing view=0, threshold after assignment',iou_min=.50,scale='median of first-frame sparse sensor depth m divided by predicted depth',track_limit=8,planar_mode='filter',planar_tau_m=.010,table_plane='seed 0 RANSAC 2000 fits, 5 mm inliers, median track p90 above plane',radius_ratio_min=.50,whole_over_subpart='one overlap only, area >1.5x, coverage >.75, length >= prior - 1, score >=.88'),
        l1=dict(sg='TripoSG 2048 tokens, 50 steps, guidance 7',auto_pose='ICP and silhouettes, support plane and opening',coacd_threshold=.03,max_hulls=48,timeout_s=180,min_main_face_fraction=.85,dimensions_m=[.005,.6],container_match_required=True,cavity_radius_gt_m=.023,cavity_depth_gt_m=.020,
                depth_carve=dict(pitch_m=.0015, delta_m=.008, erosion_px=3, protection_layers=4,
                                 max_extent_voxels=450, min_da3_views=2, min_fraction=.05, max_fraction=.75,
                                 tau_m=.024, anchor_m=.018, bias_cap_m=.012, min_anchors=24, noise_m=.010,
                                 anchor_fraction=.30, min_confidence=.35, min_weight=1.4, free_share=.60,
                                 veto_m=.005, min_rim_support=.25, min_component=.85, min_parallax_deg=3.,
                                 face_limits=[1200,1800,2800,4200], level=.475, sigma_voxels=1.,
                                 median_px=5, robust_m=.012, max_std_m=.010, plane_radius_m=.023,
                                 opening_width=5, floor_core_m=.015, floor_quantile=.90, rim_sectors=24)),
        l2=dict(model=Path(model_path).name,model_path=model_path,method='shell_fill_v1',
                dimensions='dimensions_pre_adjust_m',prompt_template_sha256=hashlib.sha256(prompt.encode()).hexdigest(),
                greedy_calls=1,max_new_tokens=320,mass_kg='(0,10]',density_kg_m3=[10,10000],friction='0<dynamic<=static<2',restitution_default=.05,usd_independent_reload=True),
        l3=dict(engines=['MuJoCo','PhysX CPU'],duration_s=2,dt_s=[.00025,.001],max_displacement_m=.01,max_tilt_deg=5,final_speed_lt_m_s=.02,max_penetration_m=.001,cube_m=.02,cube_kg=.008,cube_bottom_above_rim_m=.05,offsets_m=[0,-.01,.01],tail_s=.5,require='both rest and both 3/3 if open container'),
        infra_retries_max=1,per_task_process_watchdog_s=600,policy='No rerun of any model, geometry, timeout, simulation or acceptance failure. Shared L0 and parallel L3. No label feedback.',
        sha256={str(p):sha(p) for p in [Path('setup.sh'),Path('dev_set_manifest.json'),Path('source_manifest.json'),*sorted(Path('real2sim').rglob('*.py'))] if 'eval' not in p.parts}))


if __name__ == "__main__":
    main()
