from __future__ import annotations
import hashlib, json, os, re, sqlite3, time
from pathlib import Path

REPO = Path(r"C:\srv\realyu-newapi-rebased-20261218")
LAB = REPO / "lab"
STAGE = REPO / ".lab" / "staging-plugin-acceptance-20261219"
TASK_LIST = json.loads((STAGE / "task_list.json").read_text(encoding="utf-8"))
DRY = json.loads((STAGE / "dryrun_results.json").read_text(encoding="utf-8"))
DRY_BY_KEY = {x["key"]: x for x in DRY["results"]}
DB = STAGE / "new-api.db"
if not DB.exists() or DB.stat().st_size < 1000000:
    DB = LAB / "dc9-migration-baseline-20261219.db"

def sha256(path: Path) -> str:
    h = hashlib.sha256()
    with path.open("rb") as f:
        for chunk in iter(lambda: f.read(1024 * 1024), b""):
            h.update(chunk)
    return h.hexdigest()

def short_text(s, n=180):
    s = str(s or "").replace("\n", " ").replace("|", "\\|")
    return s if len(s) <= n else s[: n - 1] + "…"

def protocol_text(meta):
    protocols = meta.get("protocols") or []
    out = []
    for p in protocols:
        if isinstance(p, str):
            out.append(p)
        elif isinstance(p, dict):
            name = p.get("name", "")
            supports = p.get("supports") or []
            out.append(name + ("(" + ",".join(supports) + ")" if supports else ""))
    return ", ".join(out) or "request hooks"

def request_hooks(key):
    p = REPO / "plugins" / "tasks" / key / "plugin.js"
    if not p.exists(): return ""
    s = p.read_text(encoding="utf-8")
    names = []
    for name in ("request", "ingress", "outbound", "egress", "reply", "validateConfig"):
        if re.search(r"export\s+function\s+" + re.escape(name), s): names.append(name)
    return "/".join(names)

def channel_counts(c, meta):
    models = set(meta.get("models") or [])
    types = meta.get("channelTypes")
    hits = []
    for cid, ctype, status, raw_models in c.execute("select id,type,status,models from channels"):
        cm = {x.strip() for x in (raw_models or "").split(",") if x.strip()}
        # New API host channels are type 60. Plugins with no channelTypes
        # declare host protocol ownership and are counted only there.
        if not models or not (cm & models):
            continue
        if types:
            if ctype not in types: continue
        elif ctype != 60:
            continue
        hits.append((cid, ctype, status, cm & models))
    active = [x for x in hits if x[2] == 1]
    active_models = sorted(set().union(*(x[3] for x in active))) if active else []
    inactive_models = sorted(set().union(*(x[3] for x in hits if x[2] != 1))) if any(x[2] != 1 for x in hits) else []
    return len(hits), len(active), active_models, inactive_models

def trace_summary(path, expected_plugin):
    if not path.exists(): return {"status": "not_run", "detail": "没有真实冒烟工件"}
    x = json.loads(path.read_text(encoding="utf-8"))
    submit = x.get("submit") or {}
    polls = x.get("polls") or []
    completed = any(((p.get("body") or {}).get("status") == "completed") for p in polls)
    content = x.get("content") or {}
    content_http = content.get("http")
    leak = x.get("supplier_leak") or []
    if submit.get("http") == 200 and completed and content_http == 200 and not leak:
        return {"status": "PASS", "detail": f"提交、轮询、内容下载均成功，脱敏扫描 0 项"}
    if submit.get("http") == 200 and completed and not leak:
        return {"status": "PARTIAL", "detail": f"提交和任务完成成功，内容下载 HTTP {content_http}，脱敏扫描 0 项"}
    return {"status": "FAIL", "detail": f"submit={submit.get('http')} completed={completed} content={content_http} leak={len(leak)}"}

