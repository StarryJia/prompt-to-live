"""Validate generated packages, and summarize the timing of comparison MOVs."""
from fractions import Fraction
from pathlib import Path, PurePosixPath
from PIL import Image, ImageDraw, ImageOps
import numpy as np
import plistlib
import struct
import sys
import tempfile
import uuid
import zipfile
import shutil
from pair import (KEY, COUNT, MOTION, FPS, SCALE, STEP, W, H, SW, SH, PACKINFO, ID_KEY,
                  PHOTO_FPS, PHOTO_STEP, photo_video_size,
                  INFO_KEY, TIME_KEY, TRANSFORM, boxes, sub, exif_payload, mebx_data, ff, run, probe, u, h)


class CheckFailure(ValueError):
    """A check with a controlled message, safe to include in a diagnostic report."""


def need(test, msg):
    if not test:
        raise CheckFailure(msg)


def unpack(path, tmp, strict=False):
    # Never extract user-controlled paths. No symlinks, parent-relative names or nested archives.
    path = Path(path)
    if path.is_file() and path.suffix.lower() == '.mov':
        return path, None, None
    if path.is_dir():
        if strict:
            names = [path.stem + '.MOV', path.stem + '.HEIC', 'metadata.plist']
            files = [path/name for name in names]
            need(path.suffix=='.pvt' and set(path.iterdir())==set(files) and
                 all(p.is_file() and not p.is_symlink() for p in files), 'Invalid .pvt directory')
            return tuple(files)
        entries = {p.name:p for p in path.iterdir() if p.is_file() and not p.is_symlink()}
        return tuple(next((v for k,v in entries.items() if k.lower().endswith(e)),None)
                     for e in ('.mov','.heic','metadata.plist'))
    with zipfile.ZipFile(path) as z:
        items = [x for x in z.infolist() if not x.is_dir() and not x.filename.startswith('__MACOSX/')]
        need(len(items)==3 and sum(i.file_size for i in items) < 160*1024**2, "Expected one small .pvt in ZIP")
        root = PurePosixPath(items[0].filename).parent
        need(len(root.parts)==1 and root.suffix.lower()=='.pvt' and not root.is_absolute(), "Missing top-level .pvt")
        if strict:
            base = root.stem + '.pvt/'
            expected = {base, base + root.stem + '.HEIC', base + root.stem + '.MOV', base + 'metadata.plist'}
            need(len(z.infolist())==4 and set(z.namelist())==expected and '\\' not in base,
                 "Expected one V2 .pvt directory and three matching files")
            for item in z.infolist():
                attrs = (0o40755 << 16 | 0x10) if item.is_dir() else 0o100644 << 16
                need(item.create_system==3 and item.external_attr==attrs, 'Invalid V2 ZIP permissions')
                need(item.compress_type==zipfile.ZIP_STORED and (not item.is_dir() or item.file_size==0),
                     'Expected uncompressed V2 ZIP entries')
        paths = {}
        for item in items:
            name = PurePosixPath(item.filename)
            ext = name.suffix.lower()
            need(name.parent == root and ext not in paths and ext in ('.mov','.heic','.plist'),"Invalid .pvt layout")
            need(name.name=='metadata.plist' if ext=='.plist' else name.stem==root.stem, "Unexpected .pvt filename")
            paths[ext] = tmp/('check'+ext)
            paths[ext].write_bytes(z.read(item))
    return paths['.mov'], paths['.heic'], paths['.plist']


def still_size(path):
    meta = sub(path.read_bytes(),b'meta')[4:]
    return struct.unpack('>II',sub(meta,b'iprp',b'ipco',b'ispe')[4:])


