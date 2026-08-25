from __future__ import annotations

from dataclasses import dataclass

from .text import normalize_text


@dataclass(frozen=True)
class ConceptPattern:
    direct: tuple[str, ...]
    body: tuple[str, ...] = ()
    symptom: tuple[str, ...] = ()


# 这一层只描述“用户可能怎样说”，不保存回答或医学结论。组合规则用来处理
# “左手……麻”“眼睛有些干”等被分词器拆开的自然口语。
CONCEPT_PATTERNS: dict[str, ConceptPattern] = {
    "C_Eye_Dry": ConceptPattern(
        ("眼干", "眼睛干", "眼睛干涩", "干眼", "眼涩", "干涩", "迎风流泪"),
        ("眼", "眼睛", "双眼", "左眼", "右眼"),
        ("干", "干涩", "涩", "流泪", "刺痛"),
    ),
    "C_Eye_Blur": ConceptPattern(
        ("视物模糊", "看不清", "字糊", "糊在一起", "眼花", "视疲劳", "眼疲劳", "眼酸"),
        ("眼", "眼睛", "视线", "文字", "屏幕", "文档"),
        ("模糊", "糊", "看不清", "花", "疲劳", "酸"),
    ),
    "C_Headache": ConceptPattern(("头痛", "头疼", "脑袋疼", "太阳穴疼", "偏头痛")),
    "C_Dizziness": ConceptPattern(("头晕", "眩晕", "天旋地转", "站起来晕", "昏沉")),
    "C_Neck_Shoulder": ConceptPattern(
        ("脖子疼", "颈痛", "颈部", "肩颈", "肩膀疼", "肩痛", "肩膀酸", "耸肩", "脖子僵"),
        ("脖子", "颈", "颈部", "肩", "肩膀", "肩颈"),
        ("疼", "痛", "酸", "僵", "紧", "累", "抬不起来", "没力", "无力"),
    ),
    "C_Upper_Back": ConceptPattern(
        ("上背痛", "后背痛", "后背紧", "肩胛骨酸", "肩胛痛", "含胸累"),
        ("上背", "后背", "肩胛", "肩胛骨"),
        ("疼", "痛", "酸", "僵", "紧", "累"),
    ),
    "C_Low_Back": ConceptPattern(
        ("腰疼", "腰痛", "腰酸", "腰僵", "腰背痛", "坐久腰", "闪腰", "扭腰拉伸"),
        ("腰", "腰部", "腰背", "下背"),
        ("疼", "痛", "酸", "僵", "麻", "直不起来"),
    ),
    "C_Tailbone_Hip": ConceptPattern(
        ("尾骨疼", "尾椎疼", "屁股坐疼", "臀部麻", "椅子硌"),
        ("尾骨", "尾椎", "臀部", "屁股"),
        ("疼", "痛", "麻", "硌", "不适"),
    ),
    "C_Wrist": ConceptPattern(
        ("鼠标手", "手腕痛", "手腕疼", "手指麻", "手麻", "手部麻木", "夜里手麻", "腕麻"),
        ("手", "左手", "右手", "双手", "手腕", "手指", "手掌"),
        ("麻", "发麻", "麻木", "刺痛", "疼", "痛", "酸", "僵"),
    ),
    "C_Thumb_Hand": ConceptPattern(
        ("大拇指疼", "拇指疼", "手机手", "手掌酸", "手指僵"),
        ("大拇指", "拇指", "手掌"),
        ("疼", "痛", "酸", "僵", "累"),
    ),
    "C_Leg_Swelling": ConceptPattern(
        ("腿肿", "脚踝肿", "小腿肿", "小腿胀", "腿沉", "脚踝沉重"),
        ("腿", "小腿", "脚", "脚踝", "下肢"),
        ("肿", "胀", "沉", "沉重", "浮肿"),
    ),
    "C_Leg_Cramp": ConceptPattern(
        ("腿抽筋", "小腿抽筋", "小腿酸", "小腿紧", "腿酸", "脚冷"),
        ("腿", "小腿", "脚"),
        ("抽筋", "酸", "紧", "冷", "疲劳"),
    ),
    "C_DVT_Concern": ConceptPattern(("血栓", "一条腿肿", "单侧腿肿", "小腿热痛")),
    "C_Constipation": ConceptPattern(
        ("便秘", "排便困难", "拉不出", "大便干", "几天没排便", "排便不规律"),
        ("排便", "大便"),
        ("困难", "不规律", "干", "带血", "有血"),
    ),
    "C_Bloating": ConceptPattern(("肚子胀", "腹胀", "饭后胀", "排便不净", "消化慢", "放不出气")),
    "C_Fatigue": ConceptPattern(("下午犯困", "没精神", "疲劳", "很累", "每天都累", "注意力差")),
    "C_Sleep": ConceptPattern(("失眠", "睡不着", "难睡", "睡眠差", "熬夜", "入睡困难")),
    "C_Stress": ConceptPattern(("压力大", "工作压力", "压力", "焦虑", "烦躁", "紧张", "情绪低落", "撑不住")),
    "C_Indoor_Air": ConceptPattern(("办公室闷", "会议室闷", "空气差", "异味", "刺激味道", "通风差", "缺氧")),
    "C_Sedentary_Weight": ConceptPattern(("久坐发胖", "肚子大", "腰围增加", "减肚子", "局部减脂", "抵消久坐", "体重增加")),
}