conn = sqlite3.connect(DB)
rows = []
for item in TASK_LIST["data"]:
    meta = item.get("meta") or {}
    key = meta.get("key") or ""
    local_path = REPO / "plugins" / "tasks" / key / "plugin.js"
    current_hash = sha256(local_path) if local_path.exists() else ""
    served_hash = item.get("source_hash") or ""
    layer = "override" if item.get("source") == "override_over_factory" else "factory"
    declared = list(meta.get("models") or [])
    matched, active_count, active_models, inactive_models = channel_counts(conn, meta)
    dry = DRY_BY_KEY.get(key, {})
    primary = dry.get("primary") or {}
    is_request = not bool(declared)
    if is_request:
        dry_status = "PASS" if primary.get("success") is True else "FAIL"
        real_status = {"status":"SKIP","detail":"请求插件实例清单为空，未配置可执行的真实链路"}
    else:
        dry_status = "PASS" if primary.get("success") is True else "FAIL"
        if key == "realyu-video":
            real_status = trace_summary(STAGE / "real_smoke_pixverse_v7.json", key)
        elif key == "hailuo":
            real_status = trace_summary(STAGE / "real_smoke_hailuo.json", key)
        elif active_count == 0:
            real_status = {"status":"SKIP","detail":"声明模型在当前基线没有匹配的活动渠道"}
        else:
            real_status = {"status":"SKIP","detail":"有活动绑定，但本轮只对可安全复用的主链路做真实请求"}
    gaps = []
    if layer == "override" and current_hash and served_hash != current_hash:
        gaps.append("DB override hash 与当前工作树文件不一致")
    if is_request:
        gaps.append("无已配置实例，真实请求未覆盖")
    elif active_count == 0:
        gaps.append("当前基线无匹配活动渠道")
    if key == "hailuo":
        gaps.append("真实任务完成但 artifact 内容下载返回 502 artifact_request_rejected")
    if key == "realyu-video":
        gaps.append("需补测 responses stream/background、取消/重试与 remix 计费")
    rows.append({
        "key": key, "version": meta.get("version", ""), "source_layer": layer,
        "served_sha256": served_hash, "factory_sha256": current_hash,
        "api_version": meta.get("apiVersion"), "fetch_mode": meta.get("fetchMode") or "request",
        "upstreams": ",".join(meta.get("upstreams") or []) or "request-host",
        "protocols": protocol_text(meta) if declared else request_hooks(key),
        "declared_model_count": len(declared), "declared_models": declared,
        "matched_channels": matched, "active_channels": active_count,
        "active_models": active_models, "inactive_models": inactive_models,
        "runtime": item.get("runtime_status"), "enabled": bool(item.get("enabled")), "active": bool(item.get("active")),
        "dry_run": dry_status, "real_smoke": real_status["status"], "real_detail": real_status["detail"],
        "gap": "; ".join(gaps) if gaps else "-",
    })

# Facts from the isolated run, keeping credentials and upstream URLs out.
runtime = json.loads((STAGE / "runtime.json").read_text(encoding="utf-8"))
request_instances = json.loads((STAGE / "request_instances.json").read_text(encoding="utf-8"))
version_fingerprint = {
    "candidate_binary": str(REPO / ".lab" / "new-api-dc9-history-candidate.exe"),
    "candidate_sha256": "441A5FA7335AE3BBFC96142B538243E314FC869205E20410DEDDBC3015BC6343",
    "task_runtime": runtime.get("data", {}),
    "request_plugin_instances": len((request_instances.get("data") or {}).get("instances") or []),
    "generated_at": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()),
}
report = {
    "fingerprint": version_fingerprint,
    "rows": rows,
    "global_gaps": [
        "Task Plugin API v1 仍处于官方文档标注的 unreleased 状态，不能只凭 apiVersion=1 判定兼容",
        "本次真实请求只覆盖了当前有活动路由的 RealYu Video 与 Hailuo，其余插件保留为未联通状态",
        "Host 当前显式协议为 openai_responses、openai_video、openai_image，Files、Batches、Fine-tunes 等能力未纳入这套 task host 验收",
        "真实冒烟使用隔离数据库副本与本地候选二进制，不能替代公网入口和正式生产节点回归",
    ],
}
(LAB / "REALYU-PLUGIN-ACCEPTANCE-MATRIX-20261219.json").write_text(json.dumps(report, ensure_ascii=False, indent=2), encoding="utf-8")

md = []
md.append("# RealYu New API 插件验收矩阵（2026-12-19）")
md.append("")
md.append("本表来自隔离数据库副本和本地候选二进制。源码哈希是 SHA-256，`served_sha256` 是运行时实际服务的版本，`factory_sha256` 是当前工作树文件版本。报告不包含 API Key、渠道密钥、上游地址或签名 URL。")
md.append("")
md.append("## 运行指纹")
md.append("")
md.append(f"- 候选二进制 SHA-256 `{version_fingerprint['candidate_sha256']}`")
md.append(f"- Task Plugin runtime generation `{(runtime.get('data') or {}).get('current_generation')}`，重建状态 `{((runtime.get('data') or {}).get('last_rebuild') or {}).get('status')}`，插件错误数 `{((runtime.get('data') or {}).get('last_rebuild') or {}).get('plugin_error_count')}`")
md.append(f"- 请求插件已配置实例 `{version_fingerprint['request_plugin_instances']}`")
md.append("")
md.append("## 总验收表")
md.append("")
md.append("| 插件 | 版本 | 服务层 | served SHA-256 | 协议/请求钩子 | 上游类型 | 声明模型数 | 匹配渠道 / 活跃 | dry-run | 真实冒烟 | 缺口 |")
md.append("|---|---:|---|---|---|---|---:|---:|---|---|---|")
for r in rows:
    md.append("| {} | {} | {} | `{}` | {} | {} | {} | {} / {} | {} | {} | {} |".format(
        r["key"], r["version"], r["source_layer"], r["served_sha256"], short_text(r["protocols"], 150),
        r["upstreams"], r["declared_model_count"], r["matched_channels"], r["active_channels"],
        r["dry_run"], r["real_smoke"], short_text(r["gap"], 240)))
