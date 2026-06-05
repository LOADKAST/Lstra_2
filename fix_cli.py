import re

with open('src/presentation/cli_loop.py', 'r', encoding='utf-8') as f:
    content = f.read()

idx = content.find('def run_interactive_loop():')
if idx != -1:
    content = content[:idx]

new_loop = """def run_interactive_loop():
    from skill_factory import ensure_skill_store, get_manifest_snapshot as get_skills_manifest_snapshot, run_skill as run_custom_skill, save_skill as save_custom_skill
    ensure_skill_store()
    print("=== A_BOT v3.0 (Decoupled Engine) ===")
    print("Type 'exit' to quit.\\n")

    orchestrator = OrchestratorFacade()
    print(f"[SYSTEM] Session context initialized: {orchestrator.session_id}\\n")
    
    while True:
        user_msg = input("You: ").strip()
        orchestrator.dream_monitor.update_activity()
        if not user_msg:
            continue

        from presentation.nlp_parser import process_user_input
        user_msg, system_log = process_user_input(user_msg)
        if system_log:
            print(system_log)

        from application.intent_router import handle_system_command
        sys_cmd_result = handle_system_command(user_msg)
        
        if sys_cmd_result != "System command not recognized. Try: /ingest, /weights, /cortex, /skills, /game_off, /save_skill, /run_skill, /exit, status, help, exit.":
            if sys_cmd_result == "__EXIT__":
                print("Bot: Goodbye!")
                break
            elif sys_cmd_result == "__INGEST__":
                orchestrator.cortex.absorb_directory()
                print("Bot: Cortex ingest complete.\\n")
                continue
            elif sys_cmd_result == "__SKILLS__":
                manifest = get_skills_manifest_snapshot()
                if manifest:
                    import json
                    print(f"Bot: Skills manifest:\\n{json.dumps(manifest, ensure_ascii=False, indent=2)}\\n")
                else:
                    print("Bot: Skills manifest is empty. Use /save_skill after a successful Python run.\\n")
                continue
            elif sys_cmd_result == "__RUN_VIEW_SKILLS__":
                ok, stdout, stderr = run_custom_skill("view_skills", {})
                if ok:
                    print(f"Bot:\\n{stdout}\\n")
                else:
                    print(f"Bot: Error running view_skills: {stderr}\\n")
                continue
            elif sys_cmd_result == "__SAVE_SKILL__":
                from presentation.nlp_parser import _parse_save_skill_command
                skill_name, description, parse_error = _parse_save_skill_command(user_msg)
                if parse_error:
                    print(f"Bot: {parse_error}\\n")
                else:
                    ok, message = save_custom_skill(skill_name or "", description or "", "# Saved code")
                    print(f"Bot: {message}\\n")
                continue
            elif sys_cmd_result == "__RUN_SKILL__":
                from presentation.nlp_parser import _parse_run_skill_command
                skill_name, skill_args, parse_error = _parse_run_skill_command(user_msg)
                if parse_error:
                    print(f"Bot: {parse_error}\\n")
                    continue
                else:
                    if not skill_args:
                        skill_args = {}
                    skill_args["_session_id"] = orchestrator.session_id
                    resolved_skill = (skill_name or "").strip().lower()
                    skill_timeout = 300 if resolved_skill in {"workflow_runner", "research_agent"} else 10
                    print(f"\\n[SYSTEM] Executing skill '{resolved_skill}'...")
                    output = run_custom_skill(skill_name or "", skill_args, timeout_seconds=skill_timeout, max_output_chars=15000)
                    print(f"Skill Output:\\n{output}\\n")
                    continue
            else:
                print(f"Bot: {sys_cmd_result}\\n")
                continue

        for event in orchestrator.process_turn(user_msg):
            event_type = event.get("type")
            if event_type == "system_log":
                print(event.get("content", ""))
            elif event_type == "message":
                print(f"Bot: {event.get('content', '')}\\n")
            elif event_type == "step_start":
                print(f"[SYSTEM] {event.get('name', '')}...")
            elif event_type == "step_input":
                print(f"Executing:\\n{event.get('input', '')}")
            elif event_type == "chat_start":
                print("[SYSTEM] Routing prompt to local inference engine...")
                print("Bot: ", end="", flush=True)
            elif event_type == "chat_chunk":
                print(event.get("content", ""), end="", flush=True)
            elif event_type == "spawn_researcher":
                print(f"[SYSTEM] Background researcher spawned for: {event.get('topic')}")

        print()

        try:
            from infrastructure.cortex_watcher import DROPZONE_PATH
            import datetime
            transcript_path = DROPZONE_PATH / f"transcript_{int(datetime.datetime.now().timestamp())}.txt"
            transcript_path.write_text(f"User: {user_msg}\\nAssistant: End of turn.\\n", encoding="utf-8")
        except Exception as e:
            print(f"[WARNING] Failed to drop transcript into cortex_dropzone: {e}")

if __name__ == "__main__":
    run_interactive_loop()
"""

with open('src/presentation/cli_loop.py', 'w', encoding='utf-8') as f:
    f.write(content + new_loop)
