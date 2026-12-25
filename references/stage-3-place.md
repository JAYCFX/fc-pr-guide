# 阶段 3：Placement 与优化

## 主命令：place_opt

```tcl
place_opt                                   # 走完整默认流程
place_opt -from initial_place -to final_opto  # 分段执行
place_opt -list_only                        # 列出各阶段（不执行）
```

`place_opt` 的 5 个阶段（已核实，`fc_doc.py cmd place_opt`）：

1. `initial_place` — 初始摆放
2. `initial_drc` — 初始 DRV 修复
3. `initial_opto` — 初始优化
4. `final_place` — 最终摆放
5. `final_opto` — 最终优化

`-list_only` 不能与 `-from`/`-to` 同用。`-from`/`-to` 的起点不能晚于终点。

## 关键 app option

`place_opt.flow.*` 下共 35 个 option，提供细粒度流程控制。**用脚本列全**：

```bash
python3 scripts/fc_doc.py opt "place_opt.flow"
```

常见的（均已核实存在）：

| Option | 作用 |
|---|---|
| `place_opt.flow.clock_aware_placement` | 时钟感知摆放 |
| `place_opt.flow.do_path_opt` | 路径优化 |
| `place_opt.flow.do_spg` | 结构化/规则化摆放 |
| `place_opt.flow.enable_ccd` | 并发时钟数据优化 |
| `place_opt.flow.enable_power` | 功耗优化 |
| `place_opt.flow.enable_multibit_banking` | 多bit寄存器合并 |
| `place_opt.flow.cts_icg_resynthesis` | clock gate 重综合 |
| `place_opt.flow.hold_area_budgeting` | hold 面积预算 |
| `place_opt.flow.optimize_icgs` | 优化集成时钟门控 |

查看某个 option 的默认值与说明：`fc_doc.py opt place_opt.flow.enable_ccd`

## 约束与优化边界

```tcl
set_dont_touch          <objects|collection>   # 禁止优化对象
set_dont_touch_network  <nets|pins>            # 禁止改动网络
set_size_only           <cells>                # 仅允许 size
set_target_library_subset -dont_use <cells>    # 排除库单元（FC 正确写法）
set_max_transition / set_max_fanout / set_max_capacitance   # DRV 约束
```

**注意**：FC **没有** `set_dont_use`（那是 DC 命令）。排除库单元用
`set_target_library_subset -dont_use`。`set_prefer` 在 FC 中也不存在，
选型偏好通过 `set_target_library_subset -use/-only_here` 表达。

查看已生效的 dont_touch：

```tcl
report_dont_touch
list_dont_touch_types
list_size_only_types
report_size_only
```

**实践要点**：place_opt 前必须清理不必要的 dont_touch。遗留的
`set_dont_touch` 会导致优化器无解，并在 EMS 中表现为 `OPT-009`
（"dont_touch net 上的违反无法被优化修复"）。

## 阶段门禁

| 检查项 | 命令 | 判据 |
|---|---|---|
| 摆放合法性 | `check_legality` | 零 violation |
| 时序收敛 | `report_qor -include {setup}` | WNS/TNS 接近 0 且趋势向下 |
| 电气 DRC | `report_qor -include {electrical_drc}` | 零 DRV |
| 拥塞 | `report_congestion` | overflow 在阈值内 |
| 可布线性 | `check_routability` | 无严重问题 |
| 面积/利用率 | `report_area`, `report_utilization` | 未超预算 |
| 功耗 | `report_power` | 未超预算 |
| 设计一致性 | `check_design`, `check_mv_design` | 无 error |

`report_qor -include` 的合法值（已核实）：`design_stats`、`electrical_drc`、
`hold`、`setup`。

## 判读要点（经验，非文档）

- **place_opt 后 WNS 很差但 TNS 尚可**：通常是少数 critical path 被 floorplan
  限制，回看宏摆放与通道。不要靠加大 effort 硬压。
- **DRV 清零但时序不收敛**：检查是否 dont_touch 过多导致优化器动不了。
- **congestion 在 place 后已高**：route 阶段会更差，应回 floorplan 调整，
  而不是继续往下走。这是最常见的"带病下传"。
- **setup 收敛但 hold 极差**：若 clock 尚为 ideal，hold 数字无意义，
  等 clock_opt 后再看。

## 常见问题

**place_opt 跑不动 / 时间异常长**
检查 `set_dont_touch` 覆盖范围、是否误加 `-from/-to` 跳过必要阶段、
是否 DRV 约束过紧（`set_max_transition` 设得比库特性还严）。

**优化后时序反而变差**
常见于 `place_opt.flow.do_path_opt` 与 CCD 相关选项组合不当。先备份 block，
再逐项对比 option 影响。

---

命令与 option 均经 `fc_doc.py` 核实。
