# MonitorInputSwitch（飞利浦显示器输入源切换工具）

一个基于 aardio 的轻量级 Windows 绿色小工具，用于通过软件直接切换飞利浦 **272M8** 与 **271V8** 显示器的输入源，无需按显示器 OSD 实体按键，也不依赖臃肿的 Philips SmartControl 或 ControlMyMonitor。

## 功能

- 同时管理两台显示器，界面按型号分组（271V8 在上、272M8 在下），各自独立选择输入源：
  - **PHL 271V8**：HDMI / VGA（该型号仅有 VGA + HDMI 两个视频接口），并附电源控制区
  - **PHL 272M8**：DisplayPort / HDMI / VGA
- 识别依据是 **EDID 产品代码**（`PHLC213` = 271V8，`PHLC215` = 272M8），与 Windows 的 `\\.\DISPLAY1/2` 编号无关；拔掉任意一台后另一台仍可正常控制，不会因编号重排而切错显示器
- 271V8 电源控制（HDMI 直连实测可用，VCP 0xD6）：**待机（0x04）**、**彻底关闭（0x05）**、**打开/唤醒（0x01）**，三种操作均可由软件恢复，无需按物理电源键
- 通过 **EDID 产品代码**精确识别显示器（`PHLC215` = 272M8，`PHLC213` = 271V8），不依赖 Windows 显示名称（本机两台都显示为 `Generic PnP Monitor`，按名称匹配会切错显示器）。
- 启动时自动重试枚举，点击按钮前若句柄为空会自动重新扫描；窗口顶部显示目标显示器对应的 `\\.\DISPLAYn` 设备名，便于确认对象。
- 仅调用 Windows 自带 `dxva2.dll`，无第三方运行库、无安装、无后台常驻，发布后为单文件 exe。

## 工作原理

使用 Windows Monitor Configuration API（`dxva2.dll`）发送 DDC/CI 命令，写入 VESA MCCS 的 **VCP 0x60（Input Select）**：

| 输入源 | VCP 0x60 取值 |
| --- | --- |
| VGA | `0x01` |
| DisplayPort | `0x0F` |
| HDMI 1 | `0x11` |

电源控制使用 **VCP 0xD6（Power Mode）**，271V8 Capabilities 声明 `D6(01 04 05)`，实测行为：

| 命令 | 写入值 | 读回状态 | 恢复方式 |
| --- | --- | --- | --- |
| 打开/唤醒 | `0x01` | `0x0001`（DPM On） | — |
| 待机 | `0x04` | `0x0002`（DPMS Standby，DDC 保持在线） | 写 `0x01` 立即恢复 |
| 彻底关闭 | `0x05` | `0x0004`（DPMS Off，保持关闭） | 写 `0x01` 可唤醒，DDC 约需数秒恢复，期间可能返回 `0xC026258D`，工具会自动补发 |

这些均为 VESA MCCS 标准电源管理命令与 Windows 标准电源消息，不涉及电压或固件改写，不会损坏显示器。

**实测说明（重要）**：在「ThinkPad 笔记本 → ThinkPad USB-C Dock Gen 2 (40AS) → DP / DP 转 HDMI 线 → 飞利浦显示器」这条链路上，读取当前输入源 `GetVCPFeatureAndVCPFeatureReply` 会失败并返回 `0xC0262589`，而写入切换 `SetVCPFeature` 可以正常生效。因此界面将“当前输入：读不到（不影响切换）”作为中性提示，切换成功后由本地记录最后一次发送的值；这不是错误，也不影响按钮使用。

## 实测环境

- 笔记本：ThinkPad X13 Gen 5（HDMI 2.1 + 2×Thunderbolt 4）
- 扩展坞：ThinkPad USB-C Dock Gen 2（40AS），笔记本通过 Type-C 连接扩展坞
- 接线：
  - 272M8 ← 扩展坞 DP 口直连（EDID `PHLC215`，`\\.\DISPLAY1`）
  - 271V8 ← 扩展坞 DP 口 + DP 转 HDMI 线接 HDMI 口（EDID `PHLC213`，`\\.\DISPLAY2`）
- 271V8 / 272M8 的 OSD 菜单中没有 DDC/CI 开关（默认常开，不可关闭）

## 使用与构建

1. 安装 [aardio](https://www.aardio.com/)，用 IDE 打开 `default.aproj`。
2. 按 **F5** 直接运行调试，或点击 **发布** 生成单文件 `dist\PhilipsInputSwitch.exe`（工程已配置 `icon="\app.ico"`）。
3. 发布后的 exe 可单独复制到任意位置运行，绿色免安装。

界面操作：点某台显示器下面的按钮即向该显示器发送切换命令；若显示器刚唤醒或尚未枚举完整，可点「刷新」重新检测。

## 目录说明

```
main.aardio            主程序（界面 + DDC/CI 枚举与切换）
default.aproj          aardio 工程配置（含图标设置）
app.ico                程序图标（蓝色显示器 + 双向箭头）
tools/check_ddc.bat    DDC/CI 只读诊断（双击运行）
tools/ddc_probe.py     枚举显示器并读取 VCP 能力/当前值的诊断脚本
tools/ddc_caps.py      只读导出 Capabilities 与全量 VCP 列表（--all）
tools/271V8_caps.txt   271V8 直连 HDMI 的实测能力清单
tools/test_power.py    271V8 电源控制测试（严格按 EDID PHLC213 定位）
.gitignore             排除构建产物、exe、备份、预览图与缓存
```

`.gitignore` 已排除 `.build/`、`dist/`、`*.exe`、`*.bak`、`app_preview.png` 等开发/发布过程中产生的非源码文件，日常开发只需提交源码与图标资源。

## 注意事项

- **切换到未接线的输入源会导致该显示器黑屏**，且此时 Windows 可能短暂枚举不到它。需要用显示器实体按键切回有信号的输入源，再点「刷新」；工具无法读取当前输入，因此不能自动切回。
- 若点按钮显示 `0xC0262589` 等错误码，说明该链路的 DDC 写入被阻断（常见于某些 DP→HDMI 转接线或扩展坞 MST 转发），可先运行 `tools\check_ddc.bat` 查看枚举到的显示器与错误码。
- 若换显示器或换线后 EDID 产品代码变化，修改 `main.aardio` 顶部 `targets` 中的 `edid` 字段即可。
