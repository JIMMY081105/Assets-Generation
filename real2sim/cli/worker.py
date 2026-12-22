"""Serial persistent subprocess per pool slot. Responses go to a dedicated fd."""
import json,os,time,sys,traceback,importlib,gc
from pathlib import Path
from real2sim.frozen_gates import load_gate
def main():
    reply=os.fdopen(int(sys.argv[1]),'w',buffering=1)
    root=Path.cwd()
    ops={'l0':'real2sim.stages.l0_detect.run','sg':'real2sim.stages.l1_geometry_p6.sg','pose':'real2sim.stages.l1_geometry_p6.pose','collision':'collision.run','vlm':'real2sim.stages.l2_physics_p6.vlm','export':'real2sim.stages.l2_physics_p6.export','mj':'sim.run','kit':'kit.run'}
    for line in sys.stdin:
        req=json.loads(line)
        n,op,log=req['name'],req['op'],req['log']
        os.chdir(root)
        with open(log,'a') as out:
            os.dup2(out.fileno(),1)
            os.dup2(out.fileno(),2)
        print(time.time(),op,n,os.getpid(),flush=True)
        resp=dict(status='PASS',reason='',pid=os.getpid())
        try:
            module,method=ops[op].rsplit('.',1)
            loaded = load_gate(module, root) if module in {"collision", "sim", "kit"} else importlib.import_module(module)
            getattr(loaded,method)(n)
            if op in ('l0','sg','vlm'):
                import torch
                torch.cuda.synchronize()
                resp.update(peak_gpu_mib=torch.cuda.max_memory_allocated()/2**20,device=torch.cuda.get_device_name(0))
                gc.collect()
                torch.cuda.empty_cache()
        except BaseException as exc:
            traceback.print_exc()
            msg=str(exc).strip().splitlines()
            bad=isinstance(exc,(ImportError,MemoryError,FileNotFoundError,PermissionError)) or (isinstance(exc,OSError) and not isinstance(exc,TimeoutError)) or 'CUDA out of memory' in str(exc)
            resp.update(status='INFRA_ERROR' if bad else 'FAIL',reason=msg[0][:150] if msg else type(exc).__name__,error_type=type(exc).__name__)
        print(json.dumps(resp),flush=True)
        print(json.dumps(resp),file=reply,flush=True)
    if 'real2sim.frozen_gates.kit' in sys.modules:sys.modules['real2sim.frozen_gates.kit'].shutdown()


if __name__ == "__main__":
    main()
