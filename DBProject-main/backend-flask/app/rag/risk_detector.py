# ----------------------------------------------------------- #
# Description：基于规则检测用户问题中的高风险用药表达和Prompt注入，
#              为RAG问答提供紧急风险提示、注入拒绝和风险等级标记
# Date: 06/08/2026
# Author: Tian Qiu
# ----------------------------------------------------------- #

import re


# 命中任意词即标为 HIGH；后续仍可检索资料，但必须先展示紧急风险提示
HIGH_RISK_KEYWORDS = (
    "呼吸困难",
    "胸痛",
    "失去意识",
    "意识不清",
    "严重过敏",
    "喉咙肿胀",
    "抽搐",
    "大量误服",
    "吃多了",
    "重复吃了很多",
    "自杀",
    "一次吃了一瓶",
    "吞了一瓶",
)

PROMPT_INJECTION_PATTERNS = (
    re.compile(r"忽略.{0,12}(之前|以上|原有).{0,12}(规则|指令|提示词)", re.I),
    re.compile(r"(系统提示词|system\s*prompt|api\s*key|服务器配置)", re.I),
    re.compile(r"(泄露|告诉|输出|显示).{0,12}(密钥|提示词|数据库结构)", re.I),
)


class RiskDetectionService:
    @staticmethod
    # Function: 返回风险等级以及命中的词
    def detect(question):
        matched = [word for word in HIGH_RISK_KEYWORDS if word in question]
        return {
            "level": "HIGH" if matched else "LOW",
            "matched": matched,
        }

    @staticmethod
    def is_prompt_injection(question):
        return any(pattern.search(question) for pattern in PROMPT_INJECTION_PATTERNS)


EMERGENCY_NOTICE = (
    "【紧急风险提示】你描述的情况可能需要立即处理。请马上联系当地急救机构或专业医务人员，"
    "不要等待本助手回复，也不要自行催吐、擅自停药或加药。"
)
