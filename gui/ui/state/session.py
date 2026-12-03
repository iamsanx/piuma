import json
from pathlib import Path

from gui.views.image_preview import ImagePreview

SESSION_KEY = "workspace/session"


def load_session(backend):
    try:
        state = json.loads(backend.value(SESSION_KEY, "", type=str))
    except (ValueError, TypeError, RecursionError):
        return None
    if not isinstance(state, dict) or state.get("version") != 1:
        return None
    if not isinstance(state.get("workspace"), str) or not isinstance(state.get("files"), list):
        return None
    files = []
    seen = set()
    for item in state["files"]:
        if not isinstance(item, dict) or not isinstance(item.get("path"), str) or not item["path"]:
            continue
        try:
            path = Path(item["path"]).resolve()
        except (OSError, ValueError):
            continue
        if path in seen:
            continue
        seen.add(path)
        entry = {"path": str(path), "encoding": item.get("encoding") if isinstance(item.get("encoding"), str) else None, "kind": "image" if item.get("kind") == "image" else "text"}
        for key in ("cursor", "anchor", "scroll_x", "scroll_y"):
            value = item.get(key, 0)
            entry[key] = max(0, min(value, 2**31 - 1)) if isinstance(value, int) else 0
        files.append(entry)
    active = state.get("active")
    try:
        active = str(Path(active).resolve()) if isinstance(active, str) and active else None
    except (OSError, ValueError):
        active = None
    return {"workspace": state["workspace"], "files": files, "active": active}


def save_session(backend, folder, tabs):
    files = []
    for index in range(tabs.count()):
        editor = tabs.widget(index)
        if editor.file is None:
            continue
        if isinstance(editor, ImagePreview):
            files.append({"path": str(editor.file.path), "kind": "image"})
            continue
        cursor = editor.textCursor()
        files.append({
            "path": str(editor.file.path), "encoding": editor.file.encoding,
            "cursor": cursor.position(), "anchor": cursor.anchor(),
            "scroll_x": editor.horizontalScrollBar().value(),
            "scroll_y": editor.verticalScrollBar().value(),
        })
    editor = tabs.currentWidget()
    state = {
        "version": 1, "workspace": str(folder), "files": files,
        "active": str(editor.file.path) if editor and editor.file else None,
    }
    backend.setValue(SESSION_KEY, json.dumps(state))
    backend.sync()


def clear_session(backend):
    backend.remove(SESSION_KEY)
    backend.sync()
