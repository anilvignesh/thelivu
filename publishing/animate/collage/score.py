import json,os,subprocess,numpy as np,mido
from scipy.signal import butter,sosfilt,fftconvolve
from scipy.io import wavfile
SR=48000;T=json.load(open('timing.json'));V=T['V'];D=T['DUR'];C=json.load(open('cues.json'));N=int((D+4)*SR)
SF='/usr/share/sounds/sf3/MuseScore_General_Full.sf3';rng=np.random.default_rng(11)
t0=lambda k:V[k]['t0'];t1=lambda k:V[k]['t1']
def word(k,s,n=0):
    m=[w for w in V[k]['w'] if w['w'].lower().startswith(s)];return m[n]['t0']
HIT=t1('02')+1.52;END=t1('10')+.55
ST={}                       # stem -> (program, notes[(t,dur,pitch,vel)])
def st(n,p):ST[n]=(p,[]);return ST[n][1]
pno=st('piano',0);stc=st('stacc',45);cel=st('cello',42);bas=st('bass',43);trm=st('trem',44);slo=st('slow',49);tai=st('taiko',116);tim=st('timp',47);vln=st('strings',48);htk=st('hit_taiko',116);htm=st('hit_timp',47);hpn=st('hit_piano',0)
hum=lambda:rng.normal(0,.006)
def nt(s,t,d,p,v):s.append((max(0,t+hum()),d,p,int(np.clip(v+rng.normal(0,3),1,120))))
CH=[[38,45,50,53,57],[34,46,50,53,58],[41,45,48,53,60],[36,43,48,52,55]]   # Dm Bb F C
def drive(a,b,lvl,bpm=100,start=0):
    """short cello and plucked strings, locked to the section's own start"""
    s=60/bpm/2;k=0;t=a
    while t<b-.08:
        c=CH[(start+k//16)%4];g=(t-a)/(b-a)
        p=[c[0]+12,c[0]+12,c[3],c[0]+12,c[2],c[0]+12,c[3],c[4]][k%8];ac=1 if k%8 in(0,3,6) else 0
        nt(cel,t,s*.55,p,46+lvl*12+ac*16+8*g);nt(stc,t,s*.9,p+12,40+lvl*10+ac*12)
        if k%8==0:nt(bas,t,s*3.6,c[0],58+lvl*9)
        if lvl>=2 and k%8 in(0,3,6):nt(tai,t,.6,[36,40,40][[0,3,6].index(k%8)],[74,48,56][[0,3,6].index(k%8)]+lvl*4)
        if lvl>=3 and k%2:nt(tai,t,.3,48,34+14*g)
        k+=1;t=a+k*s
def chord(s,t,d,ps,v):
    for p in ps:nt(s,t,d,p,v)
def slam(t,v=110,root=26):
    nt(htk,t,2,36,v);nt(htk,t,2,31,v);nt(htm,t,2,38,v-14);chord(hpn,t,3,[root,root+12],v-8);nt(bas,t,1.6,38,v-18)
# opening: one hit on the cover, then a pulse; second hit on "nearly half"
slam(.33,84);chord(trm,.35,word('00','nearly')-.5,[50,57],40);h=word('00','nearly')+.08;slam(h,100);drive(h+.02,t0('01')-.05,1)
drive(t0('01')-.05,t0('02')-.25,2,start=0)
# the count: almost nothing, then rising strings, then a hole, then the number
for i,(dt,p) in enumerate([(0,74),(.95,69),(1.75,65)]):nt(pno,t0('02')-.1+dt,2.2,p,52-4*i)
a=t1('02')-.1;L=HIT-.28-a
for i in range(14):chord(trm,a+i*L/14,L/14+.06,[50+(i//5),57+(i//4),62+(i//3)],int(28+i*6))
slam(HIT+.14,118);chord(vln,HIT+.16,2.3,[38,50,57,62],86);nt(htk,HIT+.42,1.4,36,92)
# evidence: full drive
drive(t0('04')-.1,t0('05')-.12,3,104,0);slam(word('04','worth'),88)
e=word('05','one')-.1;drive(t0('05')-.12,e,3,104,2);chord(trm,e,word('05','eighty')-e,[50,53,57],58);slam(word('05','eighty')+.1,106);nt(htk,word('05','short',1)+.05,1.5,36,96);chord(vln,word('05','eighty')+.12,1.5,[38,50,53,57],70)
# people: warm, slow, major
a=t0('06')-.15;b=t0('07')-.25;s=(b-a)/16
for i in range(16):
    c=[[41,48,53,57,60,65],[46,50,53,58,62,65],[36,48,52,55,60,64],[41,48,53,57,60,65]][i//4];nt(pno,a+i*s,1.4,c[[1,3,4,5][i%4]],54+(6 if i%4==0 else 0))
    if i%4==0:chord(slo,a+i*s,s*4+.3,c[1:4],50);nt(bas,a+i*s,s*4,c[0],42)
# the other side: plucked, spare
drive(t0('07')+.1,t0('075')-.2,0,84,0);drive(t0('075')-.1,t0('08')-.3,1,92,1)
# the money: builds until the gap opens
g=word('08','less');drive(t0('08')-.15,g,2,104,0);slam(g+.4,100);chord(vln,g+.42,t0('09')-g-.9,[38,50,57,62],72);drive(g+.55,t0('09')-.35,2,104,2)
# the question: single notes, a hole, two blows
for dt,p in((0,62),(.7,65)):nt(pno,t0('09')-.05+dt,1.8,p,50)
w=word('09','who');slam(w+.03,92);slam(word('09','pays')+.03,98);chord(slo,w+.5,t0('10')-w,[38,50,57],46)
# close: the opening motif, resolved
a=t0('10')-.1
for dt,p in((0,74),(.9,69),(1.6,65)):nt(pno,a+dt,2,p,54)
w=word('10','someone');chord(slo,w-.1,END-w+.3,[38,50,57,62],58)
for dt,p in((0,57),(.5,62),(1,65),(1.5,69)):nt(pno,w+dt,2,p,56)
chord(pno,END,4,[26,38,50,57,62,66],86);chord(slo,END,2,[38,50,57,62,66],60);nt(htk,END,2,36,80)
# a soft drum where the picture lands and no big hit is already there
big=[x[0] for x in htk]
for t,k,v in C:
    if k in('thud','boom') and min(abs(t-b) for b in big)>.35:nt(htk,t,1,38,62*v)
def render(name):
    prog,ev=ST[name];m=mido.MidiFile(ticks_per_beat=960);tr=mido.MidiTrack();m.tracks.append(tr);tr.append(mido.MetaMessage('set_tempo',tempo=500000));tr.append(mido.Message('program_change',program=prog))
    q=[]
    for t,d,p,v in ev:q+=[(t,1,p,v),(t+d,0,p,0)]
    q.sort(key=lambda x:(x[0],x[1]));c=0
    for t,on,p,v in q:
        k=int(t*1920);tr.append(mido.Message('note_on' if on else 'note_off',note=int(p),velocity=int(v),time=max(0,k-c)));c=max(c,k)
    m.save(f'/tmp/st_{name}.mid');return subprocess.Popen(['fluidsynth','-ni','-q','-g','0.7','-r',str(SR),'-o','synth.reverb.active=0','-o','synth.chorus.active=0','-F',f'/tmp/st_{name}.wav',SF,f'/tmp/st_{name}.mid'],stdout=subprocess.DEVNULL,stderr=subprocess.DEVNULL)
for p in[render(n) for n in ST]:p.wait()
def load(f):
    x=wavfile.read(f)[1]/32768;x=x if x.ndim>1 else np.stack([x,x],1);o=np.zeros((N,2));k=min(N,len(x));o[:k]=x[:k];return o
flt=lambda x,f,t:sosfilt(butter(2,f,t,fs=SR,output='sos'),x,axis=0)
GAIN=dict(piano=.85,stacc=.55,cello=.75,bass=.75,trem=.5,slow=.6,taiko=1.15,timp=.8,hit_taiko=1.5,hit_timp=1.1,hit_piano=1.0,strings=.55);PAN=dict(hit_taiko=0,hit_timp=-.1,hit_piano=0,piano=-.1,stacc=.35,cello=-.3,bass=.05,trem=0,slow=.1,taiko=0,timp=-.1,strings=.15)
mus=np.zeros((N,2));low=np.zeros((N,2));hit=np.zeros((N,2))
for n in ST:
    x=load(f'/tmp/st_{n}.wav')*GAIN[n];x*=np.array([1-max(0,PAN[n]),1+min(0,PAN[n])]);(hit if n[:3]=='hit' else low if n=='taiko' else mus)[:]+=x
tt=lambda d:np.arange(int(d*SR))/SR
def room(x,sec,wet,seed,pre=.02):
    r=np.random.default_rng(seed);o=x.copy()
    for k in(0,1):
        n=r.standard_normal(int(sec*SR))*np.exp(-tt(sec)*6.9/sec);n=flt(n,[180,5200],'band');n/=np.sqrt((n**2).sum());w=fftconvolve(x[:,k],n)[:N];o[:,k]+=np.roll(w,int(pre*SR))*wet
    return o
mus=room(mus,2.2,.34,1);low=room(low,1.8,.28,3);hit=room(hit,2.4,.3,4)
# effects: dry grain, paper and air, kept small
fx=np.zeros((N,2))
def put(t,x,g,p=0):
    i=int(max(0,t)*SR);x=x[:N-i]*g;fx[i:i+len(x),0]+=x*(1-max(0,p));fx[i:i+len(x),1]+=x*(1+min(0,p))
def grain(d,dens,lo=1500,hi=8000):
    x=np.zeros(int(d*SR));env=lambda u:np.sin(np.pi*min(1,u*1.05))**.6
    for u in np.sort(rng.random(int(d*dens))):
        i=int(u*(len(x)-400));f=rng.uniform(lo,hi);q=tt(.006);x[i:i+len(q)]+=np.sin(2*np.pi*f*q)*np.exp(-q*900)*rng.uniform(.2,1)*env(u)
    return x
def air(d,f0,f1):n=rng.standard_normal(int(d*SR));e=np.sin(np.pi*tt(d)/d)**2;a=flt(n,[f0,f0*2.2],'band');b=flt(n,[f1,f1*2],'band');u=tt(d)/d;return(a*(1-u)+b*u)*e
def paper():return flt(rng.standard_normal(int(.3*SR))*np.interp(tt(.3),np.linspace(0,.3,24),rng.random(24)**2),[1400,7000],'band')*np.sin(np.pi*tt(.3)/.3)
for t,k,v in C:
    if k in('whoosh','swish'):put(t-.05,air(.42,500,1700),.16*v)
    elif k=='marker':put(t,paper(),.5*v)
    elif k in('pour','drain'):put(t,grain(.9,170),.16*v,-.2)
    elif k=='rumble':put(t,grain(1.5,200,900,5000),.13,.1);[put(t+.55+i*.02,flt(rng.standard_normal(int(.09*SR)),[90,420],'band')*np.exp(-tt(.09)*40),.6*rng.uniform(.4,1),rng.uniform(-.6,.6)) for i in range(48)]
    elif k=='tick':put(t,grain(.07,500,1200,4200),.3*v,rng.uniform(-.5,.5))
    elif k=='lorry':put(t,flt(air(1.5,60,110),300,'low'),.35)
fx=room(fx,.7,.12,5)
# voice: cleaned, warmed, a little room
vo=np.zeros(N)
vp=[subprocess.Popen(['ffmpeg','-v','error','-y','-i',f"voice/{v['id']}.wav",'-af','aresample=48000,highpass=f=78,equalizer=f=170:t=q:w=1:g=1.8,equalizer=f=340:t=q:w=1.1:g=-2.2,equalizer=f=3400:t=q:w=1:g=2.2,deesser=i=0.35,acompressor=threshold=-22dB:ratio=3:attack=6:release=110:makeup=2,loudnorm=I=-17:TP=-2:LRA=6','-ar','48000','-ac','1',f"/tmp/v_{v['id']}.wav"]) for v in V.values()]
for p in vp:assert p.wait()==0
for v in V.values():
    x=wavfile.read(f"/tmp/v_{v['id']}.wav")[1]/32768;f=int(.008*SR);x[:f]*=np.linspace(0,1,f);x[-f:]*=np.linspace(1,0,f);i=int(v['t0']*SR);vo[i:i+len(x)]+=x[:N-i]
vs=room(np.stack([vo,vo],1),.35,.07,7,.008)
# duck music by the voice's own level, and only its middle range by more
e=np.sqrt(np.maximum(0,sosfilt(butter(1,5,'low',fs=SR,output='sos'),vo**2)));e=np.clip(e/.09,0,1);la=int(.07*SR);e=np.concatenate([e[la:],np.zeros(la)])[:,None]
mid=flt(mus,[500,4200],'band');mus=mus-mid*.42*e
under=mus*(1-.45*e)*1.25+low*(1-.38*e)
TARGET={'00':13,'01':12.5,'02':15,'04':12.5,'05':12,'06':14,'07':14.5,'075':13.5,'08':12,'09':14,'10':13.5}
rm=lambda x,i,j:np.sqrt((x[i:j]**2).mean()+1e-12);pts=[];G={}
for k in sorted(V,key=t0):
    i,j=int(t0(k)*SR),int(t1(k)*SR);g=rm(vo,i,j)/10**(TARGET[k]/20)/rm(under.mean(1),i,j);g=float(np.clip(g,.5,4.5));G[k]=round(g,2);pts+=[(t0(k)+.15,g),(t1(k)-.15,g)]
ride=np.interp(np.arange(N)/SR,*zip(*pts));print('ride',G)
q=np.arange(N)/SR;HG=np.interp(q,[HIT-.6,HIT-.4,HIT+2.4,HIT+2.7,END-.3,END-.1],[.85,2.3,2.3,.85,.85,1.5])
bed=under*ride[:,None]+hit*(1-.55*e)*HG[:,None]+fx*(1-.4*e)
hole=np.ones(N);i,j=int((HIT-.26)*SR),int((HIT+.06)*SR);hole[i:j]=.03;hole=np.convolve(hole,np.ones(960)/960,'same');bed*=hole[:,None]
m=(vs+bed)[:int(D*SR)];m=np.tanh(m*.95);m*=np.minimum(1,(D-np.arange(len(m))/SR)/.9)[:,None]
wavfile.write('mix.wav',SR,(np.clip(m,-1,1)*32767).astype(np.int16))
L=lambda f:float([l for l in subprocess.run(['ffmpeg','-hide_banner','-nostats','-i',f,'-af','ebur128','-f','null','-'],capture_output=True,text=True).stderr.split('\n') if ' I: ' in l][-1].split()[1])
g=-14-L('mix.wav')
for _ in range(3):
    subprocess.run(['ffmpeg','-v','error','-y','-i','mix.wav','-af',f'volume={g}dB,aresample=192000,alimiter=limit=0.84:attack=3:release=60:level=0,aresample=48000','paddy/mix.wav'],check=True);g+=-14-L('paddy/mix.wav')
b=bed.mean(1)
for k in sorted(V,key=t0):
    i,j=int(t0(k)*SR),int(t1(k)*SR);r=lambda x:10*np.log10((x[i:j]**2).mean()+1e-12);print(k,'voice over bed dB',round(r(vo)-r(b),1))
print({n:round(float(np.abs(load(f'/tmp/st_{n}.wav')).max()),2) for n in ST})
