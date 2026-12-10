# 光伏多通道相变—蒸发—辐射被动热管理监测平台

第六届高校电气电子工程创新大赛赛道A硬件作品的配套监测与演示软件。

![监测平台界面](docs/screenshot.png)

## 功能

- 裸组件与复合组件温度、功率和发电增益实时对比；
- 辐照度、PCM温度、水凝胶温度、环境温湿度与剩余水量记录；
- 仿真演示模式，无硬件时可完整展示；
- 串口硬件模式，按JSON行协议接入采集端；
- 高温、负温降和负发电增益报警；
- 自动导出UTF-8 CSV和实验摘要JSON；
- 暂停、继续、实验元数据和记录目录管理；
- 被动样机无需软件即可运行，软件只承担测试、记录与演示功能。

## 运行

```powershell
python -m pip install -r requirements.txt
python main.py
```

无图形界面自检：

```powershell
python main.py --smoke-test
```

## 构建Windows成品

```powershell
powershell -ExecutionPolicy Bypass -File .\build.ps1
```

生成文件：`dist/EEEIC_PV_Thermal_Monitor.exe`。

## 使用步骤

1. 没有硬件时保留“仿真演示”，选择实验组别后点击“开始实验”。
2. 有硬件时将数据来源切换为“串口硬件”，选择COM端口。
3. 点击“开始实验”，数据自动写入`records`目录。
4. 点击“停止并记录”，生成同名前缀的`.csv`和`.summary.json`。
5. 答辩视频建议同时展示温度曲线、功率曲线、报警记录和CSV原始数据。

## 串口协议

详细字段与示例见[`docs/serial-protocol.md`](docs/serial-protocol.md)。

## 数据真实性

仿真模式所有CSV行均写入`data_type=DEMO`，备注为“仿真数据，仅用于界面演示”。硬件模式写入`data_type=HARDWARE`。不得将仿真数据作为实测结果用于竞赛报告。

## 测试

```powershell
python -m unittest discover -s tests -v
```
