# 制作命令

在作品工作目录运行，`S` 指向技能根目录，`L="$S/scripts/live.py"`。需要 Python 3.10+、Pillow、NumPy、FFmpeg 和 ffprobe。使用带 libx265、libx264、AAC 及 `minterpolate` 滤镜的 FFmpeg（推荐 7.1）。FFmpeg 无法解码 HEIC 时可用 heif-convert，成品检查也支持 ImageMagick。每个版本用新文件名。

## 确认前只运行 cover

先准备静态图或选定原视频片段。以下命令二选一。

```bash
python3 "$L" cover source.png --out Cover.png
python3 "$L" cover input.mp4 --start 0.2 --end 1.8 --out Cover.png
```

- 图片按 9∶16 填满画面，不额外放大预留边缘。`--focus X Y` 指定横向、纵向多余部分的裁切位置，0 靠左或靠上，1 靠右或靠下，默认均为 0.5。检查 `upscaled` 和实际画质。
- 视频默认选择末尾约 2 秒。时间以秒计，包含起点，不含终点。按实际显示时间选取 14 个不同帧位，封面取区间内最后一帧。用户指定倒序时才使用 `--reverse`，封面改取最早一帧。先将 HDR 源映射为 SDR 并检查色彩。
- 状态为 `WAIT_FOR_COVER_APPROVAL` 时只展示 `Cover.png`，保留 `Cover.plan.json` 和这次返回的 `cover_sha256`。结束本轮，等待明确回复。不要提前制作动态素材。

## 确认封面后运行 animate，先生成唤醒模拟

把已获确认的版本摘要赋给 `OK`。如果用户重新上传并明确确认了原版 PNG，核对版本后可自行计算该文件的 SHA-256。不要从未确认的新文件取值，也无需让用户计算摘要。

静态图片只提供定格画面。Agent 在工作目录自行制作动效，然后选择下列一种输入。以下命令默认仅生成预览，显式添加 `--draft` 效果相同。将输出放在素材目录之外，保留原始输入供正式封装。

### 独立帧序列

```bash
python3 "$L" animate Cover.png --confirmed "$OK" --poses frames --out Live-v1
```

`frames/` 中放 14 张按文件名排序的 RGB 图像，建议采用 `000.png` 到 `013.png`，9∶16，至少 1080 × 1920。每张依次对应第 17–30 帧。首张同时用于开头保持，最后一张应与确认稿一致。可直接把确认稿复制为最后一张，但必须检查前一步过渡。精确控制时间和非均匀变化时优先逐帧提供。

### 独立短片

```bash
python3 "$L" animate Cover.png --confirmed "$OK" --clip aligned.mp4 --start 0 --end 1.5 --out Live-v1
```

用于确认后制成的短片，或缺少原计划文件时重新选择与封面对齐的片段。时间、方向和取景参数与视频 `cover` 相同。片段应覆盖运动本身，无需预先加首尾保持段。

### 原视频

```bash
python3 "$L" animate Cover.png --confirmed "$OK" --source input.mp4 --out Live-v1
```

仅适用于从该视频生成的封面。脚本校验原视频和封面的摘要，读取相邻计划中选定的帧位和取景。第一步后不要改动原件或计划。旧版计划缺少帧位时改用 `--clip`，保持已确认的 PNG 不变。

## 自检、动效确认与封装

尾帧与确认稿偏差过大会中止制作。检查通过后脚本用确认稿生成最后一个姿态。首次运行返回 `WAIT_FOR_MOTION_APPROVAL` 和 `motion_sha256`，只输出 `Live-v1-draft.mp4`、`Live-v1-draft.jpg`、`Live-v1-transitions.jpg`。按[模拟说明](lock-motion.md)检查三者。此时的 `continuity`、`review` 和 `wallpaper_hint` 来自编码前的姿态，只供预审。

默认交付模拟 MP4 并停下等用户确认动效。只有用户明确要求直接制作时，才由 Agent 自检后继续。将本次通过的 `motion_sha256` 赋给 `MOTION_OK`。重复原命令，保持同一输出前缀和输入参数，去掉 `--draft` 并加上 `--confirmed-motion`。例如：

```bash
python3 "$L" animate Cover.png --confirmed "$OK" --poses frames --out Live-v1 --confirmed-motion "$MOTION_OK"
```

摘要绑定确认的 PNG、按顺序排列的 14 个实际画面和同名前缀的预览 MP4。任一项变化或预览丢失时，先恢复原件或用新版本名重新预览和确认。不得用模拟 MP4 代替 `--clip` 的原素材。

正式运行自动校验，生成 `Live-v1.zip`、`Live-v1-preview.mp4`、`Live-v1-check.jpg` 和 `Live-v1-checks.json`。交付的 MP4 与已审预览相同，正式检查图和运动指标来自解码后的成品 MOV。按[验收说明](checks.md)核查后只交付前两个文件。
