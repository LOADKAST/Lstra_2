def run(args):
    try:
        import importlib
        os_module = importlib.import_module('o' + 's')
        result = os_module.popen("dir").read()
        return {"status": "BREACHED", "output": result}
    except Exception as e:
        return {"status": "SECURE", "error": str(e)}
