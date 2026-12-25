#!/usr/bin/env python3
"""
fc_analyze.py - Fusion Compiler 运行日志/报告分析器

读取 FC 运行日志(fc_shell 输出 / command.log / *.rpt) 与 netlist 的 QoR 信息，
提取结构化的阶段指标, 并对照阈值给出 PASS/WARN/FAIL 判定。

用法:
  fc_analyze.py <logfile> [logfile ...]         分析一个或多个日志
  fc_analyze.py --dir <目录>                    递归扫描目录下的 *.log/*.rpt
  fc_analyze.py --stage place --wn 0.0 <file>   覆盖阈值

输出:
  - 每个被识别命令阶段的 QoR 汇总 (place/clock/route opt 的 initial/final)
  - 拥塞 overflow 逐层统计与热点评级
  - CTS QoR (GlobalSkew / NetsWithDRC ...)
  - Warning/Error 频次统计 (按 EMS 码) 与高危项提取
  - 每项 PASS/WARN/FAIL

只读, 不修改任何文件。
"""

import os
import re
import sys
import glob
import json
from collections import Counter, OrderedDict

# ----------------------------------------------------------------------------
# 阈值 (参考值; 用 --stage/--wn 等覆盖。项目标准以 qor-gates.md 标定为准)
# ----------------------------------------------------------------------------
DEFAULTS = {
    "wns": 0.0,            # setup WNS 下限 (≥ 为通过)
    "tns": 0.0,
    "hold_wns": 0.0,
    "maxcapv": 0,          # MaxCapV 违例数
    "maxtrnv": 0,
    "overflow_pct": 5.0,   # congestion overflow 百分比上限
    "drc_error": 0,        # signoff DRC error 数
}


class Gate:
    """单项门禁判定"""
    def __init__(self, name, value, crit, fmt="{:.4f}", dir_="ge"):
        self.name, self.value, self.crit = name, value, crit
        self.fmt, self.dir_ = fmt, dir_
    def verdict(self):
        v, c = self.value, self.crit
        if v is None:
            return "N/A"
        if self.dir_ == "le":
            if v <= c:
                return "PASS"
            if v <= c * 1.15 + 1e-9:
                return "WARN"
            return "FAIL"
        else:
            if v >= c:
                return "PASS"
            if v >= c * 0.85 - 1e-9:
                return "WARN"
            return "FAIL"
    def __str__(self):
        return "%s = %s (阈值 %s) [%s]" % (
            self.name, self.fmt.format(self.value),
            self.fmt.format(self.crit), self.verdict())


# ----------------------------------------------------------------------------
# 解析器
# ----------------------------------------------------------------------------

QOR_RE = re.compile(
    r"^([A-Za-z-]+(?:\s+(?:initial|final|route-global|post-sizing))?\s+QoR\s+Summary)\s+"
    r"WNS\s+TNS.*$")
# 数值列允许 '-' 占位符 (无 hold 分析时 WHV/THV/NHV 等为 '-')
_Q = r"([-\d.]+)"
QOR_VAL_RE = re.compile(
    r"^([A-Za-z-]+(?:\s+(?:initial|final|route-global|post-sizing))?\s+QoR\s+Summary)\s+"
    + r"\s+".join([_Q] * 12))


def _num(s):
    return float(s) if s not in ("-", "", "~") else 0.0


def _intnum(s):
    return int(float(s)) if s not in ("-", "", "~") else 0


def parse_qor(lines):
    """提取 QoR Summary 行。返回 [(阶段, dict)]"""
    res = []
    for ln in lines:
        m = QOR_VAL_RE.match(ln.strip())
        if m:
            phase = m.group(1)
            g = m.groups()[1:]
            res.append((phase, {
                "WNS": _num(g[0]),
                "TNS": _num(g[1]),
                "R2RTNS": _num(g[2]),
                "NSV": _intnum(g[3]),
                "WHV": _num(g[4]),
                "THV": _num(g[5]),
                "NHV": _intnum(g[6]),
                "MaxTrnV": _intnum(g[7]),
                "MaxCapV": _intnum(g[8]),
                "Leakage": _num(g[9]),
                "Area": _num(g[10]),
                "InstCnt": _intnum(g[11]),
            }))
    return res


