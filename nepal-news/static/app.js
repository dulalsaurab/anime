'use strict';
const $=id=>document.getElementById(id), csrf=document.querySelector('meta[name=csrf]').content;
let state, tab='today', running=false, loaded='', stopAt=Infinity;
const video=$('preview');
function el(tag,text,kind){const x=document.createElement(tag);if(text!==undefined)x.textContent=text;if(kind)x.className=kind;return x}
function button(t,fn,kind='secondary full'){const b=el('button',t,kind);b.type='button';b.onclick=fn;return b}
function link(name,url){const a=el('a',name);a.href=url;a.rel='noreferrer';a.target='_blank';return a}
function notice(text,bad=false){const n=$('status');n.textContent=text;n.className='notice'+(bad?' bad':'')+(running?' busy':'');n.hidden=!text}
async function api(url,body){
  const r=await fetch(url,body?{method:'POST',headers:{'X-Bihani':csrf},body}:{}), j=await r.json();
  if(!r.ok)throw Error(j.error||'Unable to complete this action.');
  return j;
}
function clock(){
 $('clock').textContent=new Intl.DateTimeFormat('en-US',{hour:'numeric',minute:'2-digit',timeZone:'Asia/Kathmandu'}).format(new Date())+'  ·  Kathmandu';
}
function busy(val){running=val;document.querySelectorAll('aside button,#open-settings,#stories button.copy').forEach(b=>b.disabled=val)}
async function monitor(){
 try{
  const job=await api('/api/progress');busy(job.busy);notice(job.message,job.error);
  if(job.busy)setTimeout(monitor,1200);else await refresh(false);
 }catch(e){busy(false);notice(e.message,true)}
}
async function start(action,form=new FormData()){
 if(running)return;
 busy(true);notice('Starting…');
 try{await api('/api/run/'+action,form);await monitor()}
 catch(e){busy(false);notice(e.message,true)}
}
function showSettings(google=false){
 const c=state.config,f=$('settings-form');f.reset();
 f.elements.voice.value=c.voice;f.elements.model.value=c.model;f.elements.channel.value=c.channel;
 f.elements.schedule.checked=c.schedule;f.elements.autoupload.checked=c.autoupload;
 $('storage').textContent=c.keychain?'Secrets are saved in the macOS login Keychain. Leave stored key fields empty to keep them.':'Keys are in memory for this session only. Environment variables also work.';
 f.elements.OPENAI_API_KEY.placeholder=c.research?'Saved · leave blank to keep':'Paste a new API key';
 f.elements.ELEVENLABS_API_KEY.placeholder=c.speech?'Saved · leave blank to keep':'Paste a new API key';
 $('clientstatus').textContent=c.google?'Desktop client saved. Select a file only to replace it.':'';
 $('google').open=google;$('settings-error').textContent='';$('setup').showModal();
}
async function saveSettings(form){
 try{
  await api('/api/settings',form);$('setup').close();$('settings-form').reset();await refresh(false);notice('Settings updated on this computer.');
 }catch(e){$('settings-error').textContent=e.message}
}
$('settings-form').onsubmit=e=>{e.preventDefault();saveSettings(new FormData(e.target))};
$('clear').onclick=()=>{if(confirm('Forget local credentials, disconnect YouTube and turn off the timer? Existing videos will remain.')){const f=new FormData();f.set('clear','yes');saveSettings(f)}};
$('open-settings').onclick=()=>showSettings();
document.querySelectorAll('.close').forEach(x=>x.onclick=()=>x.closest('dialog').close());
document.querySelectorAll('[data-tab]').forEach(x=>x.onclick=()=>{tab=x.dataset.tab;paint()});
function drawStory(s,i,meta){
 const row=el('article'),head=el('div',undefined,'row');
 head.append(el('span',String(i+1).padStart(2,'0')+'   /   '+s.category,'section'));
 if(meta)head.append(button('▶  Play story',()=>{stopAt=meta.start+meta.seconds;video.currentTime=meta.start;video.play()},'link'));
 row.append(head,el('h3',s.title.replaceAll('\n',' ')),el('p',s.script,'script'));
 const line=el('div',undefined,'row');
 let detail=el('details'),summary=el('summary','Sources & checks ('+s.sources.length+')');
 detail.append(summary);
 s.sources.forEach((z,n)=>{const x=el('p');x.append(link((n+1)+' · '+z.name+' ↗',z.url),el('small',z.exact===false?z.published_at.slice(0,10)+' (date only)':z.published_at||z.day),el('span',z.evidence||''));detail.append(x)});
 s.claims.forEach(c=>detail.append(el('p',c.fact+'  ['+c.sources.join(', ')+']','fact')));detail.append(el('p',s.note,'note'));
 const copy=button('Copy script',async()=>{try{await navigator.clipboard.writeText(s.script);copy.textContent='Copied'}catch{notice('Select the story text and copy it manually.')}},'link copy');
 line.append(detail,copy);row.append(line);return row;
}
function imports(e,sample){
 const wrap=el('details'), form=el('form');wrap.append(el('summary','Use downloaded MP3 files'));
 form.append(el('p','Copy each script into ElevenLabs and download its recording. Match one MP3 to each numbered story. No speech API call is made. Caption timing is estimated.'));
 e.stories.forEach((s,i)=>{const l=el('label',(i+1)+' · '+s.title.replaceAll('\n',' ')), f=el('input');f.type='file';f.required=true;f.accept='.mp3,audio/mpeg';f.name='audio'+(i+1);l.append(f);form.append(l)});
 const go=el('button','Build with recordings','secondary full');go.type='submit';form.append(go);
 form.onsubmit=ev=>{ev.preventDefault();const f=new FormData(form);f.set('copy',sample?state.sampleId:state.editionId);start(sample?'import-sample':'import',f)};
 wrap.append(form);return wrap;
}
function paint(){
 const cfg=state.config, sample=tab==='sample',edition=sample?state.sample:state.edition,meta=state.audio[tab];
 document.querySelectorAll('[data-tab]').forEach(x=>x.classList.toggle('active',x.dataset.tab===tab));
 $('cutoff').textContent=state.date+'   ·   06:00 NPT';$('schedule-label').textContent=cfg.schedule?'Daily drafts on':'Daily drafts off';
 const url=meta?'/media/'+tab+'/bulletin.mp4?v='+meta.digest:'/media/starter/demo.mp4';
 if(url!==loaded){video.pause();stopAt=Infinity;video.poster=meta?'/media/'+tab+'/01.png?v='+meta.digest:'/media/starter/poster.jpg';video.src=url;loaded=url}
 $('caption').textContent=meta?(sample?'Test · ':'Draft · ')+meta.qa.model+' · '+meta.qa.duration.toFixed(1)+' s · '+meta.qa.loudness_LUFS+' LUFS':'Archive sample · Piper Chitwan · 11.8 s';
 $('download').href=url+'&download=1';if(!meta)$('download').href=url+'?download=1';
 $('download').download=meta&&!sample?'Nepal-'+state.date+'.mp4':'voice-test.mp4';
 const files=$('links');files.replaceChildren();
 if(meta){
   for(const [name,label] of [['captions.ne.srt','Nepali captions'],['edition.json','Source notes'],['qa.json','Media checks']]){
     const a=link(label,'/media/'+tab+'/'+name+'?download=1');a.download=name;files.append(a)
   }
   if(meta.timeline.some(x=>x.timing.startsWith('estimate')))files.append(el('small','Estimated caption timing. Check the audio before uploading.'));
 }
 $('news-heading').textContent=sample?'Test script':'Story desk';
 $('count').textContent=edition?edition.stories.length+(sample?' story':' of 10 checked'):'Awaiting research';
 $('stories').replaceChildren(...(edition?edition.stories.map((s,i)=>drawStory(s,i,meta?.timeline[i])):[el('p','Your ten stories and their source links will appear here. The player above is a saved example.','empty')]));
 $('issues').replaceChildren();
 if(!sample && state.rejected.length){const d=el('details');d.append(el('summary','Held candidates ('+state.rejected.length+')'));state.rejected.forEach(x=>d.append(el('p',x)));$('issues').append(d)}
 if(!sample && state.publishers?.length){const d=el('details');d.append(el('summary','Publishers not read ('+state.publishers.length+')'));state.publishers.forEach(x=>d.append(el('p',x)));$('issues').append(d)}
 $('panel-title').textContent=sample?'Compare narration':'Build a bulletin';
 $('summary').textContent=sample?'Use the same cricket script to test your reader. The player starts with Piper until you make a new test.':'Ten Nepali reports: seven national, one world, one technology and one sport. One illustrated banner per story and a captioned 1080p video.';
 const creds=$('connections');creds.replaceChildren();
 for(const [label,ok] of [['OpenAI research',cfg.research],['ElevenLabs voice',cfg.speech&&cfg.voice]]){
   const r=el('div',undefined,'row');r.append(el('span',label),button(ok?'Configured':'Set up',()=>showSettings(),ok?'link ready':'link'));creds.append(r)
 }
 const a=$('actions');a.replaceChildren();
 if(sample){
   if(cfg.voice&&cfg.speech)a.append(button('Test ElevenLabs voice',()=>start('audition'),'primary full'));
   else a.append(button('Set up ElevenLabs',()=>showSettings(),'primary full'));
   if(meta?.qa.narrator!=='piper'&&meta)a.append(button('Replay Piper version',()=>start('demo')));
 }else{
   if(!cfg.research||!cfg.speech||!cfg.voice)a.append(button('Set up services',()=>showSettings(),'primary full'));
   else a.append(button(edition?'Build with ElevenLabs':'Generate bulletin',()=>start(edition?'render':'generate'),'primary full'));
   if(cfg.research&&!edition)a.append(button('Prepare scripts only',()=>start('prepare')));
   if(cfg.research)a.append(button('Research again',()=>{if(confirm('Start new research for this edition? This uses API credits.'))start('fresh')},'link full'));
 }
 $('manual').replaceChildren();if(edition)$('manual').append(imports(edition,sample));
 $('yt').hidden=sample;
 const y=$('yt-actions'),note=$('yt-note');y.replaceChildren();
 if(state.receipt){
    note.textContent=state.receipt.state==='received'?'This edition was already sent to YouTube.':'Check YouTube Studio before any further upload.';
    if(state.receipt.id)y.append(link('Open YouTube Studio ↗','https://studio.youtube.com/video/'+encodeURIComponent(state.receipt.id)+'/edit'));
 }else if(!cfg.connected){
   note.textContent='Optional. Verify your channel with Google to upload a reviewed video.';
   if(cfg.google&&cfg.channel)y.append(button('Connect YouTube',()=>start('connect')));else y.append(button('Set up channel',()=>showSettings(true)));
 }else{
   note.textContent='Connected · '+cfg.channel; y.append(button('Reconnect YouTube',()=>start('connect'),'link'));
   if(meta&&!sample)y.append(button('Review private upload',showUpload));else y.append(el('p','Generate a current edition to enable upload.'));
 }
 busy(running)
}
function showUpload(){
 const a=state.audio.today,f=$('send-form');f.reset();
 $('destination').textContent='Channel '+state.config.channel+' · AI narration disclosed';
 $('metadata').textContent=a.metadata.snippet.title+'\n\n'+a.metadata.snippet.description;
 f.onsubmit=e=>{e.preventDefault();const data=new FormData(f);data.set('digest',a.digest);data.set('channel',state.config.channel);$('confirm').close();start('upload',data)};
 $('confirm').showModal()
}
video.ontimeupdate=()=>{if(video.currentTime>=stopAt){stopAt=Infinity;video.pause()}};
video.onpause=()=>{stopAt=Infinity};
async function refresh(initial){
 try{state=await api('/api/state');paint();if(state.job.busy)monitor();else if(initial&&state.clock)notice(state.clock.message)}catch(e){notice(e.message,true)}
}
clock();setInterval(clock,30000);refresh(true);
setInterval(async()=>{
 if(running||!state||document.querySelector('dialog[open]'))return;
 try{const now=await api('/api/state');
 if(now.date!==state.date||now.clock?.time!==state.clock?.time||now.audio.today?.digest!==state.audio.today?.digest){
  state=now;paint();if(now.clock)notice(now.clock.message)
 }}catch{notice('Studio is offline. Restart the local app to reconnect.',true)}
},20000);
