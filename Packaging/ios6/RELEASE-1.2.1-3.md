Mumble6 首个 iOS 6 越狱版本，基于官方 Mumble for iOS 1.2.1，面向 ARMv7 / iPhone 5，最低系统 iOS 6.0。

### 主要改动

- 保留原版 iOS 6 界面、iPhone 5 启动图、Opus 与回声消除代码。
- 将固定 TLS 1.0 改为协议协商，支持在 iOS 6.1.4 上与接受 TLS 1.2 的服务器握手。
- 恢复自签名服务器的 **Trust Certificate** 确认流程，重连时重新读取并核对证书指纹。
- 修复旧证书名称解析器的异常问题，补充 TLS 错误与空证书保护。
- 使用 Mumble 专用启动器避开实测 TLSFix 1.1 干扰。该启动器会让 Mumble 跳过注入插件，包括注入式键盘和界面插件。
- 提供固定依赖、SHA-256 校验、源码补丁、构建脚本及安装包验证工具。

### 下载与安装

下载 `.deb` 和 `SHA256SUMS.txt`，运行 `shasum -a 256 -c SHA256SUMS.txt` 校验。
通过 SSH 复制到已越狱的设备后安装：

```sh
dpkg -i info.mumble.mumble-ios6_1.2.1-3_iphoneos-arm.deb
```

安装位置：`/Applications/Mumble.app`。安装脚本会以 mobile 用户刷新图标缓存。

首次连接自签名服务器时，请查看证书并选择 **Trust Certificate**。

### 验证范围

已在 iPhone 5（iPhone5,2）/ iOS 6.1.4 上验证安装、启动、全屏界面、数据库创建、TLS 1.2 握手、证书确认回调及同一证书的重连握手；最终应用已实际显示信任按钮。

双向语音、蓝牙、后台音频及客户端证书生成/导入尚未完成系统性的真机验证。其他设备与系统版本尚未实测。

构建和 TLSFix 排障细节见 [README](https://github.com/tookdes/mumble6#readme) 与 [构建记录](https://github.com/tookdes/mumble6/blob/ios6-v1.2.1-3/Packaging/ios6/README.md)。本版本是独立的越狱兼容构建，不是官方 App Store 发行版。
