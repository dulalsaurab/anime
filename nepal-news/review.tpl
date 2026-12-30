<!doctype html><html lang="en"><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1">
<title>बिहानको खबर · Voice review</title>
<style>
*{box-sizing:border-box}body{margin:0;background:#f6f4ee;color:#08232f;font:16px/1.6 system-ui,sans-serif}
main,header div{width:min(1420px,92%);margin:auto}
header{background:#08232f;color:#fff9e9}header div{display:flex;justify-content:space-between;align-items:center;padding:20px 0}
h1{font-size:28px;margin:0}h1:before{content:'◒';color:#ffca65;margin-right:12px}header span,.label{font:bold 12px/1.6 ui-monospace,monospace;letter-spacing:.08em}header span{color:#ffca65}
main{display:grid;grid-template-columns:1.28fr 1fr;gap:4%;padding:3vw 0}
video{display:block;width:100%;border-radius:12px;background:#08232f;aspect-ratio:16/9}
figure{margin:0;position:sticky;top:22px;align-self:start}figcaption{display:flex;justify-content:space-between;gap:12px;flex-wrap:wrap;margin:14px 0;color:#45616a;font:14px/1.6 ui-monospace,monospace}
h2{font-size:28px;line-height:1.4;margin:10px 0 20px}article{background:white;padding:24px;border-radius:14px;border:1px solid #dcded6;margin-bottom:20px}
button{font:inherit;display:flex;gap:14px;align-items:center;background:none;cursor:pointer;text-align:left;color:inherit;width:100%;padding:14px 8px;border:none;border-top:1px solid #dce5e2;font-size:20px}
button:hover,button.active{background:#e3f6ee}small{white-space:nowrap;font:13px ui-monospace,monospace;color:#00776d}
.label,a,b,summary{color:#00695f}details{border-top:1px solid #cadcd6;padding-top:14px;font-size:15px}summary{cursor:pointer;font-weight:600}
.note{background:#fff4d6;padding:14px;border-radius:8px}.hint{max-width:60ch;font-size:15px;color:#425d64}li{margin-bottom:.5em}
@media(max-width:840px){main{display:block}figure{position:static}article{padding:16px}h1{font-size:23px}header span{max-width:120px;text-align:right}}
</style>
<header><div><h1 lang="ne">बिहानको खबर</h1><span>$badge &nbsp; $date</span></div></header>
<main><figure><video controls playsinline preload="metadata" poster="01.png" src="bulletin.mp4"></video>
<figcaption><span>$voice · $model</span><span>$dur s · $level LUFS</span></figcaption>
<p class="hint">Select a sentence to replay it. Listen for a natural Nepali rhythm, clear names and exact numbers. Open the sources to check every line against the reports.</p>
<a href="captions.ne.srt" download>Save Nepali captions</a></figure><section>$stories</section></main>
<script>
const player=document.querySelector('video'), buttons=[...document.querySelectorAll('button')];
let stop=Infinity;
for(const b of buttons)b.onclick=()=>{player.currentTime=Number(b.dataset.from);stop=Number(b.dataset.until);player.play()};
function paint(){const t=player.currentTime;if(t>=stop){stop=Infinity;player.pause()}
for(const b of buttons)b.classList.toggle('active',t>=Number(b.dataset.from)&&t<Number(b.dataset.until));requestAnimationFrame(paint)}
player.onpause=()=>{stop=Infinity};paint();
</script></html>
