"""Run only inside the independent scoring pipeline. No poses are extracted.
IDs 1..20 are fixed before any inference. Never return labels to generation.
"""
from pathlib import Path
import zipfile,hashlib,json,sys,re,io
from PIL import Image
import numpy as np
def main():
    m=json.loads(Path('source_manifest.json').read_text())
    out=Path('scoring_only')
    out.mkdir(exist_ok=True)
    targets=[]
    with zipfile.ZipFile(sys.argv[1]) as z:
        for scene in m['scenes']:
            prefix=f"test/{int(scene['scene']):06d}/"
            table=json.loads(z.read(prefix+'scene_gt.json'))
            keys=[Path(f['source']).stem for f in scene['files'][:11:2]]
            ids=[[int(rec['obj_id']) for rec in table[str(int(k))]] for k in keys]
            for i in sorted(set.intersection(*[set(row) for row in ids])):
                if not 1<=i<=20 or any(x['id']==i for x in targets): continue
                masks=[]
                for k,row in zip(keys,ids):
                    key=prefix+f'mask_visib/{k}_{row.index(i):06d}.png'
                    masks.append(np.asarray(Image.open(io.BytesIO(z.read(key))).resize((448,336),Image.Resampling.NEAREST))>0)
                dst=out/f'{i:02d}.npz'
                np.savez_compressed(dst,mask=masks)
                targets.append(dict(id=i,scene=scene['scene'],expected_container=i in (13,14),mask_sha256=hashlib.sha256(dst.read_bytes()).hexdigest()))
    assert sorted(t['id'] for t in targets)==list(range(1,21))
    (out/'targets.json').write_text(json.dumps(targets,indent=2))
    print([(t['id'],t['scene']) for t in targets])


if __name__ == "__main__":
    main()
