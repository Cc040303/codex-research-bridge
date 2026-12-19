"""Account-backed preflight for Codex CLI and MCP. No prompt or login data on disk."""
import json
import re
import subprocess as sp
import sys
from threading import Timer


def identifier(s):
    return isinstance(s, str) and re.fullmatch(r"[A-Za-z0-9][A-Za-z0-9_./:+-]*", s)


def label(s):
    return " ".join("".join(c for c in str(s or "") if c.isprintable()).split())[:200]


def normalize(rows):
    models = {}
    for row in rows:
        name = row.get("model")
        if row.get("hidden") or not identifier(name):
            continue
        efforts = [i["reasoningEffort"] for i in row.get("supportedReasoningEfforts", [])
                   if identifier(i.get("reasoningEffort"))]
        if not efforts:
            if identifier(row.get("defaultReasoningEffort")):
                efforts = [row["defaultReasoningEffort"]]
            else:
                continue
        tiers = {"default": {"id": "default", "name": "标准 / Standard", "description": ""}}
        for t in row.get("serviceTiers") or []:
            key = t.get("id")
            if identifier(key):
                tiers[key] = dict(id=key, name=label(t.get("name")) or key,
                                  description=label(t.get("description")))
        for key in row.get("additionalSpeedTiers") or []:
            if key == "fast" and "priority" in tiers:
                continue
            if identifier(key):
                tiers.setdefault(key, dict(id=key, name=key, description=""))
        models[name] = dict(model=name, name=label(row.get("displayName")) or name,
                            efforts=efforts, tiers=list(tiers.values()))
    if not models:
        raise ValueError("No selectable models. Check the current Codex login and CLI version.")
    return list(models.values())


def discover(cmd, root, profile=None):
    args = cmd + (["-p", profile] if profile else []) + ["app-server", "--listen", "stdio://"]
    with sp.Popen(args, cwd=root, stdin=sp.PIPE, stdout=sp.PIPE, stderr=sp.DEVNULL) as proc:
        timer = Timer(20, proc.kill)
        timer.daemon = True
        timer.start()

        def call(number, method, params):
            request = dict(method=method, params=params)
            if number:
                request["id"] = number
            proc.stdin.write((json.dumps(request) + "\n").encode())
            proc.stdin.flush()
            if not number:
                return
            for line in proc.stdout:
                response = json.loads(line)
                if response.get("id") == number and "method" not in response:
                    if not isinstance(response.get("result"), dict):
                        raise ValueError(f"Codex {method} failed. Check login, profile and CLI version.")
                    return response["result"]
            raise ValueError("Model lookup stopped or timed out. No task started.")

        try:
            call(1, "initialize", {"clientInfo":{"name":"research_bridge","version":"2.0"},
                                   "capabilities":{"experimentalApi":True}})
            call(None, "initialized", {})
            account = call(2, "account/read", {"refreshToken":False})
            if not account.get("account"):
                raise ValueError("Sign in to your own Codex CLI first using codex login.")
            rows, cursor = [], None
            for page in range(100):
                data = call(3+page, "model/list", {"includeHidden":False, "cursor":cursor})
                rows.extend(data.get("data", []))
                cursor = data.get("nextCursor")
                if not cursor:
                    return normalize(rows)
            raise ValueError("Incomplete Codex model catalog. No task started.")
        except (OSError, KeyError, AttributeError, TypeError, json.JSONDecodeError) as exc:
            raise ValueError("Cannot read Codex account options. Check login and CLI compatibility.") from exc
        finally:
            timer.cancel()
            try:
                proc.stdin.close()
                proc.wait(timeout=2)
            except (OSError, sp.TimeoutExpired):
                proc.kill()


def ask(title, options):
    print("\n"+title, file=sys.stderr)
    for n, (key, desc) in enumerate(options, 1):
        print(f"  {n}. {key}  {desc}", file=sys.stderr)
    while True:
        print("输入编号或选项名称，q 取消 > ", end="", file=sys.stderr, flush=True)
        try:
            s = input().strip()
        except (EOFError, KeyboardInterrupt):
            s = "q"
        if s.lower() in ("q", "quit", "cancel"):
            raise ValueError("已取消，未启动 Codex 任务。")
        for n, (key, _) in enumerate(options, 1):
            if s in (str(n), key):
                return key


def choose(models, model, effort, tier, confirmed, interactive):
    def need(reason):
        return dict(ok=False, selection_required=True, models=models, error=reason,
                    action="Ask the user for model, effort and tier. Pass confirmed=true only after their choice.")
    if interactive and not confirmed:
        model = model or ask("1/3 选择当前账号的模型", [(m["model"],m["name"]) for m in models])
    item = next((m for m in models if m["model"] == model), None)
    if item is None:
        return need("Select an available model.")
    if interactive and not confirmed:
        effort = effort or ask("2/3 选择思考强度", [(e,"") for e in item["efforts"]])
    if effort not in item["efforts"]:
        return need("Select a supported reasoning effort for this model.")
    choices = {t["id"]:t for t in item["tiers"]}
    if interactive and not confirmed:
        tier = tier or ask("3/3 选择速率（快速模式可能增加额度消耗）",
                           [(k,t["name"]+" "+t["description"]) for k,t in choices.items()])
    if tier == "fast" and "priority" in choices and "fast" not in choices:
        tier = "priority"
    if tier not in choices:
        return need("Select a supported speed for this model.")
    if interactive and not confirmed:
        option = choices[tier]
        ask(f"确认本次使用 {model} / {effort} / {option['name']} {option['description']}？",
            [("y","确认运行")])
        confirmed = True
    if not confirmed:
        return need("User confirmation required before running Codex.")
    return dict(ok=True, selection=dict(model=model, effort=effort, tier=tier))
