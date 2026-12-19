#!/usr/bin/env python3
"""Prepare a poster, preview the wake effect, then package the reviewed motion."""
import argparse
import hashlib
import io
import json
from pathlib import Path
import shutil
import struct
import subprocess
import sys
import tempfile
import zipfile

import numpy as np
from PIL import Image, ImageOps, ImageCms
from pair import W,H,SW,SH,KEY,COUNT,MOTION,FPS,STEP,SCALE,TIME_KEY,probe,ff,run,create,make_heic
from check import (CheckFailure, validate, inspect, need, compare, sheet, continuity, wake_preview,
                   unpack, still_id, mov_summary, heic_rgb)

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


def extract_frames(path,indices,folder):
    select='+'.join(f'eq(n\\,{i})' for i in indices)
    ff('-i',path,'-map','0:V:0','-vf','select='+select,'-fps_mode','passthrough',
       '-frames:v',str(len(indices)),'-pix_fmt','rgb24','-c:v','png','-start_number','0',folder/'%03d.png')
    paths=sorted(folder.glob('*.png'))
    need(len(paths)==len(indices),'Missing selected video frames')
    return paths


def video_frames(path,indices):
    with tempfile.TemporaryDirectory() as td:
        paths=extract_frames(path,indices,Path(td))
        if indices[0]>indices[-1]:
            paths.reverse()
        for png in paths:
            with Image.open(png) as im:
                yield im.convert('RGB')


def unique(paths):
    for path in paths:
        need(not path.exists(), f"Choose a new output name, {path.name} already exists")
        path.parent.mkdir(parents=True,exist_ok=True)


def restore(a):
    """Recover editable inputs from an existing wallpaper without re-encoding it."""
    out=a.out
    need(a.path.is_dir() or a.path.suffix.lower()=='.zip','Supply a wallpaper ZIP or .pvt directory')
    need(a.path.resolve() not in out.resolve().parents,'Restore outside the original package')
    unique([out])
    with tempfile.TemporaryDirectory(dir=out.parent) as td:
        tmp=Path(td)
        mov,still,_=unpack(a.path,tmp,strict=a.path.is_dir())
        info,streams,packets,raw=mov_summary(mov)
        need(still_id(still)==info['id'],'HEIC and MOV identifiers differ')
        # Older exports can store B-frames out of presentation order.
        v=streams[0]
        need((v.get('width'),v.get('height'),v.get('time_base'))==(W,H,f'1/{SCALE}') and
             sorted(p['pts'] for p in packets[0])==list(range(0,COUNT*STEP,STEP)) and
             TIME_KEY in raw and [t['time_s'] for t in info['tracks'] if 'time_s' in t]==[KEY/FPS],
             'Different wallpaper timeline. Use inspect to locate the original still and motion.')
        work=tmp/'restored'
        (work/'frames').mkdir(parents=True)
        heic_rgb(still,tmp).save(work/'Cover.png',compress_level=3)
        paths=extract_frames(mov,range(KEY-MOTION,KEY+1),work/'frames')
        result=dict(status='RESTORED',cover=str(out/'Cover.png'),cover_sha256=digest(work/'Cover.png'),
                    poses=str(out/'frames'),first=KEY-MOTION,poster=KEY)
        if a.preview:
            wake_preview([rgb(p) for p in paths],work/'wake.mp4',work/'wake-transitions.jpg')
            result.update(preview=str(out/'wake.mp4'),transitions=str(out/'wake-transitions.jpg'))
        work.rename(out)
        return result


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
        # A draft may have been saved alongside its input poses.
        guides={a.out.with_name(a.out.name+ext).resolve() for ext in ('-draft.jpg','-transitions.jpg')}
        paths=sorted(p for p in a.poses.iterdir() if p.is_file() and p.suffix.lower() in IMAGES
                     and p.resolve() not in guides)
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
    draft=a.confirmed_motion is None
    board=dest('-draft.jpg' if draft else '-check.jpg')
    outputs=([dest('-draft.mp4'),board,dest('-transitions.jpg')] if draft else
             [dest('.zip'),dest('-preview.mp4'),board,dest('-checks.json')])
    unique(outputs)
    with tempfile.TemporaryDirectory(dir=a.out.resolve().parent) as td:
        tmp=Path(td).resolve()
        sequence=[]
        for im in poses(a):
            sequence.append(im.resize((W,H),RESAMPLE))
        errors=compare(cover,im.resize((270,480),RESAMPLE))
        need(errors[0]<3.5 and errors[1]<14, f"Motion end differs from approved cover: {errors}. Align the poses or use the poster itself.")
        # Always source the landing frame and held tail from the approved lossless PNG.
        sequence[-1]=cover.resize((W,H),RESAMPLE)
        fingerprint=hashlib.sha256(a.confirmed.encode('ascii'))
        for frame in sequence:
            fingerprint.update(frame.tobytes())
        frames=[sequence[0]]*(KEY-MOTION)+sequence+[sequence[-1]]*(COUNT-1-KEY)
        need(len(frames)==COUNT,'Timing profile error')
        preview=tmp/'preview.mp4'
        qc=tmp/'qa.jpg'
        transitions=tmp/'transitions.jpg'
        if draft:
            wake_preview(sequence,preview,transitions)
        else:
            need(dest('-draft.mp4').is_file(),'Missing motion preview. Use the reviewed output stem or preview again.')
            shutil.copyfile(dest('-draft.mp4'),preview)
        fingerprint.update(digest(preview).encode('ascii'))
        motion=fingerprint.hexdigest()
        if draft:
            small=np.stack([np.asarray(f.resize((270,480),RESAMPLE)) for f in frames])
            sheet(small,qc,KEY-MOTION,KEY)
            # Copy so outputs inherit the destination permissions outside the private temp directory.
            for src,dst in zip([preview,qc,transitions],outputs):
                shutil.copyfile(src,dst)
            return dict(status='WAIT_FOR_MOTION_APPROVAL',motion_sha256=motion,preview=str(outputs[0]),
                        board=str(board),transitions=str(outputs[2]),**continuity(small))
        need(a.confirmed_motion==motion,'Motion or preview changed. Review the new motion before packaging.')
        package=create(frames,cover,name,tmp)
        result=validate(package,tmp,board=qc)
        result.update(approved_png_sha256=a.confirmed,motion_sha256=motion,
                      landing_error=errors,zip_sha256=digest(package))
        (tmp/'qc.json').write_text(json.dumps(result,indent=2)+'\n')
        for src,dst in zip([package,preview,qc,tmp/'qc.json'],outputs):
            shutil.copyfile(src,dst)
        return dict(files=list(map(str,outputs)),**result)