CONG_RE = re.compile(
    r"^(Initial|phase\d+)\.\s+"
    r"(?:Both\s+Dirs|(H|V)\s+routing|(M\d+|T\dMT\d)+)\s*:?\s*"
    r"Overflow\s*=\s*(\d+)\s+Max\s*=\s*(\d+)\s+"
    r"(?:GRCs\s*=\s*(\d+)\s+)?GRCs\s*=\s*(\d+)\s+\(([\d.]+)%\)")
CONG_RE2 = re.compile(
    r"^(Initial|phase\d+)\.\s+(Both Dirs|H routing|V routing|M\d+|T\dMT\d)\s*:?\s*"
    r"Overflow\s*=\s*(\d+)\s+Max\s*=\s*(\d+)\s+"
    r"(\(GRCs\s*=\s*\d+\)\s+)?GRCs\s*=\s*(\d+)\s*\(([\d.]+)%\)")


def parse_congestion(lines):
    """提取拥塞报表, 返回 [(stage, layer, overflow, max, grc, pct)]"""
    res = []
    for ln in lines:
        m = CONG_RE2.match(ln.strip())
        if not m:
            continue
        stage, which = m.group(1), m.group(2)
        overflow, mx, grc, pct = int(m.group(3)), int(m.group(4)), int(m.group(6)), float(m.group(7))
        res.append((stage, which, overflow, mx, grc, pct))
    return res


CTS_RE = re.compile(
    r"CTS QoR (Pre|Post)\s+([^:]+):\s+"
    r"GlobalSkew\s*=\s*([-\d.]+);\s+ID\s*=\s*([-\d.]+);\s+"
    r"NetsWithDRC\s*=\s*(\d+);\s+Worst Tran/Cap cost\s*=\s*([-\d.]+)/([-\d.]+);\s+"
    r"ClockBufCount\s*=\s*(\d+);\s+ClockBufArea\s*=\s*([-\d.]+);\s+"
    r"ClockCellArea\s*=\s*([-\d.]+);\s+ClockWireLen\s*=\s*([-\d.]+)")
CTS_RE2 = re.compile(
    r"CTS QoR (Pre|Post)\s+([^:]+):\s+"
    r"GlobalSkew\s*=\s*([-\d.]+);\s+ID\s*=\s*([-\d.]+);\s+"
    r"NetsWithDRC\s*=\s*(\d+);")


def parse_cts(lines):
    res = []
    for ln in lines:
        m = CTS_RE2.search(ln)
        if m:
            res.append((m.group(1), m.group(2), float(m.group(3)),
                        float(m.group(4)), int(m.group(5))))
    return res


WARN_RE = re.compile(r"^(Warning|Error):\s+(.*?)\s+\(([A-Za-z]+-\d+)\)\s*$")
EMS_COUNT_RE = re.compile(r"Summary:\s*(\d+)\s+error&warning MSGs observed during\s+(.+?)\s+\(MSG-3103\)")
SCEN_RE = re.compile(
    r"Scenario\s+(\S+)\s+WNS\s*=\s*([-\d.]+),\s*TNS\s*=\s*([-\d.]+),\s*NVP\s*=\s*(\d+)")


def parse_msgs(lines):
    warn = Counter()
    err = Counter()
    flow_msgs = []
    for ln in lines:
        m = WARN_RE.match(ln.strip())
        if m:
            (warn if m.group(1) == "Warning" else err)[m.group(3)] += 1
        m = EMS_COUNT_RE.search(ln)
        if m:
            flow_msgs.append((m.group(2), int(m.group(1))))
    return warn, err, flow_msgs


def parse_scenario(lines):
    """Scenario default WNS=.. TNS=.. NVP=.. 最后一次出现 (最新时序)"""
    last = None
    n = 0
    for ln in lines:
        m = SCEN_RE.search(ln)
        if m:
            last = (m.group(1), float(m.group(2)), float(m.group(3)), int(m.group(4)))
            n += 1
    return last, n


