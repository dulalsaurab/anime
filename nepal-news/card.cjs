require('./fonts.cjs');
const DRAWN=require('./art.cjs');
const {createCanvas,loadImage,GlobalFonts}=require('@napi-rs/canvas');
const fs=require('fs'),path=require('path');
// `card.cjs --check` reads an edition on stdin and only tests that the text fits. Exit code 3 means it does not.
const checking=process.argv[2]==='--check';
const out=process.argv[2],e=JSON.parse(fs.readFileSync(checking?0:path.join(out,'edition.json'),'utf8'));
class Overflow extends Error{}
const stem=i=>String(i+1).padStart(2,'0');
const fonts=['Noto Sans Devanagari','Kohinoor Devanagari','Devanagari Sangam MN','Nirmala UI'];
const ne=fonts.find(n=>GlobalFonts.has(n));if(!ne)throw Error('Install Noto Sans Devanagari first.');
const date=new Date(e.date+'T00:00:00Z');
const label=new Intl.DateTimeFormat('ne-NP-u-ca-gregory-nu-deva',{day:'numeric',month:'long',year:'numeric',timeZone:'Asia/Kathmandu'}).format(date);
const ink='#08232f',paper='#fff9e9',gold='#ffca65',mint='#84e3cf',mist='#d3e4e7';
async function card(story,index){
 const canvas=createCanvas(1920,1080),g=canvas.getContext('2d');
 function box(x,y,w,h,color){g.fillStyle=color;g.fillRect(x,y,w,h)}
 function dot(x,y,r,col){g.fillStyle=col;g.beginPath();g.arc(x,y,r,0,2*Math.PI);g.fill()}
 function txt(val,x,y,size,clr,weight=400,align='left'){
  g.fillStyle=clr;g.font=weight+' '+size+'px "'+ne+'", "Helvetica Neue", "Arial", "DejaVu Sans", sans-serif';g.textAlign=align;
  if(val)g.fillText(val,x,y);
 }
 function fit(text,sz,min,w,max){
  while(sz>=min){
   txt('',0,0,sz,paper,max===2?700:400);
   let lines=[];
   for(let p of text.split('\n')){
    let l=''; for(let v of p.trim().split(/\s+/)){if(g.measureText(l+' '+v).width>w&&l){lines.push(l);l=''}l+=(l?' ':'')+v}if(l)lines.push(l);
   }
   if(lines.length<=max&&lines.every(l=>g.measureText(l).width<=w))return [lines,sz];
   sz--
  }
  throw new Overflow('Shorten copy for story '+(index+1));
 }
 box(0,0,1920,1080,ink);box(84,161,1752,2,'#41606b');box(84,926,1752,2,'#41606b');
 dot(138,93,45,gold);box(84,90,108,54,ink);
 g.fillStyle=mint;g.beginPath();g.moveTo(83,102);g.lineTo(117,71);g.lineTo(128,80);g.lineTo(146,53);g.lineTo(174,87);g.lineTo(183,82);g.lineTo(198,102);g.fill();
 box(91,111,99,5,mint);box(105,123,71,4,mint);
 txt(e.sample?'बिहानको खबर':'बिहानका मुख्य खबर',221,111,61,paper,700);
 txt(label,1500,106,38,mist,400,'right');box(1543,61,2,47,'#57717a');txt(e.sample?'बिहानी संस्करण':'बिहान ६ बजे',1836,107,37,gold,700,'right');
 function badge(){box(1603,828,233,59,'#08232fdc');txt('साङ्केतिक चित्र',1719,869,28,paper,400,'center')}
 // A falling-market chart would imply a directional claim. Use the city illustration.
 const slots={parliament:[0,0],river:[1,0],farm:[0,1],market:[1,2],nepal:[1,2]};
 let art=path.join(__dirname,'assets',story.art==='cricket'?'cricket.png':'topics.png');
 if(!checking&&DRAWN[story.art]){
  g.save();g.beginPath();g.rect(1151,202,685,685);g.clip();g.translate(1151,202);DRAWN[story.art](g);g.restore();
  badge();
 }else if(!checking&&fs.existsSync(art)){
  let img=await loadImage(art);
  if(slots[story.art]) {
    const [col,row]=slots[story.art];
    g.drawImage(img,512*col+6,512*row+6,500,500,1151,202,685,685);
  } else g.drawImage(img,1151,202,685,685);
  badge();
 }else{
  box(1151,202,685,685,'#103844');dot(1494,536,250,'#164752');dot(1494,536,219,'#1c5760');
  txt(stem(index).replace(/\d/g,d=>'०१२३४५६७८९'[d]),1494,633,258,gold,700,'center');box(1242,770,504,5,mint);
 }
 const [head,h]=fit(story.title,100,53,992,2);
 const [detail,d]=fit(story.detail,48,29,945,3);
 let top=548-(head.length*h*1.27+detail.length*d*1.52+109)/2;
 box(86,top+1,62,7,gold);
 txt(story.category,173,top+20,42,mint,700);
 let y=top+74+h;
 for(let row of head){txt(row,82,y,h,paper,700);y+=h*1.27}
 y+=24;for(let row of detail){txt(row,85,y,d,mist);y+=d*1.52}
 if(y-d*1.52>880||top<221)throw new Overflow('Vertical overflow');
 const offset=e.sample?0:324;
 if(!e.sample){const n=e.stories.length,step=220/n; txt(stem(index),84,1012,40,gold,700); for(let k=0;k<n;k++)box(156+step*k,993,step*.78,7,k<=index?gold:'#47616b')}
 txt('स्रोत',84+offset,1014,32,gold,700);
 let names=story.sources.slice(0,2).map(s=>s.name).join('    •    ');
 let [_,size]=fit(names,34,23,1190-offset,1);
 txt(names,184+offset,1014,size,'#c4d9de');
 txt(e.sample?'नमुना प्रसारण   •   एआई वाचन':'एआई वाचन',1836,1014,31,'#b1c7ce',400,'right');
 if(!checking)fs.writeFileSync(path.join(out,stem(index)+'.png'),canvas.toBuffer('image/png'));
}
(async()=>{for(let i=0;i<e.stories.length;i++)await card(e.stories[i],i)})().catch(e=>{console.error(e);process.exitCode=e instanceof Overflow?3:1})