SOLUTION_PATTERNS: dict[str, tuple[str, ...]] = {
    "C_Sol_Screen": ("屏幕高度", "屏幕位置", "显示器", "多屏"),
    "C_Sol_Lighting": ("反光", "眩光", "窗户", "灯光", "照明"),
    "C_Sol_EyeBreak": ("眼睛休息", "看远", "眨眼", "隐形眼镜"),
    "C_Sol_Laptop": ("笔记本", "电脑支架", "一直低头"),
    "C_Sol_Keyboard": ("键盘太高", "键盘位置", "打字"),
    "C_Sol_Mouse": ("鼠标太远", "鼠标放", "握鼠标", "鼠标位置"),
    "C_Sol_Chair": ("椅子", "座椅", "坐垫", "脚悬空", "腰靠", "扶手"),
    "C_Sol_Desk": ("升降桌", "站着办公", "坐站交替"),
    "C_Sol_Break": ("打断久坐", "起来走", "休息提醒"),
    "C_Sol_Aerobic": ("周末跑", "每周运动", "有氧运动", "跑步"),
    "C_Sol_Strength": ("力量训练", "握力器", "练开", "硬撑"),
    "C_Sol_Fiber": ("粗粮", "膳食纤维", "一下吃很多", "喝水"),
    "C_Sol_Sleep": ("睡前刷手机", "睡前", "卧室", "咖啡因"),
    "C_Sol_Air": ("通风", "通风口", "刺激味道"),
    "C_Sol_Weight": ("靠墙站", "轻食", "减脂", "健康餐"),
}


NEGATION_PREFIXES = ("没有", "并无", "不是", "不", "无", "没")
NEGATION_SUFFIXES = ("没事", "不疼", "不痛", "不麻", "没有", "正常")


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
        before = text[max(0, position - 3) : position]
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
        before = text[max(0, position - 3) : position]
        after = text[position + len(phrase) : position + len(phrase) + 3]
        if any(before.endswith(prefix) for prefix in NEGATION_PREFIXES):
            return True
        if any(after.startswith(suffix) for suffix in NEGATION_SUFFIXES):
            return True
    return False


