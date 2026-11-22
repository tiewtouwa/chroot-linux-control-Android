# 手机只读体检

用户要求体检时检查下表；只问发热、耗电等单项时只查相关项。复用现有 root/chroot，不运行完整 `phone.py doctor`，不导出界面，不安装工具。只诊断，不清理、杀进程、禁用应用或修改设置。

## 采集入口

从技能目录执行，Android 命令统一经现有桥接；每条限制 10 秒，失败记为“未取得”，继续其余项，不把缺失当作正常。

```sh
android_read() { timeout 10s sh scripts/android-shell.sh -c 'exec "$@"' health "$@"; }
```

| 项目 | 只读命令 | 保留的信息 |
|---|---|---|
| 电池 | `android_read dumpsys battery` | 电量与 scale、充电状态、供电来源、温度、health、是否停止真实更新 |
| 温控 | `android_read dumpsys thermalservice` | 当前 thermal status、当前传感器名称／类型／温度；忽略历史与回调记录 |
| 存储 | `android_read df -k /data` | 总量、可用量、使用率；不遍历私人目录 |
| 内存 | `android_read cat /proc/meminfo` | MemTotal、MemAvailable、SwapTotal、SwapFree |
| CPU | `android_read dumpsys cpuinfo` | 采样窗口、总占用及占用最高的 5 个进程 |
| 进程内存 | `android_read dumpsys meminfo` | 总 PSS 排名前 5 的进程及内存汇总；不输出完整应用清单 |

服务可能不存在、拒绝访问或返回不同格式。遇到错误或无法识别的字段直接注明；必要时查本机帮助，不猜值。采集结果只在当前任务中使用，默认不写文件，不回显完整 dumpsys。

## 判断规则

- **电池**：`dumpsys battery` 的 temperature 通常以 0.1°C 表示；thermalservice 温度按其传感器单位解释，不能混除以 10。health 是系统状态，不是电池剩余寿命百分比；电量、一次温度或电压读数不能证明损耗。出现 `UPDATES STOPPED` 时注明状态被模拟，不据此判断真实电池，也不自动 reset。
- **发热**：区分电池、CPU、机身传感器；结合系统 thermal status 与充电状态解释，不用一个温度阈值判断全部传感器。thermal status 的 0–6 依次为无、轻度、中度、严重、临界、紧急、关机级；未知值保留原值，不推断。没有数据不代表未发热。
- **存储**：报告 `/data` 可用容量与占比；可用不足 10% 仅作为排查提示，不直接判定故障。共享存储常与 `/data` 共用空间，不能重复累加。定位大文件时只查用户指定目录。
- **内存**：看 MemAvailable，不把 MemFree 少、缓存多或使用 swap 单独判作卡顿；不将应用 PSS 相加当作系统全部内存。
- **后台与耗电**：进程存在、缓存进程、一次 CPU 排名都不等于异常后台或耗电元凶。`cpuinfo` 可能是已有采样窗口；窗口不明时注明，不能称作实时测量。持续异常需另做有时限的采样；不自动扩大到长期监控或完整 batterystats／日志采集。

## 简短报告

先给结论，再列“项目｜读数｜判断”，只突出异常及未取得项，最后给最多 3 条建议。正常结论限定为“本次可读取项目未见明显异常”，不给虚构健康分。

区分已观察事实和待验证原因。例如“存储可用不足 10%”是事实，“可能影响更新或写入”是推断；只有 CPU 排名不能断言某应用导致发热。用户只要求编写技能时，不执行这份体检。
