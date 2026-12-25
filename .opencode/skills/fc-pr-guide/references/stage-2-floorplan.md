# 阶段 2：Floorplan

## 目标

确定 die/core 边界、利用率、行(row)/site 结构、宏单元摆放、电源网络雏形、
以及初步的 routing blockage。Floorplan 质量决定后续 congestion 与时序上限。

## 主命令：initialize_floorplan

```tcl
initialize_floorplan \
  -shape R \
  -core_utilization 0.70 \
  -side_ratio {1.0 1.0} \
  -core_offset {2 2}
```

已核实的常用参数（`fc_doc.py cmd initialize_floorplan`）：

| 参数 | 作用 |
|---|---|
| `-shape R \| L \| T \| U` | die 形状 |
| `-side_length {a b ...}` / `-side_ratio {a b ...}` | 边长或长宽比 |
| `-core_utilization ratio` | 核心利用率（决定 die 面积） |
| `-macro_utilization ratio` | 宏占用比例 |
| `-core_offset {value \| X Y}` | core 相对 die 的偏移 |
| `-boundary {{x y} ...}` | 显式 die 多边形 |
| `-orientation N \| W \| S \| E` | 朝向 |
| `-coincident_boundary true \| false` | die 与 core 是否重合 |
| `-site_def` / `-use_site_row` / `-row_pattern` | 行结构 |
| `-keep_placement` / `-keep_objects` / `-keep_all` | 重做 floorplan 时保留既有内容 |

**注意**：FC 没有 `create_floorplan`（那是 ICC2 习惯写法）。

重做 floorplan 时用 `-keep_placement {io macro block std_cell physical_only all}`
保留已有摆放，避免宏被冲掉。

## 宏摆放

宏摆放是 floorplan 的核心工作。相关命令（均已核实存在）：

```tcl
place_macro_ml                    # 宏摆放（ML 辅助）
move_objects                      # 移动对象（注意是 move_objects，复数）
align_objects / distribute_objects
create_macro_array / create_macro_groups
set_macro_constraints / remove_macro_constraints
create_macro_relative_location_placement / remove_macro_relative_location
add_macro_to_group / remove_macros_from_group
check_floorplan_rules / report_floorplan_rules / fix_floorplan_rules
```

floorplan rule 体系用于约束宏之间的间距/halo/对齐：

- `set_floorplan_spacing_rules`（间距）
- `set_floorplan_area_rules` / `set_floorplan_area_weight_rules`
- `set_floorplan_enclosure_rules`（包围）
- `set_floorplan_density_rules`
- `set_floorplan_corner_forbidden_rules` / `set_floorplan_forbidden_rules`
- `set_floorplan_exception_rules`
- `check_floorplan_rules` → `fix_floorplan_rules` 形成闭环

**推荐工作流**：先 `set_floorplan_*_rules` 定义规则 → `check_floorplan_rules`
检查 → `fix_floorplan_rules` 修正 → 再 `check_floorplan_rules` 确认。

宏摆放的质量判据不是规则通过，而是**后续 congestion 与 pin access**。

## 电源规划

FC 的 PG 是 **pattern → strategy → compile** 三段式模型，不是一条命令搞定：

```tcl
# 1) 定义 pattern（形状模板）
create_pg_ring_pattern    <name> -nets {VDD VSS} -horizontal_layer M9 ...
create_pg_mesh_pattern    <name> -layers {...} ...
create_pg_std_cell_conn_pattern
create_pg_macro_conn_pattern
create_pg_strap  /  create_pg_vias  /  create_pg_stapling_vias

# 2) 定义 strategy（把 pattern 绑到 region/区域）
set_pg_strategy  <name> -core -pattern {{name: <pattern>} ...}

# 3) 生成 PG
compile_pg -strategies {<strategy>}
```

`create_pg_ring_pattern` 创建的 pattern 通过 `set_pg_strategy` 关联到区域，
最终由 `compile_pg` 真正插入设计——**三步缺一不可**。

检查与报告（均已核实）：

```tcl
check_pg_drc              # PG 专用 DRC
check_pg_connectivity     # 连通性
check_pg_missing_vias     # 缺 via
report_pg_strategies / report_pg_patterns / report_pg_regions
fix_pg_missing_vias       # 修复缺 via
```

**门禁**：`check_pg_drc` 与 `check_pg_connectivity` 必须干净，否则后续
signoff 阶段返工代价极高。

## Floorplan 阶段门禁

| 检查项 | 命令 | 判据 |
|---|---|---|
| 利用率合理 | `report_utilization` | 与目标接近，留优化余量 |
| 宏规则通过 | `check_floorplan_rules` | 无 violation |
| PG DRC | `check_pg_drc` | 零 violation |
| PG 连通性 | `check_pg_connectivity` | 全连通 |
| PG 缺 via | `check_pg_missing_vias` | 零缺失 |
| 可布线性预判 | `check_routability` | 无严重问题 |
| 行/legalizer 正常 | `check_legality`, `check_legalizer_sanity` | 无异常 |

**思考点**：`check_routability` 在 floorplan 阶段就能跑，是早期发现
pin access / 通道不足问题的低成本手段。不要等到 route 阶段才发现。

## 常见问题

**宏摆放后 congestion 爆炸**
通常是宏间通道不足或宏 pin 朝向错误。用 `report_congestion` 定位热点，
检查宏的 orientation 与 pin 所在边是否朝向内部布线通道。

**initialize_floorplan 后行没生成**
检查 `-site_def` 是否指定、库中是否有该 site。`-use_site_row` 强制用 site row。

**重做 floorplan 丢了宏位置**
没加 `-keep_placement macro` 或 `-keep_all`。

---

命令与参数均经 `fc_doc.py` 核实。使用前请再确认版本一致。
