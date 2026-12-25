---
name: Fusion Compiler PR 过程指导与检查
description: 指导并检查 Synopsys Fusion Compiler 的 P&R 全流程。用于 FC 各阶段（库准备、初始化、floorplan、place_opt、clock_opt/CTS、route、chip finish/signoff）的操作指导、阶段门禁检查、QoR 判读、EMS 报错处置，以及任何关于 FC 命令用法和 app option 含义的查证。当用户问 FC 流程怎么走、某阶段该检查什么、某某报错什么意思、某命令怎么用，都应使用本 skill。
metadata:
  opencode/autoinvoke: true
---

# Fusion Compiler PR 过程指导与检查

本 skill 覆盖 FC（Fusion Compiler）单工具全流程：从库准备到 signoff。
一切命令、选项、报错都以本机安装文档为准，**不要凭记忆回答**。

## 0. 铁律：先查文档，再下结论

FC 命令名与 app option 极易记错（例如 `link_design` 在 FC 里并不存在，
实际是 `elaborate` + `link_block`；`create_floorplan` 不存在，实际是
`initialize_floorplan`；`report_drc` 不存在，实际是 `report_drc_errors` /
`signoff_check_drc`）。**任何写进脚本或回答的命令，必须先用检索脚本确认存在。**

检索脚本：`scripts/fc_doc.py`

```bash
S=.opencode/skills/fc-pr-guide/scripts/fc_doc.py

python3 $S find <关键词>     # 按命令名/摘要搜索（先做这一步）
python3 $S cmd  <命令名>     # 打印完整手册页（SYNTAX/ARGUMENTS/DESCRIPTION/EXAMPLE）
python3 $S opt  <选项名>     # 查 application option，支持子串
python3 $S opt  place_opt.flow   # 列出该前缀下所有 app option
python3 $S msg  <消息ID>     # 查 EMS 消息，如 OPT-009 / CTS-967（附 WHAT NEXT）
python3 $S grep <正则>       # 全文正则搜索所有命令手册
```

默认读取 `/local/eda/synopsys/fusioncompiler/X-2025.06-SP3-VAL-20260428`。
换版本时用环境变量覆盖：

```bash
FC_ROOT=/local/eda/synopsys/syn/X-2025.06-SP5/fusioncompiler python3 $S find place
```

脚本自带错误安全：查不到会给出相近命令名或该 EMS 组的全部 ID。
**看到脚本报"未找到"，不要自己猜替代名，直接把候选列表反馈给用户确认。**

---

## 1. FC 全流程阶段划分

FC 的标准 block 级流程。每阶段有明确的输入、动作、输出和门禁。

| # | 阶段 | 主命令 | 门禁产出 |
|---|------|--------|----------|
| 0 | 环境与库准备 | `open_lib`, `read_lib_package`, `set_app_options` | 库可读、NDM 完整 |
| 1 | 设计导入 | `elaborate`, `link_block`, `read_def`, `read_sdc` | 无 unresolved、无空 module |
| 2 | Floorplan | `initialize_floorplan`, `create_routing_blockage` 等 | utilization/长宽比/宏摆放合理 |
| 3 | Placement & 优化 | `place_opt` | setup 收敛、DRV 清零、congestion 达标 |
| 4 | CTS / 时钟 | `clock_opt` | skew/latency 达标、clock DRC 清零 |
| 5 | Routing | `route_auto`（或 `route_global`/`route_track`/`route_detail` 分步） | DRC 收敛、无 antenna |
| 6 | 后布线优化 | `route_opt` | 全 corner setup/hold 收敛 |
| 7 | Chip finish / Signoff | `signoff_*` 系列、`report_qor` | signoff 级 QoR、DRC/LVS 清洁 |

各阶段的详细指导见 `references/`：

- `references/stage-0-1-setup.md` — 环境、库、设计导入
- `references/stage-2-floorplan.md` — floorplan 与宏/电源规划
- `references/stage-3-place.md` — placement 与优化
- `references/stage-4-cts.md` — 时钟综合与 clock_opt
- `references/stage-5-6-route.md` — 布线、后布线优化
- `references/stage-7-signoff.md` — chip finish 与 signoff
- `references/qor-gates.md` — 各阶段 QoR 门禁阈值与判读
- `references/ems-playbook.md` — 常见报错码与处置
- `references/faq-commands.md` — 命令速查（均经文档核实）
- `references/log-analysis.md` — 日志/报告自动分析工作流

---

## 1b. 环境检查 + 日志分析（rpt/log 自动检查）

**环境检查**：用户问"FC 环境/工具链是否正常"或遇到启动失败时：

```bash
S=.opencode/skills/fc-pr-guide/scripts
bash $S/fc_env_check.sh                    # 全项检查(安装/共享库/license/文档)
bash $S/fc_env_check.sh --fc-root <路径>   # 指定安装根目录
```

输出 [OK]/[WARN]/[FAIL] 汇总。WARN 通常不阻塞；FAIL 需先解决。
重点看：fc_shell 可执行、共享库解析、license 服务器 TCP 可达、命令手册存在。

**日志分析**：用户给 FC 运行日志（command.log / fc_shell 输出 / *.rpt）时，
**用分析器自动找问题**，不要人肉 grep：