def still_id(path, strict=False, size=(SW,SH)):
    # Follow the metadata item location rather than matching arbitrary UUID-like strings.
    data = path.read_bytes()
    meta = sub(data,b'meta')[4:]
    need(sub(meta,b'pitm')[4:]==h(1), 'HEIC primary item')
    need(sub(sub(meta,b'iref')[4:],b'cdsc')==h(2,1,1), 'Missing Exif image reference')
    need(any(v[4:12]==h(2,0)+b'Exif' for k,v in boxes(sub(meta,b'iinf')[6:])), 'HEIC Exif type')
    loc = sub(meta,b'iloc')
    need(loc[:8]==u(0)+h(0x4400,2) and loc[22:28]==h(2,0,1), 'Unsupported HEIF item table')
    pos,n = struct.unpack_from(">II",loc,28)
    entry = data[pos:pos+n]
    need(entry.startswith(u(6)+b'Exif\0\0'), 'Broken Exif pointer')
    ex = Image.Exif()
    ex.load(entry[4:])
    note = ex.get_ifd(0x8769).get(0x927c,b'')
    # Tag 17 ends at byte 68. Older covers may pad the MakerNote after it.
    need(isinstance(note,bytes) and note.startswith(b'Apple iOS\0\0\1MM'+h(1,17,2)+u(37,32,0))
         and note[68:69]==b'\0', "Unrecognized Apple MakerNote tag 17 layout")
    uid = note[32:68].decode('ascii')
    if strict:
        # Pillow returns bytes for both BYTE and UNDEFINED. Check the encoded types too.
        need(len(entry)==n and entry==exif_payload(uid,size), 'V2 EXIF mismatch (Apple Make, MakerNote type 7 or layout)')
    return uid


def mov_summary(mov):
    need(mov is not None and mov.stat().st_size < 150*1024**2, 'Please supply a short MOV')
    p = probe(mov, True)
    by_track = {s['index']:[] for s in p['streams']}
    for packet in p.get('packets',[]):
        by_track[packet['stream_index']].append(packet)
    movie = mov.read_bytes()
    tracks = []
    for s in p['streams']:
        packets = by_track[s['index']]
        summary = dict(codec=s.get('codec_tag_string'),samples=len(packets),
                       time_base=s.get('time_base'),first_pts=packets[0].get('pts') if packets else None,
                       duration=s.get('duration'))
        if s.get('codec_type')=='video':
            summary.update(size=[s.get('width'),s.get('height')],fps=s.get('avg_frame_rate'),pixel=s.get('pix_fmt'))
        if summary['codec']=='mebx' and len(packets)==1 and 'pts' in packets[0]:
            summary['time_s']=float(Fraction(s['time_base'])*packets[0]['pts'])
        tracks.append(summary)
    return (dict(id=p['format'].get('tags',{}).get(ID_KEY.decode()),tracks=tracks,
                 keys=[k.decode().split('.')[-1] for k in (INFO_KEY, TIME_KEY, TRANSFORM) if k in movie]),
            p['streams'],by_track,movie)


def small_movie(path, count=COUNT, size=(270,480)):
    w,ht = size
    buf = ff('-i',path,'-map','0:v:0','-frames:v',str(count),'-vf',f'scale={w}:{ht}:flags=area',
             '-fps_mode','passthrough','-pix_fmt','rgb24','-f','rawvideo','-')
    need(len(buf)==count*w*ht*3,f"Movie does not decode into {count} pictures")
    return np.frombuffer(buf,dtype='uint8').reshape(count,ht,w,3)


def heic_rgb(path, tmp, size=(SW,SH)):
    try:
        raw = ff('-i',path,'-frames:v','1','-pix_fmt','rgb24','-f','rawvideo','-')
        need(len(raw)==size[0]*size[1]*3,'Incorrect decoded cover size')
        return Image.frombytes('RGB',size,raw)
    except ValueError:
        dst = tmp/'decoded.png'
        if shutil.which('heif-convert'):
            run(['heif-convert',path,dst])
        elif shutil.which('magick') or (sys.platform!='win32' and shutil.which('convert')):
            run([shutil.which('magick') or 'convert',path,dst])
        else:
            raise
        with Image.open(dst) as im:
            need(im.size==size,'Incorrect decoded cover size')
            return im.convert('RGB')


def compare(cover, frame):
    a = np.array(cover.resize(frame.size,Image.Resampling.LANCZOS),dtype=np.float32)
    b = np.asarray(frame,dtype=np.float32)
    d = np.abs(a-b)
    return round(float(d.mean()),3),round(float(np.percentile(d,98)),2)


