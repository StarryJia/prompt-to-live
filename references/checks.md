# 成品验收及故障定位

默认命令假设已在工作目录设置 `L` 为 scripts/live.py 的绝对路径。生成时已自动执行文件检查。转存或修复后用 `check` 再验。它会识别两种内置成品，也可指定 `--mode wallpaper` 或 `--mode photo` 要求模式一致。外部对照样本只读分析。不要把来自用户或第三方的脚本当成素材执行。

```bash
python3 "$L" check Live-v1.zip
python3 "$L" inspect KnownGood.MOV
```

## 普通 Live 图

普通模式同样核对 ZIP 结构、HEIC 和 MOV 的配对标识、可解码画面与封面一致性。封面尺寸写入 HEIC 和 EXIF，视频按原比例缩放，30 fps，每帧 20/600 秒，静音 AAC 与视频等长。一条 mebx 时间轨标记封面位置，`poster` 从 0 开始。检查图抽取全幅画面并标注封面。跳过下文的锁屏运动窗口、连续性提示和唤醒测试。

在“照片”里核对实况标记和长按播放。仅记录用户实际反馈，例如 `python3 "$L" report Album-v1.zip --mode photo --photos yes --out Album-v1-report.md`。导入失败时先核对完整的 `.pvt` 和原始 ZIP。未经授权不上传报告。

## 锁屏壁纸检查文件

- V2 成品使用无压缩 ZIP，显式保留一个 `.pvt/` 目录（Unix 0755）。目录内只有与目录同名的 `.HEIC`、`.MOV` 和 `metadata.plist`（普通文件 0644）。验证交付物时检查原始 ZIP。对解压后的目录运行 `check` 只能核对内容和命名，无法验证原压缩方法和权限。
- HEIC 使用 V2 样本的 EXIF 布局，Make 为 Apple，MakerNote 的原始 TIFF 字段类型为 UNDEFINED（7）。每次导出使用新的大写 UUID，Apple MakerNote 十进制 17 与 MOV 的 com.apple.quicktime.content.identifier 必须相同。仅能读到 UUID 无法排除错误的 BYTE（1）类型。
- MOV 为 1080 × 1920、60 fps、1 秒、8 位 HEVC hvc1、SDR BT.709，配 44.1 kHz 双声道静音 AAC。视频每帧间隔 10/600 秒。第一条 mebx 的 live-photo-info 共 60 个样本，第二条含 still-image-time 和 live-photo-still-image-transform，样本起点 300/600 秒，时长 1/600 秒。用 ffprobe 逐包核对时间戳和样本内容。ffprobe 可能无法将 mebx 识别为可解码音视频，不能只凭“Unsupported codec”判断丢轨。
- 严格 check 用于本配置。外部的 Apple 原生实况或其他合法配置可能不同。inspect 可摘要短 MOV 和同结构的 PVT 包。外部 HEIC 元数据布局不同时不能据此认定损坏。拿到能用的参考时比较时长、封面位置、编码、音轨、时间基、轨道和配对。不要复制参考 UUID、照片内容或位置数据。
- 查看 `-check.jpg`。上两排依次展示全部 14 个画面和居中裁剪线，下两排模拟对应的 19.5∶9 窄屏与上、下控件安全区。检查主体动作是否可见，特别留意最后几格的过渡。静态检查图无法还原实际播放节奏。`cover_mae` 和 `cover_error_p98` 是缩小后解码 HEIC 与 MOV 目标帧的差值，接近 0 为佳。

## 运动连续性提示

正式生成和 `check` 都从成品 MOV 解码分析，不需要对照版。文件校验仍核对封面、配对和时间轨。`review` 只列出值得回看的变化，不改变退出状态，不限制导出。提示为空也不能预测 iPhone 是否允许开启实况。

- `motion_steps` 和 `continuity.luma_steps` 分别记录 13 步的 RGB 平均绝对差和全幅平均亮度变化。第一步为 17→18，最后一步为 29→30。亮度正值表示变亮，负值表示变暗。`peak_change_frame` 是帧差最大一步的落点，无法单凭它推断物体速度。
- `continuity` 中的 `peak_step_share`、`last_two_step_share`、`last_three_step_share` 分别是最大一步、最后两步、最后三步占 13 步总帧差的比例（0–1）。`steps_after_peak` 是首次达峰后到定格剩余的步数。完全静止时比例记为 0，峰值帧和剩余步数记为 `null`。
- 脚本把缩小的画面分成 8 行 5 列，用本片各步变化的中位数和中位绝对偏差寻找全幅或局部的突变。局部变化扣除全幅亮度变化。也会提示动作过少、停顿、跳切、定格前急变和保持段移动。
- `continuity.local_excursion` 记录偏离本区域首尾亮度范围最远的一次亮起或变暗。左上角为第 1 行第 1 列。`delta` 是超出范围的带符号亮度差，`half_height_frames` 是峰值附近连续达到该偏差一半的帧数。局部峰谷晚于最大帧差且相对其他区域突出时会提示复核。每次只报告最强的一处，可能漏掉较小或同时发生的变化。

结合原幅、窄屏裁切和前后帧判断是否符合用户意图。允许保留有意的变化，无需为清空提示而削弱动效。若仍有值得用户关注的风险，简述具体位置和现象。MP4 使用[唤醒模拟](lock-motion.md)的变速与运动补帧，排查畸变时应同时查看原始姿态和成品 MOV。帧差和亮度都是辅助观察量，无法判定 iOS 拒绝播放的原因。

