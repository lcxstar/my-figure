#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""STRICT original-pixel cover only: 2D compositing cannot reconstruct physical table contact for a handheld plate."""
from __future__ import annotations
import argparse
import hashlib
import json
from pathlib import Path
import numpy as np
from PIL import Image, ImageDraw, ImageEnhance, ImageFilter, ImageOps
import cv2
import math

VERSION = "5.0-adaptive-original-cover"
LIMITS = {"brightness":(.90,1.15),"contrast":(.90,1.15),
          "saturation":(.88,1.25),"sharpness":(.88,1.15),"shadow_lift":(0,.15)}
DEFAULT_COLORS = {"brightness":1.08,"contrast":1.08,
                  "saturation":1.18,"sharpness":1.10,"shadow_lift":.075}
DEFAULT_BACKGROUND = {"mode":"linen_botanical","base_color":"#D8D4D0",
                      "texture_strength":1.0,"pattern_opacity":0.34}

def digest(path):
    return hashlib.sha256(Path(path).read_bytes()).hexdigest()

def resolve(parent, name):
    p=Path(name)
    return p if p.is_absolute() else (parent/p).resolve()

def pair(x, title):
    if not isinstance(x,(list,tuple)) or len(x)!=2:
        raise ValueError(f"{title} 必须是包含两个数值的数组")
    a,b=map(float,x)
    if not 0<=a<=1 or not 0<=b<=1:
        raise ValueError(f"{title} 必须在 0~1 范围内")
    return a,b


def _ellipse_mask(size, ellipse, feather):
    """Use the actual rim ellipse. Crop geometry never includes the arm in centering."""
    w,h=size
    cx,cy,rx,ry,angle=map(float,ellipse)
    if not (0<rx and 0<ry and cx-rx>=-max(rx,ry)*.15 and
            cy-ry>=-max(rx,ry)*.15):
        raise ValueError("检测到的碗盘几何不合理")
    scale=2
    pts=[]
    phi=math.radians(angle)
    for k in range(360):
        theta=math.radians(k)
        u,v=rx*math.cos(theta),ry*math.sin(theta)
        px=cx+u*math.cos(phi)-v*math.sin(phi)
        py=cy+u*math.sin(phi)+v*math.cos(phi)
        pts.append((round(px*scale),round(py*scale)))
    if min(x for x,_ in pts)<0 or max(x for x,_ in pts)>=w*scale or min(y for _,y in pts)<0 or max(y for _,y in pts)>=h*scale:
        raise ValueError("碗盘外沿超出照片边缘，需要人工轮廓蒙版")
    mask=Image.new("L",(w*scale,h*scale),0)
    ImageDraw.Draw(mask).polygon(pts,fill=255)
    mask=mask.resize((w,h),Image.Resampling.LANCZOS)
    if feather:
        mask=mask.filter(ImageFilter.GaussianBlur(feather))
    return mask

