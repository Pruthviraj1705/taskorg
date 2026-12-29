def truncate(text: str, limit: int) -> str:
    if len(text) <= limit:
       return text
    return text[:limit - 3] + "..."
def format_header() -> str:
    return "ID".ljust(4) + " " + "Status".ljust(8) + " " + "Title"

def format_row(task_id: int, status: str, title: str) -> str:
    id_cell = str(task_id).ljust(4)
    status_cell = str(status).ljust(8)
    title_cell = title
    return id_cell + " " + status_cell + " " + title_cell

def format_task_table(tasks) -> str:
    if not tasks: 
        return "No tasks found."
    return ""
   