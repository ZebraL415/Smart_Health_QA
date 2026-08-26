from __future__ import annotations

import math
import re
from collections import Counter, defaultdict
from dataclasses import dataclass, replace
from functools import lru_cache
from typing import Any

from .data_loader import is_descendant
from .models import KnowledgeRecord, OntologyData, SearchHit
from .query_understanding import (
    SemanticLexicon,
    detect_intents,
    detect_semantics,
    phrase_is_negated,
)
from .text import character_ngrams, dice_similarity, normalize_text, register_domain_words, tokenize


@dataclass(frozen=True)
class QueryAnalysis:
    normalized: str
    tokens: tuple[str, ...]
    expanded_terms: tuple[str, ...]
    alias_matches: tuple[str, ...]
    negated_terms: tuple[str, ...]
    medication_intent: bool
    clinical_intents: tuple[str, ...]
    red_flags: tuple[str, ...]
    concept_candidates: tuple[str, ...]
    solution_candidates: tuple[str, ...]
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
    query_ngrams: frozenset[str]
    detected_intents: tuple[str, ...]
    semantic_anchor: bool
    in_domain_hint: bool
    needs_clarification: bool
    clarification_reason: str
    understanding_source: str = "deterministic"


RED_FLAG_PHRASES = (
    "胸痛", "呼吸困难", "喘不上气", "突然晕厥", "意识不清", "单侧无力", "口角歪斜",
    "视力突然下降", "剧烈头痛", "便血", "黑便", "持续高热", "深静脉血栓", "腿突然肿痛",
)

MEDICATION_PHRASES = (
    "吃什么药", "用什么药", "药物", "用药", "开药", "止痛药", "眼药水", "滴眼液",
)
CLINICAL_BOUNDARY_PHRASES = (
    "做手术", "需要手术", "怎么诊断", "是什么病", "确诊", "处方", "根治", "治好",
    "针灸治疗", "理疗处方", "是不是近视", "会不会近视", "可能近视", "近视吗",
)

