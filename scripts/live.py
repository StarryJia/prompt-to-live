#!/usr/bin/env python3
"""Prepare a poster, stop for user approval, then package an iPhone Live Photo."""
import argparse
import hashlib
import io
import json
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile
import zipfile

import numpy as np
from PIL import Image, ImageOps, ImageCms
from pair import W,H,SW,SH,KEY,COUNT,MOTION,probe,ff,run,create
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


def fit(im,center):
    need(len(center)==2 and all(0<=v<=1 for v in center), 'Invalid crop focus')
    return ImageOps.fit(im,(SW,SH),method=RESAMPLE,centering=tuple(center))


def video_indices(path,start,end,reverse):
    p=probe(path)
    v=next(s for s in p['streams'] if s['codec_type']=='video' and not s.get('disposition',{}).get('attached_pic'))
    need(v.get('color_transfer') not in ['smpte2084','arib-std-b67'], 'Tone-map HDR to SDR before choosing the cover')
    duration=float(v.get('duration') or p['format']['duration'])
    end=duration if end is None else end
    start=max(0.,end-2.) if start is None else start
    need(0<=start<end<=duration+.001, "Times must be in seconds within the clip; end is exclusive")
    # Use actual presentation times, including for variable frame rate footage.
    frames=json.loads(run(['ffprobe','-v','error','-select_streams','V:0','-show_entries',
                           'frame=best_effort_timestamp_time','-of','json',path]))['frames']
    pts=np.array([float(f['best_effort_timestamp_time']) for f in frames])
    pts-=float(p['format'].get('start_time',pts[0]))
    first,last=np.searchsorted(pts,[start,end])
    need(last-first>=MOTION+1, f'Select a longer interval with at least {MOTION+1} frames')
    indices=[]
    for k,t in enumerate(np.linspace(pts[first],pts[last-1],MOTION+1)):
        # Reserve enough distinct frames for the remainder of the motion.
        low=indices[-1]+1 if indices else first
        high=last-(MOTION-k)
        indices.append(int(low+np.argmin(abs(pts[low:high]-t))))
    return indices[::-1] if reverse else indices


def video_frames(path,indices):
    # Decode once in display order. Reorder only the selected frames for reverse playback.
    with tempfile.TemporaryDirectory() as td:
        select='+'.join(f'eq(n\\,{i})' for i in indices)
        ff('-i',path,'-map','0:V:0','-vf','select='+select,'-fps_mode','passthrough',
           '-frames:v',str(len(indices)),'-pix_fmt','rgb24','-c:v','png',Path(td)/'%02d.png')
        paths=sorted(Path(td).glob('*.png'))
        need(len(paths)==len(indices),'Missing selected video frames')
        if indices[0]>indices[-1]:
            paths.reverse()
        for png in paths:
            with Image.open(png) as im:
                yield im.convert('RGB')


def unique(paths):
    for path in paths:
        need(not path.exists(), f"Choose a new output name, {path.name} already exists")
        path.parent.mkdir(parents=True,exist_ok=True)


def prepare(a):
    target=a.out
    need(target.suffix.lower()=='.png','Use --out NAME.png')
    recipe=target.with_suffix('.plan.json')
    unique([target,recipe])
    path=a.source.resolve(strict=True)
    kind=a.kind if a.kind!='auto' else ('video' if path.suffix.lower() in MOVIES else 'image')
    plan={'kind':kind,'focus':a.focus,'source_sha256':digest(path)}
    if kind=='video':
        plan['frames']=video_indices(path,a.start,a.end,a.reverse)
        im,=video_frames(path,plan['frames'][-1:])
    else:
        need(not a.reverse and a.start is None and a.end is None, 'Timing options only apply to clips')
        im=rgb(path)
    cover=fit(im,a.focus)
    cover.info.clear()
    cover.save(target,format='PNG',compress_level=3)
    plan.update(cover_sha256=digest(target),source_size=list(im.size))
    recipe.write_text(json.dumps(plan,indent=2)+'\n')
    return dict(status='WAIT_FOR_COVER_APPROVAL',cover=str(target),size=[SW,SH],**plan,
                upscaled=(im.width<SW or im.height<SH))


