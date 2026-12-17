import hashlib
import json
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile
import unittest
import zipfile

import numpy as np
from PIL import Image

SCRIPTS = Path(__file__).resolve().parents[1] / 'scripts'
sys.path.insert(0, str(SCRIPTS))
import check
import pair


class V2Tests(unittest.TestCase):
    def test_exif_matches_device_verified_v2(self):
        # SHA-256 of the verified EXIF item with only its UUID replaced.
        exif = pair.exif_payload('00000000-0000-4000-8000-000000000000')
        self.assertEqual(hashlib.sha256(exif).hexdigest(),
                         '4c95bdface5ebc1965993fe84e1b24e0819ca2f535b6b7fe85f0dd97151f3536')


def cli(*args):
    return subprocess.run([sys.executable, SCRIPTS/'live.py', *args], capture_output=True, text=True)


class ContinuityTests(unittest.TestCase):
    def test_even_fade_and_local_reversal_with_constant_global_brightness(self):
        frames = np.full((60, 8, 5, 3), 120, dtype=np.uint8)
        frames += np.clip(np.arange(60)-17, 0, 13).astype('uint8')[:, None, None, None]
        smooth = check.continuity(frames)
        self.assertEqual(smooth['review'], [])
        self.assertIsNone(smooth['continuity']['local_excursion'])
        frames[25, 2, 3] += 100
        frames[25, 4, 0] -= 100
        result = check.continuity(frames)
        self.assertEqual(result['continuity']['luma_steps'], smooth['continuity']['luma_steps'])
        self.assertEqual(result['continuity']['local_excursion']['frame'], 25)
        self.assertTrue(any('local' in flag and '25' in flag for flag in result['review']))

    def test_local_dip_after_main_change_is_located_in_time_and_space(self):
        frames = np.full((60, 8, 5, 3), 120, dtype=np.uint8)
        frames[21:] += 30
        frames[25:28, 6, 1] = np.array([70, 20, 70])[:, None]
        report = check.continuity(frames)
        self.assertEqual(report['continuity']['peak_change_frame'], 21)
        self.assertEqual(report['continuity']['local_excursion'], dict(
            frame=26, row=7, column=2, delta=-100, half_height_frames=3))
        self.assertTrue(any('26' in flag and '21' in flag for flag in report['review']))

    def test_pauses_dark_flash_and_abrupt_landing_are_advisory(self):
        frames = np.full((60, 8, 5, 3), 200, dtype=np.uint8)
        frames[18] = 0
        frames[30:] = 80
        report = check.continuity(frames)
        self.assertEqual(report['continuity']['luma_steps'][:2], [-200, 200])
        self.assertEqual(report['continuity']['luma_steps'][-1], -120)
        self.assertTrue(any('brightness' in flag and '18' in flag for flag in report['review']))
        self.assertTrue(any('cover' in flag for flag in report['review']))


class ApprovalTests(unittest.TestCase):
    def test_cover_preserves_framing_and_stops_for_approval(self):
        with tempfile.TemporaryDirectory() as td:
            root = Path(td)
            source, cover = root/'original.png', root/'Cover.png'
            image = Image.new('RGB', (1620,2880))
            image.putpixel((0,0), (255,255,255))
            image.save(source)
            plan = json.loads(cli('cover', source, '--out', cover).stdout)
            self.assertEqual(plan['status'], 'WAIT_FOR_COVER_APPROVAL')
            self.assertEqual(set(root.iterdir()), {source, cover, root/'Cover.plan.json'})
            with Image.open(cover) as confirmed:
                self.assertEqual(confirmed.getpixel((0,0)), (255,255,255))
            out = root/'job'
            bad = cli('animate', cover, '--confirmed', 'bad', '--poses', root, '--out', out)
            self.assertIn('fingerprint', bad.stderr)
            args = ('animate', cover, '--confirmed', plan['cover_sha256'], '--out', out)
            self.assertIn('--poses', cli(*args).stderr)
            self.assertIn('video', cli(*args, '--source', source).stderr)
            self.assertIn('14', cli(*args, '--poses', root).stderr)
            self.assertFalse(list(root.glob('job*')))


