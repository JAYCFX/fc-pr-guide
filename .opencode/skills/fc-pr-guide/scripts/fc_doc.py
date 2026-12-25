#!/usr/bin/env python3
"""
fc_doc.py - Fusion Compiler 本地文档检索器

数据源(安装自带, 无需联网):
  <FC_ROOT>/doc/FC/man/htmlView/command/*.html     2638 条 Tcl 命令
  <FC_ROOT>/doc/FC/man/htmlView/appOption/*.html   3003 条 application option
  <FC_ROOT>/doc/FC/man/htmlView/message/<GRP>/*.html  EMS 消息说明
  <FC_ROOT>/doc/FC/ems/<GRP>/<ID>.xml                 EMS 消息模板(含参数/严重级别)

用法:
  fc_doc.py find <keyword>          在命令名+描述中搜索
  fc_doc.py cmd  <command>          打印命令完整手册页
  fc_doc.py opt  <option>           打印 app option(支持子串, 如 place_opt.flow)
  fc_doc.py msg  <ID>               打印 EMS 消息(如 OPT-009)
  fc_doc.py grep <regex>            全文正则搜索所有命令手册
"""

import sys, os, re, glob, html

DEFAULT_ROOT = "/local/eda/synopsys/fusioncompiler/X-2025.06-SP3-VAL-20260428"
ROOT = os.environ.get("FC_ROOT", DEFAULT_ROOT)
DOC = os.path.join(ROOT, "doc", "FC")
MAN = os.path.join(DOC, "man", "htmlView")
CMD_DIR = os.path.join(MAN, "command")
OPT_DIR = os.path.join(MAN, "appOption")
MSG_DIR = os.path.join(MAN, "message")


def meta_desc(path):
    """从 <meta name="description"> 取一句话摘要。"""
    try:
        with open(path, encoding="utf-8", errors="replace") as f:
            s = f.read(4000)
    except OSError:
        return ""
    m = re.search(r'<meta\s+name="description"\s+content="([^"]*)"', s, re.I)
    if m:
        return html.unescape(m.group(1)).strip()
    return ""


def _strip_html_raw(path):
    with open(path, encoding="utf-8", errors="replace") as f:
        s = f.read()
    s = re.sub(r"(?s)<(script|style).*?</\1>", "", s)
    # 删除页首的锚点目录(NAME/SYNTAX/ARGUMENTS... 那一串 <a href="#X">)
    s = re.sub(r"(?s)<p>\s*<a href=\"#[A-Z_]+\">.*?</p>", "", s)
    s = re.sub(r"(?s)<(script|style).*?</\1>", "", s)
    s = re.sub(r"(?s)<br\s*/?>", "\n", s)
    s = re.sub(r"(?s)</(p|div|pre|h1|h2|h3|h4|tr|li|td|th)>", "\n", s)
    s = re.sub(r"(?s)<.*?>", "", s)
    s = html.unescape(s)
    s = re.sub(r"[ \t]+", " ", s)
    s = re.sub(r"\n\s*\n+", "\n", s)
    # 去掉每页尾部的 ~ 填充
    lines = [ln for ln in s.split("\n") if ln.strip() not in ("~", "")]
    return "\n".join(lines).strip()


def strip_html(path):
    return _strip_html_raw(path)


def die(msg):
    print(msg, file=sys.stderr)
    sys.exit(1)


def need_root():
    if not os.path.isdir(CMD_DIR):
        die("找不到 FC 文档目录: %s\n请设置 FC_ROOT 指向 Fusion Compiler 安装根目录。" % CMD_DIR)


def cmd_path(name):
    return os.path.join(CMD_DIR, name + ".html")


