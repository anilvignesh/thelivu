import json,os,subprocess,numpy as np
from scipy.signal import butter,sosfilt,fftconvolve
from scipy.io import wavfile
SR=48000;T=json.load(open('timing.json'));V=T['V'];D=T['DUR'];C=json.load(open('cues.json'));N=int(D*SR)+SR*3
rng=np.random.default_rng(7);mus=np.zeros((N,2));fx=np.zeros((N,2));vo=np.zeros(N)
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
# music: 104 bpm plucked ostinato, D minor; drops out for the count and before the payoff
b=60/104;hz=lambda m:440*2**((m-69)/12)
def pl(m,d=.45):
    t=tt(d);f=hz(m);return (np.sin(2*np.pi*f*t)+.5*np.sin(4*np.pi*f*t)*np.exp(-t*14)+.25*np.sin(6*np.pi*f*t)*np.exp(-t*22))*np.exp(-t*8)*np.minimum(1,t*600)
ch=[[38,62,65,69,74],[34,58,62,65,70],[41,60,65,69,72],[36,60,64,67,72]];pat=[1,2,3,4,3,2,3,2]
quiet=[(V['02']['t0']-.5,V['03']['t1']),(V['03']['t1'],V['04']['t0']-.5),(V['07']['t0']-.5,V['07']['t1']),(V['09']['t0']-.3,V['10']['t0']-.4)]
lev=lambda t:.25 if any(a<=t<c for a,c in quiet) else 1
n=0;t=.0;tE=V['10']['t1']+.55
while t<tE-.1:
    c=ch[(n//16)%4];l=lev(t)
    add(mus,t,pl(c[pat[n%8]]),.20*l*(1.25 if n%4==0 else .85),.35*(-1)**n)
    if n%8 in(0,3,6) and l==1:
        x=tt(.5);add(mus,t,np.sin(2*np.pi*hz(c[0])*x)*np.exp(-x*6)*np.minimum(1,x*300),.42)
    if n%4==2 and l==1:x=tt(.06);add(mus,t,bp(ns(.06),6000,12000)*np.exp(-x*70),.22,.2)
    if n%16==0:
        d=b*8+.6;x=tt(d);p=sum(np.sin(2*np.pi*hz(m-12)*x+i)+.4*np.sin(2*np.pi*hz(m)*1.003*x) for i,m in enumerate(c[1:4]))*np.minimum(1,np.minimum(x/1.0,(d-x)/.8));add(mus,t,p,.045)
    n+=1;t=n*b/2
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
