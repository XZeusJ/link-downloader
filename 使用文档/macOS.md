# Intel Mac 版使用与构建

本分支基于 [链接解析下载器 2.9.2](https://github.com/MoyerZhang-Claude/link-downloader/tree/7d517bfe8cdf2f321fc946cbd7d3fec5ff2fb0fe)，适用于 **Intel 处理器和 macOS 15 或更高版本**。已在 macOS 15.7.9 上运行。应用内置 Python、Qt、FFmpeg、ffprobe、Deno 和网盘引擎，使用时无需单独安装这些工具。

**[下载 Intel Mac 版 2.9.2](https://github.com/XZeusJ/link-downloader/releases/download/v2.9.2-macos/LinkDownloader-2.9.2-macos-x86_64.zip)** · [发布说明与文件校验](https://github.com/XZeusJ/link-downloader/releases/tag/v2.9.2-macos)

**M 系列 Mac** 可在 macOS 15、26、27 上通过 Rosetta 尝试运行此 x86_64 版本。首次启动时若系统提示安装 Rosetta，按提示操作即可。尚未在 Apple 芯片上实测。根据 [Apple 的说明](https://support.apple.com/zh-cn/102527)，从 macOS 28 开始，Rosetta 的支持范围仅限于部分旧游戏，届时此应用需要原生 arm64 或通用版本。

## 打开与下载

1. 已经安装时，在访达的「应用程序」里双击「链接解析下载器」。若拿到的是 `LinkDownloader-版本号-macos-x86_64.zip`，先解压，再把整个 `链接解析下载器.app` 拖到「应用程序」。
2. 将有权保存的视频或文件链接粘贴到输入框，按 Return。可以一次粘贴多条链接。
3. 选择清晰度或勾选文件，点击「下载」。默认保存到 `~/Downloads/链接解析下载器`，点击任务旁的文件夹图标可在访达里定位文件。

本地构建使用临时签名（ad hoc），未经过 Apple 公证。跨电脑传输后，系统可能拦截打开。请核对来源和校验值，或使用下面的构建方法在本机生成应用。无需关闭系统安全保护。

## 常用操作

| 操作 | 快捷键 |
| --- | --- |
| 从其他应用解析已复制的链接 | Control + Option + D |
| 解析新链接 | ⌘L |
| 搜索 | ⌘K |
| 打开下载任务 | ⌘J |
| 打开下载文件夹 | ⇧⌘O |
| 设置 | ⌘, |
| 关闭窗口 | ⌘W |
| 退出应用 | ⌘Q |

默认关闭窗口后会继续下载。点击 Dock 或菜单栏图标可恢复窗口。在「设置 → 常规」可以更改全局快捷键、关闭剪贴板提示或关闭后台下载。合盖或主动让电脑进入睡眠可能中断传输。

## 账号和文件

- 网站登录使用单独的 Edge、Chrome 或 Brave 配置。登录完成后回到下载器点击「完成」。B 站和网盘有各自的登录入口。
- 使用 Telegram 前，请在「设置 → 网络与登录 → Telegram 账号」的登录窗口中填写自己的 API ID 和 API Hash。构建脚本不提供共享凭据。
- 设置、下载记录和日志位于 `~/Library/Application Support/VideoDownloader`。在访达按 ⇧⌘G 可以前往该目录。登录信息的加密密钥由当前用户的 macOS 钥匙串保管。请勿分享登录目录和凭据。
- 替换版本前先按 ⌘Q 退出。使用新版本的完整应用替换旧应用，保留上述数据目录。Mac 版只检查本分支的 Intel Mac 发布包，解析内核可在「设置 → 解析内核」中单独更新。

## 从源码构建

需要 Intel Mac、Xcode 命令行工具，以及 uv 或 x86_64 版 Python 3.13。首次构建需要网络和数 GB 临时空间。使用独立的项目目录，避免修改其他项目的虚拟环境。

```sh
git clone https://github.com/XZeusJ/link-downloader.git
cd link-downloader
bash macos/build.sh
open dist
```

[构建脚本](../macos/build.sh)在项目的 `.venv` 安装[锁定的 Python 依赖](../macos/requirements.txt)。[准备脚本](../macos/prepare.py)下载并校验 Intel 版 Go、FFmpeg、ffprobe 和 Deno，编译网盘引擎。PyInstaller 根据[打包配置](../macos/LinkDownloader.spec)生成应用，随后核对签名、系统要求和动态库路径。

`dist` 中包含应用、ZIP 压缩包和同名的 `.sha256` 文件。构建脚本只写入项目目录，安装时将应用拖到「应用程序」。已有旧版时请先退出并确认要替换的文件。

如需检查构建结果，可将构建命令换成 `bash macos/build.sh --test`，或直接运行以下命令。自检在临时目录中生成两秒钟的音视频样本，使用本机回环地址验证 MP4 和 HLS 下载，完成后自动关闭测试窗口。

```sh
"dist/链接解析下载器.app/Contents/MacOS/LinkDownloader" --selftest-macos
```

本分支沿用 [GPL-3.0](../LICENSE)。组件声明可在「设置 → 关于 → 随包许可原文」查看。使用前请阅读[使用条款与免责声明](../README.md#使用条款与免责声明)。
