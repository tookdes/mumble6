# Mumble6 — Mumble for jailbroken iOS 6

基于官方 **Mumble for iOS 1.2.1** 的 iOS 6 越狱构建，面向 **iPhone 5 / ARMv7**，保留原版界面、Opus 和回声消除代码，并修复现代服务器的 TLS 连接与自签名证书确认流程。

An iOS 6 jailbreak build of Mumble 1.2.1 for ARMv7 devices, with TLS negotiation and certificate-trust fixes. Tested on an iPhone 5 running iOS 6.1.4.

[下载 Release](https://github.com/tookdes/mumble6/releases/latest) · [详细构建与排障记录](Packaging/ios6/README.md) · [上游项目](https://github.com/mumble-voip/mumble-iphoneos)

## 当前版本与兼容性

| 项目 | 内容 |
| --- | --- |
| Debian 包版本 | `1.2.1-3` |
| 应用版本 / 源码基线 | 官方 `v1.2.1`，提交 `2db6b93a790398d00ec726d6163082b7f95c5aa5` |
| 架构 / 最低系统 | ARMv7 / iOS 6.0 |
| 已验证真机 | `iPhone5,2`，iOS `6.1.4`，系统构建 `10B350` |
| 安装目录 | `/Applications/Mumble.app`，传统越狱系统路径 |
| Bundle ID | `info.mumble.Mumble` |
| 包标识 | `info.mumble.mumble-ios6` |

其他设备和系统版本尚未实测。`1.2.1-3` 的 `-3` 是本项目的打包修订号，应用内版本仍为 `1.2.1`。

## 安装

1. 从 [Releases](https://github.com/tookdes/mumble6/releases) 下载 `.deb` 和 `SHA256SUMS.txt`。
2. 校验文件，然后通过 SSH 复制到已越狱且安装了 OpenSSH 的设备。
3. 安装后从主屏幕打开 Mumble。

```sh
shasum -a 256 -c SHA256SUMS.txt

# 将下面的地址替换为手机的 Wi-Fi IP；此处只是文档示例地址。
IPHONE_HOST=192.0.2.10
scp -O -oHostKeyAlgorithms=+ssh-rsa -oPubkeyAcceptedAlgorithms=+ssh-rsa \
  info.mumble.mumble-ios6_1.2.1-3_iphoneos-arm.deb "root@$IPHONE_HOST:/tmp/"
ssh -oHostKeyAlgorithms=+ssh-rsa -oPubkeyAcceptedAlgorithms=+ssh-rsa "root@$IPHONE_HOST" \
  'dpkg -i /tmp/info.mumble.mumble-ios6_1.2.1-3_iphoneos-arm.deb'
```

`scp -O` 使用旧 SCP 协议，兼容老设备的 SSH。首次连接时核对设备主机密钥。安装脚本会执行 `su mobile -c /usr/bin/uicache` 刷新主屏幕图标；如需卸载，运行 `dpkg -r info.mumble.mumble-ios6`。

## TLS 与自签名证书

原版 1.2.1 把 TLS 固定为 1.0。实测目标服务器拒绝 TLS 1.0，因此旧版在取得证书前就断开，无法显示信任按钮。本项目改为协商系统支持的协议，并已在 iOS 6.1.4 真机验证 TLS 1.2 握手。

首次连接自签名服务器时，选择 **Show Certificates** 查看证书；确认后选择 **Trust Certificate** 保存该主机和端口对应的证书指纹。后续连接会重新读取证书，在发送账号凭据前核对指纹；证书变化时需要重新确认。**Ignore** 只对当前连接尝试接受该证书。

另一个实测问题来自设备上的 **TLSFix 1.1**：在注入该插件时，握手会在取得服务器证书前以 `-9806` 失败。本项目使用小型启动器，让 Mumble 自身的进程跳过注入插件，再启动 `MumbleCore`。这一方式同时意味着注入式键盘、界面等插件不会作用于 Mumble；具体实现见[构建记录](Packaging/ios6/README.md#tlsfix-与启动器)。

<img src="docs/images/ios6-trust-certificate.png" width="320" alt="iPhone 5 上的自签名证书信任对话框">

## 从源码构建

需要 macOS、完整 Xcode 开发工具、Python 3.9 或更新版本、`ldid`、Theos，以及 **`iPhoneOS10.3.sdk`**。SDK 放在 `$THEOS/sdks/iPhoneOS10.3.sdk`，本仓库不附带 Apple SDK。

```sh
# 使用完整历史克隆；构建脚本需要读取历史 v1.2.1 提交。
git clone https://github.com/tookdes/mumble6.git
cd mumble6

# 改为自己的 Theos 路径；默认值为 ~/theos。
export THEOS="$HOME/theos"
python3 Packaging/ios6/build.py
python3 Packaging/ios6/verify.py
```

产物为 `packages/info.mumble.mumble-ios6_1.2.1-3_iphoneos-arm.deb`。原始构建环境使用 `THEOS=/Volumes/Optane/theos`、Apple Clang 17 和 Theos 的 10.3 SDK。

构建脚本直接调用 Clang/链接器和 Theos `dm.pl`；当前 Xcode 的常规 iOS 构建流程无法直接产出这个 ARMv7 / iOS 6 版本。

源码组织需要特别说明：根目录的 `Source/`、Xcode 工程及子模块记录保留上游较新版本作为参考。**Release 实际使用的源码是脚本恢复的历史 1.2.1 源码，加上本仓库的兼容补丁**。因此不要通过根目录 Xcode 工程构建本 Release。

| 文件 | 用途 |
| --- | --- |
| [`build.py`](Packaging/ios6/build.py) | 恢复固定版本源码，编译、签名并打包 |
| [`sources.lock.json`](Packaging/ios6/sources.lock.json) | MumbleKit、编解码器、OpenSSL 等依赖的版本、下载地址和 SHA-256 |
| [`legacy-ios6.patch`](Packaging/ios6/legacy-ios6.patch) | 应用及 MumbleKit 的全部历史源码修改 |
| [`launcher.c`](Packaging/ios6/launcher.c) | 为当前应用跳过注入插件，并保留 SpringBoard 监控的 PID |
| [`verify.py`](Packaging/ios6/verify.py) | 检查 `.deb`、架构、最低系统、依赖、权限和启动图 |
| [`tls_smoke.m`](Packaging/ios6/tls_smoke.m) | 使用实际 MumbleKit 线程测试证书确认与重连，不发送登录或语音 |

依赖自动下载并校验，不需要递归初始化根目录的现代子模块。生成源码、缓存和日志在 `build/ios6/`，安装包在 `packages/`，均不提交到 Git。

## 已验证与待验证

2026-11-30 在 iPhone 5 / iOS 6.1.4 上完成：

- 安装、SpringBoard 启动、数据库创建，以及 640×1136 全屏界面。
- ARMv7、最低 iOS 6.0、两份可执行文件的权限和动态依赖检查。
- 真实服务器的 TLS 1.2 握手、证书确认回调和同一证书的重连握手。
- 应用界面实际显示 **Trust Certificate**，并复现、绕过 TLSFix 的干扰。

双向语音、蓝牙、后台音频及客户端证书生成/导入尚未完成系统性的真机验证。Opus 和回声消除代码已保留，启动及 TLS 测试通过不代表这些功能均已验证。

## 来源与许可证

Mumble6 是独立维护的越狱兼容构建，源自 [mumble-voip/mumble-iphoneos](https://github.com/mumble-voip/mumble-iphoneos) 和 [MumbleKit](https://github.com/mumble-voip/mumblekit)，并非官方 App Store 发行版。

保留上游的 [LICENSE](LICENSE)、[AUTHORS](AUTHORS)、[CONTRIBUTORS](CONTRIBUTORS) 及依赖许可证。应用内 Legal 页面列出了第三方组件声明；构建恢复的各依赖目录包含其原始许可证。
