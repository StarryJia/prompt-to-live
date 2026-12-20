import hashlib
import json
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile
import unittest
from unittest.mock import patch
import zipfile

import numpy as np
from PIL import Image

SCRIPTS = Path(__file__).resolve().parents[1] / 'scripts'
sys.path.insert(0, str(SCRIPTS))
import check
import live
import pair


class V2Tests(unittest.TestCase):
    def test_exif_matches_device_verified_v2(self):
        # SHA-256 of the verified EXIF item with only its UUID replaced.
        exif = pair.exif_payload('00000000-0000-4000-8000-000000000000')
        self.assertEqual(hashlib.sha256(exif).hexdigest(),
                         '4c95bdface5ebc1965993fe84e1b24e0819ca2f535b6b7fe85f0dd97151f3536')


def cli(*args):
    return subprocess.run([sys.executable, SCRIPTS/'live.py', *args], capture_output=True, text=True)


def preview_and_package(*args):
    preview = cli('animate', *args)
    if preview.returncode:
        raise AssertionError(preview.stderr)
    draft = json.loads(preview.stdout)
    if draft['status'] != 'WAIT_FOR_MOTION_APPROVAL':
        raise AssertionError('Default animate must stop after the motion preview')
    return cli('animate', *args, '--confirmed-motion', draft['motion_sha256'])


class PreflightTests(unittest.TestCase):
    @unittest.skipUnless(shutil.which('ffmpeg') and shutil.which('ffprobe'), 'FFmpeg required')
    def test_ready(self):
        result = cli('preflight')
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertEqual(json.loads(result.stdout)['status'], 'READY')

    def test_missing_tool_names_the_program(self):
        with patch.dict('os.environ', PATH=''):
            result = cli('preflight')
        self.assertNotEqual(result.returncode, 0)
        self.assertRegex(result.stderr, 'ffmpeg|ffprobe')

    def test_requires_exact_encoder_and_filter_names(self):
        encoders = b' V..... libx264\n V..... libx265\n A..... aac\n'
        with patch('shutil.which', return_value='found'), patch('live.run'):
            with patch('live.ff', return_value=encoders.replace(b'libx264', b'libx264rgb libx264')):
                with self.assertRaisesRegex(ValueError, 'libx264'):
                    live.preflight()
            with patch('live.ff', side_effect=[encoders, b' ... fps V->V']):
                with self.assertRaisesRegex(ValueError, 'minterpolate'):
                    live.preflight()

    def test_photo_preflight_does_not_require_wake_interpolation(self):
        with patch('shutil.which', return_value='found'), patch('live.run'), \
             patch('live.make_heic',return_value=b''), patch('live.heic_rgb'), \
             patch('live.ff',side_effect=[b' V..... libx264\n V..... libx265\n A..... aac\n']):
            self.assertEqual(live.preflight('photo')['status'],'READY')

    @unittest.skipUnless(shutil.which('ffmpeg') and shutil.which('ffprobe'), 'FFmpeg required')
    def test_unreadable_heic_blocks_production(self):
        with patch('live.heic_rgb', side_effect=ValueError('no decoder')):
            with self.assertRaisesRegex(ValueError, 'HEIC'):
                live.preflight()


