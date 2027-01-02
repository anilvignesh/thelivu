from PIL import Image,ImageOps
import numpy as np
def scr(g,cell,ang):
    h,w=g.shape;y,x=np.mgrid[0:h,0:w];t=np.radians(ang);u=(x*np.cos(t)+y*np.sin(t))/cell;v=(-x*np.sin(t)+y*np.cos(t))/cell
    return .5+.25*(np.cos(2*np.pi*u)+np.cos(2*np.pi*v))
def layer(g,lo,hi,cell,ang,col,out,al=None):
    ink=np.clip((hi-g)/(hi-lo),0,1);m=np.clip((ink-(1-scr(g,cell,ang)))*cell*.6+.5,0,1)*(ink>.03)
    if al is not None:m=m*al
    o=np.zeros(g.shape+(4,),'uint8');o[...,:3]=col;o[...,3]=(m*255).astype('uint8');Image.fromarray(o).save(out)
B=(20,40,140);P=(255,72,120)
def photo(src,n,size,c,crop=None):
    im=Image.open(src).convert('L')
    if crop:w,h=im.size;im=im.crop((int(crop[0]*w),int(crop[1]*h),int(crop[2]*w),int(crop[3]*h)))
    im=ImageOps.autocontrast(ImageOps.fit(im,size,Image.LANCZOS,centering=c),cutoff=2);g=np.asarray(im,float)/255
    layer(g,.15,1.05,11,45,P,f'print/a/{n}_p.png');layer(g,-.05,.62,11,15,B,f'print/a/{n}_b.png')
photo('paddy/a/sacks.jpg','sk1',(1180,1250),(.45,.3));photo('paddy/a/harvest.jpg','hv',(1180,1200),(.3,.4))
s=Image.open('paddy/a/sack.png').convert('RGBA').resize((180,154),Image.LANCZOS);a=np.asarray(s,float);g=np.asarray(ImageOps.autocontrast(s.convert('L')),float)/255;al=(a[...,3]>120)*1.
layer(g,.1,1.25,9,45,P,'print/a/s_p.png',al);layer(g,-.1,.95,9,15,B,'print/a/s_b.png',al)
