import json,math
from fontTools.ttLib import TTFont
from fontTools.varLib import instancer
from PIL import Image,ImageDraw
import numpy as np
A='s/a/'
def inst(src,out,name,**ax):
    f=TTFont(A+src);f.flavor=None
    f=instancer.instantiateVariableFont(f,ax)
    for n in f['name'].names:
        if n.nameID in(1,4,6,16):n.string=name
    if out=='head.ttf':
        g=f['GSUB'].table;m={}
        for r in g.FeatureList.FeatureRecord:
            if r.FeatureTag=='tnum':
                for l in r.Feature.LookupListIndex:
                    for st in g.LookupList.Lookup[l].SubTable:m.update(getattr(getattr(st,'ExtSubTable',st),'mapping',{}))
        for t in f['cmap'].tables:
            for c in range(48,58):
                if c in t.cmap:t.cmap[c]=m.get(t.cmap[c],t.cmap[c])
        print('tnum',len(m))
    f.save('assets/'+out);h=f['hhea'];u=f['head'].unitsPerEm
    c=f.getBestCmap();print(out,u,h.ascent/u,h.descent/u,h.lineGap,'space',f['hmtx'][c[32]][0]/u if 32 in c else None)
inst('ArchivoW.woff2','head.ttf','TLHead',wght=900,wdth=62)
inst('ArchivoW.woff2','label.ttf','TLLabel',wght=800,wdth=100)
inst('ArchivoW.woff2','small.ttf','TLSmall',wght=700,wdth=100)
inst('AnekM.woff2','anek.ttf','TLAnek',wght=800)
SS=2
def stripes(w,h):
    # css repeating-linear-gradient(135deg, a 0 14, b 14 28)
    W,H=w*4,h*4;y,x=np.mgrid[0:H,0:W]/4.
    # 135deg: direction (1,1)/sqrt2, start at top-left corner line
    L=(w+h)/math.sqrt(2);d=((x-w/2)+(y-h/2))/math.sqrt(2)+L/2
    a=(d%28)<14;o=np.where(a[...,None],[201,35,26],[169,25,16]).astype('uint8')
    return Image.fromarray(o).resize((w,h),Image.BOX)
stripes(1080,922).save('assets/stripes.png')
s=99
def R():
    global s;s=s*16807%2147483647;return s/2147483647
v=[];
for i in range(100):v.append((R()*.8+(1-math.floor(i/10)/10)*.35,i))
v.sort(key=lambda a:-a[0]);hit=sorted(i for _,i in v[:48]);print('HIT',hit)
sk=Image.open(A+'sack.png').convert('RGBA');h=round(90*sk.height/sk.width);S2=sk.resize((180,h*2),Image.LANCZOS);S2.save('assets/sack.png');print('sack h',h)
def sheet(ids,out,red=False):
    im=Image.new('RGBA',(1920,1600))
    for i in ids:
        x,y=(i%10)*96,(i//10)*72
        if red:im.paste(stripes(88,60).resize((176,120),Image.LANCZOS),((x+3)*2,(y+2)*2))
        else:im.alpha_composite(S2,(x*2,y*2))
    im.save('assets/'+out)
sheet([i for i in range(100) if i not in hit],'kept.png');sheet(hit,'gone.png',True)
im=Image.new('RGBA',(1920,h*2));[im.alpha_composite(S2,(c*192,0)) for c in range(10)];im.save('assets/row.png')
# torch hole: alpha 0 to 97% of 300, 1 at 100%; canvas 2160x3840 centred
y,x=np.mgrid[0:3840:2,0:2160:2];d=np.hypot(x+1-1080,y+1-1920);a=np.clip((d/300-.97)/.03,0,1)
o=np.zeros((1920,1080,4),'uint8');o[...,:3]=[20,17,11];o[...,3]=(a*255).astype('uint8');Image.fromarray(o).save('assets/torch.png')
t=json.load(open('s/timing.json'));V=t['V'];CH=[]
import re
for k in V:
    c=[];ws=V[k]['w']
    for i,w in enumerate(ws):
        c.append(w)
        if (len(c)>=4 and len(ws)-i-1!=1) or re.search(r'[.,?]$',w['w']) or i==len(ws)-1:CH.append(c);c=[]
CH.sort(key=lambda c:c[0]['t0'])
for i,c in enumerate(CH):
    e=c[-1]['t1'];n=CH[i+1] if i+1<len(CH) else None
    a=c[0]['t0']-.06;b=n[0]['t0']-.06 if n and n[0]['t0']-e<.5 else e+.25
    if b>4.58 and a<16.74:print([w['w'] for w in c],round(a-4.58,3),round(b-4.58,3),[(round(w['t0']-.03-4.58,3),round(w['t1']+.06-4.58,3)) for w in c])
print('lakh',[w['t0']-4.58 for w in V['01']['w'] if w['w']=='lakh'],'q2',V['02']['t1']-4.58,V['01']['t0'],V['02']['t0'],V['04']['t0'])
