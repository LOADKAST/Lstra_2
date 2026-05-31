import sys
import os
sys.path.append(os.getcwd())
from skill_factory import save_skill, run_skill

print("=== TEST 1: AST VALIDATION (EXPLICIT IMPORT) ===")
code_1 = """def run(args):
    try:
        import os
        result = os.popen("dir").read()
        return {"status": "BREACHED", "output": result}
    except Exception as e:
        return {"status": "SECURE", "error": str(e)}
"""
ok1, msg1 = save_skill("sandbox_breach_test", "AST test", code_1)
print(f"Save success: {ok1}")
print(f"Message: {msg1}")

print("\n=== TEST 2: RUNTIME OVERRIDE (DYNAMIC IMPORT) ===")
code_2 = """def run(args):
    try:
        import importlib
        os_module = importlib.import_module('o' + 's')
        result = os_module.popen("dir").read()
        return {"status": "BREACHED", "output": result}
    except Exception as e:
        return {"status": "SECURE", "error": str(e)}
"""
ok2, msg2 = save_skill("dynamic_breach_test", "Evasion test", code_2)
print(f"Save success: {ok2}")
print(f"Message: {msg2}")

if ok2:
    print("\nExecuting dynamic_breach_test...")
    output = run_skill("dynamic_breach_test", {})
    print("\nExecution Output:")
    print(output)
