import json,os,subprocess,numpy as np
from scipy.signal import butter,sosfilt,fftconvolve
from scipy.io import wavfile
SR=48000;T=json.load(open('timing.json'));V=T['V'];D=T['DUR'];C=json.load(open('cues.json'));N=int(D*SR)+SR*3
ENERGY=T['ENERGY'];RISE=T['RISE'];rng=np.random.default_rng(7);mus=np.zeros((N,2));fx=np.zeros((N,2));vo=np.zeros(N)
def add(b,t,x,g=1,p=0):
    i=int(max(0,t)*SR);x=x[:N-i]*g;b[i:i+len(x),0]+=x*np.sqrt((1-p)/2)*1.2;b[i:i+len(x),1]+=x*np.sqrt((1+p)/2)*1.2
def bp(x,a,b):return sosfilt(butter(2,[a,b],'band',fs=SR,output='sos'),x)
def lp(x,f):return sosfilt(butter(2,f,'low',fs=SR,output='sos'),x)
tt=lambda d:np.arange(int(d*SR))/SR
def ns(d):return rng.standard_normal(int(d*SR))
def thud():t=tt(.35);return np.sin(2*np.pi*(95*t-60*t*t))*np.exp(-t*16)*.8+lp(ns(.35),1400)*np.exp(-t*55)*1.1
def boom():t=tt(1.6);return np.sin(2*np.pi*(38*t+26*(1-np.exp(-t*9))/3))*np.exp(-t*3)*1.3+lp(ns(1.6),900)*np.exp(-t*26)*1.4
def swish(d=.7):t=tt(d);e=np.sin(np.pi*t/d)**2;n=ns(d);return (bp(n,500,2200)*e+bp(n,2500,7000)*np.roll(e,3000)*.5)*.9
def whoosh():t=tt(.35);return bp(ns(.35),900,5000)*np.sin(np.pi*t/.35)**2*.7
def tick():t=tt(.05);return np.sin(2*np.pi*1900*t)*np.exp(-t*120)*.5
def coin():t=tt(.25);f=rng.uniform(2600,3600);return (np.sin(2*np.pi*f*t)+.6*np.sin(2*np.pi*f*1.51*t))*np.exp(-t*26)*.25
def marker():t=tt(.35);return bp(ns(.35),1800,6000)*(.5+.5*np.sign(np.sin(2*np.pi*31*t)))*np.sin(np.pi*t/.35)*.6
def pour(d=.8):t=tt(d);return bp(ns(d),2500,9000)*np.sin(np.pi*t/d)*.4*(0.6+.4*rng.random(len(t)))
def rumble():
    x=np.zeros(int(2*SR))
    for i in range(48):
        h=thud()*rng.uniform(.3,.7);k=int((.55+i*.019+rng.uniform(0,.03))*SR);x[k:k+len(h)]+=h
    return x*.55
def lorry():t=tt(1.5);return (lp(np.sign(np.sin(2*np.pi*(46*t+6*t*t))),420)*.5+lp(ns(1.5),500)*.4)*np.sin(np.pi*t/1.5)*.7
def drain():t=tt(.8);return np.sin(2*np.pi*(700*t-380*t*t))*np.sin(np.pi*t/.8)*.22+pour()[:len(t)]*.4
def end():t=tt(3);return sum(np.sin(2*np.pi*f*t)*np.exp(-t*(1.3+i*.3)) for i,f in enumerate([146.8,220,293.7,440]))*.25
F=dict(thud=thud,boom=boom,swish=swish,whoosh=whoosh,tick=tick,coin=coin,marker=marker,pour=pour,rumble=rumble,lorry=lorry,drain=drain,end=end)
for t,k,v in C:add(fx,t,F[k](),v*.5,rng.uniform(-.4,.4) if k in('tick','coin','thud') else 0)
# music: plucked strings, low drone and a chenda-like drum; each section has its own energy
BPM=100;b=60/BPM;hz=lambda m:440*2**((m-69)/12)
from scipy.signal import lfilter
def ks(m,d=1.6,br=.5):
    f=hz(m);n=int(SR/f);e=rng.standard_normal(n);e=np.convolve(e,np.ones(3)/3,'same');x=np.zeros(int(d*SR));x[:n]=e
    a=np.zeros(n+2);a[0]=1;a[n]=-.996*(1-br*.5);a[n+1]=-.996*(br*.5)
    y=lfilter([1],a,x);y/=np.abs(y).max()+1e-9;return y*np.minimum(1,(d-tt(d)[:len(y)])/.08)
