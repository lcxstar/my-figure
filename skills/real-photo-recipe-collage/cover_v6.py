"""Non-generative V6 cover: MobileSAM mask, local image-edge refinement, V5 renderer.
A box is optional but must be supplied when automatic rim detection is unreliable.
Use licensed photographic background. No model output is used as food pixels.
"""
from pathlib import Path
import argparse, json, hashlib, sys
import cv2
import numpy as np
from PIL import Image, ImageOps
import cover_photo, cover_qa


def clean_component(mask):
    m=np.asarray(mask,dtype=np.uint8)
    contours,_=cv2.findContours(m,cv2.RETR_EXTERNAL,cv2.CHAIN_APPROX_SIMPLE)
    if not contours: raise ValueError('empty segmentation')
    out=np.zeros_like(m)
    cv2.drawContours(out,[max(contours,key=cv2.contourArea)],-1,1,-1)
    return out


def refine_mask(rgb,mask):
    """Snap a smooth convex-dish candidate to nearby observed edges; no shape fill outside search band."""
    m=clean_component(mask)
    h,w=m.shape
    c,_=cv2.findContours(m,cv2.RETR_EXTERNAL,cv2.CHAIN_APPROX_NONE)
    c=max(c,key=cv2.contourArea)
    mu=cv2.moments(c)
    cx,cy=mu['m10']/mu['m00'],mu['m01']/mu['m00']
    # Bowl silhouettes are close to convex. Correct only small model concavities;
    # large discrepancies are a failure, never an excuse to fill arbitrary background.
    hull=cv2.convexHull(c)
    ratio=cv2.contourArea(c)/cv2.contourArea(hull)
    if ratio<.965: raise ValueError('dish mask differs substantially from convex hull')
    if ratio<.999:
        m=np.zeros_like(m);cv2.drawContours(m,[hull],-1,1,-1)
    # Use the model outline, not an ellipse, as the initial boundary.
    angles=np.linspace(0,2*np.pi,1440,endpoint=False)
    ca,sa=np.cos(angles),np.sin(angles)
    r=np.arange(0,int(np.hypot(w,h)),dtype=np.float32)
    xx=(cx+ca[:,None]*r).astype(np.float32); yy=(cy+sa[:,None]*r).astype(np.float32)
    polar=cv2.remap(m,xx,yy,cv2.INTER_NEAREST,borderMode=cv2.BORDER_CONSTANT)
    rs=(polar*(r[None,:]+1)).max(axis=1)-1
    if np.min(rs)<10: raise ValueError('invalid radial contour')
    # Only for a mostly convex complete bowl: reject missing radial interior.
    if (polar.sum(axis=1)/(rs+1)<.985).mean()>.04: raise ValueError('non-convex dish requires reviewed mask')
    rad=max(5,round(min(w,h)*.014)); offsets=np.arange(-rad,rad+1)
    rr=rs[:,None]+offsets
    lab=cv2.cvtColor(rgb,cv2.COLOR_RGB2LAB).astype(np.float32)
    def sample(delta):
        return cv2.remap(lab,(cx+ca[:,None]*(rr+delta)).astype(np.float32),(cy+sa[:,None]*(rr+delta)).astype(np.float32),cv2.INTER_LINEAR,borderMode=cv2.BORDER_REFLECT)
    # Compare interior/exterior color in a narrow band. Penalize departure from SAM.
    grad=np.linalg.norm(sample(3)-sample(-3),axis=2)
    # smooth around circumference to avoid chasing individual pixels
    grad=cv2.GaussianBlur(np.vstack([grad[-12:],grad,grad[:12]]),(1,13),2.5)[12:-12]
    score=grad-0.65*np.abs(offsets)[None,:]
    best=offsets[np.argmax(score,axis=1)].astype(np.float32)
    # suppress weak boundaries and use local robust smoothing
    strength=grad.max(axis=1); best*=np.clip((strength-8)/15,0,1)
    padded=np.r_[best[-30:],best,best[:30]].astype(np.float32)
    med=np.median(np.lib.stride_tricks.sliding_window_view(padded,31),axis=1)[15:-15]
    if len(med)!=len(rs): raise ValueError('refinement shape mismatch')
    smooth=cv2.GaussianBlur(np.r_[med[-20:],med,med[:20]][:,None],(1,21),4)[20:-20,0]
    radius=rs+smooth-.6
    pts=np.round(np.c_[cx+ca*radius,cy+sa*radius]*2).astype(np.int32)
    out=np.zeros((h*2,w*2),np.uint8);cv2.fillPoly(out,[pts],255)
    # Smooth tiny contour dents left by inner-rim/food edge responses. Keep
    # the filled increment bounded; never replace a strongly nonconvex object.
    cc,_=cv2.findContours(out,cv2.RETR_EXTERNAL,cv2.CHAIN_APPROX_NONE)
    contour=max(cc,key=cv2.contourArea); hull=cv2.convexHull(contour)
    if cv2.contourArea(contour)/cv2.contourArea(hull)>.992:
        cv2.drawContours(out,[hull],-1,255,-1)
    out=cv2.GaussianBlur(out,(7,7),1.25)
    return Image.fromarray(cv2.resize(out,(w,h),interpolation=cv2.INTER_AREA))


