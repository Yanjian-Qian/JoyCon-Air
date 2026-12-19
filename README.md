# JoyCon Air

用一只 Joy-Con 2 控制 Windows 或 Mac 的全局鼠标。转动手腕移动光标，用摇杆微调，按肩键点击。应用常驻 macOS 菜单栏或 Windows 系统托盘。

**3.0 预览版** · 支持左右手柄，每次连接一只。初代 Joy-Con 和 Pro 手柄不适用。与任天堂无隶属关系。

## 下载安装

打开本仓库的 **Releases**，下载与系统相符的 ZIP。可用 [SHA256SUMS](SHA256SUMS) 检查下载文件。

- Windows 10 / 11 x64 用户解压后运行 JoyConAir.exe，点击任务栏右下角的手柄图标。应用没有发行商证书。
- macOS 12.3 及以上用户把 JoyCon Air.app 拖到“应用程序”，打开后授予蓝牙和辅助功能权限。支持 Apple 芯片和 Intel。应用仅有本地临时签名，未经 Apple 公证，系统可能阻止打开。

## 第一次连接

1. 打开电脑蓝牙，长按 Joy-Con 2 侧面的 SYNC，直到指示灯滚动。
2. 右手柄长按 HOME，左手柄长按截图键，约 0.8 秒后松开。
3. 按平时握姿静止一秒。按提示向右转腕约 15°，停半秒，再抬起手柄前端约 15° 并停住。
4. 短按同一个键冻结体感，摆回舒服的位置，再短按恢复。长按可暂停全部控制。

| 操作 | 右手柄 | 左手柄 |
| --- | --- | --- |
| 左击 / 右击 | ZR / R | ZL / L |
| 滚动 | 按住摇杆上下推 | 按住摇杆上下推 |
| 播放或暂停 | A | → |
| 上一条 / 下一条 | X / Y | ↑ / ↓ |
| 快退 / 快进 | SL / SR | SL / SR |

键盘快捷键作用于前台窗口，播放器的按键定义可能不同。玩游戏前建议暂停全部控制。详见[操作说明](使用说明.txt)。

## 从源码运行

在 Windows 或 macOS 使用 Python 3.12，建议先创建虚拟环境。

```sh
python -m pip install -r requirements.txt
python remote.py
```

运行 `python tests.py` 检查模拟输入，运行 `python remote.py --check` 测试蓝牙扫描。boot.c 是打包 Mac 应用时使用的启动器。

Windows 版完成了托盘启动和蓝牙扫描测试。左右手柄模拟测试已通过。尚未使用 Joy-Con 2 或 Mac 实机验证。

## 参考

蓝牙报文和传感器实现参考了 [joycon2py](https://github.com/TheFrano/joycon2py)、[joycon2cpp](https://github.com/TheFrano/joycon2cpp) 与 [JoyCon2Mac](https://github.com/Cadegan/JoyCon2Mac)。蓝牙通信使用 Bleak，菜单使用 PyObjC 或 pystray。