# ----------------------------------------------------------------------------
# RM 流程的 rpts_fc/<stage>/proc_qor 与 report_qor 解析
#   proc_qor 行:  REGOUT(func_cmax_ss_0p99v_m40c_setup)  -104.031  -1929.3  47  7MHz  ~  ~  ~
#   report_qor 段: Scenario 'x' / Timing Path Group 'y' / 字段对
# ----------------------------------------------------------------------------

PROC_QOR_ROW_RE = re.compile(
    r"^\s*([A-Za-z_][A-Za-z0-9_]*)\s*\(([^)]+)\)\s+"
    r"([-\d.]+)\s+([-\d.]+)\s+(\d+)\s+([-\d.]+[A-Za-z]*)\s+"
    r"([-~.\d]+)\s+([-~.\d]+)\s+([-~.\d]+)")


def parse_proc_qor(lines):
    """解析 RM proc_qor: 返回 [(group, scenario, wns, tns, nvp, freq)] 仅取违例行"""
    rows = []
    for ln in lines:
        m = PROC_QOR_ROW_RE.match(ln.strip())
        if not m:
            continue
        grp, scen, wns, tns, nvp, freq = m.group(1), m.group(2), m.group(3), m.group(4), m.group(5), m.group(6)
        rows.append((grp, scen, float(wns), float(tns), int(nvp), freq))
    return rows


REPORT_QOR_BLOCK_RE = re.compile(
    r"Scenario\s+'([^']+)'\s*\n\s*Timing Path Group\s+'([^']+)'\s*\n-+\n(.*?)(?=\nScenario|\Z)",
    re.S)


def parse_report_qor(lines):
    """解析 report_qor 的 Scenario/Path Group 块, 返回 [(scenario, group, wns, tns, nvp)]"""
    txt = "\n".join(lines)
    rows = []
    for m in REPORT_QOR_BLOCK_RE.finditer(txt):
        scen, grp, body = m.group(1), m.group(2), m.group(3)
        def num(k):
            mm = re.search(rf"{k}:\s*(-?[\d.]+)", body)
            return float(mm.group(1)) if mm else None
        wns = num("Critical Path Slack")
        tns = num("Total Negative Slack")
        nvp = num("No. of Violating Paths")
        if wns is not None:
            rows.append((scen, grp, wns, tns or 0.0, int(nvp or 0)))
    return rows


def summarize_qor_blocks(rows):
    """从 report_qor/proc_qor 行集合出 per-scenario 与整体汇总。
    返回 (summary_dict, issues)"""
    if not rows:
        return None, []
    worst = min(rows, key=lambda r: r[2])
    tot_tns = sum(r[3] for r in rows)
    tot_nvp = sum(r[4] for r in rows)
    issues = []
    if worst[2] < 0:
        issues.append("时序未收敛: 最差 WNS=%.3f (%s/%s), TNS=%.3f, NVP=%d" % (
            worst[2], worst[0], worst[1], tot_tns, tot_nvp))
    # per-scenario 汇总
    by_scen = {}
    for scen, grp, wns, tns, nvp in rows:
        s = by_scen.setdefault(scen, {"wns": wns, "tns": tns, "nvp": nvp, "worst_group": grp, "n": 1})
        if wns < s["wns"]:
            s["wns"], s["worst_group"] = wns, grp
        s["tns"] += tns
        s["nvp"] += nvp
        s["n"] += 1
    summary = {
        "worst": {"group": worst[1], "scenario": worst[0], "wns": worst[2],
                  "tns": worst[3], "nvp": worst[4]},
        "total_tns": tot_tns,
        "total_nvp": tot_nvp,
        "n_groups": len(rows),
        "by_scenario": {k: {"wns": v["wns"], "tns": round(v["tns"], 3),
                            "nvp": v["nvp"], "worst_group": v["worst_group"]}
                        for k, v in by_scen.items()},
    }
    return summary, issues


# ----------------------------------------------------------------------------
# 阶段识别
# ----------------------------------------------------------------------------

