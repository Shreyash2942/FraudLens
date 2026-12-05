"""Static publication-contract guard; this complements live reconciliation, not a general proof."""
from __future__ import annotations

import argparse
import ast
import json
from pathlib import Path
import re
import yaml

from analytics.models import load_models


ROOT = Path(__file__).resolve().parents[1]
CONTRACT = ROOT / "analytics/metric-contract.json"
FORBIDDEN_CALLS = {"divide", "div", "truediv", "floordiv", "pct_change", "mean", "average", "clip", "total_seconds"}


def audit_source(source: str, path: str, blocked: set[str]) -> list[dict]:
    tree = ast.parse(source)
    errors = []
    for node in ast.walk(tree):
        reason = None
        if isinstance(node, ast.BinOp) and isinstance(node.op, (ast.Div, ast.FloorDiv)):
            reason = "percentage_or_ratio_arithmetic_in_consumption_code"
        if isinstance(node, ast.BinOp) and isinstance(node.op, ast.Mult):
            if any(isinstance(part, ast.Constant) and part.value == 100 for part in (node.left, node.right)):
                reason = "percentage_scaling_in_consumption_code"
        if isinstance(node, ast.Call):
            name = node.func.attr if isinstance(node.func, ast.Attribute) else node.func.id if isinstance(node.func, ast.Name) else ""
            if name in FORBIDDEN_CALLS:
                reason = "unsupported_metric_transform"
            if any(keyword.arg == "normalize" and not (isinstance(keyword.value, ast.Constant) and keyword.value.value is False) for keyword in node.keywords):
                reason = "normalized_distribution_in_consumption_code"
        field = node.attr if isinstance(node, ast.Attribute) else node.slice.value if isinstance(node, ast.Subscript) and isinstance(node.slice, ast.Constant) else None
        if field in blocked:
            reason = "blocked_unqualified_metric_field"
        if reason:
            errors.append({"path": path, "line": node.lineno, "code": reason})
    return errors


def validate(root: Path = ROOT) -> dict:
    errors = []
    checked = set()
    try:
        contract = json.loads((root / "analytics/metric-contract.json").read_text(encoding="utf-8"))
        models = load_models(root / "analytics/gold-models.json")
        if contract["schema_version"] != 1 or set(contract["pages"]) != {"executive", "operations", "transactions"}:
            raise ValueError("Unsupported publication contract")
        ids = set()
        for page in contract["pages"].values():
            tree = ast.parse((root / page["module"]).read_text(encoding="utf-8"))
            declared = [node for node in tree.body if isinstance(node, ast.Assign)
                        and any(isinstance(target, ast.Name) and target.id == "FILTERS" for target in node.targets)]
            if declared and set(ast.literal_eval(declared[0].value)) != set(page["filters"]):
                raise ValueError("Presentation filters and governed grain contract differ")
            for metric in page["metrics"]:
                if metric["id"] in ids or metric["operation"] not in contract["allowed_operations"]:
                    raise ValueError("Invalid metric operation or identifier")
                ids.add(metric["id"])
                if not set(metric["fields"]) <= set(models[metric["model"]].columns):
                    raise ValueError("Metric source field is not in the reviewed registry")
        for model, relative in contract["model_sources"].items():
            path = (root / relative).resolve()
            if not path.is_relative_to((root / "dbt/models/gold").resolve()) or path.suffix != ".sql":
                raise ValueError("Invalid Gold source path")
            match = re.search(r"alias\s*=\s*['\"]([^'\"]+)['\"]", path.read_text(encoding="utf-8"))
            if not match or match.group(1) != models[model].alias:
                raise ValueError("Registry alias and dbt source differ")
        for model in ("kpi_daily_fraud_operations", "kpi_executive_periods", "kpi_portfolio_risk_snapshot"):
            if "fraudlens_pct(" not in (root / contract["model_sources"][model]).read_text(encoding="utf-8"):
                raise ValueError("KPI source no longer uses the shared macro")
        pending = ["analytics/app.py"]
        while pending:
            relative = pending.pop()
            if relative in checked:
                continue
            checked.add(relative)
            source = (root / relative).read_text(encoding="utf-8")
            errors.extend(audit_source(source, relative, set(contract["blocked_presentation_fields"])))
            for node in ast.walk(ast.parse(source)):
                if isinstance(node, ast.ImportFrom) and node.module and node.module.startswith("analytics."):
                    pending.append(node.module.replace(".", "/") + ".py")
                elif isinstance(node, ast.Import):
                    pending.extend(alias.name.replace(".", "/") + ".py" for alias in node.names if alias.name.startswith("analytics."))
        if not {page["module"] for page in contract["pages"].values()} <= checked:
            raise ValueError("A declared page is not reachable from the application")
        exposures = yaml.safe_load((root / "dbt/models/gold/gold_exposures.yml").read_text(encoding="utf-8"))["exposures"]
        exposures = {exposure["name"]: exposure for exposure in exposures}
        for page in contract["pages"].values():
            exposure = exposures[page["exposure"]]
            refs = {match.group(1) for dependency in exposure["depends_on"]
                    if (match := re.fullmatch(r"ref\(['\"]([^'\"]+)['\"]\)", dependency))}
            expected = {metric["model"] for metric in page["metrics"]}
            if refs != expected or exposure["url"] != "http://127.0.0.1:8501" or exposure["maturity"] != "low":
                raise ValueError("Exposure lineage or local portfolio boundary differs")
    except (OSError, ValueError, KeyError, SyntaxError, TypeError):
        errors.append({"code": "publication_contract_or_source_invalid"})
    return {"valid": not errors, "files_checked": len(checked), "errors": errors,
            "scope": "reachable analytics consumption modules; validators excluded because not imported by the app",
            "limitation": "Static guards cover known dangerous patterns; live dbt tests and review establish actual metric parity."}


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--report", type=Path, default=Path(".ci-artifacts/metric-policy.json"))
    args = parser.parse_args()
    report = validate()
    args.report.parent.mkdir(parents=True, exist_ok=True)
    args.report.write_text(json.dumps(report, indent=2) + "\n", encoding="utf-8")
    print(json.dumps(report, indent=2))
    return 0 if report["valid"] else 1


if __name__ == "__main__":
    raise SystemExit(main())