md.append("")
md.append("## Hash 漂移")
md.append("")
for r in rows:
    if r["served_sha256"] != r["factory_sha256"]:
        md.append(f"- `{r["key"]}` served `{r["served_sha256"]}`，工作树 factory `{r["factory_sha256"]}`")
md.append("")
md.append("## 模型绑定表")
md.append("")
md.append("| 插件 | 声明模型数 | 活跃路由模型 | 非活跃匹配模型 | 活跃渠道数 |")
md.append("|---|---:|---|---|---:|")
for r in rows:
    md.append("| {} | {} | {} | {} | {} |".format(r["key"], r["declared_model_count"], short_text(", ".join(r["active_models"]) or "—", 240), short_text(", ".join(r["inactive_models"]) or "—", 180), r["active_channels"]))
md.append("")
md.append("## dry-run 结果")
md.append("")
md.append("- 18/18 插件的可调用钩子通过。任务插件调用 `extractUsage`，请求插件调用 `/api/request_plugin/dry_run`。`meta` 是 manifest 对象而非函数，因此不把它作为失败项。")
md.append("- Hailuo 首次夹具使用 480p，被插件自身约束拒绝，改为 768p 后通过。这属于测试夹具修正，不是运行时失败。")
md.append("")
md.append("## 真实冒烟结果")
md.append("")
md.append("- `realyu-video / pixverse-v7` 通过。提交、轮询、完成态和 `video/mp4` 内容下载均为 200，任务状态 SUCCESS，usage facts 为 4 秒，结算状态 settled。首次带 `size=720x1280` 的请求因与 480p 冲突返回 400，未计入通过样本，随后省略 size 重跑成功。")
md.append("- `hailuo / MiniMax-H3` 部分通过。提交、轮询、完成态和结算均成功，5 秒 768P 任务进入 SUCCESS，但内容下载返回通用 `502 artifact_request_rejected`。这是当前明确的发布阻塞项。")
md.append("- 其他任务插件没有匹配活动渠道，未发送真实请求。请求插件没有配置实例，未发送真实请求。")
md.append("- 下游 JSON、任务状态和媒体响应的脱敏扫描未发现密钥、签名 URL 或供应商地址。Hailuo 的 artifact 错误也只返回通用错误码。")
md.append("")
md.append("## 当前缺口")
for g in report["global_gaps"]:
    md.append("- " + g)
md.append("- `realyu-video` 当前运行的是数据库 override，服务哈希与工作树 `plugin.js` 哈希不同。发布前必须决定是回读 override 作为正式源码，还是重新发布工作树版本，并重新跑一轮验收。")
md.append("- Hailuo 的 H3 artifact 下载链路需要修复或明确网关代理策略，修复后要复测成功、失败、流式事件和文件下载。")
md.append("")
md.append("## 验收判定")
md.append("")
md.append("**当前不能判定为全量安全可发布。** New API 原生插件 Host、dry-run、RealYu Video 的 Type-60 真实链路和结算链路已被实测。Hailuo artifact 下载失败、工作树与数据库 override 漂移、其他插件缺少活动路由、请求插件缺少实例，以及 Files/Batches/Fine-tunes 等协议空白仍需处理。")
md.append("")
md.append("## 参考")
md.append("")
md.append("- [New API](https://github.com/QuantumNous/new-api)")
md.append("- [New API official plugins](https://github.com/QuantumNous/new-api-plugins)")
md.append("- [Task Plugin API v1](https://github.com/QuantumNous/new-api-plugins/blob/main/docs/plugin-api/v1.md)")
md.append("- [Task Plugin API README](https://github.com/QuantumNous/new-api-plugins/blob/main/docs/plugin-api/README.md)")
(LAB / "REALYU-PLUGIN-ACCEPTANCE-MATRIX-20261219.md").write_text("\n".join(md) + "\n", encoding="utf-8")
print(LAB / "REALYU-PLUGIN-ACCEPTANCE-MATRIX-20261219.md")
