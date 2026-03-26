import json
from .provider import client
from .config import WORKDIR, TOKEN_THRESHOLD
from .compression import estimate_tokens, microcompact, auto_compact
from .tools import TODO, BG, BUS, TOOL_HANDLERS, TOOLS, SKILLS


SYSTEM = f"""You are a coding agent at {WORKDIR}. Use tools to solve tasks.
Prefer task_create/task_update/task_list for multi-step work. Use TodoWrite for short checklists.
Use task for subagent delegation. Use load_skill for specialized knowledge.
Skills: {SKILLS.descriptions()}"""


def agent_loop(messages: list):
    rounds_without_todo = 0
    while True:
        microcompact(messages)
        if estimate_tokens(messages) > TOKEN_THRESHOLD:
            print("[auto-compact triggered]")
            messages[:] = auto_compact(messages)
        notifs = BG.drain()
        if notifs:
            txt = "\n".join(f"[bg:{n['task_id']}] {n['status']}: {n['result']}" for n in notifs)
            messages.append({"role": "user", "content": f"<background-results>\n{txt}\n</background-results>"})
            messages.append({"role": "assistant", "content": "Noted background results."})
        inbox = BUS.read_inbox("lead")
        if inbox:
            messages.append({"role": "user", "content": f"<inbox>{json.dumps(inbox, indent=2)}</inbox>"})
            messages.append({"role": "assistant", "content": "Noted inbox messages."})
        response = client.create_message(
            messages=messages, system=SYSTEM,
            tools=TOOLS, max_tokens=8000,
        )
        if hasattr(response, 'assistant_content'):
            messages.append({"role": "assistant", "content": response.assistant_content})
        else:
            messages.append({"role": "assistant", "content": response.content})
        for block in response.content:
            if block.type == "text" and block.text:
                print(block.text)
        if response.stop_reason != "tool_use":
            return
        results = []
        used_todo = False
        manual_compress = False
        for block in response.content:
            if block.type == "tool_use":
                if block.name == "compress":
                    manual_compress = True
                handler = TOOL_HANDLERS.get(block.name)
                try:
                    output = handler(**block.input) if handler else f"Unknown tool: {block.name}"
                except Exception as e:
                    output = f"Error: {e}"
                print(f"> {block.name}: {str(output)[:200]}")
                messages.append({
                    "role": "tool",
                    "tool_call_id": block.id,
                    "content": str(output)
                })
                if block.name == "TodoWrite":
                    used_todo = True
        rounds_without_todo = 0 if used_todo else rounds_without_todo + 1
        if TODO.has_open_items() and rounds_without_todo >= 3:
            print("<reminder>Update your todos.</reminder>")
        if manual_compress:
            print("[manual compact]")
            messages[:] = auto_compact(messages)