class ContinuityTests(unittest.TestCase):
    def test_review_sheet_keeps_every_pose_including_both_steps_before_landing(self):
        frames = np.zeros((60,480,270,3), dtype=np.uint8)
        for i in range(14):
            frames[17+i] = 10+16*i
        with tempfile.TemporaryDirectory() as td:
            path = Path(td)/'check.jpg'
            check.sheet(frames, path, 17, 30)
            with Image.open(path) as sheet:
                for i in range(14):
                    x = (2*(i%7)+1)*sheet.width//14
                    for row in (i//7, i//7+2):
                        y = (2*row+1)*sheet.height//8
                        self.assertAlmostEqual(sheet.getpixel((x,y))[0], 10+16*i, delta=2)

    def test_late_impact_is_distinct_from_an_earlier_jump(self):
        frames = np.zeros((60, 8, 5, 3), dtype=np.uint8)
        frames[24:] = 10
        frames[28:] = 20
        frames[29:] = 50
        frames[30:] = 100
        result = check.continuity(frames)
        self.assertTrue(result.get('wallpaper_hint'))
        motion = result['continuity']
        self.assertEqual(motion['peak_change_frame'], 30)
        self.assertEqual(motion['steps_after_peak'], 0)
        self.assertEqual(motion['peak_step_share'], .5)
        self.assertEqual(motion['last_two_step_share'], .8)
        self.assertEqual(motion['last_three_step_share'], .9)

        frames[24:] = 100
        earlier = check.continuity(frames)
        self.assertTrue(earlier['review'])
        self.assertIsNone(earlier['wallpaper_hint'])
        self.assertEqual(earlier['continuity']['steps_after_peak'], 6)

    def test_warn_for_a_concentrated_penultimate_step_or_a_sharp_final_peak(self):
        frames = np.zeros((60, 8, 5, 3), dtype=np.uint8)
        frames[29:] = 80
        frames[30:] = 90
        self.assertTrue(check.continuity(frames).get('wallpaper_hint'))
        frames[:] = np.clip(np.arange(60)-17, 0, 13)[:, None, None, None]*5
        self.assertIsNone(check.continuity(frames)['wallpaper_hint'])
        frames[30:] += 10
        self.assertTrue(check.continuity(frames)['wallpaper_hint'])

    def test_static_and_nearly_static_frames_do_not_suggest_a_late_impact(self):
        frames = np.zeros((60, 8, 5, 3), dtype=np.uint8)
        result = check.continuity(frames)
        self.assertIn('wallpaper_hint', result)
        self.assertIsNone(result['wallpaper_hint'])
        self.assertIsNone(result['continuity']['steps_after_peak'])
        self.assertEqual(result['continuity']['last_two_step_share'], 0)
        frames[30:, 0, 0] = 1
        self.assertIsNone(check.continuity(frames)['wallpaper_hint'])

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
    def test_new_work_without_purpose_stops_before_reading_the_source(self):
        with tempfile.TemporaryDirectory() as td:
            root = Path(td)
            result = cli('cover', root/'missing.png', '--out', root/'Cover.png')
            self.assertEqual(result.returncode, 0, result.stderr)
            self.assertEqual(json.loads(result.stdout)['status'], 'WAIT_FOR_PURPOSE')
            self.assertFalse(list(root.iterdir()))

    def test_standalone_cover_needs_a_mode_but_legacy_plan_is_wallpaper(self):
        with tempfile.TemporaryDirectory() as td:
            root = Path(td)
            cover = root/'Approved.png'
            Image.new('RGB', (1620,2880)).save(cover)
            approved = live.digest(cover)
            args = ('animate',cover,'--confirmed',approved,'--poses',root,'--out',root/'Test')
            result = cli(*args)
            self.assertEqual(result.returncode,0,result.stderr)
            self.assertEqual(json.loads(result.stdout)['status'],'WAIT_FOR_PURPOSE')
            (root/'Approved.plan.json').write_text(json.dumps(dict(kind='image',cover_sha256=approved)))
            self.assertIn('14',cli(*args).stderr)
            self.assertFalse(list(root.glob('Test*')))

    def test_cover_preserves_framing_and_stops_for_approval(self):
        with tempfile.TemporaryDirectory() as td:
            root = Path(td)
            source, cover = root/'original.png', root/'Cover.png'
            image = Image.new('RGB', (1620,2880))
            image.putpixel((0,0), (255,255,255))
            image.save(source)
            plan = json.loads(cli('cover', source, '--mode', 'wallpaper', '--out', cover).stdout)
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
class PhotoTests(unittest.TestCase):
    def test_photo_video_uses_display_time_and_explicit_poster(self):
        with tempfile.TemporaryDirectory() as td:
            root = Path(td)
            source = root/'input.mov'
            pair.ff('-f','lavfi','-i','testsrc2=s=96x64:r=24:d=4','-c:v','png',source)
            result = cli('cover',source,'--mode','photo','--poster','0','--out',root/'First.png')
            self.assertEqual(result.returncode,0,result.stderr)
            plan = json.loads(result.stdout)
            self.assertEqual(plan['poster'],0)
            self.assertEqual(len(plan['frames']),90)
            self.assertEqual((plan['frames'][0],plan['frames'][45],plan['frames'][-1]), (0,36,71))
            invalid = cli('cover',source,'--mode','photo','--poster','90','--out',root/'Invalid.png')
            self.assertNotEqual(invalid.returncode,0)
            self.assertFalse(list(root.glob('Invalid*')))

    def test_landscape_preview_package_recheck_and_restore_full_motion(self):
        with tempfile.TemporaryDirectory() as td:
            root = Path(td)
            poses = root/'poses'
            poses.mkdir()
            for i in range(45):
                Image.new('RGB', (160,90), (20+4*i,80,90)).save(poses/f'{i:03}.png')
            cover = root/'Cover.png'
            result = cli('cover', poses/'012.png', '--mode','photo','--out',cover)
            self.assertEqual(result.returncode, 0, result.stderr)
            plan = json.loads(result.stdout)
            self.assertEqual(plan['status'], 'WAIT_FOR_COVER_APPROVAL')
            self.assertEqual(plan['size'], [160,90])
            self.assertEqual(json.loads((root/'Cover.plan.json').read_text())['mode'], 'photo')
            args = (cover, '--confirmed', plan['cover_sha256'], '--poses', poses, '--out', root/'Album')
            self.assertNotEqual(cli('animate', *args, '--mode','wallpaper').returncode, 0)
            self.assertNotEqual(cli('animate', *args, '--poster','37').returncode, 0)
            self.assertFalse(list(root.glob('Album*')))
            draft = cli('animate', *args, '--poster','12')
            self.assertEqual(draft.returncode, 0, draft.stderr)
            review = json.loads(draft.stdout)
            self.assertEqual(review['status'], 'WAIT_FOR_MOTION_APPROVAL')
            self.assertNotIn('wallpaper_hint', review)
            self.assertFalse((root/'Album.zip').exists())
            self.assertFalse((root/'Album-transitions.jpg').exists())
            approved = ('--poster','12','--confirmed-motion',review['motion_sha256'])
            last = poses/'044.png'
            original = last.read_bytes()
            shutil.copyfile(poses/'000.png', last)
            self.assertNotEqual(cli('animate', *args, *approved).returncode, 0)
            self.assertFalse((root/'Album.zip').exists())
            last.write_bytes(original)
            result = cli('animate', *args, *approved)
            self.assertEqual(result.returncode, 0, result.stderr)
            path = root/'Album.zip'
            report = json.loads(cli('check', path).stdout)
            self.assertEqual((report['mode'], report['poster'], report['cover_size']), ('photo',12,[160,90]))
            self.assertNotIn('wallpaper_hint', report)
            self.assertEqual(report['tracks'][-1]['time_s'], .4)
            self.assertTrue(check.inspect(path)['tag17_matches'])
            self.assertNotEqual(cli('check',path,'--mode','wallpaper').returncode, 0)
            feedback = root/'report.md'
            result = cli('report',path,'--photos','yes','--out',feedback)
            self.assertEqual(result.returncode,0,result.stderr)
            body = feedback.read_text(encoding='utf-8')
            self.assertIn('普通实况照片',body)
            self.assertNotIn('锁屏',body)
            mov,_,_ = check.unpack(path, root)
            self.assertEqual((root/'Album-preview.mp4').read_bytes(), Path(review['preview']).read_bytes())
            for video in (mov, review['preview']):
                v = pair.probe(video)['streams'][0]
                self.assertEqual((v['width'],v['height'],v['avg_frame_rate'],float(v['duration'])), (160,90,'30/1',1.5))
                rgb = pair.ff('-i',video,'-map','0:v:0','-vf','crop=2:2','-pix_fmt','rgb24','-f','rawvideo','-')
                np.testing.assert_allclose(list(rgb[::12]), 20+4*np.arange(45), atol=5)
            restored = cli('restore',path,'--out',root/'edit','--preview')
            self.assertEqual(restored.returncode, 0, restored.stderr)
            data = json.loads(restored.stdout)
            self.assertEqual((data['mode'],data['poster']), ('photo',12))
            self.assertEqual(len(list(Path(data['poses']).glob('*.png'))), 45)
            again = cli('animate',data['cover'],'--confirmed',data['cover_sha256'],'--poses',data['poses'],
                        '--out',root/'Next')
            self.assertEqual(again.returncode, 0, again.stderr)
            self.assertEqual(json.loads(again.stdout)['poster'], 12)
            with zipfile.ZipFile(path) as archive:
                archive.extractall(root)
            movie = root/'Album.pvt'/'Album.MOV'
            movie.write_bytes(movie.read_bytes().replace(pair.TIME_KEY, b'x'*len(pair.TIME_KEY)))
            self.assertNotEqual(cli('check',root/'Album.pvt').returncode, 0)

    def test_square_video_keeps_speed_and_midpoint_in_both_directions(self):
        with tempfile.TemporaryDirectory() as td:
            root = Path(td)
            video = root/'input.mov'
            pixels = b''.join(bytes([3*n])*64*64*3 for n in range(60))
            pair.ff('-f','rawvideo','-pix_fmt','rgb24','-s','64x64','-r','30','-i','pipe:0',
                    '-c:v','png',video,data=pixels)
            for reverse in (False,True):
                cover = root/f'Cover{reverse}.png'
                timing = ['--start','0.5','--end','1.5'] + (['--reverse'] if reverse else [])
                result = cli('cover',video,'--mode','photo',*timing,'--out',cover)
                self.assertEqual(result.returncode, 0, result.stderr)
                plan = json.loads(result.stdout)
                self.assertEqual(plan['poster'],15)
                with Image.open(cover) as frame:
                    self.assertEqual(frame.size,(64,64))
                    self.assertEqual(frame.getpixel((0,0))[0], 87 if reverse else 90)
                args = (cover,'--confirmed',plan['cover_sha256'],'--out',root/f'Album{reverse}')
                src = ['--clip',video,*timing] if reverse else ['--source',video]
                result = preview_and_package(*args,*src)
                self.assertEqual(result.returncode,0,result.stderr)
                report = json.loads(result.stdout)
                self.assertEqual(report['tracks'][0]['samples'],30)
                self.assertEqual(report['tracks'][-1]['time_s'],.5)


class ReportTests(unittest.TestCase):
    def test_unreadable_zip_records_failure_without_claiming_a_device_result(self):
        with tempfile.TemporaryDirectory() as td:
            path = Path(td)/'incomplete.zip'
            path.write_bytes(b'broken')
            out = Path(td)/'zip-report.md'
            result = cli('report', path, '--out', out)
            self.assertEqual(result.returncode, 0, result.stderr)
            data = json.loads(out.read_text(encoding='utf-8').split('```json')[1].split('```')[0])
            self.assertEqual(data['error'], 'BadZipFile')
            self.assertIsNone(data['feedback']['wallpaper'])
            self.assertNotIn('continuity', data)

    def test_failed_check_still_creates_a_shareable_report_without_exposing_paths(self):
        with tempfile.TemporaryDirectory() as td:
            path = Path(td)/'private-project.zip'
            out = Path(td)/'failed-report.md'
            with zipfile.ZipFile(path, 'x') as z:
                z.writestr('secret.jpg', b'private image')
            self.assertNotEqual(cli('check', path).returncode, 0)
            result = cli('report', path, '--out', out)
            self.assertEqual(result.returncode, 0, result.stderr)
            body = out.read_text(encoding='utf-8')
            self.assertIn('Expected one small .pvt', body)
            self.assertIn('未反馈', body)
            self.assertIn(hashlib.sha256(path.read_bytes()).hexdigest(), body)
            for private in (td, path.name, 'secret.jpg', 'private image'):
                self.assertNotIn(private, body)
            self.assertNotEqual(cli('report', path, '--photos', 'no', '--out', out).returncode, 0)
            self.assertEqual(out.read_text(encoding='utf-8'), body)


@unittest.skipUnless(shutil.which('ffmpeg') and shutil.which('ffprobe'), 'FFmpeg required')
class RestoreTests(unittest.TestCase):
    def test_restore_uses_heic_and_exact_motion_window_without_repackaging(self):
        source = SCRIPTS.parent/'assets'/'NabooV2-Afterglow.zip'
        original = source.read_bytes()
        with tempfile.TemporaryDirectory() as td:
            root = Path(td)
            out = root/'Recovered'
            result = cli('restore', source, '--out', out, '--preview')
            self.assertEqual(result.returncode, 0, result.stderr)
            data = json.loads(result.stdout)
            mov, still, _ = check.unpack(source, root)
            with Image.open(data['cover']) as cover:
                self.assertTrue(cover.tobytes()==check.heic_rgb(still, root).tobytes())
            self.assertEqual(data['cover_sha256'], hashlib.sha256((out/'Cover.png').read_bytes()).hexdigest())
            paths = sorted(Path(data['poses']).glob('*.png'))
            self.assertEqual(len(paths), 14)
            rgb = pair.ff('-i', mov, '-map', '0:v:0', '-vf', r'select=between(n\,17\,30)',
                          '-fps_mode', 'passthrough', '-pix_fmt', 'rgb24', '-f', 'rawvideo', '-')
            size = 1080*1920*3
            for i, path in enumerate(paths):
                with Image.open(path) as frame:
                    self.assertTrue(frame.tobytes()==rgb[i*size:(i+1)*size], path.name)
            self.assertEqual(pair.probe(data['preview'])['streams'][0]['width'], 540)
            self.assertTrue(Path(data['transitions']).is_file())
            self.assertFalse(list(out.rglob('*.zip')))
            self.assertNotEqual(cli('restore', source, '--out', out).returncode, 0)
            self.assertEqual(source.read_bytes(), original)

    def test_restore_older_matching_timeline_without_relaxing_strict_check(self):
        source = SCRIPTS.parent/'assets'/'Dawn-Ridgeflow-HD.zip'
        with tempfile.TemporaryDirectory() as td:
            out = Path(td)/'Old'
            result = cli('restore', source, '--out', out)
            self.assertEqual(result.returncode, 0, result.stderr)
            self.assertEqual(len(list((out/'frames').glob('*.png'))), 14)
            self.assertFalse(list(out.glob('*.mp4')))
            self.assertNotEqual(cli('check', source).returncode, 0)
            data = json.loads(result.stdout)
            draft = cli('animate', data['cover'], '--confirmed', data['cover_sha256'],
                        '--poses', data['poses'], '--out', Path(td)/'Next')
            self.assertEqual(draft.returncode, 0, draft.stderr)
            self.assertEqual(json.loads(draft.stdout)['status'], 'WAIT_FOR_MOTION_APPROVAL')
            self.assertFalse((Path(td)/'Next.zip').exists())

    def test_restore_requires_matching_pair_and_still_time(self):
        with tempfile.TemporaryDirectory() as td:
            root = Path(td)
            pvt = root/'Mixed.pvt'
            pvt.mkdir()
            mov, still, plist = check.unpack(SCRIPTS.parent/'assets'/'NabooV2-Afterglow.zip', root)
            shutil.copyfile(mov, pvt/'Mixed.MOV')
            shutil.copyfile(plist, pvt/'metadata.plist')
            uid = check.still_id(still).encode()
            (pvt/'Mixed.HEIC').write_bytes(still.read_bytes().replace(uid,b'0'*len(uid)))
            result = cli('restore', pvt, '--out', root/'New')
            self.assertIn('identifiers differ', result.stderr)
            self.assertFalse((root/'New').exists())
            shutil.copyfile(still, pvt/'Mixed.HEIC')
            (pvt/'Mixed.MOV').write_bytes(mov.read_bytes().replace(pair.TIME_KEY, b'x'*len(pair.TIME_KEY)))
            result = cli('restore', pvt, '--out', root/'New')
            self.assertIn('timeline', result.stderr)
            self.assertFalse((root/'New').exists())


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
        plan = json.loads(cli('cover', poses/'013.png', '--mode', 'wallpaper', '--out', cover).stdout)
        cls.approved = plan['cover_sha256']
        result = preview_and_package(cover, '--confirmed', plan['cover_sha256'],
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

    def test_wake_preview_interpolates_then_holds_cover_before_packaging(self):
        with tempfile.TemporaryDirectory() as td:
            root = Path(td)
            poses = root/'poses'
            shutil.copytree(self.root/'frames', poses)
            # An acceptable near match must still land on the approved PNG.
            Image.new('RGB', (90,160), (164,80,90)).save(poses/'013.png')
            args = ('animate', self.root/'Cover.png', '--confirmed', self.approved,
                    '--poses', poses, '--out', root/'Try')
            draft = cli(*args)
            self.assertEqual(draft.returncode, 0, draft.stderr)
            result = json.loads(draft.stdout)
            self.assertEqual(result['status'], 'WAIT_FOR_MOTION_APPROVAL')
            self.assertTrue((root/'Try-draft.mp4').is_file())
            self.assertTrue(Path(result['board']).is_file())
            self.assertTrue(Path(result['transitions']).is_file())
            self.assertFalse(list(root.glob('*.zip')))
            self.assertFalse(list(root.glob('*.pvt')))
            self.assertFalse(list(root.glob('*-checks.json')))
            stream, = pair.probe(result['preview'])['streams']
            self.assertEqual((stream['width'], stream['height'], stream['avg_frame_rate']), (540,1170,'30/1'))
            buf = pair.ff('-i',result['preview'],'-vf','crop=2:2','-pix_fmt','rgb24','-f','rawvideo','-')
            red = np.frombuffer(buf, dtype='uint8')[::12]
            self.assertEqual(len(red), 79)
            self.assertAlmostEqual(int(red[0]), 16, delta=4)
            self.assertGreater(len(set(red)), 30)
            self.assertGreater(int(red[26]), 94+10)
            self.assertTrue(np.all(abs(red[52:].astype(int)-172)<=4))
            self.assertEqual((self.root/'Sample-draft.mp4').read_bytes(), (self.root/'Sample-preview.mp4').read_bytes())

            video = Path(result['preview'])
            original = video.read_bytes()
            video.write_bytes(b'wrong video')
            swapped = cli(*args, '--confirmed-motion', result['motion_sha256'])
            self.assertNotEqual(swapped.returncode, 0)
            self.assertFalse((root/'Try.zip').exists())
            video.write_bytes(original)
            Image.new('RGB', (90,160), (0,0,0)).save(poses/'007.png')
            changed = cli(*args, '--confirmed-motion', result['motion_sha256'])
            self.assertNotEqual(changed.returncode, 0)
            self.assertIn('motion', changed.stderr.lower())
            self.assertFalse((root/'Try.zip').exists())

    def test_video_uses_actual_frames_in_the_requested_interval(self):
        # 60 fps followed by 12 fps. The last frame before 1.62 s is 95/60.
        video, cover = self.root/'input.mov', self.root/'Video.png'
        pixels = b''.join(bytes([n])*90*160*3 for n in range(120))
        pair.ff('-f','rawvideo','-pix_fmt','rgb24','-s','90x160','-r','60','-i','pipe:0',
                '-vf',r'select=lt(t\,1)+not(mod(n\,5))','-fps_mode','vfr','-c:v','png',video,data=pixels)
        result = cli('cover', video, '--mode', 'wallpaper', '--end', '1.62', '--out', cover)
        self.assertEqual(result.returncode, 0, result.stderr)
        with Image.open(cover) as image:
            self.assertEqual(image.getpixel((0,0)), (95,95,95))
        args = ('animate', cover, '--confirmed', json.loads(result.stdout)['cover_sha256'], '--draft')
        for flag in ('--source', '--clip'):
            timing = ['--end','1.62'] if flag=='--clip' else []
            result = cli(*args, flag, video, *timing, '--out', self.root/flag[2:])
            self.assertEqual(result.returncode, 0, result.stderr)
        short = self.root/'short.png'
        self.assertIn('14', cli('cover', video, '--mode','wallpaper','--start','1.01','--end','1.9','--out',short).stderr)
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

    def test_reports_separate_device_feedback_from_file_checks(self):
        for answer in ('yes', 'no'):
            out = self.root/f'{answer}-report.md'
            result = cli('report', self.path, '--out', out, '--device', 'iPhone 15', '--ios', '18.5',
                         '--photos', 'yes', '--wallpaper', answer, '--note', 'Same device')
            self.assertEqual(result.returncode, 0, result.stderr)
            body = out.read_text(encoding='utf-8')
            self.assertIn('iPhone 15', body)
            self.assertIn('18.5', body)
            self.assertIn('Same device', body)
            data = json.loads(body.split('```json')[1].split('```')[0])
            self.assertEqual(data['feedback'], dict(photos='yes',wallpaper=answer,wake=None))
            self.assertEqual(data['continuity'], self.report['continuity'])
            self.assertIn('文件校验通过', body)
            self.assertIn('未触发', body)
            self.assertNotIn(self.report['id'], body)
            self.assertIn(self.report['zip_sha256'], body)
            self.assertEqual(self.report['zip_sha256'], hashlib.sha256(self.path.read_bytes()).hexdigest())

    def test_late_impact_still_exports_and_can_be_reported(self):
        with tempfile.TemporaryDirectory() as td:
            poses = Path(td)
            for i in range(14):
                color = (172,80,90) if i==13 else (20,80,90)
                Image.new('RGB', (90,160), color).save(poses/f'{i:03}.png')
            result = preview_and_package(self.root/'Cover.png', '--confirmed', self.approved,
                                         '--poses', poses, '--out', poses/'Late')
            self.assertEqual(result.returncode, 0, result.stderr)
            hint = json.loads(result.stdout).get('wallpaper_hint')
            self.assertTrue(hint)
            again = cli('check', poses/'Late.zip')
            self.assertEqual(again.returncode, 0, again.stderr)
            self.assertEqual(json.loads(again.stdout)['wallpaper_hint'], hint)
            out = poses/'Late-report.md'
            report = cli('report', poses/'Late.zip', '--out', out, '--photos', 'yes', '--wallpaper', 'no')
            self.assertEqual(report.returncode, 0, report.stderr)
            self.assertIn(hint, out.read_text(encoding='utf-8'))

    def test_intentional_pause_and_flash_still_export_and_recheck(self):
        with tempfile.TemporaryDirectory() as td:
            poses = Path(td)
            for i in range(14):
                color = (255,255,255) if i==9 else (172,80,90)
                Image.new('RGB', (90,160), color).save(poses/f'{i:03}.png')
            result = preview_and_package(self.root/'Cover.png', '--confirmed', self.approved,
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
