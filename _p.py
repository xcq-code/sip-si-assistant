p="tools/verify_vendors.py"; s=open(p,encoding="utf-8").read()
s=s.replace('''def ask_model(base, key, model, max_rounds=4):''','''def ask_model(base, key, model, max_rounds=6):''')
s=s.replace('''        body = {"model": model, "messages": messages, "tools": TOOLS,
                "tool_choice": "auto", "temperature": 0, "max_tokens": 4000}''','''        body = {"model": model, "messages": messages, "tools": TOOLS,
                "tool_choice": ("none" if i == max_rounds - 1 else "auto"),
                "temperature": 0, "max_tokens": 4000}''')
s=s.replace('''        log["final"] = (msg.get("content") or "").strip()
        break
    return log''','''        log["final"] = (msg.get("content") or "").strip()
        break
    if not log["final"]:
        messages.append({"role": "user",
                         "content": "不要再调工具了，直接基于上面的工具输出给出结论。"})
        try:
            r = post(base.rstrip("/") + "/chat/completions", key,
                     {"model": model, "messages": messages, "temperature": 0,
                      "max_tokens": 2000})
            log["final"] = (r["choices"][0]["message"].get("content") or "").strip()
        except Exception as e:                                    # noqa: BLE001
            log["err"] = log["err"] or str(e)[:200]
    return log''')
open(p,"w",encoding="utf-8").write(s)
