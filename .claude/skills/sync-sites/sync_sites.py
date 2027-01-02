#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""三站同步与检查。主站 air-rem → 镜像 air-xvc / 信号塔 signaltowers。

  python sync_sites.py check           本地检查：git、数据、推广链接、构建产物、推广残留、模板
  python sync_sites.py check --live    再查线上：推广残留、机场数量、每个详情页能否打开
  python sync_sites.py sync            预览要同步什么（不写文件）
  python sync_sites.py sync --apply    写入数据与推广链接、画分享图、重新构建（不提交、不推送）

退出码：0 全部通过；1 有问题。
"""
import hashlib, html, json, os, re, subprocess, sys, time, urllib.error, urllib.request
from concurrent.futures import ThreadPoolExecutor

sys.stdout.reconfigure(encoding="utf-8")

SITES = {
    "air-rem": {
        "dir": "F:/Github_Application_air-rem/air-rem.github.io",
        "brand": "AIRREM 领航", "foreign": ["AIRXVC", "air-xvc", "SignalTower"],
        "urls": ["https://air-rem.github.io", "https://555734.xyz"]},
    "air-xvc": {
        "dir": "F:/Github_Application_air-xvc/air-xvc.github.io",
        "brand": "AIRXVC 领航", "foreign": ["AIRREM", "air-rem", "SignalTower"],
        "urls": ["https://air-xvc.github.io"]},
    "signaltowers": {
        "dir": "F:/Github_Application_signaltowers/signaltowers.github.io",
        "brand": "信号塔 SignalTower", "foreign": ["AIRREM", "air-rem", "AIRXVC", "air-xvc"],
        "urls": ["https://555736.xyz", "https://signaltowers.github.io"]},
}
MAIN = "air-rem"
VOICE = ("tagline", "verdict", "scene")     # 信号塔自己的口吻，同步时保留，上榜机场不得与主站相同
BANNED = ["leonis"]                         # 已撤下的推广，页面里不允许再出现（不分大小写）
SKILL = ".claude/skills/sync-sites"
TEXT = (".html", ".js", ".css", ".md", ".xml", ".txt", ".svg", ".webmanifest")

problems = []


def bad(site, msg):
    problems.append((site, msg))
    print("  ✗ [%s] %s" % (site, msg))


def short(items, n=6):
    items = list(items)
    return "、".join(items[:n]) + (" 等 %d 个" % len(items) if len(items) > n else "")


def path(site, rel):
    return os.path.join(SITES[site]["dir"], rel)


def read(site, rel):
    with open(path(site, rel), encoding="utf-8") as f:
        return f.read()


def write(site, rel, text):
    """保持原文件的换行风格。"""
    with open(path(site, rel), "rb") as f:
        crlf = b"\r\n" in f.read()
    with open(path(site, rel), "w", encoding="utf-8", newline="\r\n" if crlf else "\n") as f:
        f.write(text)


def git(site, *args):
    r = subprocess.run(["git", "-C", SITES[site]["dir"], *args], capture_output=True,
                       encoding="utf-8", errors="replace", timeout=40,
                       env={**os.environ, "GIT_TERMINAL_PROMPT": "0"})
    return r.returncode, r.stdout.strip()


def load(site):
    return json.loads(read(site, "data/airports.json"))


def config(site):
    """解析 config.js 的 aff / code 两段。"""
    s, out = read(site, "assets/config.js"), {}
    for key in ("aff", "code"):
        m = re.search(r"\b%s\s*:\s*\{(.*?)\}" % key, s, re.S)
        out[key] = dict(re.findall(r'"([^"]+)"\s*:\s*"([^"]*)"', m.group(1)))
    return out


def facts(a, site):
    return {k: v for k, v in a.items() if site != "signaltowers" or k not in VOICE}


# ------------------------------------------------------------------ 本地检查
def check_git():
    print("\n[1] git 状态")
    with ThreadPoolExecutor() as ex:
        fetched = dict(zip(SITES, ex.map(lambda s: git(s, "fetch", "-q", "origin")[0], SITES)))
    for s in SITES:
        if fetched[s]:
            bad(s, "git fetch 失败，无法确认是否与远端一致")
        dirty = git(s, "status", "--porcelain")[1].splitlines()
        if dirty:
            bad(s, "有 %d 个文件未提交" % len(dirty))
        code, n = git(s, "rev-list", "--left-right", "--count", "HEAD...origin/main")
        if code:
            bad(s, "无法与 origin/main 比较")
        elif n.split() != ["0", "0"]:
            bad(s, "与远端不一致：本地领先 %s 个提交，落后 %s 个" % tuple(n.split()))


def check_data(data):
    print("\n[2] 机场数据与推广链接（以 %s 为准）" % MAIN)
    main = {a["slug"]: a for a in data[MAIN]["airports"]}
    main_cfg = config(MAIN)
    for s in SITES:
        cur = {a["slug"]: a for a in data[s]["airports"]}
        cfg = config(s)
        print("  %-13s %d 家，上榜 %d 家" % (s, len(cur), sum(bool(a.get("featured")) for a in cur.values())))
        no_link = [x for x in cur if not cfg["aff"].get(x)]
        if no_link:
            bad(s, "没挂推广链接：" + short(no_link))
        if s == MAIN:
            continue
        if set(main) - set(cur):
            bad(s, "缺少机场：" + short(x for x in main if x not in cur))
        if set(cur) - set(main):
            bad(s, "多出机场：" + short(x for x in cur if x not in main))
        if [x for x in main if x in cur] != [x for x in cur if x in main]:
            bad(s, "机场排序与主站不同")
        for x in cur:
            if x in main:
                a, b = facts(main[x], s), facts(cur[x], s)
                diff = sorted(k for k in set(a) | set(b) if a.get(k) != b.get(k))
                if diff:
                    bad(s, "%s 的数据与主站不同：%s" % (x, short(diff)))
        for key, label in (("aff", "推广链接"), ("code", "优惠码")):
            diff = [x for x in main if x in cur and cfg[key].get(x) != main_cfg[key].get(x)]
            if diff:
                bad(s, "%s与主站不同：%s" % (label, short(diff)))
    same = ["%s.%s" % (a["slug"], k) for a in data["signaltowers"]["airports"]
            if a.get("featured") and a["slug"] in main
            for k in VOICE if a.get(k) == main[a["slug"]].get(k)]
    if same:
        bad("signaltowers", "上榜机场文案照抄主站，需改写：" + short(same))


def check_output(data):
    print("\n[3] 构建产物")
    for s in SITES:
        airports = data[s]["airports"]
        slugs = {a["slug"] for a in airports}
        hub, home = read(s, "airports/index.html"), read(s, "index.html")
        smap, tracked = read(s, "sitemap.xml"), set(git(s, "ls-files")[1].splitlines())
        for a in airports:
            x = a["slug"]
            page = x + "/index.html"
            if not os.path.exists(path(s, page)):
                bad(s, "%s 没有详情页" % x)
                continue
            text = html.unescape(read(s, page))
            stale = [k for k in ("tagline", "verdict", "price_from", "plan_note") if a[k] not in text]
            if stale:
                bad(s, "%s 详情页没有重新构建（%s 是旧的）" % (x, short(stale)))
            lost = [n for n, ok in (
                ("机场大全", "/%s/" % x in hub), ("sitemap", "/%s/" % x in smap),
                ("首页", not a.get("featured") or "/%s/" % x in home),
                ("分享图", os.path.exists(path(s, "assets/og/%s.png" % x)))) if not ok]
            if lost:
                bad(s, "%s 缺：%s" % (x, short(lost)))
            untracked = [f for f in (page, "assets/og/%s.png" % x) if f not in tracked]
            if untracked:
                bad(s, "没有加入 git，线上不会有：" + short(untracked))
        orphan = [f.split("/")[0] for f in tracked
                  if re.fullmatch(r"[^/.]+/index\.html", f) and f.split("/")[0] not in slugs | {"airports"}]
        if orphan:
            bad(s, "数据里已没有、页面还在：" + short(orphan))


def check_words():
    print("\n[4] 推广残留与品牌串用")
    for s, c in SITES.items():
        hit, leak = [], []
        for f in git(s, "ls-files", "-co", "--exclude-standard")[1].splitlines():
            if f.startswith(".") or f == "CLAUDE.md" or not f.endswith(TEXT) or not os.path.exists(path(s, f)):
                continue
            text = read(s, f)
            if any(w in text.lower() for w in BANNED):
                hit.append(f)
            if any(w in text for w in c["foreign"]):
                leak.append(f)
        if hit:
            bad(s, "还有已撤下的推广：" + short(hit))
        if leak:
            bad(s, "出现了其他站的品牌：" + short(leak))


def check_templates(data):
    print("\n[5] 模板")
    norm = lambda t: t.replace("AIRXVC", "AIRREM").replace("air-xvc", "air-rem")
    diff = [f for f in ("build.py", "make_images.py", "assets/app.js", "assets/style.css")
            if norm(read(MAIN, f)) != norm(read("air-xvc", f))]
    if diff:
        bad("air-xvc", "除品牌名外与主站不同：" + short(diff))
    # 信号塔模板是独立改版，无法逐行比；只保证主站用到的数据字段它都支持
    keys = {k for a in data[MAIN]["airports"] for k in a}
    used = lambda s: {k for k in keys if '"%s"' % k in read(s, "build.py")}
    if used(MAIN) - used("signaltowers"):
        bad("signaltowers", "build.py 不支持主站已用的字段：" + short(sorted(used(MAIN) - used("signaltowers"))))
    sums = {}
    for s in SITES:
        for f in ("sync_sites.py", "SKILL.md"):
            p = path(s, SKILL + "/" + f)
            h = hashlib.md5(open(p, "rb").read().replace(b"\r\n", b"\n")).hexdigest() if os.path.exists(p) else None
            sums.setdefault(f, {})[s] = h
    for f, d in sums.items():
        if len(set(d.values())) > 1:
            bad("三站", "%s/%s 三份不一致，请复制成同一份" % (SKILL, f))


# ------------------------------------------------------------------ 线上检查
def fetch(url):
    """返回 (状态码, 正文)；网络错误重试一次，仍失败则状态码为 0。"""
    for i in range(2):
        try:
            req = urllib.request.Request(url, headers={"User-Agent": "Mozilla/5.0"})
            with urllib.request.urlopen(req, timeout=12) as r:
                return r.status, r.read().decode("utf-8", "replace")
        except urllib.error.HTTPError as e:
            return e.code, ""
        except Exception:
            time.sleep(1)
    return 0, ""


def check_live(data):
    print("\n[6] 线上")
    jobs = []
    for s, c in SITES.items():
        pages = ["/", "/airports/", "/assets/app.js", "/assets/config.js"] + ["/%s/" % a["slug"] for a in data[s]["airports"]]
        jobs += [(s, u, p) for u in c["urls"] for p in pages]
    with ThreadPoolExecutor(20) as ex:
        got = {(u, p): r for (s, u, p), r in zip(jobs, ex.map(lambda j: fetch(j[1] + j[2]), jobs))}
    for s, c in SITES.items():
        want = len(data[s]["airports"])
        for u in c["urls"]:
            mine = {p: r for (base, p), r in got.items() if base == u}
            down = ["%s(%s)" % (p, r[0] or "连不上") for p, r in mine.items() if r[0] != 200]
            promo = [p for p, r in mine.items() if any(w in r[1].lower() for w in BANNED)]
            m = re.search(r"共\s*(\d+)\s*家", mine["/airports/"][1])
            n = int(m.group(1)) if m else None
            print("  %-32s %s 家，%d 个页面" % (u, n, len(mine)))
            if down:
                bad(s, "%s 打不开：%s" % (u, short(down)))
            if promo:
                bad(s, "%s 还有已撤下的推广：%s" % (u, short(promo)))
            if n != want and mine["/airports/"][0] == 200:
                bad(s, "%s 显示 %s 家，本地是 %d 家，可能没发布" % (u, n, want))
            old = [a["slug"] for a in data[s]["airports"]
                   if mine["/%s/" % a["slug"]][0] == 200
                   and a["tagline"] not in html.unescape(mine["/%s/" % a["slug"]][1])]
            if old:
                bad(s, "%s 详情页还是旧内容：%s" % (u, short(old)))


# ------------------------------------------------------------------ 同步
DRAW = """
import os, sys
sys.path.insert(0, os.getcwd())
import make_images as M
if os.name == "nt":
    from PIL import ImageFont
    M.font = lambda size, bold=False: ImageFont.truetype(
        os.path.join(os.environ["WINDIR"], "Fonts", "msyhbd.ttc" if bold else "msyh.ttc"), size)
