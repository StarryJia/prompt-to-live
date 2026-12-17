#!/usr/bin/env python3
"""Prepare a poster, stop for user approval, then render an iPhone Live Photo."""
import argparse
import hashlib
import io
import json
import math
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile
from fractions import Fraction
import zipfile

import numpy as np
from PIL import Image, ImageOps, ImageCms
from pair import W,H,SW,SH,KEY,COUNT,probe,ff,run,create
from check import validate, inspect, need, compare, sheet

RESAMPLE=Image.Resampling.LANCZOS
MOVIES={'.mov','.mp4','.m4v','.mkv','.webm','.gif','.avi'}
IMAGES={'.jpg','.jpeg','.png','.webp','.heif','.heic','.tiff','.avif'}


def digest(path):
    with path.open('rb') as src:
        d=hashlib.sha256()
        for b in iter(lambda:src.read(1<<20),b''):
            d.update(b)
    return d.hexdigest()


def rgb(path):
    try:
        im=Image.open(path)
        im.load()
    except OSError:
        if path.suffix.lower() not in ('.heic','.heif','.avif'):
            raise
        try:
            im=Image.open(io.BytesIO(ff('-i',path,'-frames:v','1','-f','image2pipe','-c:v','png','-')))
        except ValueError:
            with tempfile.TemporaryDirectory() as td:
                png=Path(td)/'decoded.png'
                run(['heif-convert',path,png])
                im=Image.open(png)
                im.load()
    im=ImageOps.exif_transpose(im)
    if 'A' in im.getbands() or 'transparency' in im.info:
        need(im.convert('RGBA').getchannel('A').getextrema()[0]==255,'Finish the background before making a wallpaper')
    profile=im.info.get('icc_profile')
    if profile:
        im=ImageCms.profileToProfile(im,ImageCms.ImageCmsProfile(io.BytesIO(profile)),
                                    ImageCms.createProfile('sRGB'),outputMode='RGB')
    im=im.convert('RGB')
    im.info.clear()
    return im


def size(width):
    return width, width*16//9


def fit(im,width,center):
    need(len(center)==2 and all(0<=v<=1 for v in center), 'Invalid crop focus')
    return ImageOps.fit(im,size(width),method=RESAMPLE,centering=tuple(center))


def center_cut(im):
    x,y=(im.width-SW)//2,(im.height-SH)//2
    return im.crop((x,y,x+SW,y+SH))


def video_times(path,start,end,reverse):
    p=probe(path)
    v=next(s for s in p['streams'] if s['codec_type']=='video' and not s.get('disposition',{}).get('attached_pic'))
    need(v.get('color_transfer') not in ['smpte2084','arib-std-b67'], 'Tone-map HDR to SDR before choosing the cover')
    rate=float(Fraction(v['avg_frame_rate'])) if v.get('avg_frame_rate','0/0')!='0/0' else 30
    duration=float(v.get('duration') or p['format']['duration'])
    end=duration if end is None else end
    start=max(0.,end-2.) if start is None else start
    need(0<=start<end<=duration+.001, "Times must be in seconds within the clip; end is exclusive")
    a,b=start,min(end,duration)-1.01/max(rate,1)
    need(b>a, "Clip too short")
    return ([b,a] if reverse else [a,b]),rate


def at(path,t):
    data=ff('-ss',f'{t:.7f}','-i',path,'-map','0:V:0','-frames:v','1',
            '-f','image2pipe','-c:v','png','-pix_fmt','rgb24','-')
    need(data,'Source frame missing; choose an earlier --end')
    return Image.open(io.BytesIO(data)).convert('RGB')


def unique(paths):
    for path in paths:
        need(not path.exists(), f"Choose a new output name, {path.name} already exists")
        path.parent.mkdir(parents=True,exist_ok=True)


