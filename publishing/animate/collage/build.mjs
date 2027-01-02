import fs from 'fs';
const L=[['00_hook','In fourteen Kerala rice mills, nearly half the paddy was not there.',.4],['01_open','On the computer, fourteen Kerala rice mills held more than one lakh twenty four thousand tonnes of paddy.',.45],['02_count','Then auditors walked in, and counted.',3.3],['04_worth','Fifty nine thousand tonnes short. Worth one hundred and sixty eight crore rupees.',.5],['05_worst','Six mills were short by more than half. One was eighty four percent short.',.6],['06_chain','This is paddy the state buys from farmers. It becomes the rice in your ration shop.',.5],['07_fair','The auditors do not call it theft. Millers say the official yield is set too high.',.45],['075_made','Eight mills made up their shortage with rice bought elsewhere.',.75],['08_cover','But across ten mills, the money held as security covered less than half the shortage.',.55],['09_pay','So if it never comes back, who pays for the rest?',.85],['10_close','The computer said it was there. Someone had to go and look.',0]];
const W=fs.existsSync('voice/words.json')?JSON.parse(fs.readFileSync('voice/words.json')):null,D=fs.existsSync('voice/dur.json')?JSON.parse(fs.readFileSync('voice/dur.json')):null;
let t=.45;const V={};
for(const[id,text,after]of L){const ws=text.split(' ');const d=D&&D[id]?D[id]:ws.length/2.55+.15;let w;
 if(W&&W[id]&&W[id].length===ws.length)w=ws.map((x,i)=>({w:x,t0:t+W[id][i].t0,t1:t+W[id][i].t1}));
 else{const tot=ws.reduce((a,x)=>a+x.length+2,0);let u=0;w=ws.map(x=>{const a=u/tot;u+=x.length+2;return{w:x,t0:t+a*d*.97+.03,t1:t+u/tot*d*.97}})}
 V[id.split('_')[0]]={id,t0:t,t1:t+d,w};t+=d+after}
const q=V['02'].t1;const ENERGY=[[0,2],[V['02'].t0-.3,0],[V['04'].t0-.1,3],[V['06'].t0-.2,1],[V['07'].t0-.2,0],[V['075'].t0-.1,1],[V['08'].t0-.1,2],[V['09'].t0-.1,0],[V['10'].t0-.1,1]],RISE=[[q+.05,q+1.5]];
const DUR=Math.ceil((t+3.2)*30)/30;
const kl=(await import('@svg-maps/india')).default.locations.find(l=>l.id==='kl').path;
const C=fs.existsSync('credits.json')?JSON.parse(fs.readFileSync('credits.json')):{};let h=fs.readFileSync('tpl.html','utf8').replaceAll('__V__',JSON.stringify(V)).replaceAll('__DUR__',DUR.toFixed(3)).replaceAll('__KL__',kl).replaceAll('__C_SACKS__',C.sacks||'x').replaceAll('__C_HARV__',C.harvest||'x').replaceAll('__C_RICE__',C.rice||'x').replaceAll('__C_ALL__',C.all||'x');
fs.writeFileSync('paddy/index.html',h);fs.writeFileSync('timing.json',JSON.stringify({V,DUR,ENERGY,RISE}));console.log('dur',DUR);
