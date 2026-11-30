# iOS 6 构建与排障记录

[返回项目说明](../../README.markdown)

## 构建基线与源码布局

Release 基于官方 `v1.2.1`，提交 `2db6b93a790398d00ec726d6163082b7f95c5aa5`，应用版本仍为 `1.2.1`，Debian 包版本为 `1.2.1-3`。

根目录保留上游较新的源码树；`build.py` 从 Git 历史恢复真正用于 iOS 6 的源码，下载固定依赖，然后应用 [`legacy-ios6.patch`](legacy-ios6.patch)。所有运行时代码改动都在该补丁和 [`launcher.c`](launcher.c) 中，构建与验证工具也随仓库提交。

| 路径 | 内容 |
| --- | --- |
| `build/ios6/downloads/` | 校验后的依赖归档缓存 |
| `build/ios6/upstream/` | 已应用兼容补丁的历史源码 |
| `build/ios6/objects/` | 编译缓存、头文件依赖记录和逐文件日志 |
| `build/ios6/stage/` | `.deb` 安装目录暂存树 |
| `packages/` | 最终安装包 |

上述目录均属于生成内容，不推送到 Git。构建脚本根据源码版本、依赖锁和补丁的指纹恢复生成源码；修改补丁后会重新生成 `upstream/`，因此持久修改应整理进补丁，不能只留在生成目录。

## 环境与命令

需要 macOS、完整 Xcode 开发工具、Python 3.9+、`ldid` 和 Theos。SDK 必须为 `$THEOS/sdks/iPhoneOS10.3.sdk`。默认 Theos 路径为 `~/theos`，也可以通过 `THEOS` 指定。

本次已验证的环境使用 `/Volumes/Optane/theos`、Apple Clang 17、Theos 的 10.3 SDK。Apple SDK 不包含在仓库或 Release 中。

```sh
# 在仓库根目录执行；根据本机实际路径设置 THEOS。
export THEOS="$HOME/theos"
python3 Packaging/ios6/build.py
python3 Packaging/ios6/verify.py

# 可选：同时构建不发送登录凭据的 TLS 探测程序。
python3 Packaging/ios6/build.py --tls-smoke
```

完整克隆包含构建所需的历史提交。浅克隆需要先执行 `git fetch --unshallow`。根目录的现代子模块不参与这个构建，无需 `git submodule update --init --recursive`。

脚本直接调用 Clang 和链接器，使用 `armv7-apple-ios6.0` 和 `-miphoneos-version-min=6.0`，从历史 Xcode 工程读取 iOS target 的源文件列表，保留各文件的 ARC/MRC 设置。现代 Xcode 的普通构建流程无法直接构建这一 ARMv7 / iOS 6 目标。

## 固定依赖

下载地址和 SHA-256 记录在 [`sources.lock.json`](sources.lock.json)，解包前逐个校验。

| 组件 | 版本 / 提交 |
| --- | --- |
| MumbleKit | `e0df6e1529b0db4ddf43935f74583c22a42279d1` |
| FMDB | `ba22f34b1132f9b6d48eb534d30d51aae13e35a3` |
| Speex / SpeexDSP | `a6d05eb5ff9d5062852cdf7df574bec728921ef9` |
| Opus | `d060dd7cbd6405c8a31510ca17adb1e051934f49` |
| Objective-C protobuf | `9eb586b2178163c2fdbdfce772a48731e5884905` |
| OpenSSL | `17076b83d70a05fa52d2f435159e7a3e590253d5`，来自历史 `mkrautz/openssl-mirror` |
| CELT | Xiph 官方 0.7.0 发布归档，替代已失效的旧 Git 地址 |

这些组件直接编译进 `MumbleCore`，无需手机额外安装编解码库或 OpenSSL。编解码器和证书处理使用历史依赖；正常应用连接的 TLS 传输仍由系统 CFStream / Secure Transport 处理。

## 编译与界面兼容要点

- 关闭 Clang modules，避免现代 Clang 与旧 SDK 的 module map 冲突。
- 启用 Objective-C/C++ 异常支持，并使用 `libgcc_s.1` 解析旧 ARMv7 运行库符号。
- 10.3 SDK stub 漏导出的 `_objc_msgSend_stret`、`_objc_msgSendSuper2_stret` 允许动态查找；它们是 iOS 6 真机已有的符号，没有添加伪实现。
- 主程序仅导出 Mach-O 执行头，内部静态库符号不对注入库公开。
- 证书单元格、证书生成进度页、Legal 页改为代码创建，绕开当前 ibtool 对历史 XIB 的支持问题。继续使用 iOS 6 的 UIWebView 和 UIKit 样式。
- 移除 `NSMainNibFile`，使用原有程序入口和应用代理创建窗口；修正图标文件名大小写。
- 保留原版 `Default.png`（320×480）、`Default@2x.png`（640×960）、`Default-568h@2x.png`（640×1136）。最后一张是 iPhone 5 全屏显示的关键。
- 移除历史 PLCrashReporter 及向旧服务器上传崩溃报告的代码，使用系统 CrashReporter。
- 修复证书单元格复用时的过期状态颜色重置。