def detect_dish_rim(original, confidence_min=0.72):
    """Detect external white plate/bowl rim; never use food saliency or hand centroid.
    Conservative detector: ambiguous objects are rejected, not silently re-centered.
    """
    if not (0.45<=confidence_min<=0.95):
        raise ValueError("confidence_min 范围为 0.45-0.95")
    w,h=original.size
    scale=min(1.,950/max(w,h))
    sw,sh=max(60,int(round(w*scale))),max(60,int(round(h*scale)))
    rgb=np.asarray(original.resize((sw,sh),Image.Resampling.LANCZOS))
    hsv=cv2.cvtColor(rgb,cv2.COLOR_RGB2HSV)
    # Plate and bowl are generally light neutral/white; hand is usually chromatic.
    bright=cv2.inRange(hsv,np.array([0,0,155],dtype=np.uint8),
                             np.array([179,80,255],dtype=np.uint8))
    bright=cv2.morphologyEx(bright,cv2.MORPH_CLOSE,
                           cv2.getStructuringElement(cv2.MORPH_ELLIPSE,(9,9)))
    contours,_=cv2.findContours(bright,cv2.RETR_EXTERNAL,cv2.CHAIN_APPROX_SIMPLE)
    found=[]
    for c in contours:
        if len(c)<5: continue
        area=cv2.contourArea(c)
        if area<sw*sh*.095: continue
        x,y,cw,ch=cv2.boundingRect(c)
        if cw<sw*.43 or cw>sw*.995 or ch<sh*.26 or ch>sh*.90:continue
        if min(x,y)<3 or x+cw>sw-3 or y+ch>sh-3:continue
        (cx,cy),(major,minor),angle=cv2.fitEllipse(c)
        # cv2.fitEllipse always returns the center and two orthogonal diameters.
        rx,ry=major/2,minor/2
        if not (.20*sw<cx<.80*sw and .19*sh<cy<.84*sh):continue
        if min(rx,ry)<sw*.13:continue
        shape_ratio=max(rx,ry)/min(rx,ry)
        if shape_ratio>1.95:continue
        ellipse_area=math.pi*rx*ry
        fill_ratio=area/max(1,ellipse_area)
        if not .70<=fill_ratio<=1.22:continue
        boundary=c.reshape(-1,2).astype(float)
        # Ellipse fit quality (normalized implicit ellipse-distance residual).
        p=math.radians(angle)
        dx,dy=boundary[:,0]-cx,boundary[:,1]-cy
        u=dx*math.cos(p)+dy*math.sin(p)
        v=-dx*math.sin(p)+dy*math.cos(p)
        radial=np.sqrt((u/max(rx,1))**2+(v/max(ry,1))**2)
        residual=float(np.quantile(np.abs(radial-1),.75))
        contour_fit=max(0.,1.-residual/.14)
        central=max(0.,1.-abs(cx/sw-.5)-abs(cy/sh-.5))
        strength=min(1.,(cw/sw)/.75)
        quality=.66*contour_fit+.20*min(1.,fill_ratio)+.09*strength+.05*central
        found.append((quality,(cx,cy,rx,ry,angle),area,contour_fit))
    if not found:
        raise ValueError("自动定位失败：无法可靠识别完整白色盘/碗外沿；请使用人工确认的 alpha_file 蒙版，不得套用旧图中心")
    quality,ellipse,area,fit=max(found,key=lambda t:t[0])
    if quality<confidence_min:
        raise ValueError(f"碗盘轮廓检测置信度不足（{quality:.3f}），需要人工蒙版或校准，禁止自动输出错误居中图")
    center_x,center_y,rad_x,rad_y,angle=ellipse
    geometry=[center_x/scale,center_y/scale,rad_x/scale,rad_y/scale,angle]
    return geometry,{"method":"white_rim_external_contour_fitEllipse",
                     "confidence":round(quality,4),
                     "fit_quality":round(fit,4),
                     "center_source_px":[round(geometry[0],2),round(geometry[1],2)],
                     "ellipse_source_px":[round(v,2) for v in geometry],
                     "hand_used_for_center":False,
                     "warning":"仅适用外沿明亮、轮廓完整的盘/碗；输出必须目视确认，不能保证无损去手"}

