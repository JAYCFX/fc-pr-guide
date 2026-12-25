# fc-pr-guide

Synopsys Fusion Compiler（FC）P&R 全流程的**过程指导与检查**工具集，以
OpenCode Skill 形式交付，并附带基于本机 FC 安装文档的检索/分析脚本。

## 内容

| 文件 | 作用 |
|---|---|
| `SKILL.md` | Skill 主入口：流程总表、门禁检查工作流、常见陷阱、环境/日志分析 |
| `scripts/fc_doc.py` | FC 命令手册 / app option / EMS 消息检索器（读本机安装 doc） |
| `scripts/fc_analyze.py` | FC 运行日志分析器：QoR / 拥塞 / CTS / 告警频次自动提取判定 |
| `scripts/fc_env_check.sh` | FC 环境诊断：安装 / 共享库 / license / 文档完整性 |
| `scripts/fc_gate_check.tcl` | fc_shell 内门禁检查脚本（只读，PASS/WARN/FAIL） |
| `references/` | 8 个阶段指导 + QoR 门禁表 + EMS 处置手册 + 命令速查 + 日志分析工作流 |

## 使用方法

### 作为 OpenCode Skill 使用

将本仓库的 `SKILL.md` 及周边文件放入任意项目的
`.opencode/skills/fc-pr-guide/`（或全局 `~/.config/opencode/skills/fc-pr-guide/`）。
OpenCode 会自动发现并触发。

### 直接运行脚本（不依赖 OpenCode）

```bash
# 环境检查
bash scripts/fc_env_check.sh

# 日志分析（读取 FC 运行日志）
python3 scripts/fc_analyze.py <run.log>
python3 scripts/fc_analyze.py --dir <rundir>
python3 scripts/fc_analyze.py --json <run.log>

# 命令手册检索（依赖本机 FC 安装文档路径）
python3 scripts/fc_doc.py cmd clock_opt
python3 scripts/fc_doc.py msg OPT-010
```

> `fc_doc.py` / `fc_env_check.sh` 默认读取 `/local/eda/synopsys/fusioncompiler`，
> 换版本时用环境变量覆盖：
> `FC_ROOT=/path/to/fusioncompiler python3 scripts/fc_doc.py cmd place_opt`

## 阈值说明

脚本内置阈值（WNS/TNS/MaxCapV/overflow 等）为**通用参考值**，应在实际项目
中按 signoff 规范重新标定（见 `references/qor-gates.md`），推荐作为团队门禁
基线后固化。

## 仓库边界

本仓库**只含** FC PR 指导与检查相关内容，与 excel2sdc（Excel 交付文档转
SDC）等其它项目仓库相互独立。
