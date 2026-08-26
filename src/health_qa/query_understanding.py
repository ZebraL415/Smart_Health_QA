from __future__ import annotations

import re
from dataclasses import dataclass
from typing import Any

from .text import normalize_text, tokenize


@dataclass(frozen=True)
class ConceptPattern:
    kind: str
    direct: tuple[str, ...]
    body: tuple[str, ...] = ()
    symptom: tuple[str, ...] = ()
    clinical: tuple[str, ...] = ()


@dataclass(frozen=True)
class SemanticMatch:
    concepts: tuple[str, ...]
    solution_concepts: tuple[str, ...]
    negated_concepts: tuple[str, ...]
    partial_concepts: tuple[str, ...]
    body_terms: tuple[str, ...]
    symptom_terms: tuple[str, ...]
    domain_terms: tuple[str, ...]
    ambiguous_terms: tuple[str, ...]
    normalized_terms: tuple[str, ...]
    fuzzy_matches: tuple[str, ...]
    clinical_matches: tuple[str, ...]
    clauses: tuple[str, ...]


class SemanticLexicon:
    """由 database/master/query_lexicon.csv 生成的只读查询词汇层。"""

    def __init__(self, payload: dict[str, Any]) -> None:
        raw_concepts = payload.get("concepts", {})
        if not isinstance(raw_concepts, dict) or not raw_concepts:
            raise ValueError("query_lexicon.json 缺少 concepts")
        patterns: dict[str, ConceptPattern] = {}
        for concept_id, value in raw_concepts.items():
            if not isinstance(value, dict):
                raise ValueError(f"{concept_id} 查询词汇格式错误")
            kind = str(value.get("kind", "issue"))
            if kind not in {"issue", "solution"}:
                raise ValueError(f"{concept_id} kind 必须是 issue 或 solution")
            patterns[str(concept_id)] = ConceptPattern(
                kind=kind,
                direct=self._terms(value.get("direct", [])),
                body=self._terms(value.get("body", [])),
                symptom=self._terms(value.get("symptom", [])),
                clinical=self._terms(value.get("clinical", [])),
            )
        self.patterns = patterns
        self.issue_patterns = {
            concept_id: pattern
            for concept_id, pattern in patterns.items()
            if pattern.kind == "issue"
        }
        self.solution_patterns = {
            concept_id: pattern
            for concept_id, pattern in patterns.items()
            if pattern.kind == "solution"
        }
        self.domain_terms = tuple(
            dict.fromkeys(
                term
                for pattern in patterns.values()
                for term in (*pattern.direct, *pattern.body, *pattern.symptom, *pattern.clinical)
                if len(term) > 1
            )
        )

    @staticmethod
    def _terms(value: object) -> tuple[str, ...]:
        if not isinstance(value, list):
            raise ValueError("查询词汇字段必须是数组")
        return tuple(
            dict.fromkeys(
                normalized
                for item in value
                if isinstance(item, str) and (normalized := normalize_text(item))
            )
        )


NEGATION_PREFIXES = ("没有", "并无", "不是", "不", "无", "没")
NEGATION_SUFFIXES = ("没事", "不疼", "不痛", "不麻", "没有", "正常")
GENERIC_DISCOMFORT_TERMS = ("不舒服", "不太舒服", "不适", "难受", "不得劲", "怪怪的")
CLAUSE_BREAK_PATTERN = re.compile(r"[，。；！？,.!?;]+|只是|但是|不过|而且|同时|却")


def split_clauses(text: str) -> tuple[str, ...]:
    clauses = tuple(
        normalized
        for part in CLAUSE_BREAK_PATTERN.split(text)
        if (normalized := normalize_text(part))
    )
    return clauses or ((normalize_text(text),) if normalize_text(text) else ())


def _occurrences(text: str, phrase: str) -> list[int]:
    positions: list[int] = []
    start = 0
    while (position := text.find(phrase, start)) >= 0:
        positions.append(position)
        start = position + max(len(phrase), 1)
    return positions


def phrase_is_positive(text: str, phrase: str) -> bool:
    phrase = normalize_text(phrase)
    if not phrase:
        return False
    for position in _occurrences(text, phrase):
        before = text[max(0, position - 4) : position]
        after = text[position + len(phrase) : position + len(phrase) + 3]
        if any(before.endswith(prefix) for prefix in NEGATION_PREFIXES):
            continue
        if any(after.startswith(suffix) for suffix in NEGATION_SUFFIXES):
            continue
        return True
    return False


def phrase_is_negated(text: str, phrase: str) -> bool:
    phrase = normalize_text(phrase)
    if not phrase:
        return False
    for position in _occurrences(text, phrase):
        before = text[max(0, position - 4) : position]
        after = text[position + len(phrase) : position + len(phrase) + 3]
        if any(before.endswith(prefix) for prefix in NEGATION_PREFIXES):
            return True
        if any(after.startswith(suffix) for suffix in NEGATION_SUFFIXES):
            return True
    return False


