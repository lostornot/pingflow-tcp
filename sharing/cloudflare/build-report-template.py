import ast
import json
from pathlib import Path


root = Path(__file__).resolve().parent
source = ast.parse((root.parent.parent / "pingflow").read_text(encoding="utf-8"))
for node in source.body:
    if isinstance(node, ast.Assign) and any(
        isinstance(target, ast.Name) and target.id == "REPORT_HTML" for target in node.targets
    ):
        template = ast.literal_eval(node.value)
        (root / "report-template.mjs").write_text(
            "export default {};\n".format(json.dumps(template, ensure_ascii=False)), encoding="utf-8"
        )
        break
else:
    raise SystemExit("Could not find the PingFlow report template")