def report(a):
    need(a.path.is_file() and a.path.suffix.lower()=='.zip','Supply the original wallpaper ZIP')
    need(a.out.suffix.lower()=='.md','Use --out NAME-report.md')
    unique([a.out])
    data=dict(zip_sha256=digest(a.path),checker_sha256=digest(Path(__file__).with_name('check.py')),
              feedback=dict(photos=a.photos,wallpaper=a.wallpaper,wake=a.wake))
    try:
        with tempfile.TemporaryDirectory() as td:
            info=validate(a.path,Path(td))
    except CheckFailure as exc:
        status='V2 文件校验未通过'
        data['error']=str(exc)
    except zipfile.BadZipFile:
        status='ZIP 无法正常读取'
        data['error']='BadZipFile'
    except (ValueError,OSError,subprocess.SubprocessError,KeyError,StopIteration,struct.error) as exc:
        # Decoder errors and raw metadata can contain local paths or user content.
        status='校验未完成，请在本地用 check 查看错误'
        data['error']=type(exc).__name__
    else:
        status='V2 文件校验通过'
        for key in ('tracks','poster','cover_mae','cover_error_p98','motion_steps','continuity','review','wallpaper_hint'):
            data[key]=info[key]

    answers={'yes':'是','no':'否',None:'未反馈'}
    lines=['# iPhone 实况锁屏诊断','',status+'。锁屏能否开启 Live 以真机测试为准。','','## 用户反馈','']
    for label,value in [('机型',a.device),('iOS',a.ios),('相册可播放',answers[a.photos]),
                        ('锁屏可开启 Live',answers[a.wallpaper]),('唤醒播放',answers[a.wake]),
                        ('复现步骤、现象或对照结果',a.note)]:
        lines.append(f"    {label} {' '.join(value.split()) if value else '未反馈'}")
    lines.extend(['','## 排查线索',''])
    if 'error' in data:
        lines.append(f"复验停在 `{data['error']}`。请核对原包和检查环境。其他封装格式可能有不同的元数据布局。")
    else:
        motion=data['continuity']
        peak=motion['peak_change_frame']
        if peak is not None:
            lines.append(f"帧差峰值在第 {peak} 帧，距定格还剩 {motion['steps_after_peak']} 步。")
        lines.append(data['wallpaper_hint'] or
                     f"最后两步占总帧差的 {motion['last_two_step_share']:.1%}，未触发末段变化提醒。"
                     "若锁屏无法开启 Live，可在同一设备上用已知可用版本交叉测试。")
        lines.append('技术数据中的 `review` 仅提示回看画面，无法据此判定锁屏故障原因。')
    lines.extend(['','<details><summary>原始 ZIP 复验数据</summary>','','```json',
                  json.dumps(data,ensure_ascii=False,indent=2),'```','','</details>',''])
    with a.out.open('x',encoding='utf-8') as f:
        f.write('\n'.join(lines))
    return dict(report=str(a.out),status=status,zip_sha256=data['zip_sha256'])


