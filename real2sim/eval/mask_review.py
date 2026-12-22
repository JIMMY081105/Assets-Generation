"""Optional post-score visualization of the six IoUs using raw mask run lengths."""
from pathlib import Path as P
import base64,json,html,csv
import numpy as np
from real2sim.frozen_gates.score import get, sha
def encode(m):return base64.b64encode(np.packbits(m.reshape(-1)).tobytes()).decode('ascii')
def main():
    rows=get('scored.json')
    data=[]
    for r in sorted(rows,key=lambda t:(t['L0']=='PASS',t['iou'])):
        scene,n=r['scene'],r['name']
        truth=np.load('scoring_only/%02d.npz'%r['id'])['mask']
        pred=np.zeros_like(truth)
        chosen=-1
        if n:
            d=P('inputs')/n
            z=np.load(d/'masks.npz')
            pred[z['indices']//2]=z['mask']
            chosen=get(d/'l0.json')['crop_idx']
        x=np.count_nonzero(truth&pred,axis=(1,2))/np.maximum(1,np.count_nonzero(truth|pred,axis=(1,2)))
        assert abs(x.mean()-r['iou'])<1e-10
        for i in range(6):
            assert P(f'raw/{scene}/{i*2:02d}.png').is_file()
        data.append(dict(id=r['id'],track=n,scene=scene,ok=r['L0']=='PASS',iou=r['iou'],chosen=chosen,
                     frames=[dict(ref=encode(t),pred=encode(p),iou=float(v)) for t,p,v in zip(truth,pred,x)]))
    body="""<!doctype html><html lang="zh-CN"><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1">
<title>六帧跟踪核对 · Real2Sim</title>
<style>
*{box-sizing:border-box}body{margin:auto;background:#f5f6f6;color:#142b39;font:15px/1.55 system-ui,'Microsoft YaHei',sans-serif}
header{background:#102c3b;color:white;padding:28px max(4%,(100vw - 1440px)/2)}h1{margin:10px 0;font-size:30px}p{margin:6px 0}header a{color:#9be6d6}
main,nav{margin:auto;max-width:1480px;padding:12px 20px}nav{background:#f5f6f6;position:sticky;top:0;z-index:2;display:flex;flex-wrap:wrap;gap:16px;align-items:center;border-bottom:1px solid #ccdadd}
article{padding:16px;margin:0 0 16px;border:1px solid #d3dede;border-radius:6px;background:white}h2{font-size:17px;margin:0 0 10px}small{color:#4e6574;font-weight:400}strong{font-variant-numeric:tabular-nums}
.frames{display:grid;grid-template-columns:repeat(6,minmax(0,1fr));gap:6px}.tile{position:relative;aspect-ratio:4/3;background:#263444}
img,canvas{position:absolute;inset:0;width:100%;height:100%;object-fit:cover}canvas{opacity:.8;pointer-events:none}.legend:before{display:inline-block;content:"";background:var(--swatch);height:12px;width:12px;border-radius:2px;margin-right:5px}figcaption{font-size:12px;color:#475e6c;padding-top:3px}figure{margin:0}a{color:#16627b}
.bad{color:#ad3e23}.good{color:#066046}select{font:inherit;border:1px solid #99aeb7;padding:5px 10px;border-radius:4px;background:white;color:inherit}
@media(max-width:960px){.frames{grid-template-columns:repeat(3,minmax(0,1fr))}}@media(max-width:570px){.frames{grid-template-columns:repeat(2,minmax(0,1fr))}nav{position:static}}
</style><header><a href="../evidence.html">返回逐件证据</a><h1>哪些帧跟错了物体？</h1>
<p>按 L0 失败优先、六帧平均交并比从低到高排列。缺帧计零，均值至少 0.50 才通过。标有星号的是算法选作重建输入的帧。</p>
<p>真值只用于独立评分。切换图层查看漏掉的区域和误选的背景，点击画面可打开原始帧。</p></header>
<nav><select id="mode" aria-label="图层"><option value="both">叠加比较</option><option value="ref">仅评分真值</option><option value="pred">仅预测掩码</option><option value="none">仅原始 RGB</option></select>
<label><input type="checkbox" id="miss"> 只看 L0 失败</label>
<span class="legend" style="--swatch:#1ace98">重合</span><span class="legend" style="--swatch:#ffb032">真值独有</span><span class="legend" style="--swatch:#ed59b3">预测独有</span>
</nav><main id="items"></main>
<script>
const rows=__INSERT__,mode=document.querySelector('#mode'),miss=document.querySelector('#miss'),items=document.querySelector('#items');
let layers=[];
function pad(n){return String(n).padStart(2,'0')}
for(const t of rows){
 const card=document.createElement('article');card.dataset.pass=t.ok;items.append(card);
 card.innerHTML='<h2><a href="../evidence.html#t'+pad(t.id)+'">目标 '+pad(t.id)+'</a>　<span class="'+(t.ok?'good':'bad')+'">'+(t.ok?'L0 通过':'L0 未过')+' · '+t.iou.toFixed(3)+'</span>　<small>场景 '+t.scene+'  /  '+(t.track||'无匹配轨迹')+'</small></h2><div class="frames"></div>';
 t.frames.forEach((f,i)=>{
 const fig=document.createElement('figure'),url='../raw/'+t.scene+'/'+pad(2*i)+'.png';
 fig.innerHTML='<a href="'+url+'"><div class="tile"><img src="'+url+'" alt="场景 '+t.scene+' 第 '+(2*i)+' 帧"><canvas width="448" height="336"></canvas></div></a><figcaption>帧 '+pad(2*i)+' · IoU <strong>'+f.iou.toFixed(3)+'</strong>'+(t.chosen===2*i?'　★ 选中':'')+'</figcaption>';
 card.querySelector('.frames').append(fig);layers.push({ctx:fig.querySelector('canvas').getContext('2d'),a:atob(f.ref),b:atob(f.pred)});
 });
}
function paint(){
 for(const {ctx,a,b} of layers){
 const im=ctx.createImageData(448,336),v=im.data;let p=0;
 for(let k=0;k<a.length;k++){
 const x=a.charCodeAt(k),y=b.charCodeAt(k);
 if(!(x|y)){p+=32;continue}
 for(let m=128;m;m>>=1,p+=4){
 const u=(x&m)&&['ref','both'].includes(mode.value),w=(y&m)&&['pred','both'].includes(mode.value);
 if(!u&&!w)continue;
 v[p]=u?(w?26:255):237;v[p+1]=u?(w?206:176):89;v[p+2]=u?(w?152:50):179;v[p+3]=225;
 }}
 ctx.putImageData(im,0,0);
 }}
mode.onchange=paint;miss.onchange=()=>{for(let c of items.children)c.hidden=miss.checked&&c.dataset.pass==='true'};paint();
</script></html>"""
    P('scores/masks.html').write_text(body.replace('__INSERT__',json.dumps(data,separators=(',',':'))))
    print('rendered',len(data)*6,'mask comparisons')
if __name__=='__main__':main()
