# NovaMC v4.0.1

开源 Minecraft Java 启动器 — 正版/离线登录、蓝奏云自动更新、私服直连、版本下载与隔离。

## 特性

- **双模式登录**：Microsoft 正版设备码登录 + 离线 UUID 登录
- **蓝奏云更新**：免登录自动检查更新，内置蓝奏云匿名解析
- **私服直连**：支持自定义服务器地址 + 端口
- **版本管理**：官方源 / BMCLAPI 双源镜像、SHA1 校验、8 线程下载
- **版本隔离**：默认开启，各版本独立目录
- **自动中文**：启动时自动写入中文语言选项
- **加载器安装**：Forge / Fabric / NeoForge / Quilt
- **MCSR Ranked 支持**：检测后自动优化内存与 GC 参数
- **自定义主题 / 壁纸 / 字体**
- **DPI 自适应**：1080p/1440p 自动缩放，支持手动比例

## 构建

```bat
# Python 3.14 + PySide6
pip install PySide6 Pillow
python -m PyInstaller --noconfirm --upx-dir . NovaMC_4.0.1.spec
```

产物：`dist/NovaMC_4.0.1.exe`（单文件，约 45 MB）

## 版本

v4.0.1 — 2026-12-23

基于 Kimi 共享设计的 MC 像素风 UI —— 左侧竖排导航栏 + 横屏横幅 + 底部大号启动按钮。

## 开源协议

MIT License

Copyright © 2026 mzhzyx  
QQ：2807043960 · 邮箱：zyx7263@qq.com · GitHub：https://github.com/mzhzyx/NovaMC