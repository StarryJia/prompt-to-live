"""Validate generated packages, and summarize the timing of comparison MOVs."""
from fractions import Fraction
from pathlib import Path, PurePosixPath
from PIL import Image, ImageDraw
import numpy as np
import plistlib
import struct
import tempfile
import uuid
import zipfile
import shutil
from pair import (KEY, COUNT, FPS, SCALE, STEP, W, H, SW, SH, PACKINFO, ID_KEY,
                  INFO_KEY, TIME_KEY, TRANSFORM, boxes, sub, mebx_data, ff, run, probe, u, h)


def need(test, msg):
    if not test:
        raise ValueError(msg)


def unpack(path, tmp):
    # Never extract user-controlled paths. No symlinks, parent-relative names or nested archives.
    path = Path(path)
    if path.is_file() and path.suffix.lower() == '.mov':
        return path, None, None
    if path.is_dir():
        entries = {p.name:p for p in path.iterdir() if p.is_file() and not p.is_symlink()}
        return tuple(next((v for k,v in entries.items() if k.lower().endswith(e)),None)
                     for e in ('.mov','.heic','metadata.plist'))
    with zipfile.ZipFile(path) as z:
        items = [x for x in z.infolist() if not x.is_dir() and not x.filename.startswith('__MACOSX/')]
        need(len(items)==3 and sum(i.file_size for i in items) < 160*1024**2, "Expected one small .pvt in ZIP")
        root = PurePosixPath(items[0].filename).parent
        need(len(root.parts)==1 and root.suffix.lower()=='.pvt' and not root.is_absolute(), "Missing top-level .pvt")
        paths = {}
        for item in items:
            name = PurePosixPath(item.filename)
            ext = name.suffix.lower()
            need(name.parent == root and ext not in paths and ext in ('.mov','.heic','.plist'),"Invalid .pvt layout")
            need(name.name=='metadata.plist' if ext=='.plist' else name.stem==root.stem, "Unexpected .pvt filename")
            paths[ext] = tmp/('check'+ext)
            paths[ext].write_bytes(z.read(item))
    return paths['.mov'], paths['.heic'], paths['.plist']


def still_id(path):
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
    need(note.startswith(b'Apple iOS\0\0\1MM'+h(1,17,2)+u(37,32)) and note[68:]==b'\0', "Apple MakerNote tag 17 missing")
    return note[32:68].decode('ascii')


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


def small_movie(path):
    buf = ff('-i',path,'-map','0:v:0','-frames:v','60','-vf','scale=270:480:flags=area',
             '-fps_mode','passthrough','-pix_fmt','rgb24','-f','rawvideo','-')
    need(len(buf)==COUNT*270*480*3,"Movie does not decode into 60 pictures")
    return np.frombuffer(buf,dtype='uint8').reshape(COUNT,480,270,3)


def heic_rgb(path, tmp):
    try:
        raw = ff('-i',path,'-frames:v','1','-pix_fmt','rgb24','-f','rawvideo','-')
        need(len(raw)==SW*SH*3,'Incorrect decoded cover size')
        return Image.frombytes('RGB',(SW,SH),raw)
    except ValueError:
        dst = tmp/'decoded.png'
        if shutil.which('heif-convert'):
            run(['heif-convert',path,dst])
        elif shutil.which('magick') or shutil.which('convert'):
            run([shutil.which('magick') or 'convert',path,dst])
        else:
            raise
        with Image.open(dst) as im:
            need(im.size==(SW,SH),'Incorrect decoded cover size')
            return im.convert('RGB')


def compare(cover, frame):
    a = np.array(cover.resize((270,480),Image.Resampling.LANCZOS),dtype=np.float32)
    b = np.asarray(frame,dtype=np.float32)
    d = np.abs(a-b)
    return round(float(d.mean()),3),round(float(np.percentile(d,98)),2)


def sheet(frames, dest, first, end):
    # Top row: whole portrait with the central 19.5:9 bounds. Bottom row: approximate lock screen.
    canvas = Image.new("RGB",(5*276,2*512),(20,23,27))
    pen = ImageDraw.Draw(canvas)
    for i,k in enumerate(np.linspace(first,end,5).round().astype(int)):
        x = 276*i+3
        im = Image.fromarray(frames[k])
        canvas.paste(im,(x,24))
        pen.text((x,5),f'frame {k}',fill='white')
        for edge in [x+24,x+245]:
            pen.line((edge,24,edge,503),fill=(255,198,90),width=1)
        crop = im.crop((24,0,246,480))
        canvas.paste(crop,(x+24,536))
        pen.text((x+24,517),'19.5:9   inspect clock + controls',fill=(217,226,241))
        for top,bottom in [(0,144),(427,479)]:
            pen.rectangle((x+25,536+top,x+244,536+bottom),outline=(255,198,90))
    canvas.save(dest,quality=92)


