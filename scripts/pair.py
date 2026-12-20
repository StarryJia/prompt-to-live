"""Build a Live Photo in a temporary working directory. Python 3.10+."""
import json
import plistlib
import struct
import subprocess
import time
import uuid
import zipfile
from records import SETUP, RECORD

W, H = 1080, 1920
SW, SH = 1620, 2880
FPS, COUNT, KEY, SCALE = 60, 60, 30, 600
MOTION = 13
STEP = SCALE // FPS
PHOTO_FPS = 30
PHOTO_STEP = SCALE // PHOTO_FPS
PACKINFO = {"PFVideoComplementMetadataVersionKey": "1"}
ID_KEY = b'com.apple.quicktime.content.identifier'
INFO_KEY = b'com.apple.quicktime.live-photo-info'
TIME_KEY = b'com.apple.quicktime.still-image-time'
TRANSFORM = b'com.apple.quicktime.live-photo-still-image-transform'
MOV_MATRIX = struct.pack(">9I", 65536, 0, 0, 0, 65536, 0, 0, 0, 1 << 30)
BE = struct.pack


def run(args, data=None):
    p = subprocess.run([str(arg) for arg in args], input=data, capture_output=True)
    if p.returncode:
        raise ValueError(f"{args[0]}: {p.stderr.decode(errors='replace')[-1700:]}")
    return p.stdout


def ff(*args, data=None):
    return run(['ffmpeg','-hide_banner','-nostdin','-v','error','-xerror',
                '-filter_threads','3','-threads','4', *args], data)


def probe(path, packets=False):
    more = ['-show_packets','-show_entries','packet=stream_index,pts,duration,size,pos'] if packets else []
    return json.loads(run(['ffprobe','-v','error','-show_streams','-show_format',
                           *more,'-of','json',path]))


def u(*items):
    return BE('>'+str(len(items))+'I', *items)


def h(*items):
    return BE('>'+str(len(items))+'H', *items)


def box(name, body):
    if isinstance(name, int):
        name = u(name)
    return u(8 + len(body)) + name + body


def full(name, body, vf=0):
    return box(name, u(vf) + body)


def boxes(data):
    """Iterate short ordinary ISO boxes with explicit boundary checks."""
    i = 0
    while i < len(data):
        n,k = struct.unpack_from('>I4s', data, i)
        if n < 8 or i+n > len(data):
            raise ValueError(f"Broken/extended box {k!r} at {i}")
        yield k, data[i+8:i+n]
        i += n


def sub(data, *names):
    for name in names:
        data = next((b for k,b in boxes(data) if k == name), None)
        if data is None:
            raise ValueError(f"Missing box {name!r}")
    return data


def exif_payload(uid, size=(SW,SH)):
    # 0x0011 is decimal 17 in the big-endian Apple MakerNote directory.
    ident = uid.encode('ascii') + b'\0'
    note = b'Apple iOS\0\0\1MM' + h(1, 17, 2) + u(len(ident), 32, 0) + ident
    # V2 uses fixed TIFF-relative offsets. Pillow can infer BYTE (1) instead
    # of UNDEFINED (7) for MakerNote, even when the decoded UUID is identical.
    tiff = (b'MM' + h(42) + u(8) + h(8)
            + h(0x010F,2) + u(6,110)             # Make
            + h(0x0112,3) + u(1) + h(1,0)        # Orientation
            + h(0x011A,5) + u(1,116)
            + h(0x011B,5) + u(1,124)
            + h(0x0128,3) + u(1) + h(2,0)
            + h(0x0131,2) + u(27,132)            # Software
            + h(0x0213,3) + u(1) + h(1,0)
            + h(0x8769,4) + u(1,160) + u(0)      # Exif IFD
            + b'Apple\0' + u(72,1,72,1) + b'ChatGPT Live Photo artwork\0\0')
    exif = (h(7)
            + h(0x9000,7) + u(4) + b'0232'
            + h(0x9101,7) + u(4) + bytes([1,2,3,0])
            + h(0x927C,7) + u(len(note),250)
            + h(0xA000,7) + u(4) + b'0100'
            + h(0xA001,3) + u(1) + h(1,0)
            + h(0xA002,3) + u(1) + h(size[0],0)
            + h(0xA003,3) + u(1) + h(size[1],0)
            + u(0) + note + b'\0')
    return u(6) + b'Exif\0\0' + tiff + exif


def photo_video_size(size):
    scale = min(1, 1920/max(size))
    return tuple(2*round(n*scale/2) for n in size)


