from __future__ import annotations

"""从 database/master 唯一主数据确定性生成软件运行数据。"""

import argparse
import csv
import hashlib
import json
import xml.etree.ElementTree as ET
from collections import Counter, defaultdict
from pathlib import Path
from typing import Iterable


ROOT = Path(__file__).resolve().parents[1]
MASTER = ROOT / "database" / "master"
DATA = ROOT / "data"
CONFIG = ROOT / "config"
AUDIT = ROOT / "database" / "audit"
NAMESPACE = "https://github.com/linzibo/office-health-qa/ontology#"
RDF = "http://www.w3.org/1999/02/22-rdf-syntax-ns#"
RDFS = "http://www.w3.org/2000/01/rdf-schema#"
OWL = "http://www.w3.org/2002/07/owl#"
XSD = "http://www.w3.org/2001/XMLSchema#"
BUILD_TIME = "2026-08-25T00:00:00+08:00"
DATA_VERSION = "3.1.1"


def read_csv(path: Path) -> list[dict[str, str]]:
    with path.open("r", encoding="utf-8-sig", newline="") as handle:
        return [{key: (value or "").strip() for key, value in row.items()} for row in csv.DictReader(handle)]


def write_csv(path: Path, fieldnames: list[str], rows: Iterable[dict[str, str]]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("w", encoding="utf-8", newline="") as handle:
        writer = csv.DictWriter(handle, fieldnames=fieldnames, lineterminator="\n")
        writer.writeheader()
        writer.writerows(rows)


def write_json(path: Path, payload: object) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(payload, ensure_ascii=False, indent=2, sort_keys=True) + "\n", encoding="utf-8")


