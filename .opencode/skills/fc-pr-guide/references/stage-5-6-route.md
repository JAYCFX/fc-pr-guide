# 阶段 5-6：布线（Routing）与布线后优化

## 布线总览

FC 布线是分层的。`route_auto` 一步跑完，或分步精细控制：

```tcl
# 一步到位
route_auto

# 或分步
route_global   # 全局布线（GR）
route_track    # 轨道分配（TA）
route_detail   # 详细布线（DR）
```

## route_auto 关键参数（已核实，`fc_doc.py cmd route_auto`）

| 参数 | 作用 |
|---|---|
| `-max_detail_route_iterations n` | 最大详细布线迭代次数（1-1000，默认 40） |
| `-reuse_existing_global_route true\|false` | 增量 GR；默认 false（忽略既有 GR） |
| `-route_nondefault_nets_first true\|false` | 先布 non-default rule 网络 |
| `-stop_after_track_assignment true\|false` | 布完 TA 即停 |
| `-save_after_global_route / -save_after_track_assignment / -save_after_detail_route` | 各阶段后自动存档 |

**经验用法**：调试阶段用 `-stop_after_track_assignment true` 检查 TA 质量，
确认没问题再跑完整 DR，省时间且能定位问题在哪一步。

## 分步布线要点

### route_global
- `-effort_level minimum|low|medium|high|ultra`
- `-congestion_map_only true`：只生成 congestion map 不做真实布线
- `-reuse_existing_global_route true`：增量 GR

### route_detail
- `-max_number_iterations n`
- `-incremental true|false`
- `-start_iteration int`：从迭代 n 续跑

## route_opt（布线后优化）

```tcl
route_opt
```

`route_opt` 对**已布线**设计做时序/DRV/面积/功耗优化，随后做
legalization 与 ECO 布线。已核实要点：

- 默认**不**做功耗优化与 CCD（concurrent clock-data optimization）
- 若启用 SI（signal integrity），会做串扰（cross-talk）缩减
- 用以下 option 启用扩展功能：
  - `route_opt.flow.enable_ccd`（并发时钟数据优化）
  - `route_opt.flow.enable_power`（功耗优化）
  - `route_opt.flow.enable_noise_closure`（噪声收敛）
  - `route_opt.flow.enable_clock_power_recovery`
  - `route_opt.flow.enable_irdrivenopt`（IR 驱动优化）
  - `route_opt.flow.enable_new_pba_optimization`

列全：`fc_doc.py opt "route_opt.flow"`（共 17 个）。

## Antenna 规则

FC 用 `define_antenna_*` 系列定义，没有 `check_antenna_rules`：

```tcl
define_antenna_rule                # 主规则
define_antenna_layer_rule          # 按层
define_antenna_area_rule           # 按面积
define_antenna_accumulation_mode   # 累积方式
define_antenna_layer_ratio_scale   # 层比缩放
report_antenna_rules               # 报告
```

布线后修复 antenna 用 `signoff_fix_drc`（含 antenna）等。详查 `fc_doc.py find antenna`。

## 阶段门禁

| 检查项 | 命令 | 判据 |
|---|---|---|
| DRC 收敛 | `signoff_check_drc` 或 `report_drc_errors` | 零/可接受 error |
| antenna | `report_antenna_rules` + DRCE 检查 | 无 antenna violation |
| 时序 | `report_qor -include {setup hold}` | setup/hold 收敛 |
| 布线后拥塞 | `report_congestion` | GR overflow 收敛 |
| 布线完整性 | `check_routability` | 无 open/short 问题 |
| 布线后合法性 | `check_legality` | 零 violation |

> **注意 DRC 命令名**：FC **没有** `report_drc` / `check_drc`。
> 正确写法是 `signoff_check_drc`（signoff 级）、`report_drc_errors`、
> `check_pg_drc`（PG 专用）。`get_drc_errors` 可遍历错误对象。

## 判读要点（经验，非文档）

- **DRC error 严重性分级**：signoff 级 DRC 的 error 分类优先级要按
  open/short → 间距/same-net → via → antenna 排序处理。open/short 必然阻塞
  时序报告，先解决。
- **DRC iteration 逼近 40 仍不收敛**：检查是否走线密度过高、
  NDR 层策略冲突、blockage 过多。不要无脑加大 `-max_detail_route_iterations`。
- **route_opt 前必须检查 DRC**：带 DRC 进 route_opt 会干扰优化，先清 DRC。
- **antenna 大面积违反**：先查 `define_antenna_accumulation_mode` 与
  layer ratio 设置是否与工艺规则一致。

## 常见问题

**route_auto 后 DRC 未收敛层集中在某几层**
通常是那些层的 track 分配或 blockage 问题。用 `report_congestion` 逐层看，
必要时调整层方向/blockage 后仅重布该层。

**GR 通过但 DR 炸**
常见原因：`route_track` 阶段质量问题、via 选择、pin access。
回到 TA 阶段用 `-stop_after_track_assignment` 定位。

**route_opt 后 DRC 又新增**
route_opt 做 ECO 布线会改动局部走线。可在 route_opt 后再次
`signoff_check_drc`，把新增 DRC 与 ECO 改动范围对应排查。

---

命令与 option 均经 `fc_doc.py` 核实。
