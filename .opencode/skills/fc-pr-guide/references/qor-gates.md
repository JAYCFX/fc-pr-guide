# FC 各阶段 QoR 门禁表

> **重要声明**：下表阈值是**通用经验参考值**，不是 Synopsys 官方标准。
> 任何项目都必须按自己的工艺、频率、PPA 目标**重新标定**。
> 对项目的门禁判定，优先以用户项目既有标准为准。

## 判读通用方法

每个检查项判为三态：**PASS / WARN / FAIL**。

- **PASS**：满足项目标准，无风险
- **WARN**：超过建议参考但可接受，需记录并继续（说明原因）
- **FAIL**：必须返工/会签，不能带病进入下一阶段

**节奏建议**：同一指标在相邻阶段对比看**趋势**，而不是单点绝对值。
例如 place 后 WNS 与 clock_opt 后 WNS 的差量，比单点数字更有决策价值。

---

## 阶段 0-1：库与设计导入

| 指标 | 参考建议 | 对应检查 |
|---|---|---|
| unresolved reference | 0 | `link_block -verbose` |
| black box 数 | 0（有意除外） | `report_design` / EMS PRSN |
| 空 module | 0 | EMS PRSN |
| SDC 读取 | 无 error、clock 数匹配 | `check_timing` + `report_clocks` |
| 约束 completeness | 所有 endpoint 有约束 | `check_timing` |

## 阶段 2：Floorplan

| 指标 | 参考建议 | 对应检查 |
|---|---|---|
| core utilization | 0.60–0.75（留余量） | `report_utilization` |
| 宏 spacing 规则 violation | 0 | `check_floorplan_rules` |
| PG DRC | 0 | `check_pg_drc` |
| PG 连通性 | 全连通 | `check_pg_connectivity` |
| PG 缺 via | 0 | `check_pg_missing_vias` |
| 早期拥塞预判 | overflow 无明显热点 | `report_congestion` / `check_routability` |

## 阶段 3：Placement

| 指标 | 参考建议 | 对应检查 |
|---|---|---|
| 摆放合法性 | 0 violation | `check_legality` |
| setup WNS | ≥ 0（收敛中，看趋势） | `report_qor -include {setup}` |
| setup TNS | 越小越好 | 同上 |
| DRV（max_transition/cap/fanout） | 0 | `report_qor -include {electrical_drc}` |
| 拥塞 overflow | ≤ 2–5% 且无 10%+ 热点 | `report_congestion` |
| 面积/利用率 | 未超预算 | `report_area` / `report_utilization` |
| 功耗 | 未超预算 | `report_power` |
| 可布线性 | 无 error | `check_routability` |

## 阶段 4：CTS / clock_opt

| 指标 | 参考建议 | 对应检查 |
|---|---|---|
| 全局 skew | 按频率/工艺标定（如 < 时钟周期的 3–10%） | `report_clock_qor` |
| 时钟 latency | 达标、接近预算 | `report_clock_qor` |
| 时钟 DRV | 0 | `report_clock_qor` / `check_clock_trees` |
| setup（propagated） | ≥ 0 | `report_qor -include {setup}` |
| hold（propagated） | ≥ 0（现在才有意义） | `report_qor -include {hold}` |
| 时钟功耗 | 未超预算 | `report_clock_power` |

## 阶段 5-6：布线 / route_opt

| 指标 | 参考建议 | 对应检查 |
|---|---|---|
| signoff DRC error | 0 error（仅 waiver 可接受） | `signoff_check_drc` |
| DRC iterations 收敛 | < 40 内收敛 | route_auto 日志 |
| antenna | 0 | `signoff_check_drc` / antenna 工具 |
| 布线后 setup/hold | ≥ 0 | `report_qor -include {setup hold}` |
| 布线后拥塞 overflow | 收敛 | `report_congestion` |
| 布线完整性 | 无 open/short | `check_routability` |

## 阶段 7：Signoff

| 指标 | 参考建议 | 对应检查 |
|---|---|---|
| signoff DRC（含 fill 后复检） | 0 error | `signoff_check_drc` |
| 金属密度 | 按工艺 spec | `signoff_report_metal_density` |
| 全 corner 时序 | 满足 signoff 标准 | `report_qor`（按 corner/scenario） |
| IR drop | 按 signoff 规范（参考 `opt.common.ir_drop_threshold`） | `report_rail_qor` / `analyze_rail` |
| LVS 前检查 | 无连接异常 | `signoff_check_lvs_explorer` |

---

## 如何标定"本项目"的阈值

不要直接抄上表。建议流程：

1. 从你项目的 signoff 规范/历史数据拿**必须满足**的数字（通常来自
   PT/StarRC signoff 或片内时序预算）。
2. FC 阶段内阈值按 signoff 目标的 ×1.1–1.3 反推（留 margin）。
3. 用 2-3 个历史 block 回测：FC 阶段报告 vs 最终 signoff 结果的
   相关性和偏差，修正系数。
4. 把标定结果写进项目的门禁配置文件，作为团队一致口径。

---

## 参数化检查脚本

`scripts/fc_gate_check.tcl` 支持按阶段检查并接受阈值覆盖：

```tcl
# 全部用默认（参考）阈值
fc_gate_check -stage place

# 覆盖阈值（不覆盖则用脚本内参考值）
fc_gate_check -stage route \
    -drc_errors 0 \
    -wns  0.0 \
    -overflow_pct 5.0 \
    -check_ir 0
```

脚本只采集与判定，**不修改设计**。
