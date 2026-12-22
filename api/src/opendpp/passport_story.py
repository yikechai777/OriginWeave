"""Explicit declaration references, bound to the exact value a document supported."""
import hashlib
import json


def claim_targets(data):
    targets = []
    for key, label in (("composition", "Material composition"), ("origin", "Origin and supply chain"), ("manufacturing", "Manufacturing"), ("environmental", "Environmental declarations"), ("lifecycleGuidance", "Care and end of life"), ("authority", "Responsible operator")):
        if isinstance(data.get(key), dict) and data[key]:
            targets.append({"path": "/" + key, "label": label, "value": data[key]})
    compliance = data.get("compliance", {})
    certificates = compliance.get("certifications", []) if isinstance(compliance, dict) else []
    if isinstance(certificates, list):
        for index, item in enumerate(certificates):
            if isinstance(item, dict) and item.get("scheme") and item.get("identifier"):
                targets.append({"path": f"/compliance/certifications/{index}", "label": f"{item['scheme']} · {item['identifier']}", "value": item})
    return targets


def value_hash(value):
    return hashlib.sha256(json.dumps(value, sort_keys=True, separators=(",", ":"), ensure_ascii=False, allow_nan=False).encode()).hexdigest()


def linked_claims(row, record):
    targets = {item["path"]: item for item in claim_targets(record.data)} if record else {}
    return [{"path": path, "label": targets[path]["label"] if path in targets else "Removed declaration", "status": "current" if path in targets and value_hash(targets[path]["value"]) == digest else "needs_review"} for path, digest in (row.claim_links or {}).items()]
