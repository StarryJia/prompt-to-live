# 操作手册

在工作目录操作，令 `S` 指向本工具的根目录，`L="$S/scripts/live.py"`。使用 Python 3.10+、Pillow、NumPy，准备带 libx265、libx264、AAC 的 FFmpeg 和 ffprobe（已测 7.1）。若 FFmpeg 不能解 HEIC，使用 heif-convert 或 ImageMagick 解码核验。照片运镜另需 C++17 编译器，支持 OpenMP 时会加速。无编译器可走视频或姿态序列路径。保持 scripts 下三个辅助模块和 C++ 源文件相邻，不依赖历史工程或外部模板。新版本使用新文件名，不覆盖用户原件。

## 第一轮只输出静态画面

选择下列其中一个命令。PNG 与同名 .plan.json 一起保留。向用户展示 PNG 后停下。只保存用户需要的封面，内部记录保留于当前工作区。

```bash
python3 "$L" cover photo.jpg --out Coast.png --reserve .08 --focus .5 .5
python3 "$L" cover peak.png --out Summit.png --reserve .25 --focus .5 .12
python3 "$L" cover video.mp4 --start .2 --end 1.8 --out Wave.png
```

- 文字创作先做完整底图。提示词交代主体、材质、光源、远近层次、静止落幅、头顶留白和安全区域。先想象最终拍摄位置，让景物自然延伸到边缘。给计划的运动留出画外内容。
- `--focus X Y` 为填满 9∶16 后多余宽/高被裁去的比例，范围 0–1。0 保留左/上，1 保留右/下。主体已在合适区域时用 .5 .5。切掉关键信息时应重新构图或扩景。
- `--reserve .25` 在底图内为推进额外留约 25% 的宽和高，封面显示中央约 80% 的宽和高。缺余量就减小。要求原构图不变时用 `--reserve 0`。用 9∶16 且尺寸匹配的原图可最大限度保留原画。若 upscaled 为真，说明这是输出尺寸，优先改用更高分辨率的源图。
- 视频默认取最后约 2 秒，以结尾抽帧作为封面。用秒指定 `--start` 和 `--end`（右端不包含）。只在用户要求倒序时指定 `--reverse`，封面则取最早帧。避免片头黑场、剪切点、尾部字幕和多余静止。先把 HDR 适当映射至 SDR 并核验色彩。
- 保存用户看到的确切文件及 `cover_sha256`。脚本验证的是文件身份，不能替代用户同意。不得在第一轮把两个命令串起来。若用户明确确认了附件中已交付的原版 PNG，可在核对该版本后读取它的 SHA-256，无需用户手工计算。不能从未经确认的最新版本取值。

## 得到明确确认后

把已确认版本的指纹记为 `OK`。选择一个命令。调整动效先加 `--draft` 只生成内部检查图，最终运行去掉该参数。用独立文件夹组织不同版本。

```bash
python3 "$L" animate Coast.png --confirmed "$OK" --source photo.jpg --out Coast-v1
python3 "$L" animate Summit.png --confirmed "$OK" --source peak.png --peak .49 .37 --arc 28 --push .25 --cloud .64 --wind .35 --density .75 --out Summit-v1
python3 "$L" animate Wave.png --confirmed "$OK" --source video.mp4 --out Wave-v1
python3 "$L" animate Accepted.png --confirmed "$OK" --arc 4 --push 0 --out Drift-v1
```

### 静态底图与动作

- 指定 `--source` 时要有相同的原文件和相邻计划文件。两者缺失时，若有确认过的原版 PNG，省略 `--source` 直接驱动封面。原图和封面一致但外圈不同，可用 `--plate expanded.png`。它须为 9∶16 的 RGB 图，宽 1620–2284、18 的倍数，中心 1620 × 2880 像素逐字节等于确认版。禁止用拉伸或模糊填充。
- `--push .08` 从较宽取景向封面推进约 8%，不得超过第一步返回的 max_push。负数是从稍近处拉远到封面。只有封面且无其他动效时默认轻微拉远。无相机移动时选 `--push 0` 并指定其他运动。
- `--arc` 为虚拟相机有符号角度。单张照片可采用轻微视差，缺少明确几何时限制在 ±8°。对山体提供 `--peak X Y`，坐标为峰顶相对于确认封面左上角的宽高比例。也可用 `--depth map.png`，提供与含余量的完整 9∶16 底板精确对齐的白近黑远深度。二选一。单图模型只能估计表面，不能揭示真实背面。
- `--cloud .64` 在画面从上往下约 64% 位置添加受深度遮挡的流动薄雾。风向正右负左，`--wind` 调整平流，`--density` 控制密度，`--seed` 默认 5273。额外薄雾在落幅前逐步消散。原画里固有的云不会自动独立运动。要求完全变化时，先在封面阶段规划底景和分层，再对齐末帧。其他场景默认不要加雾。
- 平面图标、建筑和人物尽量小幅。发现扭曲要换用清理过边界的深度图、前后景遮挡和专用几何。检查一个动作中的相邻帧，尤其是中段和收尾，避免突然变速。

### 自定义动效或视频

```bash
python3 "$L" animate Accepted.png --confirmed "$OK" --poses ordered-poses --out Custom-v1
python3 "$L" animate Accepted.png --confirmed "$OK" --clip aligned.mp4 --start 0 --end 1.5 --out Custom-v2
```

- `--poses` 文件夹默认含 14 张按文件名排序的等构图高清 RGB 图，从 000.png 到 013.png，其中最后一张应与封面一致。适合三维场景、特殊物理效果或独立渲染。各帧使用同一镜头轨迹、光照和连续时间，禁止各自随机重绘。建议对时间 t 使用 0.65 × smoothstep(t) + 0.35 × (1 − (1 − t)²)，位置切勿在中间停顿。
- `--clip` 用于确认后新制、已对齐封面的单镜头。保留用户视频的方向，选连续且足够长的片段，避免素材帧数少于所需姿态。末帧偏差明显就重做，不能用突切、强行倒放或大幅交叉淡化补救。
- 保持默认 `--motion 13`。只有明确要验证另一播放窗口时才单独实验，并在 check 时传同一数值。
