# Video2Local

Video2Local 是一个 Python 桌面工具，用于将网页视频归档到本地。它使用独立 Chrome 保存登录态，按顺序解析和下载视频，避免高并发触发平台或第三方服务限流。

## 当前能力

- 平台工作台：顶部切换 `抖音`、`Bilibili` 或 `YouTube`；切换时清空结果，拒绝执行不属于当前平台的链接。
- YouTube：支持公开视频单链接、频道视频页和播放列表的串行批量同步；当前采用匿名解析，按可用的最高画质合并音视频。部分视频可能需要登录或受平台限制。
- 抖音：收藏页、作者作品页批量同步；视频可选择原生、CDN 和 Kukutool 解析，默认启用原生和 CDN。图文作品仅使用原生解析，未选原生时跳过。
- Kukutool：可在抖音工作台手动启用，需在专用 Chrome 打开 `https://dy.kukutool.com`。
- Bilibili：收藏夹、`space.bilibili.com/<UP主>/video` 投稿页批量同步；标准视频链接、`b23.tv` 短链和分享文案单链接解析。
- 批量任务：支持前 N 个、同步前预览、首条样本和停止请求；按“解析一个、下载一个”串行执行。失效、删除或无权限的视频会自动跳过，不中断后续任务。
- 下载归档：选择输出目录后自动记住，下次启动时恢复；目录失效时需重新选择。可按 `平台/作者` 分目录或平铺输出，平铺时文件名为 `作者名-标题-视频ID[-清晰度].扩展名`。
- 同名文件：可选择跳过、覆盖或自动追加时间戳；默认跳过已有文件。
- 排查工具：界面可复制诊断信息，用于反馈 Chrome 和解析来源状态。
- 清晰度：抖音视频从所选来源的候选版本中按已知大小选择最大版本；Bilibili 优先下载最佳视频流与音频流并合并为 MP4。

## 使用流程

### 1. 选择平台工作台

- 抖音工作台可选择原生、CDN 和 Kukutool；图文需要勾选原生。
- Bilibili 工作台固定使用原生解析及专用 Chrome 登录 cookies，不会调用 Kukutool。

### 2. 单链接解析

1. 选择对应平台工作台。
2. 粘贴当前平台的分享文案、短链或标准视频链接。
3. 点击“解析分享链接”，在结果表中勾选版本。
4. 点击“下载所选版本”。

`CDN 原始高码率` 使用抖音详情的内部视频 URI 请求 `ratio=default`，取得重定向后的临时视频地址和文件大小；该地址会过期，因此解析后应尽快下载。该来源不需要打开 Kukutool 页面。

Bilibili 如需账号权限范围内的 1440P、4K 等版本，先在专用 Chrome 登录 Bilibili 后再解析；未登录时按匿名权限解析。

Bilibili 批量同步优先选择当前账号可用的最高画质并合并音视频；未连接专用 Chrome 的单链接下载使用匿名访问，不读取日常 Chrome 的登录信息。展示的文件大小可能是平台估算值，最终文件大小以实际下载为准。

### 3. 批量同步

1. 选择平台工作台并点击“启动 Chrome”。
2. 在专用 Chrome 登录对应平台。
3. 打开支持的内容页：
   - 抖音：收藏页或作者作品页。
   - Bilibili：收藏夹或 UP 主投稿页。
4. 可设置“前 N 个视频”，再点击“检查当前页面”。
5. 点击“同步前预览”核对作者、标题、可用版本和默认下载版本。
6. 点击“开始同步”。

解析或下载失败的条目会在所选输出目录根部生成 `preview-skipped-*.txt` 或 `sync-report-*.txt`。同步报告包含最终解析来源、选择清晰度、解析文件大小、CDN 预期大小、实际文件大小、处理阶段和原始错误，便于手动处理。

## 输出规则

默认输出：

```text
downloads/<platform>/<author>/<title>-<video-id>[-<quality>].mp4
```

启用平铺输出后：

```text
<选择的目录>/<author>-<title>-<video-id>[-<quality>].mp4
```

- `#` 替换为中文逗号 `，`，开头多余逗号会去除。
- 非法 Windows 文件名字符会自动清理。
- 同名文件默认跳过；可在“同步设置”改为覆盖或自动追加时间戳。
- 首条样本下载到 `<输出目录>/_smoke_test/`。

## 依赖与启动

```powershell
python -m venv .venv
.venv\Scripts\activate
python -m pip install -e .[dev]
python -m playwright install chromium
.\.venv\Scripts\python.exe -m video2local.main
```

Bilibili 的分离音视频合并需要安装 `ffmpeg`。程序会检查当前进程、当前用户和系统级 PATH，并将找到的 ffmpeg 目录显式传给 `yt-dlp`。

YouTube 使用 yt-dlp 的 EJS 组件；请安装 Node.js 22 或更新版本并加入 PATH（也可安装 Deno 2.3 以上）。更新依赖：` .\.venv\Scripts\python.exe -m pip install -U "yt-dlp[default]" `。打包 EXE 后，更新 yt-dlp 需要重新打包；Node.js 或 Deno 仍需在目标机器提供。

运行测试：

```powershell
python -m pytest -v
```

## Windows EXE

在项目根目录执行：

```powershell
.\build_exe.ps1
```

生成的 `dist\Video2Local.exe` 可在 Windows 10/11 直接双击运行，不显示命令行窗口。首次打包会安装 `PyInstaller`；如未安装，可执行：

```powershell
.\.venv\Scripts\python.exe -m pip install PyInstaller
```

EXE 仍使用系统中的 Chrome、ffmpeg 与网络环境；它会在启动目录创建 `.video2local` 和默认 `downloads` 目录。

## 边界

- 不接管日常 Chrome，也不自动登录、绕过验证码、广告、会员、地区或版权限制。
- Bilibili 当前不支持番剧、合集和多 P 选择。
- 可下载版本以当前账号和平台实际返回的格式为准，不保证等同于理论原画。
