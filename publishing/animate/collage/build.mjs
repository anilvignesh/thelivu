import fs from 'fs';
const L=[['01_open','On the computer, fourteen Kerala rice mills held more than one lakh twenty four thousand tonnes of paddy.',.5],['02_count','Then auditors walked in, and counted.',.15],['03_half','Nearly half of it was not there.',1.15],['04_worth','Fifty nine thousand tonnes short. Worth one hundred and sixty eight crore rupees.',.55],['05_worst','Six mills were short by more than half. One was eighty four percent short.',.6],['06_chain','This is paddy the state buys from farmers. It becomes the rice in your ration shop.',.5],['07_fair','The auditors do not call it theft. Millers say the official yield is set too high.',4.2],['08_cover','But across ten mills, the money held as security covered less than half the shortage.',.55],['09_pay','So if it never comes back, who pays for the rest?',.85],['10_close','The computer said it was there. Someone had to go and look.',0]];
const W=fs.existsSync('voice/words.json')?JSON.parse(fs.readFileSync('voice/words.json')):null,D=fs.existsSync('voice/dur.json')?JSON.parse(fs.readFileSync('voice/dur.json')):null;
let t=.35;const V={};
for(const[id,text,after]of L){const ws=text.split(' ');const d=D?D[id]:ws.length/2.55+.15;let w;
 if(W&&W[id]&&W[id].length===ws.length)w=ws.map((x,i)=>({w:x,t0:t+W[id][i].t0,t1:t+W[id][i].t1}));
 else{const tot=ws.reduce((a,x)=>a+x.length+2,0);let u=0;w=ws.map(x=>{const a=u/tot;u+=x.length+2;return{w:x,t0:t+a*d*.97+.03,t1:t+u/tot*d*.97}})}
 V[id.slice(0,2)]={id,t0:t,t1:t+d,w};t+=d+after}
const DUR=Math.ceil((t+3.2)*30)/30;
const kl=(await import('@svg-maps/india')).default.locations.find(l=>l.id==='kl').path;
let h=fs.readFileSync('tpl.html','utf8').replaceAll('__V__',JSON.stringify(V)).replaceAll('__DUR__',DUR.toFixed(3)).replaceAll('__KL__',kl);
fs.writeFileSync('paddy/index.html',h);fs.writeFileSync('timing.json',JSON.stringify({V,DUR}));console.log('dur',DUR);