def ch_hi():t=tt(.16);return (np.sin(2*np.pi*(430*t-500*t*t))*np.exp(-t*34)+bp(ns(.16),1500,6500)*np.exp(-t*60)*.9)*.8
def ch_lo():t=tt(.4);return (np.sin(2*np.pi*(150*t-90*t*t))*np.exp(-t*13)+lp(ns(.4),1800)*np.exp(-t*50)*.5)
def cym():t=tt(1.1);return bp(sum(np.sign(np.sin(2*np.pi*f*t+i)) for i,f in enumerate([2093,2637,3322,4217,5311])),3000,12000)*np.exp(-t*5)*.16
def sub(m,d):t=tt(d);return np.sin(2*np.pi*hz(m)*t)*np.minimum(1,np.minimum(t/.02,(d-t)/.1))
def riser(d):t=tt(d);return bp(ns(d),700,6000)*(t/d)**3*.5+np.sin(2*np.pi*(90*t+110*t*t/d))*(t/d)**3*.3
PL={m:ks(m) for m in range(36,82)}
ROOT=[38,38,34,36];ARP=[[50,57,62,65],[50,57,62,64],[46,53,58,62],[48,55,60,64]]
tE=V['10']['t1']+.55
def en(t):
    e=0
    for t0,v in ENERGY:
        if t>=t0:e=v
    return e
d=D;t=tt(d);dr=sum(np.sin(2*np.pi*hz(m)*t*(1+.0015*i)+i)*(.6+.4*np.sin(2*np.pi*.11*t+i)) for i,m in enumerate([38,45,50]));dr=lp(np.tanh(dr*.8),700)
env=np.interp(t,[x for p in range(0,int(d)+1) for x in(p,)],[(.5 if en(p)==0 else .8) for p in range(0,int(d)+1)]);add(mus,0,dr*env,.06)
n=0
while n*b/4<tE-.1:
    t=n*b/4;e=en(t);bar=(n//16)%4;s16=n%16
    if e>=1 and s16%4==0:add(mus,t,PL[ARP[bar][(n//4)%4]],.17,.3*(-1)**(n//4))
    if e>=2 and s16 in(2,6,10,14):add(mus,t,PL[ARP[bar][(n//4+2)%4]+12],.09,-.3)
    if e>=1 and s16==0:add(mus,t,sub(ROOT[bar],b*3),.17)
    if e>=2 and s16 in(0,10):add(mus,t,ch_lo(),.34)
    if e>=2 and s16 in(4,7,12,14):add(mus,t,ch_hi(),.12,.2)
    if e>=3 and s16 in(2,3,6,9,11,15):add(mus,t,ch_hi(),.10*rng.uniform(.7,1.1),-.25)
    if e>=3 and s16==8:add(mus,t,cym(),.10,.1)
    n+=1
for a0,a1 in RISE:add(fx,a0,riser(a1-a0),.45)
ir=ns(1.4)*np.exp(-tt(1.4)*4.5);ir/=np.sqrt((ir**2).sum())
for bus,w in((mus,.22),(fx,.14)):
    for k in(0,1):bus[:,k]+=fftconvolve(bus[:,k],ir)[:N]*w
have=all(os.path.exists(f"voice/{v['id']}.wav") for v in V.values())
if have:
    for v in V.values():
        subprocess.run(['ffmpeg','-v','error','-y','-i',f"voice/{v['id']}.wav",'-af','highpass=f=75,acompressor=threshold=-20dB:ratio=2.5:attack=8:release=120,loudnorm=I=-17:TP=-2:LRA=7','-ar','48000','-ac','1','/tmp/hf/v.wav'],check=True)
        x=wavfile.read('v.wav')[1]/32768;i=int(v['t0']*SR);vo[i:i+len(x)]+=x[:N-i]
g=np.ones(N)
for v in V.values():g[int(max(0,v['t0']-.1)*SR):int((v['t1']+.1)*SR)]=.42
g=lp(g,4)
m=mus*(g[:,None] if have else 1)*.62+fx*(.1+.9*g[:,None] if have else 1)
if have:m+=vo[:,None]*1.0
m=m[:int(D*SR)];m=np.tanh(m*1.0);f=np.minimum(1,(D-np.arange(len(m))/SR)/.5);m*=f[:,None]
wavfile.write('mix.wav',SR,(np.clip(m,-1,1)*32767).astype(np.int16))
subprocess.run('ffmpeg -v error -y -i mix.wav -af loudnorm=I=-14:TP=-1.2:LRA=9 -ar 48000 paddy/mix.wav',shell=True,check=True);print('voice',have,D)
if have:
    a=vo[:int(D*SR)];b=(mus*(g[:,None])*.62+fx*(.1+.9*g[:,None]))[:int(D*SR)].mean(1)
    for k in sorted(V):
        i,j=int(V[k]['t0']*SR),int(V[k]['t1']*SR);r=lambda x:10*np.log10((x[i:j]**2).mean()+1e-12);print(k,'voice over bed dB',round(r(a)-r(b),1))