def _distance_at_most_one(left: str, right: str) -> bool:
    """短领域词的单字容错；只允许一次替换/插入/删除。"""
    if left == right:
        return True
    if abs(len(left) - len(right)) > 1:
        return False
    if len(left) == len(right):
        return sum(a != b for a, b in zip(left, right)) == 1
    shorter, longer = (left, right) if len(left) < len(right) else (right, left)
    index_short = index_long = differences = 0
    while index_short < len(shorter) and index_long < len(longer):
        if shorter[index_short] == longer[index_long]:
            index_short += 1
            index_long += 1
            continue
        differences += 1
        index_long += 1
        if differences > 1:
            return False
    return True


def _fuzzy_body_matches(clause: str, terms: tuple[str, ...]) -> tuple[tuple[str, str], ...]:
    """只纠正三字以上的完整分词；二字医学词使用主词表显式错词。"""
    matches: list[tuple[str, str]] = []
    observed_tokens = tuple(token for token in tokenize(clause) if 3 <= len(token) <= 5)
    for expected in terms:
        if expected in clause or not 3 <= len(expected) <= 5:
            continue
        for observed in observed_tokens:
            if abs(len(observed) - len(expected)) > 1:
                continue
            if observed[0] != expected[0] and observed[-1] != expected[-1]:
                continue
            if _distance_at_most_one(observed, expected):
                matches.append((observed, expected))
                break
    return tuple(matches)


def _fuzzy_symptom_matches(clause: str, terms: tuple[str, ...]) -> tuple[tuple[str, str], ...]:
    """已有明确部位时，允许三至五字症状短语出现一个错字。"""
    matches: list[tuple[str, str]] = []
    for expected in terms:
        if expected in clause or not 3 <= len(expected) <= 5:
            continue
        for start in range(0, len(clause) - len(expected) + 1):
            observed = clause[start : start + len(expected)]
            if observed[0] != expected[0] and observed[-1] != expected[-1]:
                continue
            if _distance_at_most_one(observed, expected):
                matches.append((observed, expected))
                break
    return tuple(matches)


