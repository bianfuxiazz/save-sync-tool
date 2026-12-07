# GTA6 Save Sync

在 PS5 与 PC 之间双向同步存档的本地小工具。配套 PC 端的社区移植版本（如 larp / VIctory 系）使用。

两边存档共用同一套格式：`ASAV` 头 + 加密的数据块。差异只在头部（版本号、槽位号、校验值）和外层容器（两段 blob + manifest）。这个工具做的就是这层转换。

## 能做什么

- **PS5 → PC**：从 PS5 导出解密存档，转成 PC 端能读的格式，写进存档目录
- **PC → PS5**：把 PC 上的进度打包推回 PS5
- 本地网页界面，左右两栏对照显示两端的槽位、进度、时间和大小
- 每次写入前自动备份 PC 端整个存档目录

## 需要什么

**PC 端**
- Python 3.8+（只用标准库，无需 pip 安装）
- 一个社区移植版本（larp / VIctory / ztrx 等），并且至少启动过一次、产生过存档

**PS5 端**
- 已破解，且运行 `garlic-savemgr`（存档管理器，默认 HTTP 端口 8082）
- 同时开着 FTP 服务（默认 2121 端口），用于读取挂载后的存档
- 与 PC 在同一局域网

## 用法

1. 复制配置模板：
   ```
   copy config.example.json config.json
   ```

2. 编辑 `config.json`，填三样东西：
   - `ps5.host`：PS5 的局域网 IP
   - `larp.saves_dir`：PC 端存档目录（指向含 `SARC00xx~<hash>` 子目录的那一层）
   - `title_id`：游戏 ID，默认 `PPSA38500`

3. 双击 `启动同步工具.bat`，或命令行跑 `python app.py`

4. 浏览器打开 http://127.0.0.1:7788

5. 点「刷新」读两端存档 → 点某个槽位选中 → 点中间的按钮同步

## 命令行用法

不用界面也行：

```bash
python -c "import sync; print(sync.snapshot())"           # 看两端存档
python -c "import sync; print(sync.ps5_to_larp('SARC0000'))"  # PS5 拉到 PC
python -c "import sync; print(sync.larp_to_ps5('SARC0000'))"  # PC 推到 PS5
```

## 存档格式备忘

逆向过程中整理的完整规律，写在 `core.py` 顶部的注释里，包括：

- larp 容器目录命名：`<槽位名>~<FNV1a64(槽位名)>`
- `ASAV` 头 368 字节的字段布局
- 296 字节容器头的构造
- 两处校验的算法（Jenkins one-at-a-time，有符号字节，尾部 ×0x8001）
- 关键的版本号：PS5 写 1，PC 端必须改成 2

## 注意

- **先备份再操作。** 工具会自动备份 PC 端存档，但 PS5 端推回之前请自行确认存档有备份。
- **只处理自己的存档。** 工具不含任何游戏文件，不提供下载，不绕过任何授权。
- **PS5 → PC 已验证；PC → PS5 的推回路径理论可行但未充分实测**，第一次尝试请用不重要的槽位。
- 游戏更新可能改变存档格式，届时需要重新适配。

## 许可证

GPL-3.0-or-later

容器格式的分析参考了 ScarlettPort（GPL-3.0）的公开实现，因此本项目沿用同一许可。