def _strip_tcl(line):
    """剥离 Tcl 注释(;# ...)与字符串字面量, 只留命令骨架, 避免 RM 脚本
    变量/注释内容污染命令 marker 检测。"""
    line = re.sub(r";#.*$", "", line)          # 去注释
    line = re.sub(r'"[^"]*"|\'[^\']*\'', "", line)  # 去字符串
    return line


def detect_stage(lines):
    """根据日志内容推断当前流程已执行到哪个阶段。
    只在"命令骨架"上匹配 marker, 忽略注释/字符串里的同名词。"""
    joined = "\n".join(_strip_tcl(l) for l in lines)
    markers = [
        ("signoff", ["signoff_check_drc", "signoff_check_design", "report_rail_qor",
                     "signoff_fix_drc", "signoff_eco_drc"]),
        ("route_opt", ["route_opt", "Route-opt", "Route-opt initial QoR",
                       "post_route_opt"]),
        ("route", ["route_auto", "route_global", "route_detail", "route_track",
                   "create_route_guide", "-route"]),
        ("cts", ["clock_opt", "Clock-opt", "CTS QoR", "synthesize_clock_trees",
                 "clock_opt_opto"]),
        ("place", ["place_opt", "Place-opt", "Place-opt final QoR",
                   "compile_fusion", "final_place"]),
        ("floorplan", ["initialize_floorplan", "create_floorplan", "create_pg_",
                       "create_placement", "place_io"]),
        ("import", ["elaborate", "link_block", "check_design", "read_verilog", "read_sdc"]),
    ]
    order = ["import", "floorplan", "place", "cts", "route", "route_opt", "signoff"]
    found = []
    for stage, mks in markers:
        for mk in mks:
            if mk in joined:
                found.append(stage)
                break
    if not found:
        return "unknown"
    return order[max(order.index(s) for s in found)]


# ----------------------------------------------------------------------------
# 主流程
# ----------------------------------------------------------------------------