def prepare(a):
    # This subcommand only reads a single source still and writes a PNG plus a local recipe.
    target=a.out
    need(target.suffix.lower()=='.png','Use --out NAME.png')
    recipe=target.with_suffix('.plan.json')
    unique([target,recipe])
    path=a.source.resolve(strict=True)
    kind=a.kind if a.kind!='auto' else ('video' if path.suffix.lower() in MOVIES else 'image')
    plan={'kind':kind,'focus':a.focus,'source_sha256':digest(path)}
    if kind=='video':
        need(not a.reserve,'Video mode uses the actual closing frame. Omit --reserve.')
        times,fps=video_times(path,a.start,a.end,a.reverse)
        plan.update(times=times,fps=fps,width=SW)
        im=at(path,times[1])
    else:
        need(not a.reverse and a.start is None and a.end is None, 'Timing options only apply to clips')
        margin=.08 if a.reserve is None else a.reserve
        need(0<=margin<=.40,'--reserve is an extra fraction of frame width, 0 to .40')
        plan['width']=18*math.ceil((SW*(1+margin)-.000001)/18)
        im=rgb(path)
    width=plan['width']
    cover=center_cut(fit(im,width,a.focus))
    cover.info.clear()
    cover.save(target,format='PNG',compress_level=3)
    plan.update(cover_sha256=digest(target),source_size=list(im.size))
    recipe.write_text(json.dumps(plan,indent=2)+'\n')
    return dict(status='WAIT_FOR_COVER_APPROVAL',cover=str(target),size=[SW,SH],**plan,
                max_push=round(width/SW-1,6),upscaled=(im.width<width or im.height<size(width)[1]))


def clip_frames(source, times, fps, focus, steps):
    need(abs(times[1]-times[0])*fps>=steps-.1, 'Select a longer interval with enough distinct source frames')
    for t in np.linspace(*times,num=steps+1):
        yield fit(at(source,t),SW,focus)


def read_plan(cover,source):
    saved=cover.with_suffix('.plan.json')
    need(saved.is_file(), 'Source mode requires the original plan. Otherwise animate the approved cover alone.')
    plan=json.loads(saved.read_text())
    need(plan['cover_sha256']==digest(cover) and digest(source)==plan['source_sha256'],
         'Source or approved cover differs from the recorded plan')
    need(SW<=plan['width']<=SW*1.41 and plan['width']%18==0,'Invalid source margin')
    return plan


def render(a,tmp,master,preview):
    compiler=shutil.which('g++') or shutil.which('clang++') or shutil.which('c++')
    need(compiler,'A C++17 compiler is needed for stills. Pre-rendered poses or clips need no compiler.')
    peak=a.peak or [-1.,-1.]
    need(not a.peak or all(.01<x<.99 for x in peak),'Peak coordinates must be inside the approved frame')
    need(not (a.peak and a.depth), 'Choose a peak approximation or a registered depth map')
    arc=a.arc if a.arc is not None else (10. if a.peak or a.depth else 0.)
    need(abs(arc)<=30 and (abs(arc)<=8 or a.peak or a.depth),'For a larger orbit specify geometry with --peak X Y or --depth')
    max_push=master.width/SW-1
    push=a.push if a.push is not None else (min(.08,max_push) if max_push else (0 if arc or a.cloud else -.055))
    need(-.3<=push<=max_push+.000001,f"Push needs source margin. Maximum {max_push:.4f}. Keep the accepted frame; use a smaller movement or supply matching extended scenery.")
    need(a.cloud is None or .1<a.cloud<.95,'Mist height must be relative to frame')
    need(0<=a.density<=1.8 and abs(a.wind)<=.85 and 0<=a.seed<2**31, 'Invalid atmosphere settings')
    need(arc or push or (a.cloud and a.density),'Select at least one motion')
    side=540 if preview else SW
    full=18*math.ceil((master.width*side/SW-.000001)/18)
    (tmp/'source.rgb').write_bytes(master.resize(size(full),RESAMPLE).tobytes())
    if a.depth:
        dp=rgb(a.depth)
        need(abs(dp.width/dp.height-9/16)<.01,'Depth map must cover the whole 9:16 plate including any margin')
        (tmp/'depth.gray').write_bytes(dp.convert('L').resize(size(full),RESAMPLE).tobytes())
    cpp=Path(__file__).resolve().with_name('relief.cpp')
    binary=tmp/'scene'
    cmd=[compiler,'-O3','-std=c++17',cpp,'-o',binary]
    try:
        run(cmd+['-fopenmp'])
    except ValueError:
        run(cmd)
    cfg=[side,a.motion,arc,push,*peak,a.cloud or 0,a.wind,a.density,a.seed,full,master.width/SW]
    print(json.dumps(dict(arc=arc,push=push,seed=a.seed,margin=max_push)),file=sys.stderr)
    w,h=size(side)
    with subprocess.Popen([str(binary),*map(str,cfg)],cwd=tmp,stdout=subprocess.PIPE) as engine:
        for k in range(a.motion+1):
            frame=engine.stdout.read(w*h*3)
            need(len(frame)==w*h*3,'Missing rendered pose. Check coverage.')
            yield Image.frombytes('RGB',(w,h),frame)
        need(engine.wait()==0,'Renderer failed')