def sheet(frames, dest, first, end):
    # Show all 14 poses twice, first at full width and then as narrow lock screens.
    canvas = Image.new("RGB",(7*276,4*512),(20,23,27))
    pen = ImageDraw.Draw(canvas)
    for i,k in enumerate(range(first,end+1)):
        x,y = 276*(i%7)+3,512*(i//7)+24
        im = Image.fromarray(frames[k])
        canvas.paste(im,(x,y))
        pen.text((x,y-19),f'frame {k}',fill='white')
        for edge in [x+24,x+245]:
            pen.line((edge,y,edge,y+479),fill=(255,198,90),width=1)
        y += 2*512
        crop = im.crop((24,0,246,480))
        canvas.paste(crop,(x+24,y))
        pen.text((x+24,y-19),f'frame {k}   19.5:9',fill=(217,226,241))
        for top,bottom in [(0,144),(427,479)]:
            pen.rectangle((x+25,y+top,x+244,y+bottom),outline=(255,198,90))
    canvas.save(dest,quality=92)


def wake_preview(sequence, dest, transitions=None):
    """Simulate one wake. The interpolated pictures never enter the paired MOV."""
    # A 30 fps preview with a gradual ease into the still, averaging 8x slow motion.
    # Two extra poses give minterpolate lookahead at the end of the window.
    # Cap the output too: older FFmpeg can duplicate the last frame after tpad.
    landing,hold=4*MOTION,27
    pixels=b''.join(ImageOps.fit(im,(540,1170),method=Image.Resampling.LANCZOS).tobytes()
                    for im in sequence)
    vf=("scale=out_color_matrix=bt709:out_range=tv,format=yuv420p,tpad=stop_mode=clone:stop=2,"
        f"settb=1/30,setpts='3*N+round({MOTION}*pow(N/{MOTION},4))',"
        "minterpolate=fps=30:mi_mode=mci:mc_mode=aobmc:me_mode=bidir:vsbmc=1:scd=none,"
        f"trim=end_frame={landing+1},tpad=stop_mode=clone:stop={hold-1}")
    ff('-f','rawvideo','-pix_fmt','rgb24','-s','540x1170','-r','30','-i','pipe:0',
       '-vf',vf,'-color_primaries','bt709','-color_trc','bt709','-colorspace','bt709',
       '-frames:v',str(landing+hold),'-c:v','libx264','-crf','16','-threads','3','-movflags','+faststart',dest,data=pixels)
    if transitions:
        transition_sheet(dest,transitions)


def transition_sheet(preview, dest):
    # Compare each pose with a decoded, synthesized frame on its way to the next pose.
    ticks=[3*i+round(MOTION*(i/MOTION)**4) for i in range(MOTION+1)]
    raw=ff('-i',preview,'-vf','scale=180:390:flags=area','-frames:v',str(ticks[-1]+1),
           '-pix_fmt','rgb24','-f','rawvideo','-')
    frames=np.frombuffer(raw,dtype='uint8').reshape(len(raw)//(180*390*3),390,180,3)
    need(len(frames)==ticks[-1]+1,'Incomplete wake preview')
    canvas=Image.new('RGB',(7*186,4*418),(20,23,27))
    pen=ImageDraw.Draw(canvas)
    for i,t in enumerate(ticks):
        k=KEY-MOTION+i
        x,y=186*(i%7)+3,836*(i//7)
        pen.text((x,y+5),f'frame {k}',fill='white')
        canvas.paste(Image.fromarray(frames[t]),(x,y+22))
        if i<MOTION:
            mid=(t+ticks[i+1])//2
            pen.text((x,y+423),f'{k} -> {k+1}   simulated',fill=(255,198,90))
            canvas.paste(Image.fromarray(frames[mid]),(x,y+440))
    canvas.save(dest,quality=92)


def continuity(frames):
    """Describe decoded motion for review. These observations never gate export."""
    first=KEY-MOTION
    diff=np.abs(np.diff(frames.astype('int16'),axis=0)).mean((1,2,3))
    active=diff[first:KEY]
    typical=np.median(active)
    peak=first+1+int(active.argmax())
    flags=[]
    if typical<=.035:
        flags.append('Check for very little movement in the wake window')
    elif np.any(active[1:-1]<max(.04,typical*.10)):
        flags.append('Check repeated or nearly static interior frames')
    if max(diff[:first].max(),diff[KEY:].max())>=1.2:
        flags.append('Inspect movement during the opening or ending hold')
    if active.max()>max(1.2,3.5*typical):
        flags.append(f'Check for an abrupt cut or exposure change at frames {peak-1}-{peak}')
    abrupt_stop=active[-1]>max(1.0,1.6*typical)
    if abrupt_stop:
        flags.append(f'Inspect the stop into the cover at frames {KEY-1}-{KEY}')

    # Heuristics for optional review. Only the device can confirm eligibility.
    total=float(active.sum())
    shares=active/total if total else active
    tail=float(shares[-2:].sum())
    hint=None
    if tail>.5 and active[-2:].max()>1:
        hint=f'最后两步占总帧差的 {tail:.1%}。'
    elif peak==KEY and abrupt_stop:
        hint=f'画面变化在定格帧（第 {KEY} 帧）达到峰值，最后一步变化较大。'
    if hint:
        hint+='如果相册能播放但锁屏无法开启 Live，可能与定格前变化过于集中有关。可将主动作稍微提前，保留封面复测。'

    # Compare whole-frame and regional brightness changes to this clip's own spread.
    y=frames[first:KEY+1] @ np.array([.2126,.7152,.0722],dtype=np.float32)
    n,height,width=y.shape
    tiles=y.reshape(n,8,height//8,5,width//5).mean((2,4))
    luma=np.diff(y.mean((1,2)))
    jumps=np.abs(np.diff(tiles,axis=0)-luma[:,None,None]).max((1,2))
    for label,steps in [('brightness',abs(luma)),('local brightness',jumps)]:
        median=np.median(steps)
        mad=np.median(abs(steps-median))
        # Allow one 8-bit level of noise even when the robust spread is zero.
        if steps.max()>median+max(1,3*1.4826*mad):
            k=first+int(steps.argmax())
            flags.append(f'Inspect a sudden {label} change at frames {k}-{k+1}')

    # A region can brighten and return while the rest of the shot keeps darkening.
    low,high=np.minimum(tiles[0],tiles[-1]),np.maximum(tiles[0],tiles[-1])
    extra=tiles-np.clip(tiles,low,high)
    t,r,c=map(int,np.unravel_index(abs(extra).argmax(),extra.shape))
    amplitude=float(extra[t,r,c])
    excursion=None
    if abs(amplitude)>=1:
        half=extra[:,r,c]*np.sign(amplitude)>=abs(amplitude)/2
        left=np.flatnonzero(~half[:t])[-1]+1
        right=t+np.flatnonzero(~half[t:])[0]
        excursion=dict(frame=first+t,row=r+1,column=c+1,delta=round(amplitude,2),
                       half_height_frames=int(right-left))
        if first+t>peak and abs(amplitude-np.median(extra[t]))>max(1,np.median(jumps)):
            flags.append(f'Inspect local brightness reversal at frame {first+t} '
                         f'(row {r+1}, column {c+1}) after peak frame change at {peak}')
    metrics=dict(peak_change_frame=peak if total else None,steps_after_peak=KEY-peak if total else None,
                 peak_step_share=round(float(shares.max()),4),last_two_step_share=round(tail,4),
                 last_three_step_share=round(float(shares[-3:].sum()),4),
                 luma_steps=[round(float(v),2) for v in luma],
                 local_excursion=excursion)
    return dict(motion_steps=[round(float(v),3) for v in active],continuity=metrics,review=flags,
                wallpaper_hint=hint)


def photo_sheet(path, dest, count, poster, size):
    # Sample both sides of the poster at the original aspect ratio.
    w,ht = (max(1,round(n*min(1,320/max(size)))) for n in size)
    frames = small_movie(path,count,(w,ht))
    if not dest:
        return
    indices = sorted(set(np.linspace(0,count-1,11,dtype=int)) | {poster})
    cols = min(4,len(indices))
    cell = max(w,96)+6
    canvas = Image.new('RGB',(cols*cell,((len(indices)+cols-1)//cols)*(ht+26)),(20,23,27))
    pen = ImageDraw.Draw(canvas)
    for i,k in enumerate(indices):
        x,y = i%cols*cell+3,i//cols*(ht+26)+3
        canvas.paste(Image.fromarray(frames[k]),(x,y+19))
        pen.text((x,y),f'frame {k}' + ('  cover' if k==poster else ''),fill='white')
    canvas.save(dest,quality=92)


def photo_timing(info):
    video,_,key = info['tracks']
    count,pts = video['samples'],key['first_pts']
    need(count>=2 and key['samples']==1 and key['time_base']=='1/600' and pts is not None
         and 0<=pts<count*PHOTO_STEP and pts%PHOTO_STEP==0, 'Invalid photo poster time')
    return count,pts//PHOTO_STEP


def validate(path, work, *, board=None, mode=None):
    mov,still,pl = unpack(path,work,strict=True)
    need(pl and still and plistlib.loads(pl.read_bytes())==PACKINFO, "PVT metadata.plist missing/invalid")
    info,streams,packets,raw = mov_summary(mov)
    codecs = [s.get('codec_tag_string') for s in streams]
    photo = codecs==['hvc1','mp4a','mebx']
    need(photo or codecs==['hvc1','mp4a','mebx','mebx'], "Expected HEVC, AAC and timed metadata")
    info['mode'] = 'photo' if photo else 'wallpaper'
    need(mode is None or info['mode']==mode, "Live Photo mode mismatch")
    size = still_size(still) if photo else (SW,SH)
    uid = still_id(still,strict=True,size=size)
    need(str(uuid.UUID(uid)).upper()==uid and info['id']==uid,"HEIC and MOV identifiers differ")
    count,step,fps,poster = COUNT,STEP,FPS,KEY
    video_size = (W,H)
    if photo:
        count,poster = photo_timing(info)
        step,fps = PHOTO_STEP,PHOTO_FPS
        video_size = photo_video_size(size)
    v = streams[0]
    need(v.get('codec_name')=='hevc' and (v['width'],v['height'])==video_size and v['pix_fmt']=='yuv420p' and
         Fraction(v['avg_frame_rate'])==fps and v['duration_ts']==count*step, "Movie format mismatch")
    need(all(v.get(k)=='bt709' for k in ('color_space','color_transfer','color_primaries')),
         'Expected SDR BT.709 video')
    audio = streams[1]
    need(audio.get('codec_name')=='aac' and audio.get('channels')==2 and
         audio.get('sample_rate')=='44100' and audio.get('time_base')=='1/44100' and
         audio.get('duration_ts')==44100*count//fps, 'Expected matching stereo AAC duration')
    pcm = ff('-i',mov,'-map','0:a:0','-t',str(count/fps),'-f','s16le','-')
    need(len(pcm)==44100*count//fps*2*2 and not any(pcm), 'Expected silent AAC')
    t = [i for k,i in boxes(sub(raw,b'moov')) if k==b'trak']
    for i in [0,*range(2,len(streams))]:
        need(streams[i]['time_base']=='1/600', "Timing drift")
        want = [poster*step] if i==len(streams)-1 else list(range(0,count*step,step))
        need([z['pts'] for z in packets[i]]==want, "Nonuniform video or metadata timing")
    for idx,(keys,payload,samples,delta,delay) in enumerate(mebx_data(poster if photo else None),2):
        tk = t[idx]
        sd = sub(tk,b'mdia',b'minf',b'stbl',b'stsd')
        need(sub(sub(sd[8:],b'mebx')[8:],b'keys')==keys and
             sub(tk,b'tref',b'cdsc')==u(1), "Metadata declaration or reference incorrect")
        need(sub(tk,b'mdia',b'minf',b'stbl',b'stts')[4:]==u(1,samples,delta), "Metadata duration incorrect")
        for pkt in packets[idx]:
            a=int(pkt['pos'])
            need(raw[a:a+int(pkt['size'])]==payload,'Invalid timed sample')
    still_rgb=heic_rgb(still,work,size)
    # Compare the same decoding and resampling path. A second YUV downsample
    # shifts thin high-contrast edges by a pixel in scaled motion previews.
    rgb=ff('-i',mov,'-map','0:v:0','-vf',f"select=eq(n\\,{poster})",'-frames:v','1',
           '-pix_fmt','rgb24','-f','rawvideo','-')
    match=Image.frombytes('RGB',video_size,rgb)
    match.thumbnail((480,480),Image.Resampling.LANCZOS,reducing_gap=None)
    mean,p98=compare(still_rgb,match)
    need(mean<5 and p98<20, f"Cover jump or color mismatch: {mean=}, {p98=}")
    info.update(poster=poster,cover_size=list(size),cover_mae=mean,cover_error_p98=p98)
    if photo:
        photo_sheet(mov,board,count,poster,video_size)
        info.update(status="file checks passed, iPhone Photos untested",first=0)
        return info
    frames=small_movie(mov)
    first=KEY-MOTION
    info.update(continuity(frames))
    for edge in (frames[:,:,0:4],frames[:,:,-4:],frames[:,:4],frames[:,-4:]):
        if (np.std(edge.astype('float32'),axis=(1,2,3))<1.0).any():
            info['review'].append('Inspect flat edges or letterboxing')
            break
    if board:
        sheet(frames,board,first,KEY)
    info.update(status="file checks passed, iPhone wake untested",first=first)
    return info


def inspect(path):
    with tempfile.TemporaryDirectory() as td:
        tmp=Path(td)
        mov,still,pl=unpack(path,tmp)
        summary=mov_summary(mov)[0]
        if still:
            try:
                summary['tag17_matches']=still_id(still)==summary['id']
            except (KeyError,ValueError,struct.error):
                summary['tag17_matches']='layout outside bundled profile'
        return summary