def make_mask(size, data, parent, original=None):
    w,h=size
    if data.get("mode")=="auto_plate":
        if original is None: raise ValueError("auto_plate 需要真实原片输入")
        ellipse,meta=detect_dish_rim(original,float(data.get("confidence_min",.72)))
        mask=_ellipse_mask(size,ellipse,float(data.get("feather_px",1.0)))
        return mask, {"mode":"auto_plate",**meta}
    if data.get("mode")=="alpha_file":
        p=resolve(parent,data["file"])
        with Image.open(p) as im: mask=im.convert("L")
        if mask.size!=size: raise ValueError("蒙版尺寸必须等于原图尺寸；不可自动拉伸")
        return mask, {"mode":"alpha_file","sha256":digest(p),"source":str(p)}
    if data.get("mode")!="ellipse":
        raise ValueError("mask.mode 必须为 auto_plate、ellipse 或 alpha_file")
    cx,cy=pair(data["center"],"mask.center")
    rx,ry=pair(data["radius"],"mask.radius")
    if rx<=0 or ry<=0 or cx-rx<0 or cy-ry<0 or cx+rx>1 or cy+ry>1:
        raise ValueError("主体标注超出原图范围，拒绝补画盘沿")
    feather=float(data.get("feather_px",1.25))
    if feather<0 or feather>3: raise ValueError("feather_px 允许 0~3")
    supersample=3
    m=Image.new("L",(w*supersample,h*supersample),0)
    ImageDraw.Draw(m).ellipse((round((cx-rx)*w*supersample),
                               round((cy-ry)*h*supersample),
                               round((cx+rx)*w*supersample),
                               round((cy+ry)*h*supersample)),fill=255)
    m=m.resize(size,Image.Resampling.LANCZOS)
    if feather: m=m.filter(ImageFilter.GaussianBlur(feather))
    return m, {"mode":"ellipse","warning":"椭圆只是近似，需人工检查真实盘沿和手的残留"}


def rgb(code):
    if not isinstance(code,str) or len(code)!=7 or not code.startswith("#"):
        raise ValueError("颜色必须为 #RRGGBB")
    try: return tuple(int(code[k:k+2],16) for k in (1,3,5))
    except ValueError as exc: raise ValueError("背景颜色无效") from exc

