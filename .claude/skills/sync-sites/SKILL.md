---
name: sync-sites
description: 三个机场站（air-rem / air-xvc / 信号塔 signaltowers，即 555734.xyz、air-xvc.github.io、555736.xyz）的同步与检查。新增、更新、下架机场，改推广链接，加或撤推广位之后都要用。触发词：同步三站、同步检查、三站一致吗、漏同步、推广没删掉、线上没更新、机场数量不一致、sync-sites。
---

# 三站同步与检查

| 站 | 本地目录 | 线上 |
| --- | --- | --- |
| **air-rem（主站）** | `F:/Github_Application_air-rem/air-rem.github.io` | air-rem.github.io、555734.xyz |
| air-xvc | `F:/Github_Application_air-xvc/air-xvc.github.io` | air-xvc.github.io |
| signaltowers（信号塔） | `F:/Github_Application_signaltowers/signaltowers.github.io` | 555736.xyz、signaltowers.github.io |

三个仓库各放一份内容相同的本 skill，改了要复制到另外两个，`check` 会核对。

## 命令（在任一仓库根目录运行）

```bash
S=.claude/skills/sync-sites/sync_sites.py
python $S check           # 本地检查
python $S check --live    # 加查线上全部页面
python $S sync            # 预览同步内容，不写文件
python $S sync --apply    # 写入、画分享图、重新构建；不提交、不推送
```

## 流程

1. 先在主站 air-rem 改好数据并构建、提交。机场事实、排序、推广链接都以主站为准。
2. `sync` 看预览，没问题再 `sync --apply`。
3. 处理脚本列出的待办。信号塔新增的机场要改写 `tagline`、`verdict`、`scene`：第一人称老司机口吻，直说缺点，只用主站已有的事实，不编造实测。改完在信号塔重新 `python build.py`，并重画该机场的分享图（图上印有 tagline）。
4. `check`，此时只应剩「未提交」一类的问题。
5. 用户同意后，逐个仓库提交并推送到 `main`，会自动部署。
6. 等部署完成（约 1–3 分钟）再 `check --live`，全部通过才算完成。

## 规则

- **脚本不同步模板**（`build.py`、`app.js`、`style.css`、`index.html`）。air-xvc 照搬主站，只换 `AIRREM→AIRXVC`、`air-rem→air-xvc`；信号塔是独立改版，要手工移植。
- 不要把 air-rem 的 `.github/` 复制到别的仓库，工作流写死发布到 air-rem 项目。
- **撤推广必须三个站都撤**，并把关键词加进脚本的 `BANNED`，以后再出现就会报错。
- 信号塔构建时会抓取博客 RSS 放进侧栏，博客里的推广文章可能因此回到站上。`build.py` 的 `_wp_items` 已过滤 Leonis，撤其他推广时要一起加。