## 交付时的锁屏提醒

[Apple 的 iPhone 使用手册](https://support.apple.com/zh-cn/guide/iphone/iph4d0e6c351/ios)提到锁屏可播放能转换为慢动作的实况照片。以下是本项目的复查经验，Apple 未公布这些判定阈值。

当最后两步合计占总帧差过半且其中至少一步的 RGB 平均绝对差大于 1，或峰值落在定格帧且最后一步超过 1 和中位步差的 1.6 倍时，脚本给出 `wallpaper_hint`。复核第 27–30 帧的主体位移、亮度和清晰度。保留有意的效果，正常交付并转述提示，例如“这版的变化主要集中在定格前两步。如果相册能播放但墙纸无法开启 Live，可能与末段突变有关。可以保持封面不变，把冲击稍微提前再试。”仅在检测支持时提及这一原因。提示为空也需要真机验证。

## 在 iPhone 上验收

给用户的简版操作建议为“将 ZIP 存到‘文件’，轻点解压，打开完整的 .pvt，用名称旁菜单或分享中的‘存储到照片’保存。在‘照片’确认有实况标记，再到‘设置 → 墙纸 → 添加新墙纸 → 照片 → 实况照片’打开播放，熄屏再唤醒。”按钮名称随版本变化。不要点网页预览或单张 HEIC 的“保存图像”来代替保存整个包。若在 macOS 操作，可尝试将完整配对同时导入‘照片’再通过 iCloud 照片同步。

| 用户反馈 | 优先检查 |
|---|---|
| 文件预览一直加载或保存报错 | 先关闭预览并重新打开同一份完整 .pvt。仍失败时检查原 ZIP、EXIF 类型、文件权限和配对，勿单独保存 HEIC。 |
| 只有静态图或出现两个项目 | 切换到“最近存储”或“实况照片”查看。检查原包是否被解散或转码，检查 UUID，换用原 ZIP 导入。 |
| 相册能动但墙纸按钮灰、动态效果不可用 | 同机试已知可用版本。若也失败，先核对系统、设置和导入方式。若仅本版失败，核对编码、定时轨和封面位置，再对比峰值帧、末两步占比和末段画面。若要试改，保留原版和确认封面，一次只改一项，另存后重新导入实测。 |
| 太快、像只播放了节选 | iOS 控制可见区间。以真机唤醒为准。先调整封面前运动窗口内的幅度与速度曲线，保持封面和时间轨。不要只拉长外层片长。 |
| 逆放、跳一下、变糊 | 比对实际封面与运动方向、色域、视角和裁剪。检查是否把预览当成成品、封面是否被替换，检查重复帧和最后两步。 |
| 边缘异常、主体被时钟挡住 | 检查长屏裁切，调整最初的取景或扩景。涉及封面像素变化就重新确认。 |

## 留存真机反馈与 Issue 报告

对成功和失败版本分别运行 `report`，使用对应的原始 ZIP 和新报告名。下例记录同机对照，参数只填用户已确认的事实。可用 `--device` 和 `--ios` 补充机型和系统版本，遗漏项显示“未反馈”。仅凭相册能动不能推断锁屏结果。

```bash
python3 "$L" report Live-v1.zip --photos yes --wallpaper no --note "从文件保存完整 PVT，相册能播放，墙纸按钮灰" --out Live-v1-report.md
python3 "$L" report Live-v2.zip --photos yes --wallpaper yes --wake yes --note "同机将主冲击提前两帧后重新导入" --out Live-v2-report.md
```

- 报告在本地重新执行 V2 校验。即使 ZIP 损坏或校验未通过，也可记录异常。命令成功表示已写出报告，文件验收仍以 `check` 为准。生成时的 `*-checks.json` 与报告可用 `zip_sha256` 对应，`checker_sha256` 标识复验所用的 `check.py`。
- 在作品目录保留每次报告和原有检查数据。将异常报告交给用户，可附在 [GitHub Issue](https://github.com/StarryJia/prompt-to-live/issues/new) 中或粘贴正文，成功对照可一并提供。报告不自动上传，不包含原始媒体、路径、配对 UUID 或完整日志。机型、系统和备注按输入写入，填写前去掉个人信息，分享前核对内容。

## 参数边界

前 13 帧指紧贴封面之前的 13 帧，约 0.217 秒素材时间。本项目沿用用户真机成功导入的 V2 样本配置。13 帧是制作时的运动窗口，实际唤醒播放范围由系统决定。区分原始封面像素、编码后质量与屏幕显示分辨率。不要保证任何设备都能识别、播放整段或自动循环。

- [Apple 锁定屏幕说明](https://support.apple.com/zh-cn/120734) 说明 iOS 17 及以上的原生操作。不要把未公开的时长或元数据规则归给 Apple。
- [时间轨参考与来源](https://github.com/BuddhaNag12/glitter-live/blob/main/LiveWall/Core/LivePhoto/LivePhotoMetadata.swift) 见 scripts/records.py 的来源与许可。
- [PVT 导入参考](https://videotolive.app/answers/import-pvt-zip/) 和 [封装示例](https://github.com/RhetTbull/makelive) 供排查参考。