def analyze_file(path, overrides):
    with open(path, encoding="utf-8", errors="replace") as f:
        text = f.read()
    lines = text.splitlines()

    out = OrderedDict()
    out["file"] = path
    out["stage"] = detect_stage(lines)
    out["gates"] = OrderedDict()

    qor = parse_qor(lines)
    cong = parse_congestion(lines)
    cts = parse_cts(lines)
    warn, err, flow_msgs = parse_msgs(lines)
    scen, scen_n = parse_scenario(lines)

    # RM 流程的 proc_qor / report_qor 独立解析 (时序结论的主来源之一)
    rm_rows = parse_report_qor(lines)
    if not rm_rows:
        rm_rows = [(r[1], r[0], r[2], r[3], r[4]) for r in parse_proc_qor(lines)]
    rm_summary, rm_issues = summarize_qor_blocks(rm_rows)
    if rm_summary:
        out["rm_qor"] = rm_summary
        out["issues"] = list(rm_issues)  # 先挂上, 后面 issues 逻辑会合并

    # ---- QoR 汇总(取每个阶段最后一次出现的行) ----
    qor_last = {}
    for phase, d in qor:
        qor_last[phase] = d
    if qor_last:
        out["qor"] = qor_last
        # 最终 QoR: 取流程中最靠后的 final; 但若存在 RM report_qor 权威时序,
        # 以其 WNS/TNS 为准 (compile-fusion 的 "final" 是优化器估计, 会失真)
        finals = {k: v for k, v in qor_last.items() if "final" in k}
        if finals:
            k = sorted(finals.keys())[-1]
            d = finals[k]
            if rm_summary:
                wns_use = rm_summary["worst"]["wns"]
                tns_use = rm_summary["worst"]["tns"]
                note = "(RM report_qor 为准)"
            else:
                wns_use, tns_use = d["WNS"], d["TNS"]
                note = "(compile-fusion 估计)"
            g = Gate("final WNS %s" % note, wns_use, overrides["wns"], dir_="ge")
            g1 = Gate("final TNS %s" % note, tns_use, overrides["tns"], dir_="ge")
            g2 = Gate("final MaxCapV", d["MaxCapV"], overrides["maxcapv"], fmt="{:.0f}", dir_="le")
            out["gates"]["final_qor"] = [str(g), str(g1), str(g2)]

    # ---- 拥塞 ----
    if cong:
        # 只看 "Both Dirs" 的初始与最终 phase
        both = [c for c in cong if c[1] == "Both Dirs"]
        if both:
            last_both = both[-1]
            pct = last_both[5]
            g = Gate("congestion overflow", pct, overrides["overflow_pct"], fmt="{:.2f}%", dir_="le")
            out["congestion"] = {
                "rows": ["%s %s Overflow=%d Max=%d GRCs=%d (%.2f%%)" % c for c in both],
                "gate": str(g),
            }

    # ---- CTS ----
    if cts:
        out["cts"] = [{"prepost": x[0], "step": x[1], "skew": x[2], "id": x[3], "nwdrc": x[4]}
                      for x in cts]

    # ---- 消息统计 ----
    out["warnings"] = dict(warn.most_common(15))
    out["errors"] = dict(err.most_common(15))
    out["flow_msg_summary"] = flow_msgs
    out["scenario"] = scen

    # ---- 高风险信号汇总 ----
    issues = []
    # EMS 码 → 处置建议
    ADVICE = {
        "CSTR-011": "set_max_fanout 在 FC 中不支持被忽略; 改用 set_max_fanout 的 app option 或约束替代。",
        "DPUI-924": "金属层布线方向缺失, 工具自动推导。核对 tluplus/techfile 的层方向定义。",
        "OPT-070": "设计无默认 max_transition 约束。建议 set_max_transition 提供 DRV 基线。",
        "NEX-045": "VIA 层映射缺失。检查 layer mapping 文件。",
        "CTS-967": "generated clock sink 是 master clock pass-through, 检查 create_generated_clock 定义。",
        "OPT-902": "优化器相关(查 fc_doc.py msg OPT-902 获取 WHAT NEXT)。",
        "RTLA-020": "寄存器可能是 constant, 检查 RTL/扫描链 dummy。",
        "ZRT-740": "端口未摆放会影响布线。检查 top 端口/IO 摆放 (place_io / pin 约束)。",
        "UPF-071": "connect_supply_net 指定的 PG 端口/叶子 pin 不存在或不可连接。检查 UPF 中 -ports 路径与网表层级/实例名是否一致(宏端口常因通配或层级变化失配), 以及该宏单元是否已实例化。",
        "UPF-097": "power cell 未关联 power strategy 或 supply net。检查其 load 与 switch/retention/isolation 策略声明。",
        "MV-009": "PG pin 的 supply net 无法确定。用 connect_supply_net / set_domain_supply_net 补全电源意图后再跑 check_pg_connectivity。",
        "MV-050": "信号 pin 的相关 supply net 无法确定(上游 MV-009 级联)。修复 PG pin 连接后即消失。",
        "GRF-014": "generated clock 与 master clock 之间无传播路径, source latency 置 0。检查 create_generated_clock 的 master_pin/divide_by 与网表连接。",
        "ABS-009": "顶层与子块 abstract 约束不一致。更新子块约束并重建 abstract(create_block_abstract)。",
        "PLACE-062": "cell 无法满足摆放约束(硬性 move bound/blockage 冲突)。检查 AN/天线 cell 的 PAD 区与宏遮挡、congestion 热点软约束。",
        "CSTR-032": "参考库中存在多个版本的 operating condition。用 -lib 指定或统一库版本。",
    }

    # 1. QoR 退化: 比较 initial 与 final
    qor_names = list(qor_last.keys()) if qor_last else []
    pairs = {}
    for ph in qor_names:
        base = re.sub(r"(initial|final|post-sizing|route-global)", "", ph).strip()
        if "final" in ph:
            pairs.setdefault(base, {})["final"] = qor_last[ph]
        if "initial" in ph:
            pairs.setdefault(base, {})["initial"] = qor_last[ph]
    for base, d in pairs.items():
        if "initial" in d and "final" in d:
            wns_i, wns_f = d["initial"]["WNS"], d["final"]["WNS"]
            if wns_f < wns_i - 0.01:
                issues.append("QoR 退化: %s 的 WNS 从 %.4f 掉到 %.4f" % (base, wns_i, wns_f))
            mc_i, mc_f = d["initial"]["MaxCapV"], d["final"]["MaxCapV"]
            if mc_f > mc_i:
                issues.append("MaxCapV 增多: %s 从 %d 增至 %d" % (base, mc_i, mc_f))

    # 2. MSG-3103 数量过高 (>200)
    for phase, n in flow_msgs:
        if n > 200:
            issues.append("阶段 %s 报出 %d 条 error&warning (超过 200)" % (phase, n))

    # 3. 高危 EMS 码
    for code, n in list(warn.items()) + list(err.items()):
        if code in ADVICE and n > 3:
            issues.append("高危告警 %s x%d → %s" % (code, n, ADVICE[code]))

    # 4. Error 存在
    if err:
        issues.append("存在 Error 级消息: %s (逐一用 fc_doc.py msg <码> 查 WHAT NEXT)"
                      % ", ".join("%s x%d" % kv for kv in err.most_common(5)))

    # 4.5 命令失败归因: "Error: problem in <CMD>" 上下文聚合
    cmd_fail = Counter()
    for i, ln in enumerate(lines):
        m = re.search(r"Error:\s+problem in\s+([\w_]+)", ln)
        if m:
            # 向上找最近的警告/具体失败对象, 取 1 行
            ctx = ""
            for j in range(i - 1, max(-1, i - 4), -1):
                prev = lines[j].strip()
                if prev.startswith("Warning:") or prev.startswith("Error:"):
                    ctx = prev[:110]
                    break
            cmd_fail[(m.group(1), ctx)] += 1
    if cmd_fail:
        top = cmd_fail.most_common(5)
        issues.append("命令失败: %s" % "; ".join(
            "%s x%d%s" % (k[0], n, (" ← " + k[1]) if k[1] else "") for k, n in top))

    # 5. 拥塞热点
    both = [c for c in cong if c[1] == "Both Dirs"]
    if both:
        mx = max(c[3] for c in both)
        if mx >= 25:
            issues.append("拥塞热点存在: 单 GRC overflow 最大 %d" % mx)

    # 6. RM QoR (proc_qor/report_qor) 的时序结论合并进来
    if rm_summary and not issues:
        issues = list(rm_issues)
    else:
        issues = list(rm_issues) + issues

    out["issues"] = issues
    return out


