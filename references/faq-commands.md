# FC 命令速查（已逐一核实）

> 本表来源于 `fc_doc.py cmd/opt` 核实结果。**使用前仍建议再验证**，
> 因为 FC 各版本命令有出入。括号内是文档存在性核查状态。

## 初始化与设计导入

| 用途 | 命令 | 说明 |
|---|---|---|
| 分析 HDL | `analyze -format verilog -library work <files>` | （FC 支持） |
| 构建设计 | `elaborate <template>` | build，非 link |
| 读网表 | `read_verilog <file>` | |
| 解析引用 | `link_block -force` | link，非 link_design |
| 开库 | `open_lib <lib>` | NDM |
| 切 block | `current_block <block>` | |

## 约束

| 用途 | 命令 |
|---|---|
| 读约束 | `read_sdc` |
| 时钟 | `create_clock`, `create_generated_clock` |
| 时钟不确定性/延迟 | `set_clock_uncertainty`, `set_clock_latency`, `set_propagated_clock` |
| IO 延迟 | `set_input_delay`, `set_output_delay` |
| DRV | `set_max_transition`, `set_max_capacitance`, `set_max_fanout` |
| 无时序路径 | `set_false_path`, `set_multicycle_path`, `set_clock_groups` |
| 端点约束 | `set_max_delay`, `set_min_delay` |
| 路径分组 | `group_path` |

## 优化属性

| 用途 | 命令（正确写法） |
|---|---|
| 禁止优化 | `set_dont_touch`, `set_dont_touch_network`, `set_dont_retime` |
| 仅允许 size | `set_size_only` |
| 排除库单元 | `set_target_library_subset -dont_use <cells>`（**不是** set_dont_use） |
| 库单元选择策略 | `set_target_library_subset -use/-only_here` |
| 属性读写 | `set_attribute`, `get_attribute` |

## Floorplan / 电源

| 用途 | 命令 |
|---|---|
| 建 floorplan | `initialize_floorplan`（**不是** create_floorplan） |
| 宏阵列 | `create_macro_array`, `create_macro_groups` |
| 宏约束 | `set_macro_constraints` |
| 宏摆放 | `place_macro_ml`（ML）、`move_objects` |
| floorplan 规则 | `set_floorplan_spacing_rules` 等 `set_floorplan_*`，`check_floorplan_rules`，`fix_floorplan_rules` |
| PG 生成 | `create_pg_ring_pattern` → `set_pg_strategy` → `compile_pg` |
| PG 检查 | `check_pg_drc`, `check_pg_connectivity`, `check_pg_missing_vias` |

## 主流程

| 阶段 | 命令 | 阶段分解 |
|---|---|---|
| Placement | `place_opt [-from S -to E]` | initial_place / initial_drc / initial_opto / final_place / final_opto |
| CTS | `clock_opt [-from S -to E]` | build_clock / route_clock / final_opto |
| 布线 | `route_auto`，或 `route_global`→`route_track`→`route_detail` | |
| 布线后优化 | `route_opt` | |

## 优化流程选项（app option）

| 域 | 常用项 |
|---|---|
| `place_opt.flow.*` | `clock_aware_placement`, `do_path_opt`, `do_spg`, `enable_ccd`, `enable_power`, `enable_multibit_banking`, `enable_irap`, `optimize_icgs`, `hold_area_budgeting`, `cts_icg_resynthesis` |
| `clock_opt.flow.*` | `enable_ccd`, `enable_power`, `enable_clock_power_recovery`, `enable_global_route_opt`, `enable_irdrivenopt`, `optimize_ndr`, `enable_voltage_drop_aware` |
| `route_opt.flow.*` | `enable_ccd`, `enable_power`, `enable_noise_closure`, `enable_clock_power_recovery`, `enable_irdrivenopt`, `enable_new_pba_optimization` |
| `place.*` | `place.coarse.max_density`, `place.coarse.auto_density_control`（默认值用 `fc_doc.py opt` 查） |

设 option：`set_app_options -name <opt> -value <v>`；查值：`get_app_option_value`；
查默认：`report_app_options` / `fc_doc.py opt <名>`。

## 报告

| 用途 | 命令 | 常用选项 |
|---|---|---|
| QoR 汇总 | `report_qor` | `-summary`, `-include {setup hold electrical_drc design_stats}` |
| 时序 | `report_timing` | `-from/-to/-through`, `-max_paths`, `-slack_lesser_than`, `-delay_type min/max`, `-nworst` |
| 面积 | `report_area` | |
| 功耗 | `report_power` | `-hierarchy`, `-cell_power`/`-net_power`, `-sort_by` |
| 拥塞 | `report_congestion` | `-mode summary/global_route_cell_edge_based/cell_list/hot_spot`, `-layers`, `-overflow_threshold` |
| 利用率 | `report_utilization` | |
| 时钟 QoR | `report_clock_qor` | `-clocks`, `-histogram_*`, `-csv`, `-output` |
| 时钟功耗 | `report_clock_power` | |
| DRC | `signoff_check_drc` / `report_drc_errors` / `check_pg_drc` | |
| 约束覆盖 | `check_timing` | |
| 摆放合法性 | `check_legality` | `-verbose` |
| 可布线性 | `check_routability` | 大量 `-check_*` 开关 |

## 导出

| 用途 | 命令 |
|---|---|
| 网表 | `write_verilog` |
| 约束 | `write_sdc` |
| 物理 | `write_def`（**不是** export_def） |
| 归档 | `save_block`, `save_lib` |

## 查选项/属性

| 用途 | 命令 |
|---|---|
| 设 app option | `set_app_options -name <opt> -value <v>` |
| 读 app option | `get_app_option_value <opt>` |
| 汇总 app option | `report_app_options` |
| 对比/恢复 | `compare_app_options`, `reset_app_options`, `write_app_options`, `read_app_options` |
| option 帮助 | `help_app_options` |

---

## 本表 vs 官方文档

本表所有命令均来自 `<FC_ROOT>/doc/FC/man/htmlView/command/*.html` 的实际文件名。
但**参数细节、默认值、版本差异**仍以 `fc_doc.py cmd <name>` 的完整页面为准。
当命令行为与本表冲突时，先怀疑本表（可能版本过时），再核对文档。
