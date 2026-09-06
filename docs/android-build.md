# 从源码构建 Android APK

源码包包含固定版本 MR3A 资源、MaaFramework Python 绑定、应用源码、许可证和 Gradle Wrapper。没有私人游戏截图、日志、签名密钥或本机工具链。构建需要联网下载依赖，安装后的助手运行不依赖构建电脑。

## Windows 前置条件

- JDK 17，设置 `JAVA_HOME`。
- Python 3.10，或通过脚本 `-Python` 指定可执行文件。Chaquopy 构建 Python 主次版本必须匹配应用 Python 3.10。[官方配置说明](https://chaquo.com/chaquopy/doc/current/android.html)
- 从 [Android 官方工具](https://developer.android.com/studio) 安装 SDK Command-line Tools 或 Android Studio，用 SDK Manager 安装 `platforms;android-35` 和 `build-tools;35.0.0` 并接受 SDK 许可证；设置 `ANDROID_HOME`。

在源码根目录执行：

```powershell
./scripts/build_android.ps1 -Python 'C:/Python310/python.exe' -JavaHome 'C:/Java/jdk-17' -AndroidSdk 'C:/Android/sdk'
```

路径仅为示例，应替换为自己的安装位置。脚本校验 Python 版本和 SDK 目录，校验 vendor 文件哈希，准备离线资源，下载缺失的固定原生包并校验 SHA-256，保留已有下载包和签名密钥，再运行 Java 单元测试、两种 ABI 构建与 lint。任何已有下载包哈希不符都会失败，不会替换它。

输出：

- `app/build/outputs/apk/arm64/debug/app-arm64-debug.apk`
- `app/build/outputs/apk/x86_64/debug/app-x86_64-debug.apk`
- `app/build/reports/lint-results-x86_64Debug.html`

首次构建会在 `.local/signing/debug.keystore` 创建 Android 调试密钥。应自己妥善保留，后续升级沿用该密钥；新机器生成的不同密钥无法覆盖原签名已安装的 APK。源码不携带交付者的私钥，因此源码重建不承诺 APK 字节或签名与交付 APK 相同。本版未制作发行签名或上传应用商店。

## 固定输入与离线准备

| 输入 | 固定版本 |
|---|---|
| Android Gradle Plugin / Gradle | 8.9.2 / 8.11.1（Wrapper 内有分发 SHA-256） |
| Chaquopy / Python | 17.0.0 / 3.10 |
| MaaFramework | 5.12.2 |
| MR3A | `e0c17b978aa350da823721f7cbdc8b0b65620d46` |
| numpy / opencv-python / strenum | 1.26.2 / 4.5.1.48 / 0.4.15 |

原生官方来源与全包 SHA-256 在 `scripts/prepare_android_native.py`，资源和 Python 绑定逐文件校验在 `vendor/*/provenance.json`，许可证在 `vendor/`。准备脚本只取自定义控制器所需的七个原生库，不携带 ADB 控制器。

若网络无法下载，可从脚本所列官方 URL 下载两份 `MAA-android-*-v5.12.2.zip` 到 `.local/downloads/`；不要解压替换脚本期望的原始 ZIP。构建还需要 Gradle、Google Maven、Maven Central 和 Chaquopy 的缓存；只准备原生 ZIP 并不等于整套工具链已离线可用。

单独准备资源可运行 `python scripts/prepare_vendor.py` 和 `python scripts/prepare_android_native.py --download`。每次更改资源后都重新准备，生成的资源 SHA-256 绑定手机的提取缓存；Gradle 会拒绝资源内容与标识不一致的构建。生成的 `assets/mr3a`、Python `maa` 和 `jniLibs` 不纳入源码提交。

Python 行为测试：安装 `pytest`、`numpy`、`opencv-python` 后运行 `python -m pytest tests -q`。使用桌面 Maa 原生库的集成测试还需设置 `MAA_NATIVE_DIR`，未设置会跳过对应项目；Android 原生包不能当作 Windows 库使用。设备实测始终独立于单元测试，详见 [本版验证记录](validation/2026-09-06-expansion.md)。

## 第三方来源

MaaFramework 原生库和 Python 绑定固定于 [v5.12.2 源码](https://github.com/MaaXYZ/MaaFramework/tree/v5.12.2)，使用其 [LGPL-3.0 许可证](https://github.com/MaaXYZ/MaaFramework/blob/v5.12.2/LICENSE.md)；原生 ZIP 取自同版本官方 Release，未修改这些库。资源包内保留上游 MaaFramework、OCR 与相关第三方许可，MR3A 固定提交和 MIT 许可保存在 `vendor/mr3a`。下载地址、完整归档及选取库的 SHA-256 同时写入 APK 的 `native-provenance.json`，便于追溯。
