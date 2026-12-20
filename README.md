<h1 align="center">prompt-to-live</h1>

<p align="center"><strong>iPhone 实况照片（Live Photo）与锁屏壁纸生成器</strong></p>

<p align="center">
  <a href="#在-iphone-上设为锁屏"><img src="https://img.shields.io/badge/iOS-17%2B-000000?logo=apple&amp;logoColor=white" alt="iOS 17+"></a>
  <a href="SKILL.md"><img src="https://img.shields.io/badge/AI-Agent%20Skill-7C3AED" alt="AI Agent Skill"></a>
  <a href="#快速开始"><img src="https://img.shields.io/badge/Supported-Web%20%26%20Mobile-16803C" alt="Supported on Web &amp; Mobile"></a>
  <a href="https://github.com/StarryJia/prompt-to-live"><img src="https://img.shields.io/github/stars/StarryJia/prompt-to-live?style=flat&amp;logo=github&amp;label=Stars&amp;color=FACC15" alt="GitHub Stars"></a>
</p>

<p align="center">
  用一张照片、一段视频或一句描述，制作普通 Live 图或实况锁屏壁纸。<br>
  支持本地 Agent，也可在能运行 Python、FFmpeg 和 ffprobe 并返回文件的 AI 网页版或手机 App 中使用。
</p>

## 锁屏效果展示

<p align="center">
  <a href="https://github.com/StarryJia/prompt-to-live/raw/refs/heads/main/assets/Dawn-Ridgeflow-HD.zip"><img src="assets/Dawn-Ridgeflow-HD.webp" width="29%" alt="点击下载「雪山流云」实况壁纸"></a>
  <a href="https://github.com/StarryJia/prompt-to-live/raw/refs/heads/main/assets/Star-Destroyer-Hyperspace.zip"><img src="assets/Star-Destroyer-Hyperspace.webp" width="31%" alt="点击下载「歼星舰跃迁」实况壁纸"></a>
  <a href="https://github.com/StarryJia/prompt-to-live/raw/refs/heads/main/assets/NabooV2-Afterglow.zip"><img src="assets/NabooV2-Afterglow.webp" width="29%" alt="点击下载「星舰降临」实况壁纸"></a>
</p>

<p align="center">
  <sub>点击预览图下载原速壁纸。锁屏模拟预览中的关键动作已慢放至原速的 1/8。<a href="#在-iphone-上设为锁屏">查看设置步骤</a></sub>
</p>

## 快速开始

已安装技能时，可用 `$prompt-to-live` 调用。首次使用时，复制下面的提示词，附上照片、短视频、文件路径或一句画面描述，发给能运行代码并返回文件的 AI。

```text
请下载以下仓库，阅读 SKILL.md，安装完整的 prompt-to-live 技能并准备好依赖。
https://github.com/StarryJia/prompt-to-live
如果平台不支持安装技能，请在当前对话中直接使用仓库里的技能和脚本。

请根据我提供的素材或描述做一张 Live Photo。用途不明确时，先问我用在锁屏还是相册。
先给我看静态封面，确认后再预览动效。等我确认动效，再封装、校验并发给我 ZIP 和预览视频。
```

每件新作用途不明时，技能会先问“这次的动图主要想用在哪里？”。在同一会话里另做一张也会先问。想直接选定用途，可以像下面这样说。

| 用途 | 示例 | 预览 |
|---|---|---|
| [iPhone 实况锁屏壁纸](references/run.md) | “做一张实况锁屏壁纸，顶部给时钟留白。” | 模拟窄屏裁切、慢放、补帧和定格 |
| [普通 Live 图](references/photo.md) | “做成相册里看的普通实况照片，保留横构图，让海浪动两秒。” | 全幅原速播放，封面前后都可以动 |

封面满意后，回复 **「就用这张，先看动效」**。看过预览后，回复 **「按这版生成实况」**。想跳过第二次确认，可以在确认封面时说 **「就用这张，动效你自检后直接做」**。

**想继续改以前的作品？** 保存好封面 PNG 和实况 ZIP。下次附上原件，告诉 AI 要沿用哪一版、只改哪里。修改同一作品会沿用已知用途。例如「保留这张封面，只让云动得慢一点」或「用原 ZIP 重新模拟唤醒，不用打包」。只剩 ZIP 时，也可以从兼容的成品里[恢复封面和动作帧](references/run.md#恢复已有壁纸)。

两种模式的成品均为静音。锁屏预览能帮助发现重影和变形。实际播放速度、过渡效果及能否开启 Live 仍以 iPhone 为准。[了解模拟原理](references/lock-motion.md)

如果 AI 无法访问仓库，把[完整技能包](https://github.com/StarryJia/prompt-to-live/archive/refs/heads/main.zip)下载后发到同一对话即可。

## 在 iPhone 上保存普通 Live 图

将 ZIP 存到「文件」并解压，打开完整的 `.pvt`，轻点文件名旁的下拉箭头，选择「存储到照片」。在「照片」里查看实况标记，长按播放。

## 在 iPhone 上设为锁屏

1. 将**壁纸 ZIP** 存到「文件」App，轻点解压。
2. 打开解压后的 `.pvt` 文件，轻点顶部文件名旁的下拉箭头，选择「存储到照片」（Save to Photos）。
3. 在 iOS 17 或更高版本中，前往「设置 → 墙纸 → 添加新墙纸 → 照片 → 实况照片」，选中壁纸，开启播放并轻点「添加」。

<p align="center">
  <a href="assets/iphone-setup.png"><img src="assets/iphone-setup.png" width="720" alt="锁屏设置示意图，红框依次标出壁纸 ZIP、存储到照片、播放和添加按钮"></a><br>
  <sub>操作示意图，点击放大。按钮位置可能随 iOS 版本变化。</sub>
</p>

如果相册能播放但锁屏无法开启 Live，请把原始壁纸 ZIP 发给 AI，说明机型、iOS 版本和具体提示，让它生成[诊断报告](references/checks.md#留存真机反馈与-issue-报告)。检查报告内容后，可将它附在 [GitHub Issue](https://github.com/StarryJia/prompt-to-live/issues/new) 中。

[导入与排障](references/checks.md) · [技能说明](SKILL.md) · [技术来源与许可](scripts/records.py)