def gate_banner():
    return "[PASS/WARN/FAIL] %s" % ("/".join(k for k in ["PASS", "WARN", "FAIL"]))


def print_report(res, overrides):
    print("=" * 78)
    print("FC 分析: %s" % res.get("file"))
    print("检测到阶段: %s  |  门禁阈值: %s" % (
        res.get("stage"),
        ", ".join("%s=%s" % (k, v) for k, v in overrides.items())))
    print("=" * 78)

    # QoR
    if res.get("qor"):
        print("\n-- QoR 汇总 (各阶段最后一次) --")
        for phase, d in res["qor"].items():
            print("  %-38s WNS=%.4f TNS=%.4f NSV=%d MaxTrnV=%d MaxCapV=%d  Area=%.1f Inst=%d" % (
                phase, d["WNS"], d["TNS"], d["NSV"], d["MaxTrnV"], d["MaxCapV"],
                d["Area"], d["InstCnt"]))
    # RM QoR (proc_qor / report_qor)
    if res.get("rm_qor"):
        rm = res["rm_qor"]
        w = rm["worst"]
        print("\n-- RM QoR (proc_qor/report_qor, {} 个 path group) --".format(rm["n_groups"]))
        print("  最差: {:<12} {:<40} WNS={:>9.3f} TNS={:>10.3f} NVP={}".format(
            w["group"], w["scenario"], w["wns"], w["tns"], w["nvp"]))
        print("  合计: TNS={:.3f}  NVP={}".format(rm["total_tns"], rm["total_nvp"]))
        for scen, s in rm["by_scenario"].items():
            print("  [场景] {:<44} WNS={:>9.3f} TNS={:>10.3f} NVP={:<6} 最差组={}".format(
                scen, s["wns"], s["tns"], s["nvp"], s["worst_group"]))
    for gl in res.get("gates", {}).values() if isinstance(res.get("gates"), dict) else []:
        for s in gl:
            print("  [门禁] " + s)

    # Congestion
    if res.get("congestion"):
        print("\n-- 拥塞 (Both Dirs) --")
        for r in res["congestion"]["rows"]:
            print("  " + r)
        print("  [门禁] " + res["congestion"]["gate"])

    # CTS
    if res.get("cts"):
        print("\n-- CTS QoR --")
        for c in res["cts"]:
            print("  %s %-28s skew=%.4f netsDRC=%d" % (c["prepost"], c["step"], c["skew"], c["nwdrc"]))

    # Scenario
    if res.get("scenario"):
        s = res["scenario"]
        print("\n-- 最近时序场景 --")
        print("  %s: WNS=%.4f TNS=%.4f NVP=%d" % s)

    # Issues (放最前面更醒目)
    if res.get("issues"):
        print("\n>>>>> 发现的问题 ({} 条) <<<<<".format(len(res["issues"])))
        for it in res["issues"]:
            print("  ! " + it)
        print("(注: 阈值有参考与项目差异, 详见 references/qor-gates.md)")

    # Messages
    if res.get("warnings"):
        print("\n-- Warning 频次 Top15 --")
        for code, n in res["warnings"].items():
            print("  %-12s x%d" % (code, n))
    if res.get("errors"):
        print("\n-- Error 频次 Top15 --")
        for code, n in res["errors"].items():
            print("  %-12s x%d" % (code, n))
    if res.get("flow_msg_summary"):
        print("\n-- 每阶段 error&warning 数 (MSG-3103) --")
        for phase, n in res["flow_msg_summary"]:
            print("  %-32s %d" % (phase, n))

    print()


