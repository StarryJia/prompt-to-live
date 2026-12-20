# 普通 Live 图

用于相册欣赏或分享。按原构图和正常播放速度设计全段动作，封面前后都可以动。无需按锁屏留白、窄屏裁切、限制 13 步或模拟唤醒。成品沿用静音 AAC，视频原声不保留。

## 准备封面

在作品目录中将 `L` 指向内置 `scripts/live.py` 的绝对路径。需要 Python 3.10+、Pillow、NumPy、FFmpeg（libx264、libx265、AAC）和 ffprobe。若 FFmpeg 不能解码 HEIC，可使用 heif-convert。运行 `python3 "$L" preflight --mode photo`，核对原件。以下命令二选一。

```bash
python3 "$L" cover source.png --mode photo --out Cover.png
python3 "$L" cover input.mp4 --mode photo --start 0.2 --end 2.2 --out Cover.png
```

- 支持横图、竖图和方图。奇数边缩小 1 像素以便编码，保留完整画面。视频长边最多 1920 像素，按比例取偶数。
- 视频默认从开头取最多 3 秒。使用 `--start` 和 `--end` 选取其他片段，单位为秒，包含起点、不含终点。按显示时间转为 30 fps，时长取整到最近一帧。仅在用户要求时加 `--reverse`。先将 HDR 转为 SDR 并核对色彩。
- 封面默认取输出序列的中间帧，视频可加 `--poster N` 指定所选片段播放顺序中的第 N 帧，从 0 开始。上例共 60 帧，默认第 30 帧。保留 PNG 和同名计划文件。按主流程确认封面后，取对应的 `cover_sha256` 作为 `OK`。

## 制作并确认动效

根据用户要求选择时长和节奏，保留创作脚本和素材。以下命令三选一，输出放在素材目录之外。

```bash
python3 "$L" animate Cover.png --confirmed "$OK" --source input.mp4 --out Album-v1
python3 "$L" animate Cover.png --confirmed "$OK" --poses frames --out Album-v1
python3 "$L" animate Cover.png --confirmed "$OK" --clip aligned.mp4 --start 0 --end 2 --poster 20 --out Album-v1
```

- `--source` 沿用视频封面计划中的原件、片段、方向和封面位置。`--clip` 用独立短片，选段规则同上。
- `--poses` 使用按文件名排序的完整帧序列，每张占 1/30 秒。按封面比例制作，例如 2 秒用 `000.png` 到 `059.png`。将确认的封面放在对应帧，检查两侧衔接。`--poses` 和 `--clip` 可用 `--poster N` 调整位置，否则沿用计划中的位置，没有记录时取中间帧。若只有已确认 PNG 而缺少计划，显式加 `--mode photo`。
- 收到 `WAIT_FOR_MOTION_APPROVAL` 后自检 `-draft.jpg` 和原速 `-draft.mp4`。检查全幅构图、动作、变形和封面衔接，无法播放时逐帧检查并说明。默认只发原速 MP4，询问“按这版动效生成实况吗？”并结束本轮。只有用户明确允许直接制作或委托自检时才可省略动效确认，仍需确认封面、预览并自检。改动动作须重新预览，改封面回到封面确认。

## 封装与交付

取已确认或受托自检的 `motion_sha256` 作为 `MOTION_OK`。重复原预览命令，仅加 `--confirmed-motion "$MOTION_OK"`。保留同一输出前缀、输入、参数和预览，禁止用预览代替原片。以帧序列为例。

```bash
python3 "$L" animate Cover.png --confirmed "$OK" --poses frames --out Album-v1 --confirmed-motion "$MOTION_OK"
python3 "$L" check Album-v1.zip --mode photo
```

核对 `-checks.json` 的配对、封面位置、时长、封面误差和 `-check.jpg` 的画面。校验通过后交付含完整 `.pvt` 的 ZIP 和原速 `-preview.mp4`。请用户将 ZIP 存到“文件”并解压，打开完整的 `.pvt`，选择“存储到照片”，在“照片”里检查实况标记并长按播放。未实测时只说明文件校验结果，不承诺锁屏可用。

继续编辑时，`python3 "$L" restore Album-v1.zip --out Recovered --preview` 可恢复封面、原封面位置、全段帧序列和原速预览。保留原件，另存修改版。收到真机反馈后，按[校验和排障](checks.md)用 `report` 记录相册结果，未经授权不上传。
