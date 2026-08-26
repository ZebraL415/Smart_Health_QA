from __future__ import annotations

import csv
import hashlib
import json
import xml.etree.ElementTree as ET
from pathlib import Path
from typing import Any

from .models import EvidenceLink, KnowledgeRecord, OntologyData, OntologyIndividual


RDF_NS = "http://www.w3.org/1999/02/22-rdf-syntax-ns#"
RDFS_NS = "http://www.w3.org/2000/01/rdf-schema#"
OWL_NS = "http://www.w3.org/2002/07/owl#"
REQUIRED_COLUMNS = {
    "record_id",
    "keywords",
    "answer_summary",
    "concept_id",
    "source_id",
    "relieved_by_id",
}


def load_json(path: Path) -> dict[str, Any]:
    with path.open("r", encoding="utf-8") as handle:
        return json.load(handle)


def _fragment(uri: str | None) -> str:
    if not uri:
        return ""
    return uri.rsplit("#", 1)[-1].rsplit("/", 1)[-1]


def _ontology_namespace(path: Path) -> str:
    namespaces: dict[str, str] = {}
    for _event, value in ET.iterparse(path, events=("start-ns",)):
        prefix, uri = value
        namespaces[prefix or "default"] = uri
    namespace = namespaces.get("default", "")
    if not namespace:
        raise ValueError("OWL 未声明默认本体命名空间")
    return namespace


def load_knowledge(path: Path) -> dict[str, KnowledgeRecord]:
    records: dict[str, KnowledgeRecord] = {}
    with path.open("r", encoding="utf-8-sig", newline="") as handle:
        reader = csv.DictReader(handle)
        columns = set(reader.fieldnames or [])
        missing = REQUIRED_COLUMNS - columns
        if missing:
            raise ValueError(f"CSV 缺少字段：{', '.join(sorted(missing))}")
        for line_number, raw in enumerate(reader, start=2):
            row = {key: (value or "").strip() for key, value in raw.items()}
            record_id = row["record_id"]
            if not record_id:
                raise ValueError(f"CSV 第 {line_number} 行 record_id 为空")
            # 医学边界是本体控制节点，不是可检索的健康知识记录。
            if row["concept_id"] in {"MedicalBoundary", "Medical_Boundary"}:
                continue
            if record_id in records:
                raise ValueError(f"CSV record_id 重复：{record_id}")
            records[record_id] = KnowledgeRecord(
                record_id=record_id,
                keywords=tuple(item.strip() for item in row["keywords"].split(";") if item.strip()),
                answer_summary=row["answer_summary"],
                concept_id=row["concept_id"],
                source_id=row["source_id"],
                relieved_by_ids=tuple(
                    item.strip() for item in row["relieved_by_id"].split("|") if item.strip()
                ),
                boundary_ids=tuple(
                    item.strip()
                    for item in row.get("has_boundary", "").split("|")
                    if item.strip()
                ),
                title=row.get("title", ""),
                record_kind=row.get("record_kind", ""),
                intent_id=row.get("intent_id", ""),
                scenario_id=row.get("scenario_id", ""),
                body_region_id=row.get("body_region_id", ""),
                boundary_level=row.get("boundary_level", "self_care"),
                review_status=row.get("review_status", ""),
                updated_at=row.get("updated_at", ""),
                evidence_ids=tuple(item.strip() for item in row.get("evidence_ids", "").split("|") if item.strip()),
                source_ids=tuple(item.strip() for item in row.get("source_ids", row["source_id"]).split("|") if item.strip()),
            )
    return records


def load_evidence_links(path: Path) -> dict[str, tuple[EvidenceLink, ...]]:
    by_record: dict[str, list[EvidenceLink]] = {}
    with path.open("r", encoding="utf-8-sig", newline="") as handle:
        for raw in csv.DictReader(handle):
            row = {key: (value or "").strip() for key, value in raw.items()}
            link = EvidenceLink(
                evidence_id=row["evidence_id"], record_id=row["record_id"], source_id=row["source_id"],
                locator=row["locator"], support_scope=row["support_scope"], evidence_note=row["evidence_note"],
                evidence_level=row["evidence_level"], directness=row["directness"], applicability=row["applicability"],
                boundary_note=row["boundary_note"], review_status=row["review_status"], reviewer=row["reviewer"],
                review_date=row["review_date"],
            )
            by_record.setdefault(link.record_id, []).append(link)
    return {record_id: tuple(items) for record_id, items in by_record.items()}