def botanical_background(size, options):
    """Deterministic neutral linen with soft natural leaf sprigs. Background only."""
    w,h=size
    base_color=options.get("base_color","#D8D4D0")
    base=np.asarray(rgb(base_color),dtype=np.float32)
    texture=float(options.get("texture_strength",1.0))
    opacity=float(options.get("pattern_opacity",.34))
    if not (0<=texture<=1.8 and 0<=opacity<=.70):
        raise ValueError("桌布纹理强度或植物纹透明度超出允许范围")
    rng=np.random.default_rng(20261104)
    lowres=rng.normal(0,1,(max(10,h//40),max(10,w//40))).astype(np.float32)
    low=cv2.resize(lowres,(w,h),interpolation=cv2.INTER_CUBIC)
    grain=rng.normal(0,.72,(h,w)).astype(np.float32)
    arr=np.uint8(np.clip(base[None,None,:]+(1.15*low+grain)[:,:,None]*texture,0,255))
    bg=Image.fromarray(arr,"RGB").convert("RGBA")
    ink=Image.new("RGBA",(w,h),(0,0,0,0))
    draw=ImageDraw.Draw(ink)
    stems=[
        [(-.02,.255),(.025,.175),(.068,.120),(.14,.055),(.22,-.015)],
        [(.95,-.03),(.995,.055),(1.01,.115),(.92,.155),(.81,.205)],
        [(-.04,.76),(.02,.775),(.06,.83),(.11,.905),(.20,.99)],
        [(1.025,.80),(.97,.86),(.94,.90),(.87,.955),(.80,1.03)],
        [(.36,-.04),(.25,.01),(.19,.047),(.13,.095)],
    ]
    def at(a):
        return (round(a[0]*w),round(a[1]*h))
    def bezier(points,t):
        v=np.array(points,float)
        for _ in range(len(points)-1):
            v=(1-t)*v[:-1]+t*v[1:]
        return v[0]
    stem_rgba=(115,136,110,round(opacity*255*.44))
    leaf_rgba=(127,143,117,round(opacity*255*.53))
    for index,controls in enumerate(stems):
        curve=[at(bezier(controls,float(t))) for t in np.linspace(0,1,120)]
        draw.line(curve,fill=stem_rgba,width=max(2,round(w*.0018)),joint="curve")
        for j,t in enumerate(np.linspace(.10,.92,8)):
            q=bezier(controls,float(t))
            before=bezier(controls,max(0,float(t)-.02))
            after=bezier(controls,min(1,float(t)+.02))
            tangent=(after-before)*np.array([w,h])
            tangent=tangent/max(1,np.linalg.norm(tangent))
            perp=np.array([-tangent[1],tangent[0]])
            origin=np.asarray(at(q),float)
            side=1 if (j+index)%2 else -1
            length=(24+11*(1-float(t)))*(1+.15*math.sin(j+index))
            direction=(perp*side+tangent*.37)
            direction=direction/np.linalg.norm(direction)
            start=origin+direction*length*.28
            tip=origin+direction*length
            draw.line([tuple(origin),tuple(start)],fill=stem_rgba,width=1)
            axis=(tip-start)/np.linalg.norm(tip-start)
            transverse=np.array([-axis[1],axis[0]])
            half_width=4.4+1.5*math.cos(j+index)
            boundary=[]
            for sign in (1,-1):
                ts=np.linspace(0,1,10) if sign==1 else np.linspace(1,0,10)
                for u in ts:
                    pt=start+(tip-start)*u+transverse*(sign*half_width*math.sin(math.pi*u)**.78)
                    boundary.append(tuple(np.round(pt).astype(int)))
            draw.polygon(boundary,fill=leaf_rgba)
    ink=ink.filter(ImageFilter.GaussianBlur(max(1.5,w/520)))
    result=Image.alpha_composite(bg,ink).convert("RGB")
    return result,{"mode":"linen_botanical","base_color":base_color,
                   "texture_strength":texture,"pattern_opacity":opacity,
                   "seed":20261104,
                   "note":"程序生成的柔和植物布纹；若要照片级质感，应使用 background.mode=image 及无菜品的真实布料底图"}

def make_background(size,settings,parent):
    """Supports old solid-color configs, a deterministic linen design, or a real cloth photo."""
    if isinstance(settings,str):
        return Image.new("RGB",size,rgb(settings)),{"mode":"solid","color":settings}
    config={**DEFAULT_BACKGROUND,**(settings or {})}
    mode=config.get("mode")
    if mode=="linen_botanical": return botanical_background(size,config)
    if mode=="solid":
        color=config.get("color","#D0D0CB")
        return Image.new("RGB",size,rgb(color)),{"mode":"solid","color":color}
    if mode=="image":
        image_path=resolve(parent,config["file"])
        with Image.open(image_path) as im:
            bg=ImageOps.fit(ImageOps.exif_transpose(im).convert("RGB"),size,
                            method=Image.Resampling.LANCZOS,
                            centering=pair(config.get("crop_center",[.5,.5]),
                                           "background.crop_center"))
        return bg,{"mode":"image","source":str(image_path),"sha256":digest(image_path)}
    raise ValueError("background.mode 仅支持 linen_botanical、image、solid")

def grade_original(original, mask, color, white_balance="auto"):
    """Non-generative, original-resolution correction before crop; mask limits measurement."""
    arr=np.asarray(original,dtype=np.float32)
    inside=np.asarray(mask)>=240
    dist=cv2.distanceTransform(inside.astype(np.uint8),cv2.DIST_L2,5)
    peak=float(dist.max())
    hsv=cv2.cvtColor(np.asarray(original),cv2.COLOR_RGB2HSV)
    rim=(dist>max(2,peak*.025)) & (dist<peak*.22) & (hsv[:,:,1]<65) & (hsv[:,:,2]>175)
    gains=np.ones(3,dtype=np.float32)
    count=int(rim.sum())
    if white_balance not in ("auto","none"):
        raise ValueError("white_balance must be auto or none")
    if white_balance=="auto" and count>=max(100,int(inside.sum()*.005)):
        neutral=np.median(arr[rim],axis=0)
        gains=np.clip(neutral.mean()/np.maximum(neutral,1),.88,1.12)
        wb_status="rim_neutral_sample"
    else:
        wb_status="disabled" if white_balance=="none" else "no_reliable_neutral_sample"
    a=np.clip(arr*gains,0,255)/255.
    # Lift shadows smoothly, with no change to pure white.
    a=np.clip(a+float(color["shadow_lift"])*4*a*(1-a)**2,0,1)
    graded=Image.fromarray(np.uint8(np.round(a*255)),"RGB")
    # Keep contrast pivot on the dish rather than the old kitchen background.
    a=np.asarray(graded,dtype=np.float32)
    a=np.clip(a*float(color["brightness"]),0,255)
    pivot=float(a[inside].mean()) if inside.any() else 127.5
    a=np.clip(pivot+(a-pivot)*float(color["contrast"]),0,255)
    graded=Image.fromarray(np.uint8(np.round(a)),"RGB")
    graded=ImageEnhance.Color(graded).enhance(float(color["saturation"]))
    graded=ImageEnhance.Sharpness(graded).enhance(float(color["sharpness"]))
    return graded,{"white_balance_method":wb_status,"neutral_sample_pixels":count,
                   "white_balance_rgb_gains":[round(float(v),5) for v in gains]}



def grade_adaptive(original, mask, white_balance="auto"):
    """Choose bounded corrections from the original subject, not the kitchen.
    Luminance tone curves keep highlights; chroma scaling stays in gamut.
    This is deterministic non-generative correction, not aesthetic recognition.
    """
    if white_balance not in ("auto","none"):
        raise ValueError("white_balance must be auto or none")
    arr=np.asarray(original,dtype=np.float32)/255.
    inside=np.asarray(mask)>=240
    if int(inside.sum())<100:
        raise ValueError("可靠主体蒙版像素不足")
    # Use actual neutral rim samples only; no gray-world correction.
    dist=cv2.distanceTransform(inside.astype(np.uint8),cv2.DIST_L2,5)
    peak=float(dist.max())
    hsv=cv2.cvtColor(np.asarray(original),cv2.COLOR_RGB2HSV)
    rim=(dist>max(2,peak*.025)) & (dist<peak*.22) & (hsv[:,:,1]<65) & (hsv[:,:,2]>175)
    count=int(rim.sum())
    gains=np.ones(3,dtype=np.float32)
    if white_balance=="auto" and count>=max(100,int(inside.sum()*.005)):
        neutral=np.median(arr[rim],axis=0)
        gains=np.clip(neutral.mean()/np.maximum(neutral,.001),.94,1.06)
        wb_status="rim_neutral_sample"
    else:
        wb_status="disabled" if white_balance=="none" else "no_reliable_neutral_sample"
    # Compress any white-balance overflow proportionally instead of clipping channels.
    a=arr*gains
    a/=np.maximum(1.,a.max(axis=2,keepdims=True))
    weights=np.array([.2126,.7152,.0722],dtype=np.float32)
    lum=a@weights
    p10,p50,p90=np.quantile(lum[inside],[.1,.5,.9])
    # Dark photographs get stronger correction. Well-exposed photos can remain unchanged.
    lift=float(np.clip((.27-p10)*.32,0,.085))
    mid=float(np.clip((.56-p50)*.42,0,.10))
    if p90>.88:
        mid*=float(np.clip((1.-p90)/.12,.15,1.))
    target=lum+lift*4*lum*(1-lum)**2+mid*4*lum*(1-lum)
    target=np.clip(target,0,1)
    # Highlight shoulder: no channel is allowed to cross the previous headroom.
    ratio=np.minimum(target/np.maximum(lum,1e-6),1./np.maximum(a.max(axis=2),1e-6))
    ratio=np.where(lum>1e-6,ratio,1.)
    a*=ratio[:,:,None]
    hsv_f=cv2.cvtColor(np.ascontiguousarray(a,dtype=np.float32),cv2.COLOR_RGB2HSV)
    chromatic=inside & (hsv_f[:,:,1]>.12) & (hsv_f[:,:,2]>.15)
    sat75=float(np.quantile(hsv_f[:,:,1][chromatic],.75)) if chromatic.any() else 0.
    sat_gain=float(np.clip((.66-sat75)*.25,0,.10)) if chromatic.any() else 0.
    lum=a@weights
    chroma=a-lum[:,:,None]
    desired=1.+sat_gain*(1.-hsv_f[:,:,1])*(1.-lum**2)
    # Keep every color in gamut without channel clipping or changing luminance.
    limit_pos=np.where(chroma>1e-6,(1.-lum[:,:,None])/np.maximum(chroma,1e-6),np.inf)
    limit_neg=np.where(chroma< -1e-6,lum[:,:,None]/np.maximum(-chroma,1e-6),np.inf)
    limit=np.minimum(limit_pos,limit_neg).min(axis=2)
    a=lum[:,:,None]+chroma*np.minimum(desired,limit)[:,:,None]
    graded=Image.fromarray(np.uint8(np.round(np.clip(a,0,1)*255)),"RGB")
    params={"shadow_lift":round(lift,5),"midtone_lift":round(mid,5),
            "saturation_gain":round(sat_gain,5),"sharpness":1.0,
            "subject_luma_p10_p50_p90":[round(float(v),5) for v in (p10,p50,p90)],
            "subject_chromatic_saturation_p75":round(sat75,5)}
    meta={"white_balance_method":wb_status,"neutral_sample_pixels":count,
          "white_balance_rgb_gains":[round(float(v),5) for v in gains]}
    return graded,meta,params


def add_layered_shadow(background, alpha, xy, strength, offset_fraction=(.012,.015)):
    """Two deterministic layers: directional silhouette and narrow contact.
    Does not reconstruct unseen dish feet or infer lighting from a single photo.
    """
    w,h=background.size
    x,y=xy
    fw,fh=alpha.size
    dx,dy=offset_fraction
    if not all(math.isfinite(v) and abs(v)<=.05 for v in (dx,dy)):
        raise ValueError("shadow_offset_fraction must be within +/-0.05")
    directional=Image.new("L",(w,h),0)
    directional.paste(alpha,(x+round(w*dx),y+round(h*dy)))
    directional=directional.filter(ImageFilter.GaussianBlur(max(2,round(w*.018))))
    directional=directional.point(lambda p:round(p*strength*.85))
    # Narrow contact estimate under the bottom of the visible dish.
    contact=Image.new("L",(w,h),0)
    bottom=y+fh
    half_w=fw*.20
    cx=x+fw*.5
    ImageDraw.Draw(contact).ellipse((round(cx-half_w),round(bottom-fh*.07),
                                     round(cx+half_w),round(bottom+fh*.008)),fill=255)
    contact=contact.filter(ImageFilter.GaussianBlur(max(1,round(w*.004))))
    contact=contact.point(lambda p:round(p*strength*.85))
    out=background.convert("RGBA")
    for layer in (directional,contact):
        stamp=Image.new("RGBA",(w,h),(51,49,46,0))
        stamp.putalpha(layer)
        out=Image.alpha_composite(out,stamp)
    return out.convert("RGB")


def render(config):
    config=Path(config).resolve()
    data=json.loads(config.read_text(encoding="utf-8"))
    origin=resolve(config.parent,data["file"])
    if not origin.is_file(): raise FileNotFoundError(f"找不到原图: {origin}")
    sha=digest(origin)
    if data.get("approved_source_sha256") and data["approved_source_sha256"]!=sha:
        raise ValueError("原图已更换，旧的裁剪与蒙版参数不可复用")
    with Image.open(origin) as im:
        original=ImageOps.exif_transpose(im).convert("RGB")
    mask,mask_meta=make_mask(original.size,data["mask"],config.parent,original)
    bbox=mask.point(lambda x:255 if x>=128 else 0).getbbox()
    if not bbox: raise ValueError("蒙版无前景")
    left,top,right,bottom=bbox
    canvas=list(map(int,data.get("canvas",[1200,1600])))
    cw,ch=canvas
    if cw*4!=ch*3: raise ValueError("封面比例必须是 3:4")
    fraction=float(data.get("subject_width_fraction",.92))
    if not .65<=fraction<=.94: raise ValueError("主体宽度比例不合理")
    center=pair(data.get("subject_center_on_canvas",[.5,.5]),"subject_center_on_canvas")
    factor=min(cw*fraction/(right-left), ch*.92/(bottom-top))
    size=(max(1,round((right-left)*factor)),max(1,round((bottom-top)*factor)))
    x=round(cw*center[0]-size[0]/2)
    y=round(ch*center[1]-size[1]/2)
    if x<0 or y<0 or x+size[0]>cw or y+size[1]>ch:
        raise ValueError("主体超出画布，请校正中心/大小，不进行缺失补画")
    color_mode=data.get("color_mode","manual" if data.get("color") else "adaptive")
    if color_mode=="adaptive":
        if data.get("color"):
            raise ValueError("adaptive mode does not accept manual color overrides")
        graded,wb_meta,color=grade_adaptive(original,mask,data.get("white_balance","auto"))
    elif color_mode=="manual":
        color={**DEFAULT_COLORS,**data.get("color",{})}
        if any(k not in LIMITS for k in color): raise ValueError("不支持的调色参数")
        for k,v in color.items():
            lo,hi=LIMITS[k]
            if not lo<=float(v)<=hi: raise ValueError(f"{k} 超出保真范围")
        graded,wb_meta=grade_original(original,mask,color,data.get("white_balance","auto"))
    else:
        raise ValueError("color_mode must be adaptive or manual")
    fg=graded.crop(bbox)
    fg=fg.convert("RGBA")
    fg.putalpha(mask.crop(bbox))
    fg=fg.resize(size,Image.Resampling.LANCZOS)
    output,bg_meta=make_background((cw,ch),data.get("background"),config.parent)
    shadow_strength=float(data.get("contact_shadow",.14))
    if not 0 <= shadow_strength <= .20:
        raise ValueError("contact_shadow 超出保真范围")
    shadow_offset=tuple(map(float,data.get("shadow_offset_fraction",[.012,.015])))
    if len(shadow_offset)!=2 or not all(math.isfinite(v) and abs(v)<=.05 for v in shadow_offset):
        raise ValueError("shadow_offset_fraction must contain two values within +/-0.05")
    if shadow_strength:
        if data.get("shadow_style")=="grounded_v6":
            from cover_v6 import grounded_shadow
            output=grounded_shadow(output,fg.getchannel("A"),(x,y),shadow_strength,shadow_offset)
        else:
            output=add_layered_shadow(output,fg.getchannel("A"),(x,y),shadow_strength,shadow_offset)
    output.paste(fg,(x,y),fg.getchannel("A"))
    out=resolve(config.parent,data.get("output","output/封面图.png"))
    out.parent.mkdir(parents=True,exist_ok=True)
    output.save(out)
    # Final-file validation: the requested canvas setting is not a sufficient proof.
    # Reopen the actual exported image rather than trusting the config value.
    with Image.open(out) as saved:
        saved.load()
        actual_size=list(saved.size)
        actual_format=saved.format
    ratio_verified=(actual_size[0]*4==actual_size[1]*3 and
                    actual_size[0]<actual_size[1] and actual_format=="PNG")
    if not ratio_verified:
        out.unlink(missing_ok=True)
        raise RuntimeError("封面实际导出不是严格 3:4 PNG；已拒绝交付")
    margin_px=dict(left=x,right=cw-(x+size[0]),top=y,bottom=ch-(y+size[1]))
    margin_fraction={key:round(v/(cw if key in ("left","right") else ch),5)
                     for key,v in margin_px.items()}
    if any(v<=0 for v in margin_px.values()) or min(
         margin_fraction["left"],margin_fraction["right"])<.03:
        out.unlink(missing_ok=True)
        raise RuntimeError("主体触边或左右安全边距小于 3%，已拒绝交付")
    center_px=[x+size[0]/2,y+size[1]/2]
    center_target_px=[cw*center[0],ch*center[1]]
    grade_path=out.with_name(out.stem+"_graded_source.png")
    source_mask_path=out.with_name(out.stem+"_source_mask.png")
    final_mask_path=out.with_name(out.stem+"_final_mask.png")
    graded.save(grade_path)
    mask.save(source_mask_path)
    final_mask=Image.new("L",(cw,ch),0)
    final_mask.paste(fg.getchannel("A"),(x,y))
    final_mask.save(final_mask_path)
    qa={"version":VERSION,"status":"review_required",
        "source":str(origin),"source_sha256":sha,
        "source_size":list(original.size),"only_original_subject_pixels":True,
        "generative_redraw":False,"hand_removal_verified":False,
        "mask":mask_meta,"source_bbox_px":list(bbox),
        "subject_bbox_canvas_px":[x,y,x+size[0],y+size[1]],
        "canvas":canvas,"actual_export_size":actual_size,
        "actual_export_format":actual_format,
        "final_aspect_ratio_verified":ratio_verified,
        "subject_bbox_margin_px":margin_px,
        "subject_bbox_margin_fraction":margin_fraction,
        "subject_geometry_check":"bbox margin only; not proof of intact 360-degree rim",
        "background":bg_meta,"color":color,"color_mode":color_mode,
        "grade_stage":"original_before_crop","white_balance":wb_meta,
        "image_sha256":digest(out),
        "graded_source":{"file":grade_path.name,"sha256":digest(grade_path)},
        "source_mask":{"file":source_mask_path.name,"sha256":digest(source_mask_path)},
        "final_mask":{"file":final_mask_path.name,"sha256":digest(final_mask_path)},
        "center_px":center_px,"center_target_px":center_target_px,
        "center_error_px":[center_px[0]-center_target_px[0],center_px[1]-center_target_px[1]],
        "contact_shadow":shadow_strength,"shadow_offset_fraction":list(shadow_offset),
        "shadow_model":data.get("shadow_style","directional_silhouette_plus_estimated_contact"),
        "scene_grounding_verified":False,
        "lighting_color_consistency_verified":False,
        "scene_compositing_limit":"2D layered shadow is an approximation, not proof of actual tabletop contact.",
        "note":"本脚本仅为原片二维抠图。手托盘转为落桌场景时，必须额外目视检查浮空感、色温差和投影；无法可信落桌时不交付；仅在用户明确许可本次使用 AI 时可尝试 hybrid_natural_cover，仍须符合现行证据和验收要求。"}
    # Diagnostic overlay is generated from the unmodified original and excluded from final cover.
    preview=original.copy()
    d=ImageDraw.Draw(preview)
    width=max(3,round(min(original.size)/240))
    if mask_meta.get("mode")=="auto_plate":
        cx,cy,rx,ry,angle=mask_meta["ellipse_source_px"]
        phi=math.radians(angle)
        boundary=[]
        for k in range(241):
            t=2*math.pi*k/240
            u,v=rx*math.cos(t),ry*math.sin(t)
            boundary.append((cx+u*math.cos(phi)-v*math.sin(phi),
                             cy+u*math.sin(phi)+v*math.cos(phi)))
        d.line(boundary,fill=(255,60,40),width=width,joint="curve")
        d.line((cx-18,cy,cx+18,cy),fill=(10,130,250),width=width)
        d.line((cx,cy-18,cx,cy+18),fill=(10,130,250),width=width)
    else:
        d.rectangle(bbox,outline=(255,60,40),width=width)
    preview_path=out.with_name(out.stem+"_QA_rim_preview.png")
    preview.save(preview_path)
    qa["rim_preview"]=str(preview_path)
    qa["placement_basis"]="plate_bowl_outer_rim_mask_not_food_or_hand"
    qa["hand_removal_method"]="mask_exclusion_of_pixels_outside_plate"
    out.with_name(out.stem+"_QA.json").write_text(
        json.dumps(qa,ensure_ascii=False,indent=2)+"\n",encoding="utf-8")
    return out,qa

def main():
    ap=argparse.ArgumentParser(description="真实原图美食封面：禁止 AI 重绘")
    ap.add_argument("--config",required=True)
    args=ap.parse_args()
    out,qa=render(args.config)
    print(f"{out}\nQA: {out.with_name(out.stem+'_QA.json')}\n{qa['status']}")

if __name__=="__main__":
    main()
