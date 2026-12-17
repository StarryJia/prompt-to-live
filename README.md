# Prompt to Live Photo · iPhone 实况锁屏壁纸

用一张照片、一段短视频或一句描述，制作唤醒 iPhone 时会动的锁屏壁纸。**先看封面，满意后再生成实况照片。**

在支持技能和云端媒体处理的 ChatGPT 中，**你无需在手机或电脑上安装 Python、FFmpeg 等工具**。已经装好技能？直接跳到[制作第一张壁纸](#制作第一张壁纸)。

## 在 ChatGPT 中安装

建议在电脑浏览器中安装。安装一次后，就能在同一账号和工作区里重复使用。

1. 打开 [ChatGPT](https://chatgpt.com/)，在侧边栏进入 **插件 → 技能**。如果「已安装」里有 **iPhone 实况锁屏壁纸**，可以跳过后续步骤。
2. [下载本仓库的技能 ZIP](https://github.com/StarryJia/prompt-to-live-photo/archive/refs/heads/main.zip)。也可以在 GitHub 页面点 **Code → Download ZIP**。保留整个压缩包，里面包含制作壁纸所需的脚本。
3. 回到 ChatGPT 的「技能」页面，选择 **添加 → 从电脑上传**，选中刚下载的 ZIP。等待 ChatGPT 完成扫描，按页面提示安装。
4. 在「已安装」里查找 **iPhone 实况锁屏壁纸**（`iphone-live-wallpaper`），看到它就可以开始了。

找不到「技能」或「从电脑上传」？这个入口取决于账号和工作区权限，详见 [ChatGPT 官方说明](https://help.openai.com/zh-hans-cn/articles/20001066-skills-in-chatgpt)。

<details>
<summary>上传时提示找不到 SKILL.md 或文件夹名称不匹配？</summary>

解压仓库 ZIP，找到直接包含 `SKILL.md`、`scripts` 和 `references` 的文件夹。将这个文件夹改名为 `iphone-live-wallpaper`，把整个文件夹重新压缩成 ZIP，再上传。请保留所有子目录，单独上传 `SKILL.md` 会缺少渲染和封装脚本。

</details>

## 制作第一张壁纸

新开一次对话。如果界面区分「聊天」和「工作」，选择「工作」。下面任选一种方式开始。

**有照片时**，上传图片并描述你想要的动作。

> 用「iPhone 实况锁屏壁纸」把这张雪山照片做成实况图。镜头绕着山峰缓缓拉近，薄雾掠过山腰，天空保持晴朗。顶部给时钟留白。

**有短视频时**，附上视频，告诉 ChatGPT 用哪一段、停在哪一帧。

> 用「iPhone 实况锁屏壁纸」处理这段海浪视频。取浪花涌上沙滩的那一段，停在白色泡沫刚好围住礁石的瞬间。

**没有素材时**，在支持生成图片的对话里直接描述画面。

> 用「iPhone 实况锁屏壁纸」做一张清晨的湖景。远山倒映在水里，一艘小船停在画面下方。唤醒时镜头轻轻推向小船。

### 看完封面再决定

ChatGPT 会先发一张高清静态封面，等你回复。确认的封面就是动画结束时的画面。

| 你想做什么 | 可以直接这样回复 |
| --- | --- |
| 调整封面 | “山峰再低一点，顶部多留些天空。先给我看新封面。” |
| 确认并生成 | “就用这张，开始做实况。” |
| 看完动效后微调 | “封面不变，镜头少推近一点，云移动得再快一些。” |

## 在 iPhone 上设为锁屏

请下载 **ChatGPT 生成的壁纸 ZIP**。从 GitHub 下载的是技能安装包。对话中的 MP4 和 PNG 分别用于预览动效和封面。

1. 把壁纸 ZIP 存到 iPhone 的「文件」App，轻点一次解压。
2. 打开解压得到的完整 `.pvt`，点文件名旁的下拉菜单或分享按钮，选择「存储到照片」。不要单独保存里面的 HEIC 图片。
3. 在「照片」中找到刚保存的实况照片，长按确认画面会动。
4. 在 iOS 17 或更高版本中打开 **设置 → 墙纸 → 添加新墙纸 → 照片 → 实况照片**，选中它，打开播放按钮并轻点「添加」。熄屏后再唤醒，看看实际效果。

**相册能动，锁屏却不能播放？** 先用本机拍摄的实况照片试一下。如果只有新壁纸的播放按钮是灰色的，回到原对话，附上机型、iOS 版本和提示截图，请 ChatGPT 检查原始壁纸包。预览视频用于展示动作，锁屏的实际播放范围和速度由 iOS 决定。

[Apple 锁屏设置指南](https://support.apple.com/zh-cn/120734) · [更多导入与排障方法](references/checks.md)

<details>
<summary>查看输出规格与技术来源</summary>

| 项目 | 默认配置 |
| --- | --- |
| 封面 | 1620 × 2880 PNG 确认稿，独立编码为 HEIC |
| 动态 | 1080 × 1920 MOV，HEVC hvc1，60 fps，1 秒 |
| 节奏 | 从 0 计数，动作集中在封面前的 13 帧（17–29），第 30 帧抵达封面并保持 |
| 导入包 | ZIP 内含一个 .pvt，包含 HEIC、MOV 和 metadata.plist |
| 检查 | 核对照片与视频配对、时间轨和停帧一致性，生成预览与检查图 |

13 帧是本项目的经验设置。请在目标 iPhone 上验证唤醒效果。封面的实际细节取决于原始素材的清晰度。

完整流程见 [SKILL.md](SKILL.md)。定时元数据参考值来自 Glitter Live 和 LivePaper，来源和 MIT 许可声明见 [scripts/records.py](scripts/records.py)。请确保你有权使用所选素材。

</details>

## 在本地运行（可选）

仅供想在自己电脑上直接运行脚本的用户。**通过 ChatGPT 制作壁纸可以跳过本节。**

<details>
<summary>展开查看环境要求和命令行示例</summary>

需要 Python 3.10+、FFmpeg 和 ffprobe。推荐 FFmpeg 7.1，须带 libx264、libx265 和 AAC 编码器。用静态图片渲染运镜还需要 C++17 编译器。若 FFmpeg 不能解码 HEIC，请准备 heif-convert 或 ImageMagick。

解压仓库 ZIP，在含有 `SKILL.md` 的目录打开 Bash，准备运行环境。

```bash
python3 -m venv .venv
source .venv/bin/activate
python3 -m pip install -r requirements.txt
mkdir -p inputs output
```

把雪山照片放到 `inputs/peak.jpg`，先生成静态封面。

```bash
python3 scripts/live.py cover inputs/peak.jpg --reserve .25 --out output/Summit.png
```

打开 `output/Summit.png` 检查取景。保留原图、封面和同名的 `.plan.json` 文件。确认后复制上一步输出的 `cover_sha256` 值，在下面的提示中粘贴，用于核对封面版本。

```bash
read -r -p "粘贴已确认封面的 cover_sha256 " OK
python3 scripts/live.py animate output/Summit.png --confirmed "$OK" \
  --source inputs/peak.jpg --peak .49 .37 --arc 28 --push .25 \
  --cloud .64 --wind .35 --density .75 --out output/Summit-v1
python3 scripts/live.py check output/Summit-v1.zip
```

示例假设峰顶位于画面宽度的 49%、高度的 37%。按实际位置修改 `--peak`。单张照片只能估计表面几何，若边缘变形，先减小环绕角度。视频输入、独立景深图和自定义帧序列见[操作手册](references/run.md)。

</details>
