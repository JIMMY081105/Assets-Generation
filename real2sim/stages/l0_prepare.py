"""Windows input staging. Only public RGB, first raw sensor depth and its unit."""
from pathlib import Path
import zipfile,hashlib,json,sys,concurrent.futures
import numpy as np
def main():
    archive=Path(sys.argv[1])
    meta=json.loads(Path(str(archive)+'.json').read_text())
    assert hashlib.sha256(archive.read_bytes()).hexdigest()==meta['sha']
    def stage(i):
        with zipfile.ZipFile(archive) as z:
            seq=f'{i:03d}'
            folder=f'test/{i:06d}/'
            keys=sorted(x for x in z.namelist() if x.startswith(folder+'rgb/') and x.endswith('.png'))
            assert len(keys)==75
            frames=[keys[j] for j in np.rint(np.linspace(0,74,11)).astype(int)]
            dep=frames[0].replace('/rgb/','/depth/')
            unit=json.loads(z.read(folder+'scene_camera.json'))[str(int(Path(dep).stem))]['depth_scale']
            d=Path('raw')/seq
            d.mkdir(parents=True,exist_ok=True)
            info={'scene':seq,'depth_scale_mm':unit,'files':[]}
            for j,key in enumerate(frames+[dep]):
                data=z.read(key)
                p=d/(f'{j:02d}.png' if j<11 else 'depth.png')
                p.write_bytes(data)
                info['files'].append({'path':p.as_posix(),'source':key,'sha256':hashlib.sha256(data).hexdigest()})
            (d/'frames.json').write_text(json.dumps(info,indent=2))
            return info
    with concurrent.futures.ThreadPoolExecutor(4) as pool:
        records=list(pool.map(stage,range(48,60)))
    Path('source_manifest.json').write_text(json.dumps(dict(dataset='BOP YCB-Video test',archive=meta,scenes=records),indent=2))


if __name__ == "__main__":
    main()