def poses(a,cover,tmp):
    if a.poses:
        paths=sorted(p for p in a.poses.iterdir() if p.suffix.lower() in IMAGES)
        need(len(paths)==a.motion+1,f"Expected {a.motion+1} ordered stills (including the final pose)")
        return (fit(rgb(p),SW,(.5,.5)) for p in paths)
    if a.clip:
        times,rate=video_times(a.clip,a.start,a.end,a.reverse)
        return clip_frames(a.clip,times,rate,a.focus,a.motion)
    if a.source:
        plan=read_plan(a.cover,a.source)
        if plan['kind']=='video':
            need(not (a.arc or a.cloud or a.peak or a.depth or a.push), 'For new 3D motion omit --source and animate the cover alone')
            return clip_frames(a.source,plan['times'],plan['fps'],plan['focus'],a.motion)
        master=fit(rgb(a.source),plan['width'],plan['focus'])
        need(center_cut(master).tobytes()==cover.tobytes(),'The original frame cannot be reproduced exactly')
    elif a.plate:
        master=rgb(a.plate)
        need(master.size==size(master.width) and SW<=master.width<=SW*1.41 and master.width%18==0 and
             center_cut(master).tobytes()==cover.tobytes(), 'Expanded plate must contain the exact approved pixels in its center')
    else:
        master=cover
    return render(a,tmp,master,a.draft)


def animate(a):
    need(a.confirmed==digest(a.cover), 'Approval fingerprint does not match the selected PNG; return to cover approval')
    cover=rgb(a.cover)
    need(cover.size==(SW,SH) and a.cover.suffix.lower()=='.png','Select the prepared full resolution PNG')
    need(a.clip or (not a.reverse and a.start is None and a.end is None and a.focus==[.5,.5]),
         'Timing and focus were fixed at cover preparation; only --clip accepts new ones')
    need(4<=a.motion<=KEY,'Motion must fit before the cover')
    name=a.out.name
    need(name and name not in ('.','..') and not name.startswith('.') and not name.lower().endswith(('.zip','.pvt')) and
         len(name.encode('utf-8'))<=100 and all(c.isalnum() or c in '-_.' for c in name), 'Use a short output stem, e.g. Ridge-v1')
    def dest(ext):
        return a.out.with_name(name+ext)
    board=dest('-draft.jpg' if a.draft else '-check.jpg')
    outputs=[board] if a.draft else [dest('.zip'),dest('-preview.mp4'),board,dest('-checks.json')]
    unique(outputs)
    with tempfile.TemporaryDirectory(dir=a.out.resolve().parent) as td:
        tmp=Path(td).resolve()
        sequence=[]
        for im in poses(a,cover,tmp):
            if a.draft:
                sequence.append(np.array(im.resize((270,480),RESAMPLE)))
            else:
                sequence.append(im.resize((W,H),RESAMPLE))
        errors=compare(cover,im.resize((270,480),RESAMPLE))
        need(errors[0]<3.5 and errors[1]<14, f"Motion end differs from approved cover: {errors}. Align the poses or use the poster itself.")
        if a.draft:
            sheet(sequence,board,0,a.motion)
            return dict(status='post-approval motion draft',board=str(board))
        # Always source the landing frame and held tail from the approved lossless PNG.
        sequence[-1]=cover.resize((W,H),RESAMPLE)
        frames=[sequence[0]]*(KEY-a.motion)+sequence+[sequence[-1]]*(COUNT-1-KEY)
        need(len(frames)==COUNT,'Timing profile error')
        package=create(frames,cover,name,tmp)
        preview=tmp/'preview.mp4'
        qc=tmp/'qa.jpg'
        result=validate(package,tmp,a.motion,preview,qc)
        result.update(approved_png_sha256=a.confirmed,landing_error=errors)
        (tmp/'qc.json').write_text(json.dumps(result,indent=2)+'\n')
        for src,dst in zip([package,preview,qc,tmp/'qc.json'],outputs):
            shutil.move(src,dst)
        return dict(files=list(map(str,outputs)),**result)