def sha256(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as handle:
        for chunk in iter(lambda: handle.read(1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()


def file_info(path: Path) -> dict[str, object]:
    return {"path": str(path.relative_to(ROOT)), "bytes": path.stat().st_size, "sha256": sha256(path)}


def validate_master(
    records: list[dict[str, str]],
    keywords: list[dict[str, str]],
    concepts: list[dict[str, str]],
    relations: list[dict[str, str]],
    boundaries: list[dict[str, str]],
    sources: list[dict[str, str]],
    evidence: list[dict[str, str]],
) -> list[str]:
    errors: list[str] = []
    active = [row for row in records if row["status"] == "active"]
    record_ids = [row["record_id"] for row in records]
    active_ids = {row["record_id"] for row in active}
    concept_ids = {row["concept_id"] for row in concepts if row["status"] == "active"}
    source_ids = {row["source_id"] for row in sources if row["status"] == "active"}
    boundary_ids = {row["boundary_id"] for row in boundaries if row["status"] == "active"}
    if len(record_ids) != len(set(record_ids)):
        errors.append("records.csv 存在重复 record_id")
    for row in active:
        missing = [field for field in ("record_id", "record_kind", "canonical_title", "answer_summary", "concept_id", "boundary_level", "primary_source_id", "review_status") if not row[field]]
        if missing:
            errors.append(f"{row['record_id']} 必填字段为空: {','.join(missing)}")
        if row["concept_id"] not in concept_ids:
            errors.append(f"{row['record_id']} 未知 concept_id {row['concept_id']}")
        if row["primary_source_id"] not in source_ids:
            errors.append(f"{row['record_id']} 未知 primary_source_id {row['primary_source_id']}")
        if not row["review_status"].startswith("source_checked"):
            errors.append(f"{row['record_id']} 未完成来源审核")
    keyword_records = {row["record_id"] for row in keywords if row["status"] == "active"}
    missing_keywords = active_ids - keyword_records
    if missing_keywords:
        errors.append(f"缺少关键词: {','.join(sorted(missing_keywords))}")
    evidence_by_record: dict[str, int] = Counter(row["record_id"] for row in evidence if row["review_status"].startswith("source_checked"))
    for row in active:
        if not evidence_by_record[row["record_id"]]:
            errors.append(f"{row['record_id']} 没有已审核证据")
    for row in evidence:
        if row["record_id"] not in active_ids:
            errors.append(f"{row['evidence_id']} 指向非 active 记录 {row['record_id']}")
        if row["source_id"] not in source_ids:
            errors.append(f"{row['evidence_id']} 指向未知来源 {row['source_id']}")
        if not row["locator"]:
            errors.append(f"{row['evidence_id']} 缺少 locator")
    for row in sources:
        if row["status"] == "active" and (not row["url"].startswith("https://") or not row["accessed_date"] or not row["scope_boundary"]):
            errors.append(f"{row['source_id']} 缺少 HTTPS URL、访问日期或适用边界")
    for row in relations:
        if row["status"] != "active":
            continue
        if row["subject_id"] not in active_ids:
            errors.append(f"{row['relation_id']} 未知 subject {row['subject_id']}")
        if row["predicate"] == "relieved_by" and row["object_id"] not in active_ids:
            errors.append(f"{row['relation_id']} 未知 solution {row['object_id']}")
        if row["predicate"] == "has_boundary" and row["object_id"] not in boundary_ids:
            errors.append(f"{row['relation_id']} 未知 boundary {row['object_id']}")
    forbidden = ("颈椎杀手", "一过性脑供血不足", "颈椎压迫血管", "富氧血液", "改善静脉曲张", "预防腹部脂肪堆积", "玻璃酸钠滴眼液", "按摩太阳穴及风池穴")
    for row in active:
        for phrase in forbidden:
            if phrase in row["answer_summary"]:
                errors.append(f"{row['record_id']} 含停用表述：{phrase}")
    return errors


def validate_query_lexicon(
    rows: list[dict[str, str]], concepts: list[dict[str, str]]
) -> list[str]:
    errors: list[str] = []
    active_concepts = {
        row["concept_id"]: row["entity_kind"]
        for row in concepts
        if row["status"] == "active"
    }
    seen: set[str] = set()
    for row in rows:
        if row["status"] != "active":
            continue
        concept_id = row["concept_id"]
        if concept_id in seen:
            errors.append(f"query_lexicon.csv 重复 concept_id: {concept_id}")
        seen.add(concept_id)
        if concept_id not in active_concepts:
            errors.append(f"query_lexicon.csv 未知 concept_id: {concept_id}")
        if row["concept_kind"] not in {"issue", "solution"}:
            errors.append(f"{concept_id} concept_kind 必须是 issue 或 solution")
        elif active_concepts.get(concept_id) != row["concept_kind"]:
            errors.append(f"{concept_id} concept_kind 与 concepts.csv 不一致")
        terms = [
            term.strip()
            for field in ("direct_terms", "body_terms", "symptom_terms", "clinical_terms")
            for term in row[field].split("|")
            if term.strip()
        ]
        if not terms:
            errors.append(f"{concept_id} 没有任何查询词汇")
        if row["concept_kind"] == "solution" and not row["direct_terms"]:
            errors.append(f"{concept_id} 方案概念必须提供 direct_terms")
    required_issues = {
        row["concept_id"]
        for row in concepts
        if row["status"] == "active"
        and row["entity_kind"] == "issue"
        and row["concept_id"].startswith("C_")
    }
    missing = required_issues - seen
    if missing:
        errors.append("查询词汇缺少问题概念: " + ",".join(sorted(missing)))
    return errors


def build_owl(
    concepts: list[dict[str, str]],
    records: list[dict[str, str]],
    keywords_by_record: dict[str, list[str]],
    relations: list[dict[str, str]],
    boundaries: list[dict[str, str]],
) -> None:
    ET.register_namespace("", NAMESPACE)
    ET.register_namespace("rdf", RDF)
    ET.register_namespace("rdfs", RDFS)
    ET.register_namespace("owl", OWL)
    ET.register_namespace("xsd", XSD)
    root = ET.Element(f"{{{RDF}}}RDF")
    ontology = ET.SubElement(root, f"{{{OWL}}}Ontology", {f"{{{RDF}}}about": NAMESPACE.removesuffix("#")})
    ET.SubElement(ontology, f"{{{OWL}}}versionIRI", {f"{{{RDF}}}resource": NAMESPACE.removesuffix("#") + "/3.0.0"})
    ET.SubElement(ontology, f"{{{OWL}}}versionInfo").text = "3.0.0"
    for property_name in ("relieved_by", "has_boundary"):
        ET.SubElement(root, f"{{{OWL}}}ObjectProperty", {f"{{{RDF}}}about": f"{NAMESPACE}{property_name}"})
    for property_name in ("has_keywords", "has_answer_summary", "has_source_id", "has_title", "has_boundary_level", "has_review_status", "has_evidence_ids"):
        ET.SubElement(root, f"{{{OWL}}}DatatypeProperty", {f"{{{RDF}}}about": f"{NAMESPACE}{property_name}"})
    for row in sorted((row for row in concepts if row["status"] == "active"), key=lambda item: item["concept_id"]):
        element = ET.SubElement(root, f"{{{OWL}}}Class", {f"{{{RDF}}}about": f"{NAMESPACE}{row['concept_id']}"})
        if row["parent_id"]:
            ET.SubElement(element, f"{{{RDFS}}}subClassOf", {f"{{{RDF}}}resource": f"{NAMESPACE}{row['parent_id']}"})
        ET.SubElement(element, f"{{{RDFS}}}label", {"{http://www.w3.org/XML/1998/namespace}lang": "zh-CN"}).text = row["label_zh"]
    relation_map: dict[tuple[str, str], list[str]] = defaultdict(list)
    for row in relations:
        if row["status"] == "active":
            relation_map[(row["subject_id"], row["predicate"])].append(row["object_id"])
    for row in boundaries:
        if row["status"] != "active":
            continue
        element = ET.SubElement(root, f"{{{OWL}}}NamedIndividual", {f"{{{RDF}}}about": f"{NAMESPACE}{row['boundary_id']}"})
        ET.SubElement(element, f"{{{RDF}}}type", {f"{{{RDF}}}resource": f"{NAMESPACE}MedicalBoundary"})
        ET.SubElement(element, f"{{{NAMESPACE}}}has_answer_summary").text = row["user_message"]
        ET.SubElement(element, f"{{{NAMESPACE}}}has_title").text = row["label"]
    evidence_ids: dict[str, list[str]] = defaultdict(list)
    for row in read_csv(MASTER / "record_sources.csv"):
        evidence_ids[row["record_id"]].append(row["evidence_id"])
    for row in sorted((row for row in records if row["status"] == "active"), key=lambda item: item["record_id"]):
        record_id = row["record_id"]
        element = ET.SubElement(root, f"{{{OWL}}}NamedIndividual", {f"{{{RDF}}}about": f"{NAMESPACE}{record_id}"})
        ET.SubElement(element, f"{{{RDF}}}type", {f"{{{RDF}}}resource": f"{NAMESPACE}{row['concept_id']}"})
        values = {
            "has_keywords": ";".join(keywords_by_record[record_id]),
            "has_answer_summary": row["answer_summary"],
            "has_source_id": row["primary_source_id"],
            "has_title": row["canonical_title"],
            "has_boundary_level": row["boundary_level"],
            "has_review_status": row["review_status"],
            "has_evidence_ids": "|".join(evidence_ids[record_id]),
        }
        for name, value in values.items():
            ET.SubElement(element, f"{{{NAMESPACE}}}{name}").text = value
        for predicate in ("relieved_by", "has_boundary"):
            for object_id in sorted(relation_map[(record_id, predicate)]):
                ET.SubElement(element, f"{{{NAMESPACE}}}{predicate}", {f"{{{RDF}}}resource": f"{NAMESPACE}{object_id}"})
    tree = ET.ElementTree(root)
    ET.indent(tree, space="  ")
    DATA.mkdir(parents=True, exist_ok=True)
    tree.write(DATA / "health_ontology.owl", encoding="utf-8", xml_declaration=True, short_empty_elements=True)
    with (DATA / "health_ontology.owl").open("a", encoding="utf-8") as handle:
        handle.write("\n")


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--check", action="store_true", help="只校验主数据")
    args = parser.parse_args()
    records = read_csv(MASTER / "records.csv")
    keywords = read_csv(MASTER / "keywords.csv")
    concepts = read_csv(MASTER / "concepts.csv")
    relations = read_csv(MASTER / "relations.csv")
    boundaries = read_csv(MASTER / "boundaries.csv")
    sources = read_csv(MASTER / "sources.csv")
    evidence = read_csv(MASTER / "record_sources.csv")
    query_lexicon = read_csv(MASTER / "query_lexicon.csv")
    errors = validate_master(records, keywords, concepts, relations, boundaries, sources, evidence)
    errors.extend(validate_query_lexicon(query_lexicon, concepts))
    if errors:
        for error in errors:
            print(f"ERROR: {error}")
        return 1
    if args.check:
        print("master validation: OK")
        return 0

    active_records = sorted((row for row in records if row["status"] == "active"), key=lambda item: item["record_id"])
    keywords_by_record: dict[str, list[str]] = defaultdict(list)
    for row in sorted((row for row in keywords if row["status"] == "active"), key=lambda item: (item["record_id"], -int(item["priority"]), item["keyword_id"])):
        if row["keyword"] not in keywords_by_record[row["record_id"]]:
            keywords_by_record[row["record_id"]].append(row["keyword"])
    relation_map: dict[tuple[str, str], list[str]] = defaultdict(list)
    for row in relations:
        if row["status"] == "active":
            relation_map[(row["subject_id"], row["predicate"])].append(row["object_id"])
    evidence_by_record: dict[str, list[dict[str, str]]] = defaultdict(list)
    for row in evidence:
        evidence_by_record[row["record_id"]].append(row)
    runtime_fields = ["record_id", "keywords", "answer_summary", "concept_id", "source_id", "relieved_by_id", "has_boundary", "title", "record_kind", "intent_id", "scenario_id", "body_region_id", "boundary_level", "review_status", "updated_at", "evidence_ids", "source_ids"]
    runtime_rows = []
    for row in active_records:
        record_id = row["record_id"]
        source_ids = list(dict.fromkeys(item["source_id"] for item in evidence_by_record[record_id]))
        runtime_rows.append({
            "record_id": record_id, "keywords": ";".join(keywords_by_record[record_id]),
            "answer_summary": row["answer_summary"], "concept_id": row["concept_id"], "source_id": row["primary_source_id"],
            "relieved_by_id": "|".join(sorted(relation_map[(record_id, "relieved_by")])),
            "has_boundary": "|".join(sorted(relation_map[(record_id, "has_boundary")])),
            "title": row["canonical_title"], "record_kind": row["record_kind"], "boundary_level": row["boundary_level"],
            "intent_id": row["intent_id"], "scenario_id": row["scenario_id"], "body_region_id": row["body_region_id"],
            "review_status": row["review_status"], "updated_at": row["updated_at"],
            "evidence_ids": "|".join(item["evidence_id"] for item in evidence_by_record[record_id]),
            "source_ids": "|".join(source_ids),
        })
    write_csv(DATA / "knowledge.csv", runtime_fields, runtime_rows)
    write_csv(DATA / "evidence_links.csv", ["evidence_id", "record_id", "source_id", "locator", "support_scope", "evidence_note", "evidence_level", "directness", "applicability", "boundary_note", "review_status", "reviewer", "review_date"], sorted(evidence, key=lambda item: item["evidence_id"]))
    write_csv(DATA / "safety_rules.csv", ["rule_id", "rule_type", "pattern", "priority", "response_status", "boundary_id", "source_id", "status", "reviewer", "review_date"], read_csv(MASTER / "safety_rules.csv"))
    build_owl(concepts, records, keywords_by_record, relations, boundaries)

    concepts_json = {row["concept_id"]: row["label_zh"] for row in concepts if row["status"] == "active"}
    write_json(CONFIG / "concepts.json", concepts_json)
    query_lexicon_json = {
        "schema_version": "1.0.0",
        "data_version": DATA_VERSION,
        "concepts": {
            row["concept_id"]: {
                "kind": row["concept_kind"],
                "direct": [term for term in row["direct_terms"].split("|") if term],
                "body": [term for term in row["body_terms"].split("|") if term],
                "symptom": [term for term in row["symptom_terms"].split("|") if term],
                "clinical": [term for term in row["clinical_terms"].split("|") if term],
            }
            for row in query_lexicon
            if row["status"] == "active"
        },
    }
    write_json(CONFIG / "query_lexicon.json", query_lexicon_json)
    alias_json: dict[str, list[str]] = {}
    for row in active_records:
        terms = keywords_by_record[row["record_id"]]
        if terms:
            alias_json[row["canonical_title"]] = terms[1:]
    write_json(CONFIG / "aliases.json", alias_json)
    source_json = {
        row["source_id"]: {
            "title": row["title"], "organization": row["publisher"], "year": row["updated_date"] or row["publication_date"],
            "kind": row["source_type"], "url": row["url"], "publication_date": row["publication_date"],
            "updated_date": row["updated_date"], "accessed_date": row["accessed_date"], "locator": row["default_locator"],
            "authority_grade": row["authority_grade"], "scope_boundary": row["scope_boundary"],
            "freshness_class": row["freshness_class"], "next_review_due": row["next_review_due"],
        }
        for row in sources if row["status"] == "active"
    }
    write_json(CONFIG / "sources.json", source_json)
    write_csv(DATA / "evaluation_queries.csv", ["case_id", "split", "query", "expected_status", "must_top1", "acceptable_top1", "expected_related", "forbidden_ids", "body_region", "intent", "difficulty", "reviewer", "review_date"], read_csv(ROOT / "database" / "evaluation" / "gold_single_turn.csv"))

    output_paths = [DATA / "knowledge.csv", DATA / "health_ontology.owl", DATA / "evidence_links.csv", DATA / "safety_rules.csv", DATA / "evaluation_queries.csv", CONFIG / "sources.json", CONFIG / "aliases.json", CONFIG / "concepts.json", CONFIG / "query_lexicon.json"]
    input_paths = sorted(MASTER.glob("*.csv")) + [ROOT / "database" / "evaluation" / "gold_single_turn.csv"]
    active_issues = sum(row["record_kind"] == "issue" for row in active_records)
    active_solutions = sum(row["record_kind"] == "solution" for row in active_records)
    cited_source_ids = {row["source_id"] for row in evidence}
    relief_count = sum(row["predicate"] == "relieved_by" and row["status"] == "active" for row in relations)
    boundary_count = sum(row["predicate"] == "has_boundary" and row["status"] == "active" for row in relations)
    manifest = {
        "schema_version": "1.0.0", "data_version": DATA_VERSION, "ontology_version": "3.0.0", "generator_version": "1.1.0",
        "source_snapshot_date": "2026-08-25", "build_timestamp": BUILD_TIME, "ontology_namespace": NAMESPACE,
        "statistics": {
            "active_records": len(active_records), "retired_records": len(records) - len(active_records), "issues": active_issues,
            "solutions": active_solutions, "keywords": sum(len(value) for value in keywords_by_record.values()),
            "classes": len(concepts_json), "sources": len(source_json), "cited_sources": len(cited_source_ids), "evidence_links": len(evidence),
            "relief_relations": relief_count, "boundary_relations": boundary_count,
            "evaluation_cases": len(read_csv(DATA / "evaluation_queries.csv")), "source_coverage_percent": 100.0,
            "source_review_coverage_percent": 100.0, "clinical_review_coverage_percent": 0.0,
            "overdue_sources": sum(row["freshness_class"] == "review_due" for row in sources if row["status"] == "active"),
            "query_lexicon_concepts": len(query_lexicon_json["concepts"]),
        },
        "review_disclosure": "全部 active 记录已完成来源与逻辑审计，但尚未由持证临床人员逐条医学审核。",
        "inputs": [file_info(path) for path in input_paths], "outputs": [file_info(path) for path in output_paths],
    }
    write_json(DATA / "manifest.json", manifest)
    AUDIT.mkdir(parents=True, exist_ok=True)
    write_json(AUDIT / "validation_report.json", {"ok": True, "errors": [], "statistics": manifest["statistics"], "checked_at": BUILD_TIME})
    print(json.dumps({"ok": True, **manifest["statistics"]}, ensure_ascii=False, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
