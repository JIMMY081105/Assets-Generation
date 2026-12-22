"""Serial persistent subprocess per pool slot. Responses go to a dedicated fd."""
import json,os,time,sys,traceback,importlib,gc
from pathlib import Path
reply=os.fdopen(int(sys.argv[1]),'w',buffering=1)
root=Path.cwd()
ops={'l0':'detect.run','sg':'geom.sg','pose':'geom.pose','collision':'collision.run','vlm':'props.vlm','export':'props.export','mj':'sim.run','kit':'kit.run'}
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
        module,method=ops[op].split('.')
        getattr(importlib.import_module(module),method)(n)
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
if 'kit' in sys.modules:sys.modules['kit'].shutdown()