def preflight():
    for tool in ('ffmpeg','ffprobe'):
        need(shutil.which(tool),f'{tool} not found on PATH')
    run(['ffprobe','-version'])
    for kind,required in [('encoders',('libx264','libx265','aac')),('filters',('minterpolate',))]:
        lines=ff('-'+kind).decode(errors='replace').splitlines()
        names={row[1] for row in map(str.split,lines) if len(row)>1}
        missing=[name for name in required if name not in names]
        need(not missing,f"Missing FFmpeg {kind}: {', '.join(missing)}")
    # A build with HEVC support may still be unable to read HEIC containers.
    with tempfile.TemporaryDirectory() as td:
        tmp=Path(td)
        still=tmp/'test.heic'
        still.write_bytes(make_heic(Image.new('RGB',(SW,SH)),'00000000-0000-4000-8000-000000000000',tmp))
        try:
            heic_rgb(still,tmp)
        except (OSError,ValueError) as exc:
            raise ValueError('Cannot decode HEIC. Check FFmpeg, heif-convert or ImageMagick.') from exc
    return dict(status='READY')


def main():
    cli=argparse.ArgumentParser(description=__doc__)
    modes=cli.add_subparsers(dest='task',required=True)
    modes.add_parser('preflight',help='Check ffprobe and the FFmpeg encoders and filters needed for production.')
    restore_cmd=modes.add_parser('restore',help='Recover the cover and 14 motion frames of a previous wallpaper.')
    restore_cmd.add_argument('path',type=Path,help='Original ZIP or .pvt directory')
    restore_cmd.add_argument('--out',required=True,type=Path,help='New working directory')
    restore_cmd.add_argument('--preview',action='store_true',help='Also simulate the original wake effect')
    c=modes.add_parser('cover',help='Prepare the static PNG. Confirm the selected version before animation.')
    c.add_argument('source',type=Path)
    c.add_argument('--kind',choices=['auto','video','image'],default='auto')
    c.add_argument('--out',type=Path,required=True)
    m=modes.add_parser('animate',help='Preview motion first, then package with --confirmed-motion.')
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
    review=m.add_mutually_exclusive_group()
    review.add_argument('--draft',action='store_true',help='Preview only (default)')
    review.add_argument('--confirmed-motion',metavar='MOTION_SHA256',help='Package the reviewed draft with the same --out stem')
    check=modes.add_parser('check',help='Strict check of a V2 ZIP or unpacked .pvt')
    check.add_argument('path',type=Path)
    r=modes.add_parser('report',help='Recheck a ZIP and save device feedback as a local Markdown issue report')
    r.add_argument('path',type=Path)
    r.add_argument('--out',type=Path,required=True,metavar='NAME-report.md')
    r.add_argument('--device',help='iPhone model')
    r.add_argument('--ios',help='iOS version')
    r.add_argument('--photos',choices=['yes','no'],help='Plays in Photos')
    r.add_argument('--wallpaper',choices=['yes','no'],help='Live can be enabled on the Lock Screen')
    r.add_argument('--wake',choices=['yes','no'],help='Plays on wake')
    r.add_argument('--note',help='Public reproduction steps, symptom or comparison, without personal information')
    modes.add_parser('inspect',help='Read timing of an external short MOV or matching PVT layout').add_argument('path',type=Path)
    a=cli.parse_args()
    if a.task=='preflight':
        result=preflight()
    elif a.task=='restore':
        result=restore(a)
    elif a.task=='cover':
        result=prepare(a)
    elif a.task=='animate':
        result=animate(a)
    elif a.task=='inspect':
        result=inspect(a.path)
    elif a.task=='report':
        result=report(a)
    else:
        with tempfile.TemporaryDirectory() as td:
            result=validate(a.path,Path(td))
    print(json.dumps(result,ensure_ascii=False,indent=2))

if __name__=='__main__':
    try:
        main()
    except (ValueError,OSError,subprocess.SubprocessError,zipfile.BadZipFile,KeyError,StopIteration) as exc:
        sys.exit(f"Cannot finish: {exc or 'invalid input'}")