def segment(original,model_dir,box=None):
    import torch
    sys.path.insert(0,str(model_dir))
    from mobile_sam import sam_model_registry, SamPredictor
    torch.set_num_threads(min(4,torch.get_num_threads()))
    rgb=np.array(original);h,w=rgb.shape[:2]
    if box is None:
        ellipse,_=cover_photo.detect_dish_rim(original)
        rough=cover_photo._ellipse_mask(original.size,ellipse,0)
        x,y,X,Y=rough.getbbox();box=[x/w,y/h,X/w,Y/h]
    box=np.asarray(box,float)
    if box.shape!=(4,) or not np.all(np.isfinite(box)) or not (0<box[0]<box[2]<1 and 0<box[1]<box[3]<1): raise ValueError('invalid normalized box')
    model=sam_model_registry['vit_t'](checkpoint=str(Path(model_dir)/'mobile_sam.pt'));model.eval();pred=SamPredictor(model)
    pred.set_image(rgb)
    masks,scores,_=pred.predict(box=box*np.array([w,h,w,h]),multimask_output=True)
    i=int(np.argmax(scores));m=clean_component(masks[i])
    if scores[i]<.8: raise ValueError('low model confidence; review candidate')
    out=refine_mask(rgb,m)
    return out,{'method':'MobileSAM box + bounded observed edge refinement','scores':scores.tolist(),'selected':i,'box':box.tolist(),'weight_sha256':cover_photo.digest(Path(model_dir)/'mobile_sam.pt')}


def grounded_shadow(background, alpha, xy, strength, offset_fraction=(.012,.015)):
    """Contact AO and a foreshortened soft cast shadow, darkening actual cloth texture."""
    w,h=background.size;x,y=xy;fw,fh=alpha.size;cx=x+fw*.5;bottom=y+fh
    Y,X=np.ogrid[:h,:w];dx,dy=offset_fraction
    # Light from upper left; estimate the contact plane, not a duplicate full silhouette.
    cast=np.exp(-.5*((X-(cx+dx*w*3.2))/(fw*.33))**2-.5*((Y-(bottom-fh*.17+dy*h*1.1))/(fh*.115))**2)
    contact=np.exp(-.5*((X-(cx+dx*w*.25))/(fw*.19))**2-.5*((Y-(bottom-fh*.018))/(fh*.012))**2)
    ambient=np.exp(-.5*((X-cx)/(fw*.38))**2-.5*((Y-(bottom-fh*.18))/(fh*.15))**2)
    darkness=np.clip(strength*(1.5*cast+1.18*contact+.30*ambient),0,.42)
    rgb=np.asarray(background,dtype=np.float32)
    # Broad illumination gradient on the photographed textile; retain its texture.
    illumination=1.025+.055*(.75-X/w)-.035*(Y/h-.35)
    return Image.fromarray(np.uint8(np.round(np.clip(rgb*illumination[:,:,None]*(1-darkness[:,:,None]),0,255))))


def run(config):
    config=Path(config).resolve();data=json.loads(config.read_text());root=config.parent
    src=cover_photo.resolve(root,data['file']);sha=cover_photo.digest(src)
    if data.get('approved_source_sha256')!=sha: raise ValueError('source hash must match approved input')
    with Image.open(src) as im: original=ImageOps.exif_transpose(im).convert('RGB')
    if data['background'].get('mode')!='image': raise ValueError('V6 requires photographic background file')
    out=cover_photo.resolve(root,data['output']);out.parent.mkdir(parents=True,exist_ok=True)
    mask,info=segment(original,cover_photo.resolve(root,data['model_dir']),data.get('box'))
    mask_path=out.with_name(out.stem+'_model_mask.png');mask.save(mask_path)
    data['mask']={'mode':'alpha_file','file':str(mask_path)}
    data['shadow_style']='grounded_v6'; data['contact_shadow']=float(data.get('contact_shadow',.19))
    prepared=config.with_name(config.stem+'_render.json');prepared.write_text(json.dumps(data,indent=2))
    out,report=cover_photo.render(prepared)
    report['segmentation']=info;report['pipeline']='6.0';proof=out.with_name(out.stem+'_QA.json');proof.write_text(json.dumps(report,indent=2,ensure_ascii=False))
    qa=cover_qa.inspect(out,src,out.with_name(out.stem+'_final_mask.png'),grade_report=proof)
    out.with_name(out.stem+'_inspection.json').write_text(json.dumps(qa,indent=2,ensure_ascii=False))
    return out,qa

if __name__=='__main__':
    p=argparse.ArgumentParser();p.add_argument('--config',required=True);a=p.parse_args();print(run(a.config))