class HybridRetriever:
    """可解释的字段加权检索 + OWL 单跳关系扩展。"""

    def __init__(
        self,
        records: dict[str, KnowledgeRecord],
        ontology: OntologyData | None,
        aliases: dict[str, list[str]],
        settings: dict[str, Any],
        query_lexicon: dict[str, Any],
        safety_rules: list[dict[str, str]] | None = None,
        semantic_routes: dict[str, Any] | None = None,
    ) -> None:
        self.records = records
        self.ontology = ontology
        self.aliases = aliases
        self.minimum_score = float(settings.get("minimum_score", 1.8))
        self.high_confidence_score = float(settings.get("high_confidence_score", 5.0))
        self.max_direct = int(settings.get("max_direct_results", 3))
        self.max_ontology = int(settings.get("max_ontology_results", 3))
        self.max_ngram_candidates = int(settings.get("max_ngram_candidates", 72))
        self.query_lexicon = SemanticLexicon(query_lexicon)
        self.safety_rules = safety_rules or []
        self.semantic_routes = {
            record_id: tuple(tuple(normalize_text(term) for term in group) for group in groups)
            for record_id, groups in (semantic_routes or {}).get("record_cues", {}).items()
            if record_id in records
        }
        self.dynamic_red_flags = tuple(
            phrase
            for rule in self.safety_rules
            if rule.get("rule_type") == "emergency"
            for phrase in rule.get("pattern", "").split("|")
            if phrase
        )
        self.dynamic_boundary_phrases = tuple(
            phrase
            for rule in self.safety_rules
            if rule.get("rule_type") == "boundary"
            for phrase in rule.get("pattern", "").split("|")
            if phrase
        )
        self.phrases = {
            record_id: tuple(normalize_text(item) for item in record.keywords)
            for record_id, record in records.items()
        }
        register_domain_words(
            aliases,
            (
                phrase
                for phrases in (
                    (record.keywords for record in records.values()),
                    (self.query_lexicon.domain_terms,),
                )
                for group in phrases
                for phrase in group
            ),
        )
        self.keyword_tokens = {
            record_id: frozenset(tokenize(" ".join(record.keywords)))
            for record_id, record in records.items()
        }
        self.answer_tokens = {
            record_id: frozenset(tokenize(record.answer_summary))
            for record_id, record in records.items()
        }
        self.concept_index: dict[str, set[str]] = defaultdict(set)
        self.token_index: dict[str, set[str]] = defaultdict(set)
        self.ngram_index: dict[str, set[str]] = defaultdict(set)
        self.record_ngrams: dict[str, frozenset[str]] = {}
        self.alias_terms_by_first: dict[str, list[tuple[str, str]]] = defaultdict(list)
        self.alias_term_records: dict[str, set[str]] = defaultdict(set)
        title_to_record = {
            normalize_text(record.title): record_id for record_id, record in records.items()
        }
        for canonical, alias_terms in aliases.items():
            canonical_normalized = normalize_text(canonical)
            record_id = title_to_record.get(canonical_normalized)
            for raw_term in (canonical, *alias_terms):
                term = normalize_text(raw_term)
                if not term:
                    continue
                self.alias_terms_by_first[term[0]].append((term, canonical_normalized))
                if record_id:
                    self.alias_term_records[term].add(record_id)
        for record_id, record in records.items():
            self.concept_index[record.concept_id].add(record_id)
            for token in self.keyword_tokens[record_id]:
                self.token_index[token].add(record_id)
            record_grams: set[str] = set()
            for phrase in self.phrases[record_id]:
                record_grams.update(character_ngrams(phrase))
            self.record_ngrams[record_id] = frozenset(record_grams)
            for ngram in record_grams:
                self.ngram_index[ngram].add(record_id)
        for values in self.alias_terms_by_first.values():
            values.sort(key=lambda item: (-len(item[0]), item[0]))
        self.document_frequency = self._document_frequency()
        self.ngram_document_frequency = Counter(
            ngram for values in self.record_ngrams.values() for ngram in values
        )
        total_records = max(len(self.records), 1)
        self.ngram_idf = {
            ngram: math.log(
                1.0 + (total_records - frequency + 0.5) / (frequency + 0.5)
            )
            for ngram, frequency in self.ngram_document_frequency.items()
        }

    def _document_frequency(self) -> Counter[str]:
        frequency: Counter[str] = Counter()
        for record in self.records.values():
            terms = set(self.keyword_tokens[record.record_id]) | set(self.answer_tokens[record.record_id])
            frequency.update(terms)
        return frequency

    def _idf(self, token: str) -> float:
        total = max(len(self.records), 1)
        frequency = self.document_frequency.get(token, 0)
        return math.log(1.0 + (total - frequency + 0.5) / (frequency + 0.5))

    def _ngram_idf(self, ngram: str) -> float:
        return self.ngram_idf.get(ngram, 0.0)

    @lru_cache(maxsize=512)
    def analyze(self, query: str) -> QueryAnalysis:
        normalized = normalize_text(query)
        tokens = tokenize(query)
        semantics = detect_semantics(query, self.query_lexicon)
        detected_intents = tuple(dict.fromkeys([
            *detect_intents(query),
            *(("medication_diagnosis",) if semantics.clinical_matches else ()),
        ]))
        expanded: list[str] = list(semantics.normalized_terms)
        matched_aliases: list[str] = []
        negated: list[str] = []
        seen_alias_pairs: set[tuple[str, str]] = set()
        for first_character in set(normalized):
            for term, canonical in self.alias_terms_by_first.get(first_character, ()):
                pair = (term, canonical)
                if pair in seen_alias_pairs or term not in normalized:
                    continue
                seen_alias_pairs.add(pair)
                if phrase_is_negated(normalized, term):
                    negated.append(term)
                    continue
                matched_aliases.append(term)
                expanded.append(canonical)
        for token in tokens:
            if not any(normalize_text(token) in normalize_text(term) for term in negated):
                expanded.append(normalize_text(token))
        expanded = [item for item in dict.fromkeys(expanded) if len(item) > 1]
        query_ngrams = frozenset(
            ngram
            for term in expanded
            if 2 <= len(term) <= 12
            for ngram in character_ngrams(term)
        )
        red_flags = list(
            phrase for phrase in dict.fromkeys([*RED_FLAG_PHRASES, *self.dynamic_red_flags])
            if normalize_text(phrase) in normalized
        )
        if "说话" in normalized and any(cue in normalized for cue in ("不清楚", "说不清", "含糊")):
            red_flags.append("突发语言异常")
        if "腿" in normalized and "肿" in normalized and any(cue in normalized for cue in ("突然", "一条", "单侧")) and any(cue in normalized for cue in ("热", "发热", "变色", "痛")):
            red_flags.append("单侧腿突发肿痛发热")
        if any(cue in normalized for cue in ("胸痛", "胸口疼", "胸疼")) and any(cue in normalized for cue in ("喘不过气", "气短", "呼吸困难")):
            red_flags.append("胸痛伴呼吸异常")
        if any(cue in normalized for cue in ("突然", "突发")) and any(
            cue in normalized for cue in ("下肢无力", "腿无力", "双腿无力", "走不了")
        ):
            red_flags.append("突发下肢无力")
        medication = any(
            normalize_text(phrase) in normalized
            for phrase in (*MEDICATION_PHRASES, *self.dynamic_boundary_phrases)
        )
        clinical_intents = tuple(dict.fromkeys([
            *(phrase for phrase in CLINICAL_BOUNDARY_PHRASES if normalize_text(phrase) in normalized),
            *semantics.clinical_matches,
        ]))
        semantic_anchor = bool(
            semantics.concepts
            or semantics.solution_concepts
            or matched_aliases
            or semantics.fuzzy_matches
        )
        in_domain_hint = bool(
            semantic_anchor
            or semantics.partial_concepts
            or semantics.domain_terms
            or semantics.ambiguous_terms
        )
        clarification_reason = ""
        if in_domain_hint and not semantic_anchor:
            if semantics.body_terms and semantics.ambiguous_terms:
                clarification_reason = "known_body_generic_discomfort"
            elif semantics.body_terms:
                clarification_reason = "known_body_missing_symptom"
            elif semantics.ambiguous_terms:
                clarification_reason = "missing_body_and_symptom"
            else:
                clarification_reason = "partial_domain_expression"
        return QueryAnalysis(
            normalized=normalized,
            tokens=tuple(tokens),
            expanded_terms=tuple(expanded),
            alias_matches=tuple(dict.fromkeys(matched_aliases)),
            negated_terms=tuple(dict.fromkeys(negated)),
            medication_intent=medication,
            clinical_intents=clinical_intents,
            red_flags=tuple(dict.fromkeys(red_flags)),
            concept_candidates=semantics.concepts,
            solution_candidates=semantics.solution_concepts,
            negated_concepts=semantics.negated_concepts,
            partial_concepts=semantics.partial_concepts,
            body_terms=semantics.body_terms,
            symptom_terms=semantics.symptom_terms,
            domain_terms=semantics.domain_terms,
            ambiguous_terms=semantics.ambiguous_terms,
            normalized_terms=semantics.normalized_terms,
            fuzzy_matches=semantics.fuzzy_matches,
            clinical_matches=semantics.clinical_matches,
            clauses=semantics.clauses,
            query_ngrams=query_ngrams,
            detected_intents=detected_intents,
            semantic_anchor=semantic_anchor,
            in_domain_hint=in_domain_hint,
            needs_clarification=bool(in_domain_hint and not semantic_anchor),
            clarification_reason=clarification_reason,
        )

    def _score_record(self, analysis: QueryAnalysis, record_id: str) -> SearchHit | None:
        record = self.records[record_id]
        phrases = self.phrases[record_id]
        matched: list[str] = []
        phrase_score = 0.0

        issue_concepts = set(analysis.concept_candidates)
        solution_concepts = set(analysis.solution_candidates)
        if record.concept_id in analysis.negated_concepts:
            return None
        if issue_concepts and record.record_kind == "issue" and record.concept_id not in issue_concepts:
            return None
        if record.record_kind == "issue" and record.concept_id in issue_concepts:
            # 明确识别出的“部位 + 症状”应先回答问题本身，再把工位方案放到补充区。
            phrase_score += 60.0
        if record.record_kind == "solution" and record.concept_id in solution_concepts:
            phrase_score += 52.0

        for phrase in phrases:
            if phrase == analysis.normalized:
                phrase_score += 32.0
                matched.append(phrase)
                break
            if len(phrase) >= 4 and (phrase in analysis.normalized or analysis.normalized in phrase):
                phrase_score += 10.0
                matched.append(phrase)
                break

        intent = record.intent_id
        query = analysis.normalized
        solution_pattern = self.query_lexicon.solution_patterns.get(record.concept_id)
        if solution_pattern and any(cue in query for cue in solution_pattern.direct):
            phrase_score += 12.0
        residual = re.sub(
            r"已经|休息|调整|还是|仍然|仍旧|依旧|做了|动作|一直|不好|影响工作|怎么办|一定是|久坐|导致的|导致|吗|办公时|工作后|吃什么药|怎么确诊|了",
            "",
            query,
        )
        if (
            not issue_concepts
            and not solution_concepts
            and len(residual) >= 2
            and any(residual in phrase or phrase in residual for phrase in phrases if len(phrase) >= 2)
        ):
            phrase_score += 20.0
        if intent in analysis.detected_intents:
            phrase_score += 10.0 if intent == "direct" else 39.0
        elif intent == "direct" and analysis.semantic_anchor:
            phrase_score += 7.0
        if record.record_kind == "solution" and any(cue in query for cue in ("怎么", "如何", "怎么办", "调整", "放得", "可以吗")):
            phrase_score += 5.0
        semantic_groups = self.semantic_routes.get(record_id, ())
        matched_group = next(
            (group for group in semantic_groups if all(term in query for term in group)),
            (),
        )
        if matched_group:
            phrase_score += 44.0
            matched.extend(matched_group)

        for term in analysis.expanded_terms:
            best = 0.0
            for phrase in phrases:
                if term == phrase:
                    best = max(best, 5.0)
                elif term in phrase or phrase in term:
                    length_ratio = min(len(term), len(phrase)) / max(len(term), len(phrase))
                    best = max(best, 2.4 + length_ratio)
                else:
                    similarity = dice_similarity(term, phrase)
                    if similarity >= 0.58:
                        best = max(best, 1.8 * similarity)
            if best:
                phrase_score += best
                matched.append(term)

        query_tokens = set(analysis.tokens)
        keyword_overlap = sum(self._idf(token) for token in query_tokens & self.keyword_tokens[record_id])
        answer_overlap = sum(self._idf(token) for token in query_tokens & self.answer_tokens[record_id])
        ngram_overlap = sum(
            self._ngram_idf(ngram)
            for ngram in analysis.query_ngrams & self.record_ngrams[record_id]
        )
        score = phrase_score + 0.8 * keyword_overlap + 0.12 * answer_overlap + 0.08 * ngram_overlap
        if score < self.minimum_score:
            return None
        channels = ["字段相关性排序"]
        if record.concept_id in issue_concepts:
            channels.append("部位与症状组合")
        if record.concept_id in solution_concepts:
            channels.append("方案语义命中")
        if matched_group:
            channels.append("知识语义路由")
        if analysis.alias_matches:
            channels.append("口语别名归一")
        if analysis.normalized_terms:
            channels.append("语义框架归一")
        if analysis.fuzzy_matches:
            channels.append("单字容错")
        if analysis.understanding_source == "llm":
            channels.append("LLM 低置信度语义解析")
        if answer_overlap:
            channels.append("摘要语义补充")
        return SearchHit(
            record=record,
            score=score,
            channels=list(dict.fromkeys(channels)),
            matched_terms=list(dict.fromkeys(matched)),
        )

    def _candidate_ids(self, analysis: QueryAnalysis) -> set[str]:
        if not analysis.semantic_anchor:
            return set()
        candidates: set[str] = set()
        for concept_id in (*analysis.concept_candidates, *analysis.solution_candidates):
            candidates.update(self.concept_index.get(concept_id, ()))
        for token in analysis.tokens:
            candidates.update(self.token_index.get(token, ()))
        for alias in analysis.alias_matches:
            candidates.update(self.alias_term_records.get(normalize_text(alias), ()))
        ngram_scores: Counter[str] = Counter()
        for ngram in analysis.query_ngrams:
            weight = self._ngram_idf(ngram)
            for record_id in self.ngram_index.get(ngram, ()):
                ngram_scores[record_id] += weight
        candidates.update(
            record_id
            for record_id, _score in ngram_scores.most_common(self.max_ngram_candidates)
        )
        return candidates

    def _direct_hits(self, analysis: QueryAnalysis, limit: int = 12) -> list[SearchHit]:
        candidate_ids = self._candidate_ids(analysis)
        hits = [
            hit
            for record_id in sorted(candidate_ids)
            if (hit := self._score_record(analysis, record_id)) is not None
        ]
        return sorted(hits, key=lambda hit: (-hit.score, hit.record.record_id))[:limit]

    def _issue_hit(self, hit: SearchHit) -> bool:
        return bool(
            self.ontology
            and is_descendant(
                hit.record.concept_id,
                "SubHealthIssue",
                self.ontology.class_hierarchy,
            )
        )

    def _ontology_hits(
        self, analysis: QueryAnalysis, direct_hits: list[SearchHit]
    ) -> tuple[list[SearchHit], list[str]]:
        if not self.ontology:
            return [], []
        concept_scores: dict[str, float] = defaultdict(float)
        relation_origins: dict[str, set[str]] = defaultdict(set)
        target_scores: dict[str, float] = defaultdict(float)

        issue_candidates = [hit for hit in direct_hits if self._issue_hit(hit)]
        top_issue_score = issue_candidates[0].score if issue_candidates else 0.0
        selected_issue_hits: list[SearchHit] = []
        selected_concepts: set[str] = set()
        intended_concepts = set(analysis.concept_candidates)
        for hit in issue_candidates:
            if intended_concepts and hit.record.concept_id not in intended_concepts:
                continue
            if not intended_concepts and hit.score < max(self.minimum_score, top_issue_score * 0.82):
                continue
            if hit.record.concept_id in selected_concepts:
                continue
            selected_issue_hits.append(hit)
            selected_concepts.add(hit.record.concept_id)
            maximum = max(1, min(len(intended_concepts), 3)) if intended_concepts else 1
            if len(selected_issue_hits) >= maximum:
                break

        for hit in selected_issue_hits:
            if not self._issue_hit(hit):
                continue
            concept_scores[hit.record.concept_id] += hit.score
            for target_id in self.ontology.relieved_by.get(hit.record.record_id, ()):
                if target_id in self.records:
                    relation_origins[target_id].add(hit.record.record_id)
                    target_scores[target_id] = max(target_scores[target_id], 1.2 + min(hit.score, 6.0) * 0.18)

        ontology_hits: list[SearchHit] = []
        direct_map = {hit.record.record_id: hit for hit in direct_hits}
        for target_id, score in target_scores.items():
            if target_id in direct_map:
                direct = direct_map[target_id]
                ontology_hits.append(
                    SearchHit(
                        record=direct.record,
                        score=direct.score + score,
                        channels=list(dict.fromkeys([*direct.channels, "OWL 关系扩展"])),
                        matched_terms=direct.matched_terms,
                        related_from=sorted(relation_origins[target_id]),
                    )
                )
            else:
                ontology_hits.append(
                    SearchHit(
                        record=self.records[target_id],
                        score=score,
                        channels=["OWL 关系扩展"],
                        related_from=sorted(relation_origins[target_id]),
                    )
                )
        concepts = [hit.record.concept_id for hit in selected_issue_hits]
        return sorted(ontology_hits, key=lambda hit: (-hit.score, hit.record.record_id)), concepts

    def search(
        self,
        query: str,
        *,
        enable_ontology: bool = True,
        supplemental_concept_ids: tuple[str, ...] = (),
        supplemental_intents: tuple[str, ...] = (),
        understanding_source: str = "",
        candidate_record_ids: tuple[str, ...] = (),
        excluded_record_ids: tuple[str, ...] = (),
        preferred_record_ids: tuple[str, ...] = (),
    ) -> dict[str, Any]:
        analysis = self.analyze(query)
        allowed_concepts = tuple(
            concept_id
            for concept_id in supplemental_concept_ids
            if concept_id in self.query_lexicon.issue_patterns
            and concept_id in self.concept_index
        )
        allowed_intents = tuple(
            intent
            for intent in supplemental_intents
            if intent in {
                "direct", "office_trigger", "failed_self_care", "persistent",
                "misconception", "device_expectation", "medication_diagnosis",
            }
        )
        if allowed_concepts or allowed_intents:
            analysis = replace(
                analysis,
                concept_candidates=tuple(dict.fromkeys([
                    *analysis.concept_candidates, *allowed_concepts
                ])),
                detected_intents=tuple(dict.fromkeys([
                    *analysis.detected_intents, *allowed_intents
                ])),
                clinical_intents=tuple(dict.fromkeys([
                    *analysis.clinical_intents,
                    *(("llm_medication_diagnosis",) if "medication_diagnosis" in allowed_intents else ()),
                ])),
                semantic_anchor=True,
                in_domain_hint=True,
                needs_clarification=False,
                clarification_reason="",
                understanding_source=understanding_source or analysis.understanding_source,
            )
        if not analysis.normalized:
            return {"status": "invalid", "analysis": analysis, "direct": [], "related": [], "concepts": []}
        if analysis.red_flags:
            return {"status": "safety", "analysis": analysis, "direct": [], "related": [], "concepts": []}

        unconstrained_hits = self._direct_hits(analysis)
        boundary_hits = [
            hit
            for hit in unconstrained_hits
            if enable_ontology
            and self.ontology
            and hit.record.record_id in self.ontology.has_boundary
            and hit.record.boundary_level in {"seek_medical", "emergency"}
            and hit.score >= self.high_confidence_score
        ]
        boundary_hit = boundary_hits[0] if boundary_hits else None
        high_risk_intent = analysis.medication_intent or bool(analysis.clinical_intents)
        top_hit_is_boundary = bool(
            boundary_hit
            and unconstrained_hits
            and boundary_hit.record.record_id == unconstrained_hits[0].record.record_id
        )
        if boundary_hit and (high_risk_intent or top_hit_is_boundary):
            boundary_hit.channels = list(
                dict.fromkeys([*boundary_hit.channels, "OWL 医学边界"])
            )
            return {
                "status": "boundary_evidence",
                "analysis": analysis,
                "direct": [boundary_hit],
                "related": [],
                "concepts": [boundary_hit.record.concept_id],
                "boundary_ids": list(
                    self.ontology.has_boundary.get(boundary_hit.record.record_id, ())
                ),
            }
        if high_risk_intent:
            return {"status": "medical_boundary", "analysis": analysis, "direct": [], "related": [], "concepts": []}

        excluded = set(excluded_record_ids)
        candidates = {
            record_id for record_id in candidate_record_ids if record_id in self.records
        }
        direct_all = [
            hit
            for hit in unconstrained_hits
            if hit.record.record_id not in excluded
            and (not candidates or hit.record.record_id in candidates)
        ]
        direct_map = {hit.record.record_id: hit for hit in direct_all}
        top_score = max((hit.score for hit in direct_all), default=self.high_confidence_score)
        for index, record_id in enumerate(preferred_record_ids):
            if record_id in excluded or record_id not in self.records:
                continue
            existing = direct_map.get(record_id)
            boosted_score = top_score + 1.0 - index * 0.01
            if existing is not None:
                direct_map[record_id] = SearchHit(
                    record=existing.record,
                    score=max(existing.score, boosted_score),
                    channels=list(dict.fromkeys([*existing.channels, "对话替代方案"])),
                    matched_terms=existing.matched_terms,
                    related_from=existing.related_from,
                )
            else:
                direct_map[record_id] = SearchHit(
                    record=self.records[record_id],
                    score=boosted_score,
                    channels=["对话替代方案"],
                )
        direct_all = sorted(
            direct_map.values(), key=lambda hit: (-hit.score, hit.record.record_id)
        )
        if not direct_all:
            status = "needs_clarification" if analysis.in_domain_hint else "out_of_scope"
            return {"status": status, "analysis": analysis, "direct": [], "related": [], "concepts": []}

        ontology_hits, concepts = self._ontology_hits(analysis, direct_all) if enable_ontology else ([], [])
        ontology_hits = [
            hit
            for hit in ontology_hits
            if hit.record.record_id not in excluded
            and (not candidates or hit.record.record_id in candidates)
        ]
        direct = direct_all[: self.max_direct]
        direct_ids = {hit.record.record_id for hit in direct}
        related = [
            hit for hit in ontology_hits if hit.record.record_id not in direct_ids
        ][: self.max_ontology]
        return {
            "status": "ok",
            "analysis": analysis,
            "direct": direct,
            "related": related,
            "concepts": concepts,
        }

    def query_concept_ids(self) -> tuple[str, ...]:
        return tuple(
            concept_id
            for concept_id in self.query_lexicon.issue_patterns
            if concept_id in self.concept_index
        )

    def confidence(self, score: float) -> dict[str, str]:
        if score >= self.high_confidence_score:
            return {"level": "high", "label": "高相关"}
        return {"level": "medium", "label": "中等相关"}