def encode(frames, dest, size, fps, count, *, still=False, preview=False):
    # Stream RGB frames so an entire full-resolution clip need not fit in memory.
    w, ht = size
    src = ['-f','rawvideo','-pix_fmt','rgb24','-s',f'{w}x{ht}','-r',str(fps),'-i','pipe:0']
    audio = [] if still or preview else ['-f','lavfi','-i','anullsrc=r=44100:cl=stereo',
             '-map','0:v:0','-map','1:a:0','-c:a','aac','-b:a','64k','-t',str(count/fps)]
    vf = 'scale=out_color_matrix=bt709:out_range=tv:flags=lanczos+accurate_rnd,format=yuv420p,setsar=1'
    codec = (['-c:v','libx264','-crf','16','-threads','3','-movflags','+faststart'] if preview else
            ['-c:v','libx265','-tag:v','hvc1','-preset','fast','-crf','13' if still else '15',
            '-x265-params','log-level=error:pools=none:frame-threads=4:colorprim=bt709:transfer=bt709:colormatrix=bt709:bframes=0:keyint=30:scenecut=0:info=0:repeat-headers=0',
            '-video_track_timescale','600','-movie_timescale','600','-f','mov'])
    opts = ['-map_metadata','-1','-vf',vf,*codec,'-pix_fmt','yuv420p',
            '-color_primaries','bt709','-color_trc','bt709','-colorspace','bt709',str(dest)]
    with subprocess.Popen(['ffmpeg','-nostdin','-v','error','-filter_threads','3',*src,*audio,*opts],
                          stdin=subprocess.PIPE) as p:
        for frame in frames:
            if frame.mode != 'RGB' or frame.size != (w, ht):
                raise ValueError('Expected RGB frames with consistent dimensions')
            p.stdin.write(frame.tobytes())
        p.stdin.close()
        if p.wait():
            raise ValueError("Video encoding failed")


def make_heic(frame, uid, tmp):
    """A self-contained HEVC image + EXIF item in an HEIF container."""
    one = tmp/'one.mov'
    encode([frame], one, frame.size, FPS, 1, still=True)
    raw = one.read_bytes()
    desc = sub(raw,b'moov',b'trak',b'mdia',b'minf',b'stbl',b'stsd')
    config = sub(sub(desc[8:], b'hvc1')[78:], b'hvcC')
    picture = sub(raw,b'mdat')
    exif = exif_payload(uid,frame.size)
    ftyp = box(b'ftyp',b'heic'+u(0)+b'mif1heicmiaf')
    handler = full(b'hdlr',u(0)+b'pict'+u(0,0,0)+b'Picture\0')
    primary = full(b'pitm',h(1))
    infos = full(b'iinf',h(2) + full(b'infe',h(1,0)+b'hvc1Image\0',2<<24)
                 + full(b'infe',h(2,0)+b'ExifExif\0',2<<24))
    refs = full(b'iref',box(b'cdsc',h(2,1,1)))
    props = (box(b'hvcC',config)+full(b'ispe',u(*frame.size))+full(b'pixi',bytes([3,8,8,8]))
             +box(b'colr',b'nclx'+h(1,1,1)+b'\0'))
    iprp = box(b'iprp',box(b'ipco',props)+full(b'ipma',u(1)+h(1)+bytes([4,129,2,3,4])))

    def metadata(off):
        iloc = full(b'iloc',b'\x44\0'+h(2)+h(1,0,1)+u(off,len(picture))+
                    h(2,0,1)+u(off+len(picture),len(exif)))
        return full(b'meta',handler+primary+iloc+infos+refs+iprp)
    offset = len(ftyp)+len(metadata(0))+8
    return ftyp+metadata(offset)+box(b'mdat',picture+exif)


def declaration(key, data_type, extra=b''):
    return box(b'keyd', b'mdta'+key) + box(b'dtyp',data_type) + extra


def mebx_data(poster=None):
    # The wallpaper profile adds a live-photo-info track to the timed still marker.
    still = box(1,declaration(TIME_KEY,u(0,65)))+box(2,declaration(TRANSFORM,u(0,83)))
    tag = box(1,b'\xff')+box(2,BE('>9d',1,0,0,0,1,0,0,0,1))
    if poster is not None:
        return [(still,tag,1,1,poster*PHOTO_STEP)]
    setup = box(b'setu',box(b'cfgv',SETUP)+box(b'dims',u(1920,1440)))
    extra = setup + box(b'ctps',box(b'dtyp',u(0,0)))
    dtype = u(1)+b'com.apple.quicktime.'+INFO_KEY
    info = box(1,declaration(INFO_KEY,dtype,extra))
    return [(info,box(1,RECORD),COUNT,STEP,0), (still,tag,1,1,KEY*STEP)]


