# 时间记录器 (Time Recorder)

一个轻量级的 Windows 桌面时间记录器。定时弹出窗口询问“你在做什么？”，支持记录日志和突发的想法，并可随时回顾某天的全部记录。

## 功能特性
- **定时提醒**：默认 30 分钟弹窗一次，支持自定义时段。
- **双模式记录**：支持记录“日志”和“想法/问题”。
- **回顾功能**：按日期查看、筛选当天的所有记录，并支持导出 TXT。
- **数据安全**：所有记录以 JSONL 格式保存在本地 `data` 文件夹中，完全离线，保护隐私。
- **界面置顶**：弹窗自动置顶并获取焦点，防止错过记录。

## 如何使用
1. 下载 Releases 中的 `时间记录器.exe`。
2. 将 exe 放在一个独立的文件夹中，双击运行。
3. 首次运行会在 exe 同级目录生成 `data` 文件夹和 `config.json`。
4. 可以通过修改 `config.json` 来调整提醒间隔、生效时间等。

## 从源码运行 / 自行打包
如果你需要修改代码或自行打包：
1. 安装依赖：`pip install pyinstaller`
2. 运行源码：`python time_recorder.py`
3. 打包命令：
   `pyinstaller --noconfirm --onefile --windowed --icon "app.ico" --add-data "app.ico;." --name "时间记录器" time_recorder.py`

## 配置文件说明 (`config.json`)
- `interval_minutes`: 提醒间隔（分钟）
- `active_start` / `active_end`: 生效时间段
- `fixed_times`: 指定提醒时刻（如 `["09:30", "14:00"]`）