def poses(a):
    if a.poses:
        paths=sorted(p for p in a.poses.iterdir() if p.is_file() and p.suffix.lower() in IMAGES)
        need(len(paths)==MOTION+1,f"Expected {MOTION+1} ordered stills (including the final pose)")
        return (fit(rgb(p),(.5,.5)) for p in paths)
    if a.clip:
        indices=video_indices(a.clip,a.start,a.end,a.reverse)
        return (fit(im,a.focus) for im in video_frames(a.clip,indices))
    saved=a.cover.with_suffix('.plan.json')
    need(saved.is_file(), 'Original video requires the cover plan. Otherwise use --poses or --clip.')
    plan=json.loads(saved.read_text())
    need(plan['kind']=='video','--source needs the original video. For a static cover supply --poses or --clip.')
    need(plan['cover_sha256']==a.confirmed and digest(a.source)==plan['source_sha256'],
         'Source or approved cover differs from the recorded plan')
    indices=plan.get('frames',[])
    need(len(indices)==MOTION+1 and all(type(i) is int and i>=0 for i in indices) and
         (min(np.diff(indices))>0 or max(np.diff(indices))<0), 'Invalid or older video plan. Use --clip.')
    return (fit(im,plan['focus']) for im in video_frames(a.source,indices))


def animate(a):
    need(a.confirmed==digest(a.cover), 'Approval fingerprint does not match the selected PNG; return to cover approval')
    cover=rgb(a.cover)
    need(cover.size==(SW,SH) and a.cover.suffix.lower()=='.png','Select the prepared full resolution PNG')
    need(a.clip or (not a.reverse and a.start is None and a.end is None and a.focus==[.5,.5]),
         'Timing and focus were fixed at cover preparation; only --clip accepts new ones')
    name=a.out.name
    need(name and name not in ('.','..') and not name.startswith('.') and not name.lower().endswith(('.zip','.pvt')) and
         len(name.encode('utf-8'))<=100 and all(c.isalnum() or c in '-_.' for c in name), 'Use a short output stem, e.g. Live-v1')
    def dest(ext):
        return a.out.with_name(name+ext)
    board=dest('-draft.jpg' if a.draft else '-check.jpg')
    outputs=[board] if a.draft else [dest('.zip'),dest('-preview.mp4'),board,dest('-checks.json')]
    unique(outputs)
    with tempfile.TemporaryDirectory(dir=a.out.resolve().parent) as td:
        tmp=Path(td).resolve()
        sequence=[]
        for im in poses(a):
            if a.draft:
                sequence.append(np.array(im.resize((270,480),RESAMPLE)))
            else:
                sequence.append(im.resize((W,H),RESAMPLE))
        errors=compare(cover,im.resize((270,480),RESAMPLE))
        need(errors[0]<3.5 and errors[1]<14, f"Motion end differs from approved cover: {errors}. Align the poses or use the poster itself.")
        if a.draft:
            sheet(sequence,board,0,MOTION)
            return dict(status='post-approval motion draft',board=str(board))
        # Always source the landing frame and held tail from the approved lossless PNG.
        sequence[-1]=cover.resize((W,H),RESAMPLE)
        frames=[sequence[0]]*(KEY-MOTION)+sequence+[sequence[-1]]*(COUNT-1-KEY)
        need(len(frames)==COUNT,'Timing profile error')
        package=create(frames,cover,name,tmp)
        preview=tmp/'preview.mp4'
        qc=tmp/'qa.jpg'
        result=validate(package,tmp,preview,qc)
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
    m=modes.add_parser('animate',help='Package the approved PNG with a frame sequence or video.')
    m.add_argument('cover',type=Path)
    m.add_argument('--confirmed',required=True,metavar='APPROVED_PNG_SHA256')
    m.add_argument('--out',type=Path,required=True,metavar='STEM')
    src=m.add_mutually_exclusive_group(required=True)
    src.add_argument('--source',type=Path,help='Original video used for this cover')
    src.add_argument('--poses',type=Path,help='Directory of pre-rendered numbered frames')
    src.add_argument('--clip',type=Path,help='Custom aligned video ending on this cover')
    for parser in (m,c):
        parser.add_argument('--focus',nargs=2,type=float,default=[.5,.5],metavar=('X','Y'))
        parser.add_argument('--start',type=float)
        parser.add_argument('--end',type=float)
        parser.add_argument('--reverse',action='store_true')
    m.add_argument('--draft',action='store_true',help='Only inspect motion after approval at low resolution')
    check=modes.add_parser('check',help='Strict check of a V2 ZIP or unpacked .pvt')
    check.add_argument('path',type=Path)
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
            result=validate(a.path,Path(td))
    print(json.dumps(result,ensure_ascii=False,indent=2))

if __name__=='__main__':
    try:
        main()
    except (ValueError,OSError,subprocess.SubprocessError,zipfile.BadZipFile,KeyError,StopIteration) as exc:
        sys.exit(f"Cannot finish: {exc or 'invalid input'}")