```bash
S=.opencode/skills/fc-pr-guide/scripts

# 分析单个日志
python3 $S/fc_analyze.py <run.log>

# 分析整个运行目录（递归 *.log *.rpt）
python3 $S/fc_analyze.py --dir <rundir>

# 覆盖阈值（默认见 qor-gates.md）
python3 $S/fc_analyze.py --wns 0.05 --overflow_pct 3.0 <run.log>

# 机器可读输出
python3 $S/fc_analyze.py --json <run.log>
```

分析器自动提取并判定：

| 指标 | 日志来源 | 判定 |
|---|---|---|
| 各阶段 final WNS/TNS/NSV | `Place/Clock/Route-opt final QoR Summary` | ≥ 阈值 |
| MaxCapV / MaxTrnV | 同上 | ≤ 阈值 |
| 拥塞 overflow % | `Initial./phaseN. Both Dirs: Overflow=... (x%)` | ≤ 阈值 |
| CTS 质量 | `CTS QoR ... GlobalSkew=...; NetsWithDRC=...` | skew/DRC |
| Warning/Error 频次 | `Warning:/Error: ... (EMS-码)` | 高危码特别关注 |
| 阶段告警量 | `MSG-3103 Summary: N error&warning ...` | >200 预警 |
| 流程阶段 | 命令/报告特征自动识别 | — |

**输出中的 `! 发现的问题` 列表是结论**：包含 QoR 退化、MaxCapV 增多、
阶段告警爆量、高危 EMS 码（附处置建议）。

**分析流程铁律**：
1. 分析器发现问题 → 用 `fc_doc.py msg <码>` 查该 EMS 的 WHAT NEXT。
2. 涉及命令用 `fc_doc.py cmd <命令>` 核对再给用户。
3. 阈值是参考值，**以项目 signoff 规范为准**；用户有标准时优先用用户的。
4. 分析器未识别的报告段（如特殊 DRC 表），人工读原始段并用
   `fc_doc.py find` 查对应命令。

---

## 2. 阶段门禁检查（核心工作流）

用户说"帮我检查某阶段的 PR 结果"时，按此流程走：

### 2.1 先确认上下文

必须问清或从工程确认，不要假设：

1. 当前处于哪个阶段？（place_opt 后？clock_opt 后？）
2. 设计规模与类型？（block 级 / top 级；宏数量级）
3. 工艺节点与金属层数？（影响 congestion 与 DRC 判读）
4. 目标频率与 corner 数量？（影响时序门禁严格度）
5. **门禁阈值来自哪里？** 是项目既有标准、还是需要我给建议值？

第 5 点最重要：**不要凭空编造绝对阈值**。若项目无既定标准，明确说明
"以下为通用经验值，需按项目实际标定"，并给出可调整的参数化脚本。

### 2.2 再跑检查脚本

用 `scripts/fc_gate_check.tcl` 在 fc_shell 中采集客观数据：

```tcl
# 在 fc_shell 中
source .opencode/skills/fc-pr-guide/scripts/fc_gate_check.tcl
```

它会按阶段采集时序/DRV/拥塞/面积/功耗，输出结构化报告。
脚本只做**采集与判定**，不修改设计——除非显式传 `-fix` 参数。

### 2.3 最后对照门禁表判读

对照 `references/qor-gates.md`，逐项给出 PASS / WARN / FAIL，
并说明每一项的判读理由与下一步动作建议。

---

## 3. 回答风格要求

- **引用来源**：每个命令结论后附上文档路径或"已用 fc_doc.py cmd 核实"。
- **区分事实与建议**：文档里写的（事实）与经验判断（建议）必须分开讲。
- **不确定就说不确定**：文档查不到时明确告知，不编造选项名。
- **给可执行命令**：用户要的是能在 fc_shell 里跑的东西，不是概念描述。

---

## 4. 常见陷阱（写脚本前必读）

这些是 FC 与 DC/ICC2 最容易混淆的点，均已在文档中核实：

| 常见误写 | FC 中的正确写法 | 说明 |
|---|---|---|
| `link_design` | `elaborate` + `link_block` | FC 把 elaboration 与 linking 分开 |
| `create_floorplan` | `initialize_floorplan` | ICC2 风格命令，FC 不使用 |
| `place_opt_design` | `place_opt` | |
| `clock_opt_design` / `cts_opt` | `clock_opt` | |
| `report_drc` / `check_drc` | `report_drc_errors` / `signoff_check_drc` / `check_pg_drc` | |
| `export_def` | `write_def` | |
| `set_tlu_plus_files` | `set_parasitic_parameters` / `read_parasitic_tech` | FC 用 parasitic tech 模型 |
| `set_routing_layers` | `set_routing_rule`（+ 层范围相关 app option） | |
| `set_max_area` | FC 通过 app option 控制（无同名命令） | |
| `set_max_leakage_power` / `set_max_dynamic_power` | FC 通过 app option 控制 | |
| `report_clock_tree` | `report_clock_qor` / `check_clock_trees` | |
| `all_ideal_nets` | `remove_ideal_network` / `set_ideal_network` 管理 | |

**使用前务必再 `find` 确认一次**，此表仅作防错起点，不作为权威。

---

## 5. 与其他工具的边界

本 skill 只覆盖 FC 单工具全流程。以下超出范围，需另行提供文档：

- DC/FC 综合衔接细节（综合脚本、`.ddc` 交接）
- PT / StarRC / PrimePower 的 signoff 深度分析
- 库表征（Library Compiler / NDM 构建细节）
- DFT（Tessent）流程

遇到这些话题时，明确告知边界，不要用 FC 文档硬凑答案。
