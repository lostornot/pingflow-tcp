import json
from pathlib import Path


root = Path(__file__).resolve().parent
template = (root / "report-v3.html").read_text(encoding="utf-8")
(root / "report-template.mjs").write_text(
    "export default {};\n".format(json.dumps(template, ensure_ascii=False)),
    encoding="utf-8",
)