def validate(path, work, motion=13, preview=None, board=None):
    need(4<=motion<=KEY, 'Bad motion length')
    mov,still,pl = unpack(path,work)
    need(pl and still and plistlib.loads(pl.read_bytes())==PACKINFO, "PVT metadata.plist missing/invalid")
    info,streams,packets,raw = mov_summary(mov)
    uid = still_id(still)
    need(str(uuid.UUID(uid)).upper()==uid and info['id']==uid,"HEIC and MOV identifiers differ")
    need([s.get('codec_tag_string') for s in streams]==['hvc1','mp4a','mebx','mebx'], "Expected HEVC, AAC, and two mebx tracks")
    v = streams[0]
    need((v['width'],v['height'],v['pix_fmt'])==(W,H,'yuv420p') and
         Fraction(v['avg_frame_rate'])==FPS and v['duration_ts']==SCALE, "Movie format mismatch")
    t = [i for k,i in boxes(sub(raw,b'moov')) if k==b'trak']
    for i in [0,2,3]:
        need(streams[i]['time_base']=='1/600', "Timing drift")
        want = [KEY*STEP] if i==3 else list(range(0,COUNT*STEP,STEP))
        need([z['pts'] for z in packets[i]]==want, "Nonuniform video or metadata timing")
    for idx,(keys,payload,count,step,delay) in enumerate(mebx_data(),2):
        tk = t[idx]
        sd = sub(tk,b'mdia',b'minf',b'stbl',b'stsd')
        need(sub(sub(sd[8:],b'mebx')[8:],b'keys')==keys and
             sub(tk,b'tref',b'cdsc')==u(1), "Metadata declaration or reference incorrect")
        need(sub(tk,b'mdia',b'minf',b'stbl',b'stts')[4:]==u(1,count,step), "Metadata duration incorrect")
        for pkt in packets[idx]:
            a=int(pkt['pos'])
            need(raw[a:a+int(pkt['size'])]==payload,'Invalid timed sample')
    still_rgb=heic_rgb(still,work)
    frames=small_movie(mov)
    # Compare the same decoding and resampling path. A second YUV downsample
    # shifts thin high-contrast edges by a pixel in scaled motion previews.
    rgb=ff('-i',mov,'-map','0:v:0','-vf',f"select=eq(n\\,{KEY})",'-frames:v','1',
           '-pix_fmt','rgb24','-f','rawvideo','-')
    match=Image.frombytes('RGB',(W,H),rgb).resize((270,480),Image.Resampling.LANCZOS)
    mean,p98=compare(still_rgb,match)
    need(mean<5 and p98<20, f"Cover jump or color mismatch: {mean=}, {p98=}")
    first=KEY-motion
    diff=np.abs(np.diff(frames.astype('int16'),axis=0)).mean((1,2,3))
    active=diff[first:KEY]
    need(np.median(active)>.035 and np.count_nonzero(active>.035)>=min(4, motion), "No visible change in wake window")
    need(max(diff[:first].max(initial=0),diff[KEY:].max(initial=0)) < 1.2, "Opening or ending hold jumped")
    flags=[]
    if np.any(active[1:-1]<max(.04,np.median(active)*.10)):
        flags.append('Check repeated or nearly static interior frames')
    if np.max(active)>max(1.2,3.5*np.median(active)):
        flags.append('Check for an abrupt cut or exposure change')
    if active[-1]>max(1.0,1.6*np.median(active)):
        flags.append('Inspect the stop into the cover')
    for edge in (frames[:,:,0:4],frames[:,:,-4:],frames[:,:4],frames[:,-4:]):
        if (np.std(edge.astype('float32'),axis=(1,2,3))<1.0).any():
            flags.append('Inspect flat edges or letterboxing')
            break
    if board:
        sheet(frames,board,first,KEY)
    if preview:
        # Illustrative center crop at a readable speed. Never encode guides or UI into the Live Photo.
        vf=(f"trim=start_frame={first}:end_frame={KEY+1},crop=886:1920:96:0,"
            f"scale=540:1170:flags=lanczos,setsar=1,setpts=(PTS-STARTPTS)*{48/motion:.7f},"
            "fps=30,tpad=stop_mode=clone:stop_duration=0.9,format=yuv420p")
        ff('-i',mov,'-map','0:v:0','-an','-vf',vf,'-c:v','libx264','-crf','16',
           '-threads','3','-movflags','+faststart',preview)
    info.update(status="file checks passed, iPhone wake untested",poster=KEY,
                cover_size=[SW,SH],cover_mae=mean,cover_error_p98=p98,first=first,
                motion_steps=[round(float(i),3) for i in active],review=flags)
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
