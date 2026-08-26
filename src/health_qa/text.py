from __future__ import annotations

import re
from collections.abc import Iterable

import jieba


STOP_WORDS = {
    "的", "了", "吗", "呢", "啊", "吧", "呀", "哦", "嘛", "请问", "什么", "为什么",
    "怎么", "如何", "怎么办", "咋办", "咋整", "哪些", "哪个", "我", "你", "我们",
    "可以", "能", "会", "一下", "一些", "有点", "比较", "很", "太", "非常", "最近",
    "老是", "总是", "经常", "难受", "严重", "轻微", "缓解", "改善", "预防", "治疗",
    "解决", "处理", "一个", "一种", "这个", "那个", "多少", "久坐", "办公室", "办公",
    "上班", "工作", "电脑", "时候", "坐久", "天天",
    "起来", "只是", "还有", "而且", "同时",
}

GENERIC_INTENT_WORDS = {
    "吃什么", "怎么做", "怎么办", "如何", "缓解", "改善", "预防", "治疗", "药", "用药",
}


def normalize_text(text: str) -> str:
    if not text:
        return ""
    normalized: list[str] = []
    for character in text.strip():
        code = ord(character)
        if code == 12288:
            code = 32
        elif 65281 <= code <= 65374:
            code -= 65248
        normalized.append(chr(code))
    return re.sub(r"[^\u4e00-\u9fa5a-zA-Z0-9\-]", "", "".join(normalized)).lower()


def segmentable_text(text: str) -> str:
    if not text:
        return ""
    normalized: list[str] = []
    for character in text.strip():
        code = ord(character)
        if code == 12288:
            code = 32
        elif 65281 <= code <= 65374:
            code -= 65248
        normalized.append(chr(code))
    return re.sub(r"[^\u4e00-\u9fa5a-zA-Z0-9\-]+", " ", "".join(normalized)).lower()


def tokenize(text: str) -> list[str]:
    normalized = segmentable_text(text)
    if not normalized:
        return []
    tokens = [
        token.strip().lower()
        for token in jieba.lcut(normalized, cut_all=False)
        if len(token.strip()) > 1 and token not in STOP_WORDS and not token.isdigit()
    ]
    return list(dict.fromkeys(tokens))


def character_bigrams(text: str) -> set[str]:
    normalized = normalize_text(text)
    if len(normalized) < 2:
        return {normalized} if normalized else set()
    return {normalized[index : index + 2] for index in range(len(normalized) - 1)}


def character_ngrams(text: str, sizes: tuple[int, ...] = (2, 3)) -> set[str]:
    """用于中文容错召回；二元组保召回，三元组抑制长句噪声。"""
    normalized = normalize_text(text)
    return {
        normalized[index : index + size]
        for size in sizes
        if len(normalized) >= size
        for index in range(len(normalized) - size + 1)
    }


def dice_similarity(left: str, right: str) -> float:
    left_parts = character_bigrams(left)
    right_parts = character_bigrams(right)
    if not left_parts or not right_parts:
        return 0.0
    return 2.0 * len(left_parts & right_parts) / (len(left_parts) + len(right_parts))


def register_domain_words(groups: dict[str, list[str]], keyword_phrases: Iterable[str]) -> None:
    for canonical, aliases in groups.items():
        jieba.add_word(canonical)
        for alias in aliases:
            jieba.add_word(alias)
    for phrase in keyword_phrases:
        if len(phrase) > 1:
            jieba.add_word(phrase)
