"""Write the private page: one self-contained HTML file with styles, scripts and data inline."""
import json
import math
from datetime import datetime
from pathlib import Path

from .config import OUTPUT_HTML, WEB

STYLES = ["fonts.css", "style.css"]
SCRIPTS = ["vendor/d3.min.js", "charts.js", "app.js"]


def clean(value):
    """Replace NaN and infinities (not valid JSON) with None."""
    if isinstance(value, float) and not math.isfinite(value):
        return None
    if isinstance(value, dict):
        return {k: clean(v) for k, v in value.items()}
    if isinstance(value, list):
        return [clean(v) for v in value]
    return value


def render(data: dict, web: Path = WEB) -> str:
    template = (web / "index.html").read_text()
    styles = "\n".join((web / f).read_text() for f in STYLES)
    scripts = "\n".join(f"<script>\n{(web / f).read_text()}\n</script>" for f in SCRIPTS)
    payload = json.dumps(clean(data), ensure_ascii=False, allow_nan=False).replace("</", "<\\/")
    return (template.replace("/*STYLES*/", styles)
            .replace("<!--DATA-->", f"<script>const DATA = {payload};</script>")
            .replace("<!--SCRIPTS-->", scripts))


def write(data: dict, path: Path = OUTPUT_HTML) -> Path:
    data = {**data, "generated": datetime.now().astimezone().isoformat(timespec="minutes")}
    path.write_text(render(data), encoding="utf-8")
    return path