def detect_semantics(text: str, lexicon: SemanticLexicon) -> SemanticMatch:
    """按分句语义框架识别部位、症状、方案、否定和医学边界。"""
    normalized = normalize_text(text)
    clauses = split_clauses(text)
    concepts: list[str] = []
    solutions: list[str] = []
    negated_concepts: list[str] = []
    partial_concepts: list[str] = []
    body_terms: list[str] = []
    symptom_terms: list[str] = []
    domain_terms: list[str] = []
    normalized_terms: list[str] = []
    fuzzy_matches: list[str] = []
    clinical_matches: list[str] = []
    ambiguous_terms = [
        term for term in GENERIC_DISCOMFORT_TERMS if phrase_is_positive(normalized, term)
    ]
    generic_body_matches: dict[str, list[str]] = {}

    for concept_id, pattern in lexicon.issue_patterns.items():
        positive_direct = [term for term in pattern.direct if phrase_is_positive(normalized, term)]
        negated_direct = [term for term in pattern.direct if phrase_is_negated(normalized, term)]
        positive_clinical = [term for term in pattern.clinical if phrase_is_positive(normalized, term)]
        matched = bool(positive_direct or positive_clinical)
        negated = bool(negated_direct)
        concept_bodies: list[str] = []
        concept_symptoms: list[str] = []
        concept_fuzzy: list[tuple[str, str]] = []

        for clause in clauses:
            positive_body = [term for term in pattern.body if phrase_is_positive(clause, term)]
            positive_symptom = [term for term in pattern.symptom if phrase_is_positive(clause, term)]
            negated_body = [term for term in pattern.body if phrase_is_negated(clause, term)]
            negated_symptom = [term for term in pattern.symptom if phrase_is_negated(clause, term)]
            fuzzy_body = _fuzzy_body_matches(clause, pattern.body) if not positive_body else ()
            fuzzy_symptom = (
                _fuzzy_symptom_matches(clause, pattern.symptom)
                if positive_body and not positive_symptom
                else ()
            )
            generic_in_clause = [
                term
                for term in GENERIC_DISCOMFORT_TERMS
                if phrase_is_positive(clause, term)
            ]
            informative_symptoms = [term for term in positive_symptom if len(term) > 1]
            if positive_body or informative_symptoms:
                partial_concepts.append(concept_id)
            if positive_body:
                body_terms.extend(positive_body)
                domain_terms.extend(positive_body)
            if informative_symptoms:
                symptom_terms.extend(informative_symptoms)
                domain_terms.extend(informative_symptoms)
            if positive_body and generic_in_clause:
                generic_body_matches.setdefault(concept_id, []).extend(positive_body)
            if (positive_symptom or fuzzy_symptom) and (positive_body or fuzzy_body):
                matched = True
                concept_bodies.extend(positive_body or [item[1] for item in fuzzy_body])
                concept_symptoms.extend(positive_symptom or [item[1] for item in fuzzy_symptom])
                concept_fuzzy.extend((*fuzzy_body, *fuzzy_symptom))
            if (positive_body and negated_symptom) or (negated_body and positive_symptom):
                negated = True

        if matched:
            concepts.append(concept_id)
            body_terms.extend(concept_bodies)
            symptom_terms.extend(concept_symptoms)
            normalized_terms.extend(positive_direct)
            normalized_terms.extend(term for _, term in concept_fuzzy)
            fuzzy_matches.extend(f"{observed}→{expected}" for observed, expected in concept_fuzzy)
            clinical_matches.extend(positive_clinical)
        elif negated:
            negated_concepts.append(concept_id)

    # “某部位不舒服”只有一个可能概念时可以直接归一；同一部位对应多个
    # 问题概念（如“眼睛不舒服”“腿不舒服”）时保留为半命中，交给追问层。
    generic_concepts = tuple(dict.fromkeys(generic_body_matches))
    generic_signatures = {
        concept_id: max(generic_body_matches[concept_id], key=len)
        for concept_id in generic_concepts
    }
    unambiguous_generic = bool(
        len(generic_concepts) == 1
        or (
            generic_concepts
            and len(set(generic_signatures.values())) == len(generic_concepts)
        )
    )
    if unambiguous_generic:
        concepts.extend(generic_concepts)
        normalized_terms.extend(ambiguous_terms)
        symptom_terms.extend(ambiguous_terms)
        domain_terms.extend(ambiguous_terms)

    for concept_id, pattern in lexicon.solution_patterns.items():
        matches = [term for term in pattern.direct if phrase_is_positive(normalized, term)]
        if matches:
            solutions.append(concept_id)
            normalized_terms.extend(matches)

    # “眼疲劳”不能同时扩成全身疲劳。
    if "C_Eye_Blur" in concepts and "C_Fatigue" in concepts and not any(
        phrase_is_positive(normalized, cue)
        for cue in ("犯困", "没精神", "身体疲劳", "很累", "每天都累", "注意力差")
    ):
        concepts.remove("C_Fatigue")

    return SemanticMatch(
        concepts=tuple(dict.fromkeys(concepts)),
        solution_concepts=tuple(dict.fromkeys(solutions)),
        negated_concepts=tuple(dict.fromkeys(negated_concepts)),
        partial_concepts=tuple(
            concept_id
            for concept_id in dict.fromkeys(partial_concepts)
            if concept_id not in concepts and concept_id not in negated_concepts
        ),
        body_terms=tuple(dict.fromkeys(body_terms)),
        symptom_terms=tuple(dict.fromkeys(symptom_terms)),
        domain_terms=tuple(dict.fromkeys(domain_terms)),
        ambiguous_terms=tuple(dict.fromkeys(ambiguous_terms)),
        normalized_terms=tuple(dict.fromkeys(normalized_terms)),
        fuzzy_matches=tuple(dict.fromkeys(fuzzy_matches)),
        clinical_matches=tuple(dict.fromkeys(clinical_matches)),
        clauses=clauses,
    )


def detect_intents(text: str) -> tuple[str, ...]:
    normalized = normalize_text(text)
    intents: list[str] = []
    tried = any(cue in normalized for cue in ("已经", "做过", "试过", "用了", "练过", "进行了", "之前的方法", "按之前"))
    failed = any(cue in normalized for cue in ("还是", "仍然", "没用", "没效果", "不管用", "没减轻", "未缓解"))
    if tried and failed:
        if any(cue in normalized for cue in ("动作", "拉伸", "训练", "练", "扭转")):
            intents.append("negated_failed_action")
        intents.append("failed_self_care")
    if any(cue in normalized for cue in ("一直不好", "反复", "最近几周", "连续几周", "持续", "影响工作", "影响生活", "没法做事", "抬不起来", "越来越没力", "夜里也疼", "每天都累")):
        intents.append("persistent")
    if any(cue in normalized for cue in ("是不是", "会不会", "可能是", "提示", "一定", "完全抵消", "越久越", "治好", "能减掉", "就能好", "代表")):
        intents.append("misconception")
    if any(cue in normalized for cue in ("买个", "买什么", "护具", "设备", "贵坐垫", "显示器")):
        intents.append("device_expectation")
    if any(cue in normalized for cue in ("继续练", "练开", "硬撑", "加码", "反而")):
        intents.append("negated_failed_action")
    if any(cue in normalized for cue in ("突然加重", "伴严重症状", "需要急诊", "突发严重")):
        intents.append("red_flag")
    if "排便" in normalized and any(cue in normalized for cue in ("一直", "有血", "带血", "便血")):
        intents.append("persistent")
    if any(cue in normalized for cue in ("办公时", "工作后", "上班", "坐了一天", "坐一天")):
        intents.append("office_trigger")
    if not intents:
        intents.append("direct")
    return tuple(dict.fromkeys(intents))
