# iPhone 实况锁屏壁纸

先确认高清封面，再让镜头在唤醒时落到这张画面。支持照片、短视频和自定义渲染帧。只有文字描述时，由支持图像生成的助手先制作静态底图。

[制作流程](SKILL.md) · [命令与参数](references/run.md) · [导入与排障](references/checks.md)

## 在对话中使用

在支持 Skill 的环境中加载本目录，附上图片或视频，描述你希望看到的动作。

> 用 $iphone-live-wallpaper 把这张雪山照片做成实况锁屏。镜头绕峰拉近，薄雾掠过山腰，天空保持晴朗。顶部给时钟留白，不加渐亮。

1. **确认封面**。助手先展示一张静态 PNG。可以反复改构图、颜色和留白，直到你明确同意继续。
2. **制作实况**。回复“就用这张，开始做实况”。助手按确认版制作运动，检查配对、时间轨、停帧和裁切，交付实况 ZIP 和 MP4 预览。

仅调整运动时可以直接说“封面不变，推进少一点，云慢一半”。更换封面后重新确认。

## 在本地运行

需要 Python 3.10+、FFmpeg 和 ffprobe。推荐 FFmpeg 7.1，须带 libx264、libx265 和 AAC 编码器。静态图片运镜还需要支持 C++17 的编译器。若 FFmpeg 不能解码 HEIC，请准备 heif-convert 或 ImageMagick。

在仓库根目录执行以下命令，把自己的照片放在 `inputs/peak.jpg`。示例适用于 Bash。

```bash
python3 -m venv .venv
source .venv/bin/activate
python3 -m pip install -r requirements.txt
mkdir -p inputs output
python3 scripts/live.py cover inputs/peak.jpg --reserve .25 --out output/Summit.png
```

**在这里停下，打开并检查 `output/Summit.png`。** 保留源图和同名计划文件。确认后，将上一步输出中该版本的 `cover_sha256` 赋给 `OK`，再执行下面的命令。摘要用于核对文件版本。

```bash
read -r -p "粘贴已确认封面的 cover_sha256 " OK
python3 scripts/live.py animate output/Summit.png --confirmed "$OK" \
  --source inputs/peak.jpg --peak .49 .37 --arc 28 --push .25 \
  --cloud .64 --wind .35 --density .75 --out output/Summit-v1
python3 scripts/live.py check output/Summit-v1.zip
```

示例假设峰顶位于画面宽度的 49%、高度的 37%。按实际位置修改 `--peak`。单张照片仅能估计表面几何，若边缘变形，先减小环绕角度。视频输入、独立景深图和自定义帧序列见[操作手册](references/run.md)。

## 输出与验收

| 项目 | 默认配置 |
| --- | --- |
| 封面 | 1620 × 2880 PNG 确认稿，独立编码为 HEIC |
| 动态 | 1080 × 1920 MOV，HEVC hvc1，60 fps，1 秒 |
| 节奏 | 从 0 计数，17–29 帧集中运动，第 30 帧到达封面并保持 |
| 导入包 | ZIP 内含一个 .pvt，包含 HEIC、MOV 和 metadata.plist |
| 预览与检查 | MP4 为放慢的窄屏示意，另有检查图和 JSON |

在 iPhone 的“文件”中轻点 ZIP 解压，打开完整的 .pvt，存入“照片”。确认实况标志后，按 [Apple 锁屏指南](https://support.apple.com/zh-cn/120734) 设置墙纸，开启播放并熄屏唤醒测试。

13 帧是本项目的经验配置。系统决定实际播放区间，文件检查通过后仍需在目标 iPhone 上验证锁屏效果。输出尺寸也不代表原图具有同等细节。

## 来源

定时元数据的参考值出自 Glitter Live 和 LivePaper，来源和 MIT 许可声明保留在 [scripts/records.py](scripts/records.py)。仓库只包含制作工具和说明，使用者自行提供有权使用的素材。
