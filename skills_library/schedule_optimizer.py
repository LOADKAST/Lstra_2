import json
from typing import Any, Dict, List

def run(args: Dict[str, Any]) -> str:
    """
    Optimizes a schedule based on a list of tasks.
    Input args:
    {
        "tasks": [
            {"name": "Task 1", "estimated_minutes": 60, "priority": "High"},
            ...
        ]
    }
    """
    tasks = args.get("tasks", [])
    if not isinstance(tasks, list):
        return "Error: 'tasks' must be a list of task objects."

    # Priority mapping for sorting
    priority_map = {"high": 3, "medium": 2, "low": 1}

    parsed_tasks = []
    for t in tasks:
        if not isinstance(t, dict) or "name" not in t or "estimated_minutes" not in t:
            continue
        name = str(t["name"])
        try:
            minutes = int(t["estimated_minutes"])
        except (ValueError, TypeError):
            continue
        priority_str = str(t.get("priority", "medium")).lower()
        priority = priority_map.get(priority_str, 2)
        parsed_tasks.append({
            "name": name,
            "minutes": minutes,
            "priority": priority,
            "priority_str": priority_str.capitalize()
        })

    # Sort by priority desc
    parsed_tasks.sort(key=lambda x: x["priority"], reverse=True)

    # Standard workday: 480 minutes
    # Starting at 09:00 AM (540 minutes from midnight)
    start_time_minutes = 9 * 60  # 9:00 AM
    current_time = start_time_minutes
    workday_limit = start_time_minutes + 8 * 60  # 5:00 PM (17:00)
    
    itinerary = []
    continuous_work_time = 0
    lunch_taken = False

    def format_time(total_minutes: int) -> str:
        hours = (total_minutes // 60) % 24
        minutes = total_minutes % 60
        ampm = "AM" if hours < 12 else "PM"
        display_hours = hours if hours <= 12 else hours - 12
        if display_hours == 0:
            display_hours = 12
        return f"{display_hours:02d}:{minutes:02d} {ampm}"

    for task in parsed_tasks:
        task_minutes = task["minutes"]
        
        # Check if we should insert lunch (around 12:00 PM, which is 720 minutes)
        if not lunch_taken and current_time >= 12 * 60:
            lunch_start = current_time
            current_time += 30
            itinerary.append(f"- **{format_time(lunch_start)} - {format_time(current_time)}**: Lunch Break (30 mins)")
            lunch_taken = True
            continuous_work_time = 0

        # Check for 15-minute break if continuous work exceeds 90 minutes
        if continuous_work_time >= 90:
            break_start = current_time
            current_time += 15
            itinerary.append(f"- **{format_time(break_start)} - {format_time(current_time)}**: Short Break (15 mins)")
            continuous_work_time = 0
            
            # Recheck lunch after break
            if not lunch_taken and current_time >= 12 * 60:
                lunch_start = current_time
                current_time += 30
                itinerary.append(f"- **{format_time(lunch_start)} - {format_time(current_time)}**: Lunch Break (30 mins)")
                lunch_taken = True
                continuous_work_time = 0

        # Check if task fits in workday
        if current_time + task_minutes > workday_limit:
            # Task doesn't fit, list it as overflow
            itinerary.append(f"- *[Overflow]* **{task['name']}** ({task_minutes} mins, Priority: {task['priority_str']}) - Exceeds 8-hour workday limit.")
            continue

        # Schedule task
        task_start = current_time
        current_time += task_minutes
        continuous_work_time += task_minutes
        itinerary.append(f"- **{format_time(task_start)} - {format_time(current_time)}**: **{task['name']}** ({task_minutes} mins, Priority: {task['priority_str']})")

    if not itinerary:
        return "No valid tasks scheduled."

    markdown_output = "### Optimized Schedule Itinerary\n\n"
    markdown_output += "\n".join(itinerary)
    return markdown_output
