# 阶段 4：时钟综合（CTS）/ clock_opt

## 主命令：clock_opt

```tcl
clock_opt                                        # 完整：build + route + final_opto
clock_opt -from build_clock -to route_clock      # 分段
clock_opt -list_only                             # 列出各阶段
```

`clock_opt` 的 3 个阶段（已核实，`fc_doc.py cmd clock_opt`）：

1. `build_clock` — 合成时钟树
2. `route_clock` — 时钟树布线
3. `final_opto` — 时钟后优化（时序/DRV/面积/功耗/可布线性 + 全局布线）

> `final_opto` 阶段会基于传播后的真实时钟延迟做优化，先优化再摆放合法化，
> 然后跑完整 global route 做 global route 驱动的优化。

## 关键 app option

```bash
python3 scripts/fc_doc.py opt "clock_opt.flow"    # 列全部 17 个
```

常见（均已核实）：

| Option | 作用 |
|---|---|
| `clock_opt.flow.enable_ccd` | 并发时钟数据优化（默认 true；会顺带开 `cts.compile.enable_local_skew` 与 `cts.optimize.enable_local_skew`） |
| `clock_opt.flow.enable_power` | 时钟功耗优化 |
| `clock_opt.flow.enable_clock_power_recovery` | 时钟功耗回收 |
| `clock_opt.flow.enable_global_route_opt` | 全局布线优化 |
| `clock_opt.flow.enable_irdrivenopt` | IR 驱动优化 |
| `clock_opt.flow.optimize_ndr` | 优化 non-default rule 时钟走线 |
| `clock_opt.flow.enable_voltage_drop_aware` | IR drop 感知 |

CTS 本身的 option 前缀 `cts.*`（`cts.compile.*`、`cts.optimize.*`、
`cts.common.*`）同样可用脚本列举。

## 前置条件与约束

时钟树综合前，时钟约束必须正确：

```tcl
create_clock ...
set_clock_uncertainty ...
set_clock_latency ...        # 外部时钟延迟（source latency）
set_propagated_clock ...     # 传播时钟
```

CTS 前的常见检查：

```tcl
check_clock_trees            # 时钟网络核查
report_clock_qor             # 时钟 QoR（skew/latency/DRC/面积/功耗）
report_timing -through <clock_pin>
```

`check_clock_trees` 会检查 netlist、时序约束、时钟约束和时钟网络的问题。

## 阶段门禁

| 检查项 | 命令 | 判据 |
|---|---|---|
| 时钟树 QoR | `report_clock_qor` | skew/latency 达标 |
| 时钟功能正确 | `check_clock_trees` | 无 error |
| 时钟 DRC | `report_clock_qor -include {...}` / `check_clock_trees` | 零 DRV |
| 时钟后 setup | `report_qor -include {setup}` | WNS/TNS 收敛 |
| 时钟后 hold | `report_qor -include {hold}` | hold 达标（现在看才有意义） |
| 时钟功耗 | `report_clock_power` | 未超预算 |

## 判读要点（经验，非文档）

- **CTS 之前 hold 数字没有意义**：时钟还是 ideal 时优化器无法正确处理 hold。
  真正评估 hold 要等 clock_opt 之后。
- **skew 与 CCAD**：`clock_opt.flow.enable_ccd` 默认开启 local skew 优化，
  若看到 skew 明显偏大，先查是否已正确启用 CCD 与 local skew。
- **CTS 报 CTS-967 类错误**（generated clock sink 是 master clock 的 pass-through
  pin）表示时钟结构设计有问题，会破坏 skew 平衡——先查时钟结构，
  不要盲目加 buffer。
- **NDR 时钟线**：需要 `set_clock_tree_options`（或 NDR 相关 command）指定
  时钟层的 non-default route 规则；`clock_opt.flow.optimize_ndr` 辅助其优化。

## 常见问题

**clock_opt 后 setup 反弹**
final_opto 会因真实 clock latency 变化重新优化，若 setup 反弹说明
place_opt 阶段对时序的收敛是"假收敛"（ideal clock 下）。回看约束是否正确。

**hold 大面积违例**
先确认是否已 `set_propagated_clock`，并且 `set_clock_uncertainty`
对 hold/setup 分别合理设定。

**时钟树面积/功耗过大**
检查 `clock_opt.flow.enable_clock_power_recovery` 与时钟 gating 覆盖率。

---

命令与 option 均经 `fc_doc.py` 核实。
