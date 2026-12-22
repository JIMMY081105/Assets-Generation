"""Read-only audit of previous experiment code and environment. No predictions."""
from pathlib import Path as P
import ast,re,hashlib,json,os,sys,platform,subprocess,shutil
def sha(p):
    with p.open('rb') as f:return hashlib.file_digest(f,'sha256').hexdigest()
def main():
    base=P(os.environ['OLD'])
    out=P('metadata')
    out.mkdir(exist_ok=True)
    patterns={'manual_boxes':'PROMPTS|manual_box','manual_view':'SOURCE|crop_index','orientation':'axis_hint|right_hint|upright_refine','category_rule':'mug|bowl','cached':'cached|locked_selection','material_fill':'fill|assumed_fill|density','retries':'attempt|range[(]3[)]','collision':'coacd|contour_repair','coupled':'mj_step|trajectory[(]|run_physx','gt_terms':'scene_gt|mask_visib|gt_pose'}
    items=[]
    for dr in ['delivery','work/pilot','work/trial/src','work/zip_reloaded/src']:
        for p in sorted((base/dr).rglob('*')):
            if p.suffix not in ['.sh','.py']:continue
            txt=p.read_text(encoding='utf-8-sig')
            funcs=[]
            if p.suffix=='.py':
                funcs=[node.name for node in ast.walk(ast.parse(txt)) if isinstance(node,(ast.FunctionDef,ast.ClassDef))]
            else:subprocess.run(['bash','-n',p],check=True)
            matches={k:[i+1 for i,line in enumerate(txt.splitlines()) if re.search(v,line)] for k,v in patterns.items()}
            items.append(dict(source=str(p.relative_to(base)),sha256=sha(p),lines=len(txt.splitlines()),functions=funcs,flagged_lines={k:v for k,v in matches.items() if v}))
    (out/'old_script_audit.json').write_text(json.dumps(items,indent=2))
    for n in ('requirements.txt','environment.json','src/upstream/runtime_files.json','src/upstream/requirements.txt','src/upstream/runtime.tar.gz'):
        shutil.copyfile(base/'delivery'/n,out/('reference_'+n.replace('/','_')))
    versions=json.loads((out/'reference_environment.json').read_text())
    verify={k:sha(P(os.environ['VLM_MODEL'])/k)==v for k,v in versions['qwen_hashes'].items()}
    print('Previous scripts',len(items),'Qwen checks',verify)
    assert all(verify.values())
    # The read-only prior runtime archive contains source and licenses only.
    info=dict(python=sys.version,host=platform.node(),system=platform.release(),qwen_files_verified=verify,old_script_count=len(items),cpu_quota=int(P('/sys/fs/cgroup/cpu/cpu.cfs_quota_us').read_text())/int(P('/sys/fs/cgroup/cpu/cpu.cfs_period_us').read_text()),memory_limit_bytes=int(P('/sys/fs/cgroup/memory/memory.limit_in_bytes').read_text()),gpu=subprocess.check_output(['nvidia-smi','--query-gpu=name,memory.total,driver_version','--format=csv'],text=True).strip())
    (out/'environment.json').write_text(json.dumps(info,indent=2))
    for path in sorted(P('real2sim').rglob('*.py')):
        if path.stem in ('l0_detect','l1_geometry_p6','b_orientation','collision','l2_physics_p6','sim','kit','dispatch','worker'):
            text=path.read_text()
            for token in ('axis_hint','right_hint','PROMPTS','scoring_only','scene_gt','mask_visib','bowl/',"== 'mug'",'== "mug"'):
                assert token not in text,(path,token)
    print('generation path forbidden patterns absent')


if __name__ == "__main__":
    main()