def meta_trak(tid, start, keys, sample, count, delta, delay):
    length = count*delta
    header = full(b'tkhd', u(0,0,tid,0,length+delay)+bytes(16)+MOV_MATRIX+u(0,0), 3)
    lead = BE('>IiI',delay,-1,65536) if delay else b''
    edits = box(b'edts',full(b'elst',u(1+bool(delay))+lead+u(length,0,65536)))
    refs = box(b'tref',box(b'cdsc',u(1)))
    timing = full(b'mdhd',u(0,0,SCALE,length)+h(0,0))
    def handler(kind, code, name):
        return full(b'hdlr',kind+code+u(0,0,0)+bytes([len(name)])+name)
    gmin = box(b'gmhd',full(b'gmin',h(64,32768,32768,32768,0,0)))
    data_handler = handler(b'dhlr', b'alis',b'Core Media Data Handler')
    dinf = box(b'dinf', full(b'dref',u(1)+full(b'alis',b'',1)))
    mebx = box(b'mebx', bytes(6)+h(1)+box(b'keys',keys))
    table = (full(b'stsd',u(1)+mebx)+full(b'stts',u(1,count,delta))+
             full(b'stsc',u(1,1,count,1))+full(b'stsz',u(len(sample),count))+
             full(b'stco',u(1,start)))
    media = box(b'minf',gmin+data_handler+dinf+box(b'stbl',table))
    return box(b'trak',header+edits+refs+box(b'mdia', timing+
               handler(b'mhlr', b'meta', b'Core Media Metadata')+media))


def add_live_metadata(raw, uid, poster=None, count=COUNT):
    # Append samples *before* a trailing moov to preserve all existing media offsets.
    layout = list(boxes(raw))
    if layout[-1][0] != b'moov':
        raise ValueError("Expected non-fragmented MOV with a final moov")
    prev = b''.join(box(k,v) for k,v in layout[:-1])
    moov = layout[-1][1]
    tracks = [v for k,v in boxes(moov) if k==b'trak']
    head = sub(moov,b'mvhd')
    duration = count*(PHOTO_STEP if poster is not None else STEP)
    if head[12:20] != u(SCALE,duration) or len(tracks)!=2 or sub(tracks[0],b'tkhd')[12:16]!=u(1):
        raise ValueError("Unexpected movie timescale, duration or streams")
    data = bytearray()
    for tid, values in enumerate(mebx_data(poster),3):
        tracks.append(meta_trak(tid,len(prev)+8+len(data),*values)[8:])
        data += values[1]*values[2]
    # QuickTime mdta metadata is a direct child of moov. Strip inherited identifying tags.
    mdta = full(b'hdlr',u(0)+b'mdta'+u(0,0,0)+b'\0')
    keys = full(b'keys',u(1)+box(b'mdta',ID_KEY))
    vals = box(b'ilst',box(1,box(b'data',u(1,0)+uid.encode('ascii'))))
    moov = box(b'mvhd',head[:-4]+u(len(tracks)+1)) + b''.join(box(b'trak',b) for b in tracks)
    return prev+box(b'mdat',data)+box(b'moov',moov+box(b'meta',mdta+keys+vals))


def create(frames, cover, name, tmp, *, poster=None, count=COUNT):
    uid = str(uuid.uuid4()).upper()
    mov = tmp/'video.mov'
    size = (W,H) if poster is None else photo_video_size(cover.size)
    encode(frames, mov, size, FPS if poster is None else PHOTO_FPS, count)
    movie = add_live_metadata(mov.read_bytes(),uid,poster,count)
    still = make_heic(cover,uid,tmp)
    dest = tmp/'result.zip'
    base = f"{name}.pvt/"
    entries = [('', b''), (name + '.HEIC', still), (name + '.MOV', movie),
               ('metadata.plist', plistlib.dumps(PACKINFO))]
    stamp = time.localtime()[:6]
    with zipfile.ZipFile(dest, 'x') as z:
        for filename, data in entries:
            item = zipfile.ZipInfo(base + filename, stamp)
            item.create_system = 3  # Unix permissions, including on Windows
            item.external_attr = (0o40755 << 16 | 0x10) if item.is_dir() else 0o100644 << 16
            z.writestr(item, data, compress_type=zipfile.ZIP_STORED)
    return dest