def _positive_terms_are_near(text: str, left_terms: list[str], right_terms: list[str]) -> bool:
    """只在同一局部短语内组合部位与症状，避免跨“只是/而且”错误配对。"""
    for left in left_terms:
        normalized_left = normalize_text(left)
        for left_position in _occurrences(text, normalized_left):
            if not phrase_is_positive(text, normalized_left):
                continue
            left_end = left_position + len(normalized_left)
            for right in right_terms:
                normalized_right = normalize_text(right)
                for right_position in _occurrences(text, normalized_right):
                    if not phrase_is_positive(text, normalized_right):
                        continue
                    right_end = right_position + len(normalized_right)
                    gap = max(left_position, right_position) - min(left_end, right_end)
                    if gap <= 4:
                        return True
    return False


def detect_concepts(text: str) -> tuple[tuple[str, ...], tuple[str, ...], tuple[str, ...], tuple[str, ...]]:
    """返回正向概念、否定概念、命中的部位词和症状词。"""
    normalized = normalize_text(text)
    concepts: list[str] = []
    negated_concepts: list[str] = []
    body_terms: list[str] = []
    symptom_terms: list[str] = []
    for concept_id, pattern in CONCEPT_PATTERNS.items():
        positive_direct = [cue for cue in pattern.direct if phrase_is_positive(normalized, cue)]
        negated_direct = [cue for cue in pattern.direct if phrase_is_negated(normalized, cue)]
        positive_body = [cue for cue in pattern.body if phrase_is_positive(normalized, cue)]
        positive_symptom = [cue for cue in pattern.symptom if phrase_is_positive(normalized, cue)]
        negated_body = [cue for cue in pattern.body if phrase_is_negated(normalized, cue)]
        negated_symptom = [cue for cue in pattern.symptom if phrase_is_negated(normalized, cue)]
        compositional = _positive_terms_are_near(normalized, positive_body, positive_symptom)
        negated_compositional = bool(
            (positive_body and negated_symptom) or (negated_body and positive_symptom)
        )
        if positive_direct or compositional:
            concepts.append(concept_id)
            body_terms.extend(positive_body)
            symptom_terms.extend(positive_symptom)
        elif negated_direct or negated_compositional:
            negated_concepts.append(concept_id)
    # “眼疲劳”中的“疲劳”不是全身/工作疲劳，避免子串把眼部问题扩成两个领域。
    if "C_Eye_Blur" in concepts and "C_Fatigue" in concepts and not any(
        phrase_is_positive(normalized, cue)
        for cue in ("犯困", "没精神", "身体疲劳", "很累", "每天都累", "注意力差")
    ):
        concepts.remove("C_Fatigue")
    return (
        tuple(dict.fromkeys(concepts)),
        tuple(dict.fromkeys(negated_concepts)),
        tuple(dict.fromkeys(body_terms)),
        tuple(dict.fromkeys(symptom_terms)),
    )


def detect_solution_concepts(text: str) -> tuple[str, ...]:
    normalized = normalize_text(text)
    return tuple(
        concept_id
        for concept_id, cues in SOLUTION_PATTERNS.items()
        if any(phrase_is_positive(normalized, cue) for cue in cues)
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
    if any(cue in normalized for cue in ("一直不好", "反复", "最近几周", "连续几周", "连续失眠", "影响工作", "影响生活", "没法做事", "抬不起来", "越来越没力", "夜里也疼", "每天都累")):
        intents.append("persistent")
    if any(cue in normalized for cue in ("是不是", "一定", "完全抵消", "越久越", "治好", "能减掉", "就能好", "代表")):
        intents.append("misconception")
    if any(cue in normalized for cue in ("买个", "买什么", "护具", "设备", "贵坐垫", "显示器")):
        intents.append("device_expectation")
    if any(cue in normalized for cue in ("继续练", "练开", "硬撑", "加码", "反而")):
        intents.append("negated_failed_action")
    if "排便" in normalized and any(cue in normalized for cue in ("一直", "有血", "带血", "便血")):
        intents.append("persistent")
    if any(cue in normalized for cue in ("办公", "工作后", "上班", "久坐", "坐了一天", "坐一天")):
        intents.append("office_trigger")
    if not intents:
        intents.append("direct")
    return tuple(dict.fromkeys(intents))
