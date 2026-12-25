# 阶段 7：Chip Finish 与 Signoff

## 主命令：signoff_* 系列

FC 的 signoff 检查都有独立命令（已核实存在，`fc_doc.py cmd signoff_check_drc` 等）：

```tcl
signoff_check_design    # 综合设计检查（时序、功耗、IR drop 等视图）
signoff_check_drc       # signoff 级 DRC
signoff_fix_drc         # 修复 DRC
signoff_check_live_drc  # live DRC（并行/增量）
signoff_init_live_drc / signoff_set_live_drc_rules
signoff_check_lvs_explorer   # LVS 前检查
signoff_create_metal_fill     # 金属填充
signoff_report_metal_density  # 金属密度
signoff_fix_isolated_via      # 孤立 via 修复
signoff_calculate_hier_antenna_property  # 层次天线分析
signoff_create_pg_augmentation           # PG 增强
```

列全：`fc_doc.py find signoff`。

## 报告与导出

```tcl
report_qor -summary                          # QoR 汇总
report_qor -include {design_stats electrical_drc hold setup}
report_timing -max_paths n -slack_less_than x   # 关键路径
report_power -hierarchy all                   # 功耗
report_congestion -order {gr|ta|dr}           # 拥塞
```

数据导出到交接工具（PT/StarRC/Formality 等）：

```tcl
write_verilog                                 # 网表
write_sdc                                     # 约束（注意某些 exception 需单独出）
write_def                                     # 物理数据（注意不是 export_def）
save_block                                    # FC 自有格式归档
save_lib                                      # 库更新
```

## 阶段门禁（综合）

| 检查项 | 命令 | 判据 |
|---|---|---|
| Signoff DRC | `signoff_check_drc` | 零 error / 仅有可 waiver 项 |
| 金属密度 | `signoff_report_metal_density` | 达标 |
| 金属填充 | `signoff_create_metal_fill` | 已填充且再检 DRC 干净 |
| 设计完整性 | `signoff_check_design` | 无 error |
| 时序 | `report_qor -include {setup hold}` | 全 corner/模式满足 |
| IR drop / 功耗 | `report_power` + `report_rail_qor`（IR drop 阈值：`opt.common.ir_drop_threshold`） | 满足 signoff 规范 |
| 布线后 DRC 再确认 | `signoff_check_drc`（填充后） | 填充未引入新 violation |
| 天线 | `signoff_calculate_hier_antenna_property` | 无 antenna 问题 |

## 交付物清单（交接 checklist，经验建议）

1. `write_verilog` 最终网表（含电源、物理 cell）
2. `write_sdc` 最终约束（`set_propagated_clock` 已生效）
3. `write_def`/层次化 DEF 或 `save_block` 归档
4. 时序/功耗/DRC 报告（`report_qor`、`report_power`、`report_drc_errors`）
5. 关键例外清单：unconstrained paths、waiver 列表、已知 limitation

## 常见问题

**填充（metal fill）后 DRC 新增**
`signoff_create_metal_fill` 之后必须重新 `signoff_check_drc`。
填充造成的新 violation 用 `signoff_fix_drc` 处理，不要手工删 fill 硬压。

**LVS explorer 报的连接与网表不符**
通常是 `write_verilog` 里电源/地网络或 tie cell 未完整导出。
用 `write_verilog` 时确认包含 PG 连接与 physical cell。

**跨 corner 时序崩**
FC 内部做 multi-corner 优化；若 signoff 时才看 full corner，
说明流程早期未加载正确的 corner/scenario。回到阶段 1 检查
corner 配置，而不是在 signoff 硬修。

---

命令均经 `fc_doc.py` 核实。遗留未核实项（功耗深入分析、PT 交接细节）
超出本 skill 范围，见 SKILL.md 边界说明。
