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
    r"^([A-Za-z-]+(?:opt)?\s+(?:initial|final|route-global)\s+QoR\s+Summary)\s+"
    r"WNS\s+TNS.*$")
QOR_VAL_RE = re.compile(
    r"^([A-Za-z-]+(?:opt)?\s+(?:initial|final|route-global)\s+QoR\s+Summary)\s+"
    r"([-\d.]+)\s+([-\d.]+)\s+([-\d.]+)\s+(\d+)\s+([-\d.]+)\s+([-\d.]+)\s+(\d+)\s+"
    r"(\d+)\s+(\d+)\s+([-\d.]+)\s+([-\d.]+)\s+(\d+)")


def parse_qor(lines):
    """提取 QoR Summary 行。返回 [(阶段, dict)]"""
    res = []
    for ln in lines:
        m = QOR_VAL_RE.match(ln.strip())
        if m:
            phase = m.group(1)
            res.append((phase, {
                "WNS": float(m.group(2)),
                "TNS": float(m.group(3)),
                "R2RTNS": float(m.group(4)),
                "NSV": int(m.group(5)),
                "WHV": float(m.group(6)),
                "THV": float(m.group(7)),
                "NHV": int(m.group(8)),
                "MaxTrnV": int(m.group(9)),
                "MaxCapV": int(m.group(10)),
                "Leakage": float(m.group(11)),
                "Area": float(m.group(12)),
                "InstCnt": int(m.group(13)),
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
# 阶段识别
# ----------------------------------------------------------------------------

def detect_stage(lines):
    """根据日志内容推断当前流程已执行到哪个阶段。"""
    joined = "\n".join(lines)
    markers = [
        ("signoff", ["signoff_check_drc", "signoff_check_design", "report_rail_qor"]),
        ("route_opt", ["route_opt", "Route-opt", "Route-opt initial QoR"]),
        ("route", ["route_auto", "route_global", "route_detail", "route_track", "Route"]),
        ("cts", ["clock_opt", "Clock-opt", "CTS QoR", "synthesize_clock_trees"]),
        ("place", ["place_opt", "Place-opt", "Place-opt final QoR"]),
        ("floorplan", ["initialize_floorplan", "floorplan", "create_pg_"]),
        ("import", ["elaborate", "link_block", "read_verilog"]),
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

    # ---- QoR 汇总(取每个阶段最后一次出现的行) ----
    qor_last = {}
    for phase, d in qor:
        qor_last[phase] = d
    if qor_last:
        out["qor"] = qor_last
        # 最终 QoR: 取流程中最靠后的 final
        finals = {k: v for k, v in qor_last.items() if "final" in k}
        if finals:
            k = sorted(finals.keys())[-1]
            d = finals[k]
            g = Gate("final WNS", d["WNS"], overrides["wns"], dir_="ge")
            g1 = Gate("final TNS", d["TNS"], overrides["tns"], dir_="ge")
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
    }

    # 1. QoR 退化: 比较 initial 与 final
    qor_names = list(qor_last.keys()) if qor_last else []
    pairs = {}
    for ph in qor_names:
        base = ph.replace("final", "").replace("initial", "").strip()
        if "final" in ph:
            pairs.setdefault(base, {})["final"] = qor_last[ph]
        if "initial" in ph:
            pairs.setdefault(base, {})["initial"] = qor_last[ph]
    for base, d in pairs.items():
        if "initial" in d and "final" in d:
            wns_i, wns_f = d["initial"]["WNS"], d["final"]["WNS"]
            if wns_f < wns_i - 0.005:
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

    # 5. 拥塞热点
    both = [c for c in cong if c[1] == "Both Dirs"]
    if both:
        mx = max(c[3] for c in both)
        if mx >= 25:
            issues.append("拥塞热点存在: 单 GRC overflow 最大 %d" % mx)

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
            files += sorted(glob.glob(os.path.join(args.dir, "**", pat), recursive=True))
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
