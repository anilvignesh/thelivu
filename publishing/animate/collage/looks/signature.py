import mido,subprocess,numpy as np
from scipy.io import wavfile
SR=48000;SF='/usr/share/sounds/sf3/MuseScore_General_Full.sf3'
def r(prog,ev,n):
    m=mido.MidiFile(ticks_per_beat=960);t=mido.MidiTrack();m.tracks.append(t);t.append(mido.Message('program_change',program=prog));q=sorted([(a,1,p,v) for a,d,p,v in ev]+[(a+d,0,p,0) for a,d,p,v in ev]);c=0
    for a,on,p,v in q:k=int(a*1920);t.append(mido.Message('note_on' if on else 'note_off',note=p,velocity=v,time=k-c));c=k
    m.save(f'{n}.mid');subprocess.run(['fluidsynth','-ni','-q','-g','.7','-r',str(SR),'-F',f'{n}.wav',SF,f'{n}.mid'],check=True,stdout=subprocess.DEVNULL,stderr=subprocess.DEVNULL);return wavfile.read(f'{n}.wav')[1]/32768
b=.34
P=r(0,[(0.05,1.2,62,84),(0.05+b,1.2,69,84),(.05+3*b,2.6,74,100),(.05+3*b,2.6,50,92),(.05+3*b,2.6,38,90)],'sp');D=r(116,[(.05+3*b,2,36,112)],'sd');S=r(48,[(.05+3*b,1.7,p,62) for p in(50,57,62,66)],'ss')
N=int(3.2*SR);o=np.zeros((N,2))
for x,g in((P,1),(D,1.3),(S,.35)):k=min(N,len(x));o[:k]+=x[:k]*g
i,j=int((.05+2*b-.02)*SR),int((.05+3*b-.01)*SR);o[i:j]*=np.linspace(.35,.0,j-i)[:,None]
o*=np.minimum(1,(N-np.arange(N))/SR/.8)[:,None];o/=abs(o).max()/.85;wavfile.write('sig.wav',SR,(o*32767).astype(np.int16))
