# Prompt to Live Photo · iPhone 实况锁屏壁纸

用一张照片、一段短视频或一句描述，制作唤醒 iPhone 时会动的锁屏壁纸。**先看封面，满意后再生成实况照片。**

画面和动效由 Agent 根据你的意图和可用工具创作，技能统一处理封面确认、运动时间轴、实况封装和校验。静态图需要 Agent 另行制作动效，脚本直接接收帧序列或视频。

想反复使用，可以让 Agent 安装。想先试一张，可以直接在网页对话里做。**助手在云端制作时，你的设备无需安装 Python 或 FFmpeg。**

已经装好？跳到[制作第一张壁纸](#制作第一张壁纸)。

## 方式一 · 让 Agent 帮你安装

把下面这段话发给支持安装技能的 Agent。如果网页版也支持安装，同样可以这样做。

```text
请帮我安装「iPhone 实况锁屏壁纸」（iphone-live-wallpaper）。
https://github.com/StarryJia/prompt-to-live-photo

请先检查仓库里的代码，再为我安装完整技能。已经装过请核对是否为支持 V2 封装的版本。
请检查当前环境能否制作并导出实况照片，并告诉我以后开新对话能否直接使用。
```

如果 Agent 读不到仓库，可以[下载完整技能 ZIP](https://github.com/StarryJia/prompt-to-live-photo/archive/refs/heads/main.zip)，上传后告诉它「请改用这个压缩包安装」。私有仓库需要有访问权限才能下载。

## 方式二 · 在网页对话里直接用

只想试做一张，或网页没有安装入口？打开支持上传文件、运行代码和下载结果的对话，附上一张照片，发送下面这段话。

```text
请在这次对话里使用这个仓库的「iPhone 实况锁屏壁纸」，不用安装。
https://github.com/StarryJia/prompt-to-live-photo

请先检查技能和脚本。用我上传的照片做一张实况壁纸，镜头缓缓拉近，顶部给时钟留白。
先只给我看高清静态封面，等我确认后再制作实况，并提供能导入 iPhone 的壁纸 ZIP。
```

- 如果网页读不到仓库，把[完整技能 ZIP](https://github.com/StarryJia/prompt-to-live-photo/archive/refs/heads/main.zip) 也上传到同一对话，告诉它「请改用我上传的技能包，按里面的 SKILL.md 和配套脚本继续」。
- **对封面满意后**，在同一对话回复「就用这张，开始做实况」。临时使用时，换到新对话可能需要重新提供技能包。

**网页只能聊天？** 你可以请它设计构图和运镜。要拿到壁纸 ZIP，请换到能运行脚本、处理视频并返回文件的对话。

<details>
<summary>网页要求手动上传安装时怎么办？</summary>

在网页的技能管理页面选择上传完整技能 ZIP。例如，支持技能的 ChatGPT 工作区可以从侧边栏进入 **插件 → 技能 → 添加 → 从电脑上传**，按提示完成扫描和安装。在「已安装」里找到「iPhone 实况锁屏壁纸」后，就能在这个工作区里重复使用。入口和权限见 [ChatGPT 官方说明](https://help.openai.com/zh-hans-cn/articles/20001066-skills-in-chatgpt)。

如果平台提示找不到 `SKILL.md` 或文件夹名称不匹配，可以让助手帮你重新打包。把下载的 ZIP 附上，再发送下面这段话。

```text
请把这个 ZIP 里直接包含 SKILL.md 的文件夹改名为 iphone-live-wallpaper。
保留其中的全部脚本、资源和子目录，把整个文件夹重新压缩成可供我下载的 ZIP。
```

</details>

## 制作第一张壁纸

装好后可以新开对话。临时使用时，在上传素材的对话里继续。

**有照片时**，上传图片并描述你想要的动作。

> 用「iPhone 实况锁屏壁纸」把这张雪山照片做成实况图。镜头绕着山峰缓缓拉近，薄雾掠过山腰，天空保持晴朗。顶部给时钟留白。

**有短视频时**，附上视频，说明要用哪一段、停在哪一帧。

> 用「iPhone 实况锁屏壁纸」处理这段海浪视频。取浪花涌上沙滩的那一段，停在白色泡沫刚好围住礁石的瞬间。

**没有素材时**，在支持生成图片的对话里直接描述画面。

> 用「iPhone 实况锁屏壁纸」做一张清晨的湖景。远山倒映在水里，一艘小船停在画面下方。唤醒时镜头轻轻推向小船。

### 看完封面再决定

助手会先发一张高清静态封面，等你回复。确认的封面就是动画结束时的画面。

| 你想做什么 | 可以直接这样回复 |
| --- | --- |
| 调整封面 | “山峰再低一点，顶部多留些天空。先给我看新封面。” |
| 确认并生成 | “就用这张，开始做实况。” |
| 看完动效后微调 | “封面不变，镜头少推近一点，云移动得再快一些。” |

## 在 iPhone 上设为锁屏

请下载**对话中生成的壁纸 ZIP**。GitHub 上的 ZIP 是技能包。对话里的 MP4 和 PNG 分别用于预览动效和封面。

1. 把壁纸 ZIP 存到 iPhone 的「文件」App，轻点一次解压。
2. 打开解压得到的完整 `.pvt`，点文件名旁的下拉菜单或分享按钮，选择「存储到照片」。不要单独保存里面的 HEIC 图片。
3. 在「照片」中找到刚保存的实况照片，长按确认画面会动。
4. 在 iOS 17 或更高版本中打开 **设置 → 墙纸 → 添加新墙纸 → 照片 → 实况照片**，选中它，打开播放按钮并轻点「添加」。熄屏后再唤醒，看看实际效果。

**文件一直在加载？** 先关闭预览，重新打开解压后的完整 .pvt，再尝试存储。

**相册能动，锁屏却不能播放？** 先用本机拍摄的实况照片试一下。如果只有新壁纸的播放按钮是灰色的，回到原对话，附上机型、iOS 版本和提示截图，请助手检查原始壁纸包。预览视频用于展示动作，锁屏的实际播放范围和速度由 iOS 决定。

[Apple 锁屏设置指南](https://support.apple.com/zh-cn/120734) · [更多导入与排障方法](references/checks.md)

<details>
<summary>查看输出规格与技术来源</summary>

| 项目 | 默认配置 |
| --- | --- |
| 封面 | 1620 × 2880 PNG 确认稿，独立编码为 HEIC |
| 动态 | 1080 × 1920 MOV，HEVC hvc1，60 fps，1 秒 |
| 节奏 | 从 0 计数，动作集中在封面前的 13 帧（17–29），第 30 帧抵达封面并保持 |
| 导入包 | V2 无压缩 ZIP 内含一个 .pvt，包含 HEIC、MOV 和 metadata.plist |
| 检查 | 核对 EXIF 字段类型、ZIP 权限、配对、时间轨、静音和停帧一致性，生成预览与检查图 |
| 运动连续性 | 提示亮度突变、局部闪动、停顿和定格前急变，供 Agent 回看。提示不会阻止导出，也无法保证锁屏可用 |

13 帧是本项目的经验设置。请在目标 iPhone 上验证唤醒效果。封面的实际细节取决于原始素材的清晰度。

完整流程见 [SKILL.md](SKILL.md)。定时元数据参考值来自 Glitter Live 和 LivePaper，来源和 MIT 许可声明见 [scripts/records.py](scripts/records.py)。请确保你有权使用所选素材。

</details>

## 在本地运行（可选）

仅供想在自己电脑上直接运行脚本的用户。由助手代为制作时可以跳过本节。

<details>
<summary>展开查看环境要求和命令行示例</summary>

需要 Python 3.10+、FFmpeg 和 ffprobe。推荐 FFmpeg 7.1，须带 libx264、libx265 和 AAC 编码器。若 FFmpeg 不能解码 HEIC，请准备 heif-convert。成品检查也支持 ImageMagick。

解压仓库 ZIP，在含有 `SKILL.md` 的目录打开 Bash，准备运行环境。

```bash
python3 -m venv .venv
source .venv/bin/activate
python3 -m pip install -r requirements.txt
mkdir -p inputs output
```

将至少有 14 帧有效画面的 SDR 短片放到 `inputs/video.mp4`。默认从末尾约两秒选择画面，以最后一帧制作静态封面。

```bash
python3 scripts/live.py cover inputs/video.mp4 --out output/Cover.png
```

打开 `output/Cover.png` 检查取景。保留原视频、封面和同名的 `.plan.json` 文件。确认后复制上一步输出的 `cover_sha256` 值，在下面的提示中粘贴，用于核对封面版本。

```bash
read -r -p "粘贴已确认封面的 cover_sha256 " OK
python3 scripts/live.py animate output/Cover.png --confirmed "$OK" \
  --source inputs/video.mp4 --out output/Live-v1
python3 scripts/live.py check output/Live-v1.zip
```

如果从静态图开始，先用 `cover` 生成确认稿。确认后由 Agent 自行制作 14 张有序画面或对齐封面的短片，分别通过 `--poses` 或 `--clip` 封装。详见[操作手册](references/run.md)。

</details>