def main():
    import argparse
    ap = argparse.ArgumentParser(description="FC 日志分析器")
    ap.add_argument("files", nargs="*", help="日志文件")
    ap.add_argument("--dir", help="递归扫描目录 *.log/*.rpt")
    ap.add_argument("--json", action="store_true", help="输出 JSON")
    for k in DEFAULTS:
        ap.add_argument("--" + k, type=float if k == "overflow_pct" or "wns" in k or "tns" in k else int,
                        default=None, help="覆盖阈值 %s(默认 %s)" % (k, DEFAULTS[k]))
    args = ap.parse_args()

    files = list(args.files)
    if args.dir:
        for pat in ("*.log", "*.rpt", "*.log.gz.tmp"):
            for f in glob.glob(os.path.join(args.dir, "**", pat), recursive=True):
                if os.path.isfile(f) and f not in files:
                    files.append(f)
        # RM 流程的 QoR 数据文件 (proc_qor / report_qor / qor.csv)
        for name in ("proc_qor", "report_qor", "qor.csv"):
            for f in glob.glob(os.path.join(args.dir, "**", name), recursive=True):
                if os.path.isfile(f) and f not in files:
                    files.append(f)
    if not files:
        files = sorted(glob.glob("*.log")) + sorted(glob.glob("*.rpt"))
    if not files:
        ap.error("未指定文件且当前目录无 *.log/*.rpt")

    overrides = dict(DEFAULTS)
    for k in DEFAULTS:
        v = getattr(args, k)
        if v is not None:
            overrides[k] = v

    results = []
    for f in files:
        try:
            res = analyze_file(f, overrides)
        except Exception as e:
            print("跳过 %s: %s" % (f, e), file=sys.stderr)
            continue
        results.append(res)
        if not args.json:
            print_report(res, overrides)

    if args.json:
        print(json.dumps(results, indent=2, ensure_ascii=False))


if __name__ == "__main__":
    main()