def cmd_find(keyword):
    need_root()
    kw = keyword.lower()
    hits = []
    for p in sorted(glob.glob(CMD_DIR + "/*.html")):
        name = os.path.basename(p)[:-5]
        score = 0
        if kw == name.lower():
            score = 100
        elif kw in name.lower():
            score = 50
        else:
            # 只在 NAME 段做正文匹配, 避免大页噪声
            if kw in meta_desc(p).lower():
                score = 20
            else:
                score = 0
        if score:
            hits.append((score, name, meta_desc(p)[:110]))
    hits.sort(key=lambda x: (-x[0], x[1]))
    if not hits:
        print("无匹配: %s" % keyword)
        return
    print("匹配 %d 条 (按相关度):\n" % len(hits))
    for score, name, desc in hits[:40]:
        print("  %-42s %s" % (name, desc))


def cmd_show(name):
    need_root()
    p = cmd_path(name)
    if not os.path.exists(p):
        cands = [os.path.basename(x)[:-5] for x in glob.glob(CMD_DIR + "/*.html")
                 if name.lower() in os.path.basename(x).lower()][:15]
        die("未找到命令 '%s'。相近的有: %s" % (name, ", ".join(cands) or "(无)"))
    print("源文件: %s\n" % p)
    print(strip_html(p))


def opt_show(pattern):
    need_root()
    pat = pattern.lower()
    files = sorted(glob.glob(OPT_DIR + "/*.html"))
    exact = [f for f in files if os.path.basename(f)[:-5].lower() == pat]
    if exact:
        print("源文件: %s\n" % exact[0])
        print(strip_html(exact[0]))
        return
    subs = [f for f in files if pat in os.path.basename(f).lower()]
    if not subs:
        die("未找到 app option 匹配 '%s'" % pattern)
    if len(subs) > 1:
        print("匹配 %d 个 app option:\n" % len(subs))
        for f in subs[:60]:
            print("  " + os.path.basename(f)[:-5])
        print("\n指定完整名称可打印详情, 例如: fc_doc.py opt %s"
              % os.path.basename(subs[0])[:-5])
        return
    print("源文件: %s\n" % subs[0])
    print(strip_html(subs[0]))


def msg_show(msg_id):
    need_root()
    mid = msg_id.upper()
    grp = mid.split("-")[0]
    p = os.path.join(MSG_DIR, grp, mid + ".html")
    x = os.path.join(DOC, "ems", grp, mid + ".xml")
    print("源文件: %s\n" % p if os.path.exists(p) else "")
    if os.path.exists(x):
        print("--- XML 模板 ---")
        with open(x, encoding="utf-8", errors="replace") as f:
            print(f.read().strip())
        print()
    if os.path.exists(p):
        print("--- 说明 ---")
        print(strip_html(p))
        return
    # 未命中则按组列出
    gdir = os.path.join(MSG_DIR, grp)
    if os.path.isdir(gdir):
        ids = sorted(os.path.basename(f)[:-5] for f in glob.glob(gdir + "/*.html"))
        print("未找到 %s。该组(%s)共 %d 条, 全部 ID:" % (mid, grp, len(ids)))
        print("  " + " ".join(ids))
        return
    die("未找到消息 %s, 组 '%s' 也不存在。" % (mid, grp))


def cmd_grep(pattern):
    need_root()
    try:
        rx = re.compile(pattern, re.I)
    except re.error as e:
        die("正则错误: %s" % e)
    n = 0
    for p in sorted(glob.glob(CMD_DIR + "/*.html")):
        text = strip_html(p)
        if rx.search(text):
            name = os.path.basename(p)[:-5]
            for ln in text.split("\n"):
                if rx.search(ln):
                    print("%-34s %s" % (name, ln.strip()[:120]))
                    break
            n += 1
            if n >= 60:
                print("... (结果过多, 请细化正则)")
                return


def main():
    if len(sys.argv) < 3:
        print(__doc__)
        sys.exit(1)
    verb, arg = sys.argv[1], sys.argv[2]
    {"find": cmd_find, "cmd": cmd_show, "opt": opt_show,
     "msg": msg_show, "grep": cmd_grep}.get(verb, lambda a: die(__doc__))(arg)


if __name__ == "__main__":
    main()