def load_safety_rules(path: Path) -> list[dict[str, str]]:
    with path.open("r", encoding="utf-8-sig", newline="") as handle:
        return [
            {key: (value or "").strip() for key, value in row.items()}
            for row in csv.DictReader(handle)
            if (row.get("status") or "").strip() == "active"
        ]


def verify_manifest(project_root: Path, manifest: dict[str, Any]) -> dict[str, Any]:
    errors: list[str] = []
    checked: list[str] = []
    for item in manifest.get("outputs", []):
        relative = item.get("path", "")
        if not isinstance(relative, str) or not relative:
            errors.append("manifest 输出路径无效")
            continue
        path = (project_root / relative).resolve()
        try:
            path.relative_to(project_root.resolve())
        except ValueError:
            errors.append(f"manifest 路径越界：{relative}")
            continue
        if not path.is_file():
            errors.append(f"生成文件缺失：{relative}")
            continue
        digest = hashlib.sha256(path.read_bytes()).hexdigest()
        if digest != item.get("sha256"):
            errors.append(f"SHA-256 不一致：{relative}")
        if path.stat().st_size != item.get("bytes"):
            errors.append(f"文件大小不一致：{relative}")
        checked.append(relative)
    return {"ok": not errors, "checked_files": checked, "errors": errors}


def load_ontology(path: Path) -> OntologyData:
    namespace = _ontology_namespace(path)
    root = ET.parse(path).getroot()
    rdf_about = f"{{{RDF_NS}}}about"
    rdf_resource = f"{{{RDF_NS}}}resource"

    hierarchy: dict[str, str] = {}
    for cls in root.findall(f"{{{OWL_NS}}}Class"):
        class_id = _fragment(cls.get(rdf_about))
        parent = cls.find(f"{{{RDFS_NS}}}subClassOf")
        hierarchy[class_id] = _fragment(parent.get(rdf_resource)) if parent is not None else ""

    def text(element: ET.Element, name: str) -> str:
        child = element.find(f"{{{namespace}}}{name}")
        return (child.text or "").strip() if child is not None else ""

    individuals: dict[str, OntologyIndividual] = {}
    relations: dict[str, tuple[str, ...]] = {}
    boundaries: dict[str, tuple[str, ...]] = {}
    for element in root.findall(f"{{{OWL_NS}}}NamedIndividual"):
        individual_id = _fragment(element.get(rdf_about))
        type_element = element.find(f"{{{RDF_NS}}}type")
        concept_id = _fragment(type_element.get(rdf_resource)) if type_element is not None else ""
        individuals[individual_id] = OntologyIndividual(
            individual_id=individual_id,
            concept_id=concept_id,
            keywords=tuple(
                item.strip() for item in text(element, "has_keywords").split(";") if item.strip()
            ),
            answer_summary=text(element, "has_answer_summary"),
            source_id=text(element, "has_source_id"),
            title=text(element, "has_title"),
        )
        targets = tuple(
            _fragment(relation.get(rdf_resource))
            for relation in element.findall(f"{{{namespace}}}relieved_by")
        )
        if targets:
            relations[individual_id] = targets
        boundary_targets = tuple(
            _fragment(relation.get(rdf_resource))
            for relation in element.findall(f"{{{namespace}}}has_boundary")
        )
        if boundary_targets:
            boundaries[individual_id] = boundary_targets

    boundary_messages = {
        individual_id: individual.answer_summary
        for individual_id, individual in individuals.items()
        if is_descendant(individual.concept_id, "MedicalBoundary", hierarchy)
    }

    return OntologyData(
        namespace=namespace,
        class_hierarchy=hierarchy,
        individuals=individuals,
        relieved_by=relations,
        has_boundary=boundaries,
        boundary_messages=boundary_messages,
    )


