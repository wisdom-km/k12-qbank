"""Six abilities per subject. One question carries at most one of them.

Math follows 03-analytics.md. The other subjects are a first draft for junior
high school. A teacher of that subject confirms them before a formal report
uses them. A key is stored on question tags, so rename the label, not the key.
"""

from __future__ import annotations

SUBJECT_ABILITIES: dict[str, tuple[tuple[str, str], ...]] = {
    "math": (
        ("math_computation", "数学运算"),
        ("conceptual_understanding", "概念理解"),
        ("logical_reasoning", "逻辑推理"),
        ("spatial_intuition", "空间与直观"),
        ("math_modeling", "数学建模"),
        ("transfer_synthesis", "综合迁移"),
    ),
    "chinese": (
        ("chinese_foundation", "基础积累"),
        ("chinese_usage", "语言运用"),
        ("chinese_modern_reading", "现代文阅读"),
        ("chinese_classical_reading", "古诗文阅读"),
        ("chinese_writing", "写作表达"),
        ("chinese_appreciation", "思维与鉴赏"),
    ),
    "english": (
        ("english_vocabulary", "词汇"),
        ("english_grammar", "语法"),
        ("english_reading", "阅读理解"),
        ("english_writing", "书面表达"),
        ("english_listening", "听力"),
        ("english_speaking", "口语"),
    ),
    "physics": (
        ("physics_concept", "概念理解"),
        ("physics_law", "规律应用"),
        ("physics_modeling", "模型与推理"),
        ("physics_experiment", "实验探究"),
        ("physics_data", "图像与数据"),
        ("physics_calculation", "计算与表达"),
    ),
    "chemistry": (
        ("chemistry_concept", "概念与原理"),
        ("chemistry_notation", "化学用语"),
        ("chemistry_property", "性质与变化"),
        ("chemistry_experiment", "实验探究"),
        ("chemistry_evidence", "证据与推理"),
        ("chemistry_calculation", "化学计算"),
    ),
    "biology": (
        ("biology_concept", "概念理解"),
        ("biology_structure", "结构与功能"),
        ("biology_reasoning", "科学思维"),
        ("biology_experiment", "实验探究"),
        ("biology_data", "图表与信息"),
        ("biology_application", "实际应用"),
    ),
    "geography": (
        ("geography_concept", "地理概念"),
        ("geography_region", "区域认知"),
        ("geography_map", "读图用图"),
        ("geography_cause", "成因分析"),
        ("geography_human", "人地关系"),
        ("geography_practice", "实践应用"),
    ),
}


def abilities_of(subject_id: str) -> tuple[tuple[str, str], ...]:
    """Key and label pairs in display order. An unknown subject has none."""
    return SUBJECT_ABILITIES.get(subject_id.strip(), ())


def ability_known(subject_id: str, key: str) -> bool:
    return any(key == item for item, _label in abilities_of(subject_id))