@unittest.skipUnless(shutil.which('ffmpeg') and shutil.which('ffprobe'), 'FFmpeg required')
class PackageTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        work = tempfile.TemporaryDirectory()
        cls.addClassCleanup(work.cleanup)
        cls.root = Path(work.name)
        poses = cls.root/'frames'
        poses.mkdir()
        for i in range(14):
            Image.new('RGB', (90,160), (16+12*i,80,90)).save(poses/f'{i:03}.png')
        cover = cls.root/'Cover.png'
        plan = json.loads(cli('cover', poses/'013.png', '--out', cover).stdout)
        cls.approved = plan['cover_sha256']
        result = cli('animate', cover, '--confirmed', plan['cover_sha256'],
                     '--poses', poses, '--out', cls.root/'Sample')
        if result.returncode:
            raise AssertionError(result.stderr)
        cls.report = json.loads(result.stdout)
        cls.path = cls.root/'Sample.zip'

    def test_rejects_animation_ending_on_a_different_cover(self):
        with tempfile.TemporaryDirectory() as td:
            poses = Path(td)
            for i in range(14):
                shutil.copyfile(self.root/'frames'/f'{13-i:03}.png', poses/f'{i:03}.png')
            result = cli('animate', self.root/'Cover.png', '--confirmed', self.approved,
                         '--poses', poses, '--out', poses/'Wrong')
            self.assertIn('Motion end differs', result.stderr)
            self.assertFalse((poses/'Wrong.zip').exists())

    def test_video_uses_actual_frames_in_the_requested_interval(self):
        # 60 fps followed by 12 fps. The last frame before 1.62 s is 95/60.
        video, cover = self.root/'input.mov', self.root/'Video.png'
        pixels = b''.join(bytes([n])*90*160*3 for n in range(120))
        pair.ff('-f','rawvideo','-pix_fmt','rgb24','-s','90x160','-r','60','-i','pipe:0',
                '-vf',r'select=lt(t\,1)+not(mod(n\,5))','-fps_mode','vfr','-c:v','png',video,data=pixels)
        result = cli('cover', video, '--end', '1.62', '--out', cover)
        self.assertEqual(result.returncode, 0, result.stderr)
        with Image.open(cover) as image:
            self.assertEqual(image.getpixel((0,0)), (95,95,95))
        args = ('animate', cover, '--confirmed', json.loads(result.stdout)['cover_sha256'], '--draft')
        for flag in ('--source', '--clip'):
            timing = ['--end','1.62'] if flag=='--clip' else []
            result = cli(*args, flag, video, *timing, '--out', self.root/flag[2:])
            self.assertEqual(result.returncode, 0, result.stderr)
        short = self.root/'short.png'
        self.assertIn('14', cli('cover', video, '--start','1.01','--end','1.9','--out',short).stderr)
        self.assertFalse(short.exists())

    def test_v2_archive_and_timeline(self):
        with zipfile.ZipFile(self.path) as z:
            self.assertEqual(z.namelist(), ['Sample.pvt/', 'Sample.pvt/Sample.HEIC',
                                            'Sample.pvt/Sample.MOV', 'Sample.pvt/metadata.plist'])
            for item in z.infolist():
                self.assertEqual(item.external_attr, 0x41ed0010 if item.is_dir() else 0x81a40000)
                self.assertEqual((item.create_system, item.compress_type), (3, zipfile.ZIP_STORED))
        video, audio, info, key = self.report['tracks']
        self.assertEqual([t['codec'] for t in (video,audio,info,key)], ['hvc1','mp4a','mebx','mebx'])
        self.assertEqual((video['samples'],info['samples'],key['samples']), (60,60,1))
        self.assertEqual(self.report['tracks'][3]['first_pts'], 300)
        self.assertEqual((self.report['first'], self.report['poster']), (17,30))
        self.assertEqual(len(self.report['motion_steps']), 13)
        self.assertTrue(check.inspect(self.path)['tag17_matches'])
        # Check the decoded pixels too. A report alone cannot prove when movement occurred.
        with tempfile.TemporaryDirectory() as td:
            mov,_,_ = check.unpack(self.path, Path(td))
            rgb = pair.ff('-i',mov,'-map','0:v:0','-vf','crop=2:2','-pix_fmt','rgb24','-f','rawvideo','-')
            self.assertEqual(len(rgb), 60*12)
            for frame,red in enumerate(rgb[::12]):
                self.assertAlmostEqual(red, 16+12*min(13,max(0,frame-17)), delta=4)

    def test_intentional_pause_and_flash_still_export_and_recheck(self):
        with tempfile.TemporaryDirectory() as td:
            poses = Path(td)
            for i in range(14):
                color = (255,255,255) if i==9 else (172,80,90)
                Image.new('RGB', (90,160), color).save(poses/f'{i:03}.png')
            result = cli('animate', self.root/'Cover.png', '--confirmed', self.approved,
                         '--poses', poses, '--out', poses/'Flash')
            self.assertEqual(result.returncode, 0, result.stderr)
            report = json.loads((poses/'Flash-checks.json').read_text())
            again = cli('check', poses/'Flash.zip')
            self.assertEqual(again.returncode, 0, again.stderr)
            self.assertEqual(report['status'], self.report['status'])
            self.assertTrue(report['review'])
            self.assertEqual(report['review'], json.loads(again.stdout)['review'])
            self.assertEqual(report['continuity'], json.loads(again.stdout)['continuity'])

    def test_strict_check_rejects_legacy_exif_and_invalid_archives(self):
        for error in ('MakerNote', 'Make', 'permissions', 'directory', 'compression', 'identifier', 'sound'):
            with self.subTest(error=error), tempfile.TemporaryDirectory() as td:
                bad = Path(td)/'changed.zip'
                with zipfile.ZipFile(self.path) as source, zipfile.ZipFile(bad, 'x') as target:
                    for item in source.infolist():
                        data = source.read(item)
                        if item.is_dir() and error == 'directory':
                            continue
                        if item.filename.endswith('.HEIC'):
                            if error == 'MakerNote':
                                data = data.replace(b'\x92\x7c\x00\x07', b'\x92\x7c\x00\x01', 1)
                            if error == 'Make':
                                data = data.replace(b'Apple\0', b'Other\0', 1)
                            if error == 'permissions':
                                item.external_attr = 0o100600 << 16
                            if error == 'compression':
                                item.compress_type = zipfile.ZIP_DEFLATED
                            if error == 'identifier':
                                data = data.replace(self.report['id'].encode(),
                                                    b'00000000-0000-4000-8000-000000000000')
                        if item.filename.endswith('.MOV') and error == 'sound':
                            original, tone = Path(td)/'video.mov', Path(td)/'tone.mov'
                            original.write_bytes(data)
                            pair.ff('-i',original,'-f','lavfi','-i','sine=duration=1',
                                    '-map','0:v:0','-map','1:a:0','-map_metadata','-1','-c:v','copy',
                                    '-c:a','aac','-ac','2','-video_track_timescale','600','-movie_timescale','600',tone)
                            data = pair.add_live_metadata(tone.read_bytes(), self.report['id'])
                        target.writestr(item, data)
                with self.assertRaises(ValueError):
                    check.validate(bad, Path(td))
                if error == 'MakerNote':
                    self.assertTrue(check.inspect(bad)['tag17_matches'])