## TLS 与证书确认

原版 MumbleKit 使用 `kCFStreamSocketSecurityLevelTLSv1`，把 TLS 固定为 1.0。本次目标服务器拒绝 TLS 1.0，但接受 TLS 1.2，导致旧版在取得服务器证书前就中断。本项目改为 `kCFStreamSocketSecurityLevelNegotiatedSSL`。

补丁同时处理以下问题：

1. 每次重连清除旧服务器证书缓存、连接错误和信任状态，读取本次握手实际收到的证书。
2. 同时处理读写流的错误，等待证书确认时不再让稍后的一般性错误覆盖证书错误。
3. 对可恢复的证书验证失败显示原有信任对话框，补充空证书和信任评估失败保护。
4. 在发送账号凭据前复核当前证书与已保存或本次明确接受的指纹。服务器更换证书后重新询问。
5. 直接读取 OpenSSL ASN.1 名称条目，替换旧的证书名称字符串扫描器；后者用异常表示扫描结束，在本次工具链下导致测试进程终止。

**Trust Certificate** 保存主机和端口对应的证书指纹；**Ignore** 只在当前连接尝试中接受该证书。Preferences 中的客户端 Certificate 设置用于客户端身份，与服务器证书确认是不同功能。

## TLSFix 与启动器

设备上安装了 TLSFix 1.1。对同一台服务器进行有/无 TLSFix 注入的对照测试后发现：注入时，连接会在取得服务器证书前以 `-9806` 失败；使用系统实现时，TLS 1.2、证书确认回调和重连均正常。隐藏主程序导出符号不能解决这一问题。

[`launcher.c`](launcher.c) 编译成 bundle 中的 `Mumble`：它仅链接系统 C 运行库，设置 `_MSSafeMode=1`、移除当前进程的 `DYLD_INSERT_LIBRARIES`，随后以 `execv` 执行同目录的 `MumbleCore`。PID 保持不变，SpringBoard 继续监控正常应用进程。

该方式只作用于 Mumble，不修改 TLSFix 的全局配置，也不卸载插件。由于它跳过整个进程的注入插件，第三方注入式键盘、界面插件等也不会作用于 Mumble。这是当前 Release 的已知取舍。

## 打包与安装

Theos `dm.pl` 使用 gzip 生成 `control.tar.gz`、`data.tar.gz`，兼容 iOS 6 的旧 dpkg。包架构为 `iphoneos-arm`；两个可执行文件实际都是 ARMv7，最低系统 6.0。

应用安装到 `/Applications/Mumble.app`，Bundle ID 为 `info.mumble.Mumble`。安装脚本使用 mobile 用户刷新图标缓存，避免 root 执行 `uicache` 的缓存权限问题。

从 [Release](https://github.com/tookdes/mumble6/releases/latest) 下载并按[根 README](../../README.markdown#安装) 安装。SSH 使用 `ssh-rsa` 兼容参数，SCP 使用 `-O`；不要把 `.app` 再嵌套到同名目录中。

## 验证结果与边界

2026-11-30，在 `iPhone5,2` / iOS `6.1.4`（`10B350`）完成：

- `dpkg` 状态为 `install ok installed`；SpringBoard 启动的进程持续运行。
- `mumble.sqlite` 正常创建且属主为 mobile；640×1136 界面铺满屏幕。
- 静态检查通过：gzip 包结构、安装路径、metadata、权限、启动图、两个 ARMv7 可执行文件及最低 iOS 6.0。
- 系统实现与真实服务器完成 TLS 1.2 握手；证书校验返回单张自签名证书及可恢复的信任失败。
- 使用实际 MumbleKit 连接线程验证证书确认回调，以及接受同一张证书后的重连握手。
- 最终 `1.2.1-3` 在应用中实际显示 **Trust Certificate**；已安装的 `MumbleCore` 与打包文件 SHA-256 一致。

[最终真机截图](../../docs/images/ios6-trust-certificate.png)。信任由用户在手机上确认，程序没有预先替用户保存服务器证书。

[`tls_smoke.m`](tls_smoke.m) 编译后输出 `build/ios6/mumble-tls-smoke`。复制到设备后运行：

```sh
/tmp/mumble-tls-smoke SERVER_HOST SERVER_PORT
```

它临时接受首次收到的证书，在重连后核对是否为同一张证书，但不保存应用信任记录、不发送登录或语音。此探测的成功不等于完整登录或通话已经验证。

双向语音、蓝牙、客户端证书生成/导入和后台音频尚未完成系统性的真机验证。Opus 和回声消除代码已保留，这些功能仍需独立实测。
