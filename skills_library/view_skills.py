
def run(args: dict):
    try:
        from skill_factory import get_manifest_snapshot
        manifest = get_manifest_snapshot()
        
        if not manifest:
            return "No custom skills are currently registered in the system."
            
        output = ["=== REGISTERED SKILLS ==="]
        for name, data in manifest.items():
            desc = data.get("description", "No description provided.")
            success = data.get("success_count", 0)
            failure = data.get("failure_count", 0)
            output.append(f"• {name}")
            output.append(f"  Description: {desc}")
            output.append(f"  Telemetry: {success} successes | {failure} failures")
            output.append("")
            
        return "\n".join(output)
    except Exception as e:
        return f"Error retrieving skills: {e}"
