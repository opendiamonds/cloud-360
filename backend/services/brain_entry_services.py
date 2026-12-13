"""brain_entry_services.py — 入口大功能／子服務目錄與「自行輸入 → 最多三個推薦」純函式（261213-brain-entry-ux）

**單一來源的對齊**：前端 `frontend/src/nav/featureGroups.ts` 是側欄與入口共用的導覽來源（FR1.2）；
本檔是它在**後端推薦路徑**的鏡像（FR4：自行輸入後，伺服器端分析並回推薦提示）。兩份以
`tests/test_brain_entry_recommend.py` 的漂移測試鎖住（路徑與 story id 必須逐項出現在前端來源）。

硬約束（與 `intent_routing_decisions` 同屬純函式區，ADR-0006 PBT 落點）：

- **零 I/O、零 DB、零網路、無時間相依、無隨機值。** 權限判定由呼叫端傳入 `permitted_story_ids`
  （閘道以 `rbac.user_can` 取得），本檔不認得任何使用者。
- **輸出恆為輸入允許集合的子集、長度 ≤ `MAX_RECOMMENDATIONS`（3）、不含被排除的大功能組。**
  即使呼叫端傳入的 `limit` 超過 3，也被夾回 3。
- **不湊數**：只有相關度（路由分數或關鍵字命中）大於 0 的服務才會被推薦；沒有就回空，
  由閘道改回一句說明（FR4.4）。
- 使用者原文只用於本檔的關鍵字比對，不被記錄、不被回傳（NFR5／`SEC-3`）。
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import Collection, Final, Mapping, Optional, Sequence, Tuple

from services.work_orchestrator_rules import CAP_ARCHITECTURE, CAP_COST, CAP_REVIEW

#: FR4.1：推薦提示的上限。
MAX_RECOMMENDATIONS: Final = 3

#: 路由分數低於此值的能力視為「沒有相關」，不拿來湊數（FR4.1「不得湊無相關選項」）。
MIN_ROUTER_SCORE: Final = 0.2
#: 路由沒有給分數（`confidence=None`，`OQ-10`）時，候選以中性分數參與排序。
NEUTRAL_ROUTER_SCORE: Final = 0.3
#: 每個關鍵字命中的加權；單一服務的關鍵字加分上限為 `KEYWORD_CAP`。
KEYWORD_WEIGHT: Final = 0.5
KEYWORD_CAP: Final = 1.0

#: 入口不列出的大功能組（FR1.1）：專案管理、系統管理／使用者管理。
GROUP_PROJECTS: Final = "projects"
GROUP_ADMIN: Final = "admin"
EXCLUDED_GROUP_IDS: Final = frozenset({GROUP_PROJECTS, GROUP_ADMIN})

GROUP_ARCHITECTURE: Final = "architecture"
GROUP_COST: Final = "cost"
GROUP_IAC: Final = "iac"

#: NFR5：路由日誌的動作分類。
ACTION_DELEGATE: Final = "delegate"
ACTION_NAVIGATE: Final = "navigate"
ACTION_RECOMMEND: Final = "recommend"


@dataclass(frozen=True)
class EntryService:
    """入口與推薦可見的一個子服務。`capability` 非 None＝可由大腦交辦，None＝只能導頁。"""

    service_id: str
    group_id: str
    brain_name: str
    path: str
    story_id: str
    capability: Optional[str]
    keywords: Tuple[str, ...]

    @property
    def dispatchable(self) -> bool:
        return self.capability is not None


#: 目錄順序＝側欄順序（架構 → 成本 → 基礎建設）；同分時依此排序，結果決定性。
#: 大腦慣用名：三個可交辦能力與 `work_orchestrator_rules.CAPABILITY_NAMES` 一致（測試鎖住）；
#: IaC 三項沿用側欄名稱（OQ1）。
ENTRY_SERVICES: Final[Tuple[EntryService, ...]] = (
    EntryService(
        "architecture-design",
        GROUP_ARCHITECTURE,
        "架構設計",
        "/workspace",
        "A1",
        CAP_ARCHITECTURE,
        ("架構圖", "畫一張", "畫圖", "設計", "架構", "拓樸", "diagram"),
    ),
    EntryService(
        "architecture-review",
        GROUP_ARCHITECTURE,
        "架構檢視",
        "/assessment",
        "A3",
        CAP_REVIEW,
        ("檢查", "評核", "檢視", "評估", "風險", "可靠性", "安全性", "well-architected"),
    ),
    EntryService(
        "cost-analysis",
        GROUP_COST,
        "成本分析",
        "/cost",
        "C1",
        CAP_COST,
        ("成本", "花費", "費用", "預算", "多少錢", "價格", "報價", "cost"),
    ),
    EntryService(
        "iac-generate",
        GROUP_IAC,
        "Terraform 產出",
        "/iac/generate",
        "D1",
        None,
        ("terraform", "iac", "基礎建設", "產出", "程式碼", "部署"),
    ),
    EntryService(
        "iac-scan",
        GROUP_IAC,
        "IaC 安全掃描",
        "/iac/scan",
        "D2",
        None,
        ("掃描", "安全問題", "漏洞", "scan", "tfsec", "checkov"),
    ),
    EntryService(
        "iac-secrets",
        GROUP_IAC,
        "Secret／敏感值",
        "/iac/secrets",
        "D3",
        None,
        ("secret", "敏感值", "密碼", "金鑰", "憑證", "token"),
    ),
)

SERVICES_BY_ID: Final[Mapping[str, EntryService]] = {s.service_id: s for s in ENTRY_SERVICES}


def permitted_services(
    permitted_story_ids: Collection[str],
    services: Sequence[EntryService] = ENTRY_SERVICES,
) -> Tuple[EntryService, ...]:
    """權限過濾：只保留 `story_id` 在允許集合內、且不屬於被排除大功能組的服務（保持目錄順序）。"""
    allowed = frozenset(permitted_story_ids)
    return tuple(
        s for s in services if s.story_id in allowed and s.group_id not in EXCLUDED_GROUP_IDS
    )


def keyword_hits(utterance: str, service: EntryService) -> int:
    """使用者原文命中該服務關鍵字的個數（大小寫不分）。"""
    text = (utterance or "").lower()
    return sum(1 for keyword in service.keywords if keyword.lower() in text)


def relevance(
    utterance: str,
    service: EntryService,
    router_scores: Mapping[str, Optional[float]],
) -> float:
    """相關度（> 0 才可能被推薦）。路由分數只對可交辦能力有意義；IaC 只靠關鍵字。"""
    score = 0.0
    capability = service.capability
    if capability is not None and capability in router_scores:
        raw = router_scores[capability]
        value = NEUTRAL_ROUTER_SCORE if raw is None else float(raw)
        if value >= MIN_ROUTER_SCORE:
            score += value
    score += min(KEYWORD_CAP, KEYWORD_WEIGHT * keyword_hits(utterance, service))
    return score


def rank_recommendations(
    utterance: str,
    router_scores: Mapping[str, Optional[float]],
    permitted: Sequence[EntryService],
    limit: int = MAX_RECOMMENDATIONS,
) -> Tuple[EntryService, ...]:
    """相關度由高到低、同分依目錄順序，只保留相關度 > 0，最多 `limit`（夾在 0..3）。

    輸入的 `permitted` 是**呼叫端已做完權限過濾**的集合；本函式仍再套一次排除組過濾與去重，
    使「輸出 ⊆ 允許集合、無被排除組、長度 ≤ 3」不依賴呼叫端守規矩（PBT 的性質）。
    """
    cap = max(0, min(int(limit), MAX_RECOMMENDATIONS))
    if cap == 0:
        return ()
    seen = set()
    scored = []
    for order, service in enumerate(permitted):
        if service.group_id in EXCLUDED_GROUP_IDS or service.service_id in seen:
            continue
        seen.add(service.service_id)
        value = relevance(utterance, service, router_scores)
        if value > 0:
            scored.append((-value, order, service))
    scored.sort(key=lambda row: (row[0], row[1]))
    return tuple(service for _neg, _order, service in scored[:cap])


def recommend(
    utterance: str,
    router_scores: Mapping[str, Optional[float]],
    permitted_story_ids: Collection[str],
    limit: int = MAX_RECOMMENDATIONS,
) -> Tuple[EntryService, ...]:
    """自行輸入 → 最多三個有權限且相關的子服務（FR4.1／FR4.2／FR4.4）。純函式。"""
    return rank_recommendations(
        utterance, router_scores, permitted_services(permitted_story_ids), limit
    )


__all__ = [
    "ACTION_DELEGATE",
    "ACTION_NAVIGATE",
    "ACTION_RECOMMEND",
    "ENTRY_SERVICES",
    "EXCLUDED_GROUP_IDS",
    "GROUP_ADMIN",
    "GROUP_ARCHITECTURE",
    "GROUP_COST",
    "GROUP_IAC",
    "GROUP_PROJECTS",
    "MAX_RECOMMENDATIONS",
    "MIN_ROUTER_SCORE",
    "SERVICES_BY_ID",
    "EntryService",
    "keyword_hits",
    "permitted_services",
    "rank_recommendations",
    "recommend",
    "relevance",
]