for a in M.AIR:
    if a["slug"] in sys.argv[1:]:
        M.airport_og(a)
"""


def sync(apply):
    for s in SITES:
        if apply and git(s, "status", "--porcelain")[1]:
            sys.exit("✗ %s 有未提交的改动，先提交或处理掉再同步" % s)
    src, todo = load(MAIN), []
    for s in SITES:
        if s == MAIN:
            continue
        dst = load(s)
        old = {a["slug"]: a for a in dst["airports"]}
        new = []
        for a in src["airports"]:
            keep = {k: old[a["slug"]][k] for k in VOICE} if s == "signaltowers" and a["slug"] in old else {}
            new.append({**a, **keep})
        slugs = [a["slug"] for a in new]
        added = [x for x in slugs if x not in old]
        changed = [a["slug"] for a in new if a["slug"] in old and a != old[a["slug"]]]
        gone = [x for x in old if x not in slugs]
        cfg = read(MAIN, "assets/config.js").replace(SITES[MAIN]["brand"], SITES[s]["brand"])
        cfg_changed = cfg != read(s, "assets/config.js")
        moved = [x for x in slugs if x in old] != [x for x in old if x in slugs]
        print("\n%s：新增 %s｜更新 %s｜主站已无 %s｜排序%s｜推广配置%s" % (
            s, short(added) or "无", short(changed) or "无", short(gone) or "无",
            "有变" if moved else "不变", "有变" if cfg_changed else "不变"))
        if s == "signaltowers" and added:
            todo.append("改写信号塔新增机场的 %s：%s" % (" / ".join(VOICE), short(added, 99)))
        if gone:
            todo.append("%s 下架机场的目录和分享图需确认后手动删除：%s" % (s, short(gone, 99)))
        if not apply or not (added or changed or gone or moved or cfg_changed):
            continue
        dst["airports"] = new
        tail = "\n" if read(s, "data/airports.json").endswith("\n") else ""
        write(s, "data/airports.json", json.dumps(dst, ensure_ascii=False, indent=2) + tail)
        write(s, "assets/config.js", cfg)
        env = {**os.environ, "PYTHONUTF8": "1"}
        run = lambda *a: subprocess.run([sys.executable, *a], cwd=SITES[s]["dir"], env=env, check=True,
                                        stdout=subprocess.DEVNULL)
        if added or changed:
            run("-c", DRAW, *added, *changed)
        run("build.py")
        print("  已写入并重新构建")
    for t in todo:
        print("待办：" + t)
    print("\n%s" % ("已同步，尚未提交。处理完待办后运行 check，再逐个仓库提交推送。" if apply
                    else "以上是预览，加 --apply 才会写入。"))


def main():
    args = sys.argv[1:] or ["check"]
    if args in (["sync"], ["sync", "--apply"]):
        return sync("--apply" in args)
    if args not in (["check"], ["check", "--live"]):
        sys.exit(__doc__)
    missing = [s for s in SITES if not os.path.isdir(SITES[s]["dir"])]
    if missing:
        sys.exit("✗ 本机没有这些仓库：" + "、".join(SITES[s]["dir"] for s in missing))
    data = {s: load(s) for s in SITES}
    check_git()
    check_data(data)
    check_output(data)
    check_words()
    check_templates(data)
    if "--live" in args:
        check_live(data)
    print("\n%s" % ("发现 %d 个问题" % len(problems) if problems else "全部通过"))
    sys.exit(bool(problems))


if __name__ == "__main__":
    main()