def main():
    cli=argparse.ArgumentParser(description=__doc__)
    modes=cli.add_subparsers(dest='task',required=True)
    c=modes.add_parser('cover',help='Static PNG only. Show it and wait for explicit approval.')
    c.add_argument('source',type=Path)
    c.add_argument('--kind',choices=['auto','video','image'],default='auto')
    c.add_argument('--out',type=Path,required=True)
    c.add_argument('--reserve',type=float,help='Extra image area for dolly, e.g. .08 or .25. Default .08 for stills.')
    m=modes.add_parser('animate',help='After approval only. Use the accepted PNG and its SHA-256.')
    m.add_argument('cover',type=Path)
    m.add_argument('--confirmed',required=True,metavar='APPROVED_PNG_SHA256')
    m.add_argument('--out',type=Path,required=True,metavar='STEM')
    src=m.add_mutually_exclusive_group()
    src.add_argument('--source',type=Path,help='Exactly the source used to make this poster')
    src.add_argument('--plate',type=Path,help='Larger 9:16 PNG with exact accepted pixels centered')
    src.add_argument('--poses',type=Path,help='Directory of pre-rendered numbered frames')
    src.add_argument('--clip',type=Path,help='Custom aligned video ending on this cover')
    for parser in (m,c):
        parser.add_argument('--focus',nargs=2,type=float,default=[.5,.5],metavar=('X','Y'))
        parser.add_argument('--start',type=float)
        parser.add_argument('--end',type=float)
        parser.add_argument('--reverse',action='store_true')
    m.add_argument('--arc',type=float,help='Orbital sweep, signed degrees')
    m.add_argument('--push',type=float,help='Fractional dolly forward. Negative for pullback.')
    m.add_argument('--peak',type=float,nargs=2,metavar=('X','Y'))
    m.add_argument('--depth',type=Path)
    m.add_argument('--cloud',type=float,help='Mist altitude as fraction of screen height from top')
    m.add_argument('--wind',type=float,default=.32)
    m.add_argument('--density',type=float,default=.75)
    m.add_argument('--seed',type=int,default=5273)
    m.add_argument('--draft',action='store_true',help='Only inspect motion after approval at low resolution')
    for parser in (m,modes.add_parser('check',help='Strict check of ZIPs created with this profile')):
        parser.add_argument('--motion',type=int,default=13)
        if parser is not m:
            parser.add_argument('path',type=Path)
    modes.add_parser('inspect',help='Read timing of an external short MOV or matching PVT layout').add_argument('path',type=Path)
    a=cli.parse_args()
    if a.task=='cover':
        result=prepare(a)
    elif a.task=='animate':
        result=animate(a)
    elif a.task=='inspect':
        result=inspect(a.path)
    else:
        with tempfile.TemporaryDirectory() as td:
            result=validate(a.path,Path(td),a.motion)
    print(json.dumps(result,ensure_ascii=False,indent=2))

if __name__=='__main__':
    try:
        main()
    except (ValueError,OSError,subprocess.SubprocessError,zipfile.BadZipFile,KeyError,StopIteration) as exc:
        sys.exit(f"Cannot finish: {exc or 'invalid input'}")
