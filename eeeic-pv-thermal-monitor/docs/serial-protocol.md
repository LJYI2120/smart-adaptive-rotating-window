# 串口通信协议

## 连接参数

- 串口：任意可用COM端口
- 波特率：115200
- 数据位：8
- 校验：无
- 停止位：1
- 编码：UTF-8
- 帧格式：每行一个JSON对象，以换行符结束

## 最小数据帧

```json
{"irradiance":850,"t_ambient":30,"t_base":62.3,"t_test":52.1,"v_base":30.8,"i_base":5.2,"v_test":30.9,"i_test":5.4}
```

若采集端已经计算功率，也可直接发送：

```json
{"irradiance":850,"t_ambient":30,"t_base":62.3,"t_test":52.1,"p_base":160.2,"p_test":166.9}
```

## 完整数据帧

```json
{
  "timestamp": "2026-12-10T10:20:30",
  "elapsed_s": 125,
  "experiment": "三系统复合",
  "irradiance_w_m2": 850,
  "ambient_temp_c": 30,
  "base_temp_c": 62.3,
  "test_temp_c": 52.1,
  "pcm_temp_c": 42.0,
  "gel_temp_c": 50.6,
  "relative_humidity_pct": 35,
  "wind_speed_m_s": 1.2,
  "base_voltage_v": 30.8,
  "base_current_a": 5.2,
  "test_voltage_v": 30.9,
  "test_current_a": 5.4,
  "water_remaining_g": 400,
  "note": "outdoor-demo"
}
```

## 字段别名

软件兼容以下短字段名：

| 标准字段 | 兼容字段 |
|---|---|
| `irradiance_w_m2` | `irradiance`, `g` |
| `ambient_temp_c` | `t_ambient`, `t_amb` |
| `base_temp_c` | `t_base` |
| `test_temp_c` | `t_test` |
| `pcm_temp_c` | `t_pcm` |
| `gel_temp_c` | `t_gel` |
| `relative_humidity_pct` | `rh`, `humidity` |
| `wind_speed_m_s` | `wind`, `wind_speed` |
| `base_voltage_v` | `v_base` |
| `base_current_a` | `i_base` |
| `test_voltage_v` | `v_test` |
| `test_current_a` | `i_test` |
| `base_power_w` | `p_base` |
| `test_power_w` | `p_test` |
| `water_remaining_g` | `water_g` |

未发送功率时，软件自动按`电压 × 电流`计算。