def is_descendant(concept_id: str, ancestor: str, hierarchy: dict[str, str]) -> bool:
    visited: set[str] = set()
    current = concept_id
    while current and current not in visited:
        if current == ancestor:
            return True
        visited.add(current)
        current = hierarchy.get(current, "")
    return False


def validate_data(
    records: dict[str, KnowledgeRecord],
    ontology: OntologyData | None,
    sources: dict[str, Any],
) -> dict[str, Any]:
    errors: list[str] = []
    warnings: list[str] = []
    relief_relation_count = (
        sum(len(items) for items in ontology.relieved_by.values()) if ontology else 0
    )
    boundary_relation_count = (
        sum(len(items) for items in ontology.has_boundary.values()) if ontology else 0
    )
    metrics = {
        "records": len(records),
        "classes": len(ontology.class_hierarchy) if ontology else 0,
        "individuals": len(ontology.individuals) if ontology else 0,
        "relations": relief_relation_count + boundary_relation_count,
        "relief_relations": relief_relation_count,
        "boundary_relations": boundary_relation_count,
        "sources": len(sources),
    }

    for record in records.values():
        if not record.keywords or not record.answer_summary or not record.concept_id or not record.source_id:
            errors.append(f"{record.record_id} 存在必填字段为空")
        if record.source_id not in sources:
            errors.append(f"{record.record_id} 引用了未登记来源 {record.source_id}")
        for source_id in record.source_ids:
            if source_id not in sources:
                errors.append(f"{record.record_id} 引用了未登记补充来源 {source_id}")
        if not record.evidence_ids:
            errors.append(f"{record.record_id} 未绑定 evidence_id")

    if ontology is None:
        warnings.append("OWL 未加载，系统将使用基线检索模式")
        return {"ok": not errors, "metrics": metrics, "errors": errors, "warnings": warnings}

    boundary_nodes = {
        individual_id
        for individual_id, individual in ontology.individuals.items()
        if is_descendant(individual.concept_id, "MedicalBoundary", ontology.class_hierarchy)
    }
    knowledge_individuals = set(ontology.individuals) - boundary_nodes
    if set(records) != knowledge_individuals:
        errors.append("CSV record_id 与 OWL 个体 ID 集合不一致")

    for record_id in sorted(set(records) & set(ontology.individuals)):
        record = records[record_id]
        individual = ontology.individuals[record_id]
        if record.concept_id != individual.concept_id:
            errors.append(f"{record_id} concept_id 与 OWL type 不一致")
        if record.keywords != individual.keywords:
            errors.append(f"{record_id} keywords 与 OWL 不一致")
        if record.answer_summary != individual.answer_summary:
            errors.append(f"{record_id} answer_summary 与 OWL 不一致")
        if record.source_id != individual.source_id:
            errors.append(f"{record_id} source_id 与 OWL 不一致")
        if set(record.relieved_by_ids) != set(ontology.relieved_by.get(record_id, ())):
            errors.append(f"{record_id} relieved_by 关系与 OWL 不一致")
        if set(record.boundary_ids) != set(ontology.has_boundary.get(record_id, ())):
            errors.append(f"{record_id} has_boundary 关系与 OWL 不一致")

    for source_id, targets in ontology.relieved_by.items():
        if source_id not in ontology.individuals:
            errors.append(f"关系源不存在：{source_id}")
            continue
        source_type = ontology.individuals[source_id].concept_id
        if not is_descendant(source_type, "SubHealthIssue", ontology.class_hierarchy):
            errors.append(f"关系源不属于 SubHealthIssue：{source_id}")
        for target_id in targets:
            if target_id not in ontology.individuals:
                errors.append(f"关系目标不存在：{target_id}")
                continue
            target_type = ontology.individuals[target_id].concept_id
            if not is_descendant(target_type, "ReliefSolution", ontology.class_hierarchy):
                errors.append(f"关系目标不属于 ReliefSolution：{target_id}")

    for source_id, targets in ontology.has_boundary.items():
        if source_id not in records:
            errors.append(f"医学边界关系源不是知识记录：{source_id}")
        for target_id in targets:
            if target_id not in boundary_nodes:
                errors.append(f"医学边界关系目标类型错误：{target_id}")

    return {"ok": not errors, "metrics": metrics, "errors": errors, "warnings": warnings}
