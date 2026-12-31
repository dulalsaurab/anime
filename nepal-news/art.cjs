// Symbolic illustrations drawn in code, in the palette of assets/topics.png. Each fills 685 x 685.
const ink='#08232f',teal='#1f7f86',deep='#125660',mint='#84e3cf',gold='#ffca65',red='#d8432f',paper='#fff3d6',green='#3f8f56';
const disc=(g,x,y,r,c)=>{g.fillStyle=c;g.beginPath();g.arc(x,y,r,0,2*Math.PI);g.fill()};
const poly=(g,c,...p)=>{g.fillStyle=c;g.beginPath();p.forEach(([x,y],i)=>i?g.lineTo(x,y):g.moveTo(x,y));g.closePath();g.fill()};
const pill=(g,x,y,w,h,r,c)=>{g.fillStyle=c;g.beginPath();g.roundRect(x,y,w,h,r);g.fill()};
function sky(g){
 const s=g.createLinearGradient(0,0,0,685);s.addColorStop(0,deep);s.addColorStop(1,teal);
 g.fillStyle=s;g.fillRect(0,0,685,685);
}
function hills(g){
 poly(g,paper,[0,520],[120,410],[190,470],[310,370],[420,480],[520,400],[685,520],[685,685],[0,685]);
 poly(g,'#2d6f7c',[0,560],[110,480],[230,545],[350,470],[470,550],[590,490],[685,560],[685,685],[0,685]);
}
function world(g){
 sky(g);disc(g,560,125,62,gold);hills(g);
 const x=342,y=335,r=225;
 disc(g,x,y,r+14,ink);disc(g,x,y,r,'#2b9aa0');
 g.save();g.beginPath();g.arc(x,y,r,0,2*Math.PI);g.clip();
 g.strokeStyle='#bfeee3';g.lineWidth=5;
 for(const w of [75,155]){g.beginPath();g.ellipse(x,y,w,r,0,0,2*Math.PI);g.stroke()}
 g.beginPath();g.moveTo(x,y-r);g.lineTo(x,y+r);g.stroke();
 for(const d of [-120,0,120]){g.beginPath();g.moveTo(x-r,y+d);g.lineTo(x+r,y+d);g.stroke()}
 g.restore();
 g.strokeStyle=gold;g.lineWidth=9;g.beginPath();g.ellipse(x,y,300,92,-.42,0,2*Math.PI);g.stroke();
 disc(g,x+274,y-122,21,red);disc(g,x-274,y+122,21,red);
}
function tech(g){
 sky(g);disc(g,342,342,300,'#17646d');
 g.lineWidth=11;
 for(let i=0;i<5;i++){
  const p=222+i*60,c=i%2?gold:mint;g.strokeStyle=c;
  for(const [a,b,m,n] of [[p,170,p,70],[p,515,p,615],[170,p,70,p],[515,p,615,p]]){
   g.beginPath();g.moveTo(a,b);g.lineTo(m,n);g.stroke();disc(g,m,n,15,c);
  }
 }
 pill(g,160,160,365,365,34,ink);pill(g,184,184,317,317,22,'#0f4550');pill(g,248,248,189,189,16,red);
 pill(g,272,272,141,141,10,gold);poly(g,ink,[352,288],[300,352],[338,352],[326,398],[384,328],[346,328]);
}
function sports(g){
 sky(g);disc(g,560,125,62,gold);hills(g);
 g.fillStyle=green;g.fillRect(0,590,685,95);g.fillStyle='#4fa568';g.fillRect(0,590,685,14);
 g.strokeStyle='#e79c2f';g.lineWidth=26;
 for(const [x,a,b] of [[205,.5,1.5],[480,-.5,.5]]){g.beginPath();g.ellipse(x,235,78,88,0,a*Math.PI,b*Math.PI);g.stroke()}
 g.fillStyle=gold;g.beginPath();g.moveTo(190,130);g.lineTo(495,130);g.bezierCurveTo(490,330,430,400,372,415);
 g.lineTo(313,415);g.bezierCurveTo(255,400,195,330,190,130);g.fill();
 g.fillStyle='#ffe2a3';g.beginPath();g.moveTo(222,158);g.lineTo(262,158);g.bezierCurveTo(264,280,290,340,310,372);g.bezierCurveTo(250,335,226,270,222,158);g.fill();
 pill(g,172,108,341,34,14,'#e79c2f');g.fillStyle='#e79c2f';g.fillRect(318,412,50,80);
 pill(g,262,484,162,30,8,gold);pill(g,226,512,234,86,10,ink);pill(g,282,536,122,38,6,red);
}
module.exports={world,tech,sports};
