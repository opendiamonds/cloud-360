"""261213-brain-entry-ux：入口大功能／子服務目錄、自行輸入推薦（FR4）與入口點選交辦（FR2.2）。

三層：

1. 純函式 `services/brain_entry_services.py`——example（FR4 邊界）＋ Hypothesis 性質（ADR-0006、NFR3）：
   輸出 ⊆ 允許集合、長度 ≤ 3、不含被排除的大功能組、不湊無關項、決定性。
2. 與前端導覽來源的漂移測試（路徑／story id／大腦慣用名必須同時出現在 `featureGroups.ts`；NFR4）。
3. 閘道整合（替身路由與編排，不呼叫 LLM）：推薦反問、導頁／交辦的選定、入口結構化交辦、權限 deny。
"""

import tests.helpers  # noqa: F401  -- installs the psycopg stub before services import

import re
import unittest
from pathlib import Path

from hypothesis import given, settings
from hypothesis import strategies as st
from starlette.testclient import TestClient

from services import brain_entry_services as entry
from services.intent_routing_types import (
    ROUTABLE_CAPABILITIES,
    ClarifyCandidate,
    ClarifyOption,
    ClarifyResolution,
    Intent,
    IntentDecision,
)
from services.work_orchestrator_rules import CAPABILITY_NAMES
from tests.brain_gateway_fakes import (
    WS_PATH,
    Harness,
    assert_non_turn_error,
    hello,
    nothing_more,
    protocols,
    read_turn,
    recv_json,
    types_of,
    user_message,
)

ALL_STORIES = sorted({s.story_id for s in entry.ENTRY_SERVICES})
FRONTEND_NAV = Path(__file__).resolve().parents[2] / "frontend" / "src" / "nav" / "featureGroups.ts"
FRONTEND_IAC_NAV = Path(__file__).resolve().parents[2] / "frontend" / "src" / "iac" / "iacNav.ts"


# ---------------------------------------------------------------------------
# 1. 純函式
# ---------------------------------------------------------------------------


class RecommendPureTest(unittest.TestCase):
    def test_keyword_match_picks_the_matching_iac_service_only(self):
        """
        @purpose FR4.1／FR4.2：IaC 沒有路由分數，只靠關鍵字相關；只推薦相關且有權限的那一項。
        @given 使用者擁有全部入口 story；路由沒有任何分數
        @step 輸入「幫我掃描 terraform 有沒有安全問題」 | 推薦含 iac-scan 與 iac-generate，不含 cost-analysis
        @pass 不相關的服務不被湊數
        @story US8.1
        """
        picks = entry.recommend("幫我掃描 terraform 有沒有安全問題", {}, ALL_STORIES)
        ids = [s.service_id for s in picks]
        self.assertEqual(ids[0], "iac-scan")
        self.assertIn("iac-generate", ids)
        self.assertNotIn("cost-analysis", ids)

    def test_router_scores_rank_dispatchable_capabilities(self):
        """
        @purpose FR4.1：路由分數高的能力排前面；低於門檻的能力不推薦。
        @given 路由分數：成本 0.8、設計 0.5、檢視 0.1（低於 MIN_ROUTER_SCORE）
        @step 輸入不含任何關鍵字的句子 | 依序推薦 cost-analysis、architecture-design；不含 architecture-review
        @pass 排序與截斷符合相關度
        @story US8.1
        """
        scores = {"cost-finops": 0.8, "architecture-design": 0.5, "well-architected-review": 0.1}
        ids = [s.service_id for s in entry.recommend("弄一下", scores, ALL_STORIES)]
        self.assertEqual(ids, ["cost-analysis", "architecture-design"])

    def test_permission_filter_removes_services_without_view(self):
        """
        @purpose FR4.2／NFR4：沒有權限的子服務不得被推薦（deny 側）。
        @given 使用者只有 K1 風格以外的 D2（IaC 掃描）權限；句子同時提到成本與掃描
        @step 推薦 | 只含 iac-scan
        @pass 無權限的 cost-analysis 不出現
        @story US8.1
        """
        ids = [s.service_id for s in entry.recommend("估算成本並掃描", {"cost-finops": 0.9}, ["D2"])]
        self.assertEqual(ids, ["iac-scan"])

    def test_no_permission_or_unrelated_returns_empty(self):
        """
        @purpose FR4.4：沒有任何有權限且相關的服務 → 空（由閘道回一句說明）。
        @given 空權限；或有權限但句子與路由皆無關
        @pass 兩案皆為空 tuple
        @story US8.1
        """
        self.assertEqual(entry.recommend("估算成本", {"cost-finops": 0.9}, []), ())
        self.assertEqual(entry.recommend("今天天氣如何", {}, ALL_STORIES), ())

    def test_missing_router_score_is_neutral_not_irrelevant(self):
        """
        @purpose OQ-10：路由沒有給分數（None）時，候選以中性分數參與，而不是被當成無關。
        @given architecture-design 的分數為 None
        @pass 仍被推薦
        @story US8.1
        """
        ids = [s.service_id for s in entry.recommend("弄一下", {"architecture-design": None}, ALL_STORIES)]
        self.assertEqual(ids, ["architecture-design"])

    def test_limit_is_clamped_to_three(self):
        """
        @purpose FR4.1：即使呼叫端要求更多，最多三個；limit≤0 回空。
        @given 全部能力都高分、全部關鍵字都命中
        @pass limit=10 → 3 個；limit=0／-1 → 空
        @story US8.1
        """
        text = "架構圖 成本 terraform 掃描 secret 檢查"
        scores = {c: 0.9 for c in ROUTABLE_CAPABILITIES}
        self.assertEqual(len(entry.recommend(text, scores, ALL_STORIES, limit=10)), 3)
        self.assertEqual(entry.recommend(text, scores, ALL_STORIES, limit=0), ())
        self.assertEqual(entry.recommend(text, scores, ALL_STORIES, limit=-1), ())

    def test_excluded_groups_never_recommended_even_if_passed_in(self):
        """
        @purpose FR1.1／FR4.4：專案管理、系統管理組即使被塞進允許集合也不會被推薦。
        @given 兩個假的 projects／admin 服務，關鍵字與句子完全相符
        @pass 輸出為空
        @story US8.1
        """
        fakes = (
            entry.EntryService("p", entry.GROUP_PROJECTS, "專案", "/projects", "K2", None, ("專案",)),
            entry.EntryService("a", entry.GROUP_ADMIN, "使用者", "/admin/users", "J3a", None, ("使用者",)),
        )
        self.assertEqual(entry.rank_recommendations("專案 使用者", {}, fakes), ())
        self.assertEqual(entry.permitted_services(["K2", "J3a"], fakes), ())

    def test_catalog_names_match_the_orchestrator_capability_names(self):
        """
        @purpose OQ1：三個可交辦服務的大腦慣用名與 `CAPABILITY_NAMES` 一致（單一來源）；能力值域不超出封閉集合。
        @pass 名稱相等；dispatchable 的 capability ⊆ ROUTABLE_CAPABILITIES；IaC 皆導頁
        @story US8.1
        """
        for service in entry.ENTRY_SERVICES:
            if service.dispatchable:
                self.assertIn(service.capability, ROUTABLE_CAPABILITIES)
                self.assertEqual(service.brain_name, CAPABILITY_NAMES[service.capability])
            else:
                self.assertEqual(service.group_id, entry.GROUP_IAC)
        self.assertEqual(
            {s.capability for s in entry.ENTRY_SERVICES if s.dispatchable}, set(ROUTABLE_CAPABILITIES)
        )


_SCORES = st.dictionaries(
    st.sampled_from(list(ROUTABLE_CAPABILITIES)),
    st.one_of(st.none(), st.floats(min_value=0.0, max_value=1.0, allow_nan=False)),
)
_STORIES = st.lists(st.sampled_from(ALL_STORIES + ["K1", "K2", "J3a", "J3b", "Z9"]), max_size=12)
_EXCLUDED_FAKES = (
    entry.EntryService("x-projects", entry.GROUP_PROJECTS, "專案管理", "/projects", "K2", None, ("專案",)),
    entry.EntryService("x-admin", entry.GROUP_ADMIN, "系統管理", "/admin/users", "J3a", None, ("管理",)),
)


class RecommendPropertyTest(unittest.TestCase):
    """ADR-0006／NFR3：推薦純函式的性質。"""

    @settings(max_examples=200, deadline=None)
    @given(text=st.text(max_size=80), scores=_SCORES, stories=_STORIES, limit=st.integers(-3, 12))
    def test_output_is_a_bounded_subset_of_the_permitted_set(self, text, scores, stories, limit):
        """輸出 ⊆ 有權限集合、長度 ≤ 3（且 ≤ 正的 limit）、無重複、不含被排除的大功能組。"""
        allowed = entry.permitted_services(stories)
        picks = entry.recommend(text, scores, stories, limit=limit)
        self.assertLessEqual(len(picks), entry.MAX_RECOMMENDATIONS)
        self.assertLessEqual(len(picks), max(0, limit))
        self.assertTrue(set(picks) <= set(allowed))
        self.assertEqual(len({s.service_id for s in picks}), len(picks))
        for service in picks:
            self.assertNotIn(service.group_id, entry.EXCLUDED_GROUP_IDS)
            self.assertIn(service.story_id, set(stories))

    @settings(max_examples=150, deadline=None)
    @given(text=st.text(max_size=60), scores=_SCORES, stories=_STORIES)
    def test_every_pick_is_relevant_and_ranking_is_deterministic(self, text, scores, stories):
        """不湊數：每個推薦的相關度 > 0；同一輸入結果相同；相關度非遞增。"""
        picks = entry.recommend(text, scores, stories)
        self.assertEqual(picks, entry.recommend(text, scores, stories))
        values = [entry.relevance(text, s, scores) for s in picks]
        self.assertTrue(all(v > 0 for v in values))
        self.assertEqual(values, sorted(values, reverse=True))

    @settings(max_examples=100, deadline=None)
    @given(text=st.text(max_size=60), scores=_SCORES)
    def test_excluded_groups_injected_into_the_permitted_set_are_still_dropped(self, text, scores):
        """即使呼叫端把被排除組放進允許集合，輸出仍不含它們。"""
        permitted = entry.permitted_services(ALL_STORIES) + _EXCLUDED_FAKES
        picks = entry.rank_recommendations(text + " 專案 管理", scores, permitted)
        self.assertFalse({s.group_id for s in picks} & entry.EXCLUDED_GROUP_IDS)

    @settings(max_examples=100, deadline=None)
    @given(stories=_STORIES)
    def test_nothing_relevant_means_nothing_recommended(self, stories):
        """沒有路由分數、句子沒有任何關鍵字 → 空（不湊無關項）。"""
        self.assertEqual(entry.recommend("zzzz 無關", {}, stories), ())


# ---------------------------------------------------------------------------
# 2. 與前端導覽來源的漂移
# ---------------------------------------------------------------------------


class NavDriftTest(unittest.TestCase):
    def test_backend_catalog_is_mirrored_in_the_shared_frontend_nav(self):
        """
        @purpose NFR4／FR1.2：後端推薦目錄的路徑、大腦慣用名與 story id 必須與前端共用導覽來源逐項對得上。
        @given frontend/src/nav/featureGroups.ts
        @step 對每個後端服務 | 該檔含 path、brainName；非架構服務另含 storyId，架構服務含 archView
        @pass 無漂移
        @story US8.1
        """
        source = FRONTEND_NAV.read_text(encoding="utf-8")
        iac_source = FRONTEND_IAC_NAV.read_text(encoding="utf-8")
        # 基礎建設三項由 featureGroups 直接取自 IAC_NAV_ITEMS（側欄同一來源），所以字面值在 iacNav.ts。
        self.assertIn("IAC_NAV_ITEMS", source)
        for service in entry.ENTRY_SERVICES:
            if service.group_id == entry.GROUP_IAC:
                self.assertIn(f"storyId: '{service.story_id}', path: '{service.path}', label: '{service.brain_name}'", iac_source, service.service_id)
                continue
            self.assertIn(f"path: '{service.path}'", source, service.service_id)
            self.assertIn(f"brainName: '{service.brain_name}'", source, service.service_id)
            if service.story_id == "A1":
                self.assertIn("archView: true", source)
            else:
                self.assertIn(f"storyId: '{service.story_id}'", source, service.service_id)
            self.assertIn(f"capability: '{service.capability}'", source, service.service_id)
        self.assertRegex(source, re.compile(r"excludeFromBrainEntry:\s*true"))


# ---------------------------------------------------------------------------
# 3. 閘道整合
# ---------------------------------------------------------------------------


def routed(*pairs):
    """低信心判定：`pairs` 為 (capability, confidence)；與真的 U11 同形（附行程內的 resolution）。"""
    cands = tuple(
        ClarifyCandidate(id=f"c{i}", label=f"讀法{i}", capability=cap, confidence=conf)
        for i, (cap, conf) in enumerate(pairs, start=1)
    )
    resolution = ClarifyResolution(
        options=tuple(ClarifyOption(c.id, 0, Intent(c.capability, None)) for c in cands), settled=()
    )
    return IntentDecision(intents=(), confidence=0.4, below_threshold=True, candidates=cands, resolution=resolution)


class GatewayRecommendTest(unittest.TestCase):
    def setUp(self):
        self.h = Harness()
        self.h.user("alice")  # Project_Architect：A1／A3／C1／D1–D3 皆可
        self.h.user("dev", role="Developer")  # 沒有 C1
        self.tokens = {n: self.h.token(n) for n in ("alice", "dev")}

    def tearDown(self):
        self.h.close()

    def connect(self, client, who="alice"):
        return client.websocket_connect(WS_PATH, subprotocols=protocols(self.tokens[who]))

    def test_free_text_gets_at_most_three_recommendations_with_navigate_for_iac(self):
        """
        @purpose FR4.1／FR4.2／FR2.3：意圖不明確的自由文 → recommend 反問，最多三項；IaC 項帶 path（導頁）、可交辦項不帶。
        @given 路由低信心（成本 0.3、設計 0.3、檢視 0.25，皆低於關鍵字命中的 IaC 項）；句子含「掃描 terraform」
        @step 送一句 | clarify(kind=recommend)；候選數 ≤ 3；iac-scan 候選的 path=/iac/scan；可交辦候選的 path 為 null
        @pass 推薦形狀符合契約
        @story US8.1
        @api WS /api/brain/ws -> 101
        """
        self.h.router_script.default = routed(
            ("cost-finops", 0.3), ("architecture-design", 0.3), ("well-architected-review", 0.25)
        )
        with TestClient(self.h.app) as client, self.connect(client) as ws:
            hello(ws)
            user_message(ws, "幫我掃描 terraform 弄一下")
            clarify = read_turn(ws)[-1]
        payload = clarify["payload"]
        self.assertEqual((clarify["type"], payload["kind"]), ("clarify", "recommend"))
        candidates = payload["candidates"]
        self.assertLessEqual(len(candidates), 3)
        by_label = {c["label"]: c for c in candidates}
        self.assertEqual(by_label["IaC 安全掃描"]["path"], "/iac/scan")
        for label in ("成本分析", "架構設計", "架構檢視"):
            if label in by_label:
                self.assertIsNone(by_label[label]["path"])

    def test_recommend_pick_of_a_dispatchable_service_delegates_it(self):
        """
        @purpose FR4.2：點選可交辦推薦 → 沿用同一輪交辦（work_items、token、done，turnId 與 clarify 相同）。
        @given 路由低信心，成本 0.9
        @step 送一句後選第一個候選 | 收到 work_items、token、done；dispatch 1 次，能力為 cost-finops
        @pass 以選定能力交辦
        @story US8.1
        @api WS /api/brain/ws -> 101
        """
        self.h.router_script.default = routed(("cost-finops", 0.9))
        with TestClient(self.h.app) as client, self.connect(client) as ws:
            hello(ws)
            user_message(ws, "弄一下")
            clarify = read_turn(ws)[-1]
            first = clarify["payload"]["candidates"][0]
            self.assertEqual(first["label"], "成本分析")
            ws.send_json({"v": 1, "type": "select_clarify_candidate", "payload": {"candidateId": first["id"]}})
            rest = read_turn(ws)
        self.assertEqual(types_of(rest), ["work_items", "token", "done"])
        self.assertEqual({m["turnId"] for m in rest[1:]}, {clarify["turnId"]})
        calls = self.h.orchestrator.dispatch_calls
        self.assertEqual(len(calls), 1)
        self.assertEqual([i.capability for i in calls[0].decision.intents], ["cost-finops"])

    def test_recommend_pick_of_a_navigate_service_ends_silently_and_logs_navigate(self):
        """
        @purpose FR2.3／NFR5：選導頁項 → 伺服器不交辦、不送任何訊息；日誌 action=navigate，且不含使用者原文。
        @given 句子「掃描 terraform」，路由低信心
        @step 選 iac-scan 候選 | 之後沒有任何訊息；dispatch 0 次
        @step 檢視 log | 含 action=navigate，不含原句
        @pass 導頁被記錄且不交辦
        @story US8.1
        @api WS /api/brain/ws -> 101
        """
        self.h.router_script.default = routed(("architecture-design", 0.5))
        with self.assertLogs("cloud360.brain_gateway", level="INFO") as logs:
            with TestClient(self.h.app) as client, self.connect(client) as ws:
                hello(ws)
                user_message(ws, "請掃描 terraform SECRET-MARKER")
                clarify = read_turn(ws)[-1]
                scan = next(c for c in clarify["payload"]["candidates"] if c["path"] == "/iac/scan")
                ws.send_json({"v": 1, "type": "select_clarify_candidate", "payload": {"candidateId": scan["id"]}})
                self.assertTrue(nothing_more(ws))
        self.assertEqual(self.h.orchestrator.dispatch_calls, [])
        text = "\n".join(logs.output)
        self.assertIn("action=navigate", text)
        self.assertIn("action=recommend", text)
        self.assertNotIn("SECRET-MARKER", text)

    def test_nothing_relevant_replies_with_one_explanation_and_no_clarify(self):
        """
        @purpose FR4.4：沒有相關推薦 → 一句說明（token）＋ done，不送 clarify、不交辦。
        @given 路由低信心且所有分數低於門檻；句子無關鍵字
        @step 送一句 | token、done；訊息文字等於 NO_RECOMMENDATION_MESSAGE
        @pass 說明＋保留輸入（沒有懸空反問）
        @story US8.1
        @api WS /api/brain/ws -> 101
        """
        from services.brain_gateway import NO_RECOMMENDATION_MESSAGE

        self.h.router_script.default = routed(("cost-finops", 0.05), ("architecture-design", 0.05))
        with TestClient(self.h.app) as client, self.connect(client) as ws:
            hello(ws)
            user_message(ws, "今天天氣如何")
            turn = read_turn(ws)
        self.assertEqual(types_of(turn), ["token", "done"])
        self.assertEqual(turn[0]["payload"]["text"], NO_RECOMMENDATION_MESSAGE)
        self.assertEqual(self.h.orchestrator.dispatch_calls, [])

    def test_user_without_the_story_is_not_recommended_that_service(self):
        """
        @purpose FR4.2／NFR4 的 deny 側：沒有 C1 的角色，即使路由高分也不被推薦成本分析。
        @given Developer（無 C1）；路由成本 0.95、設計 0.5
        @step 送一句 | 推薦不含「成本分析」，含「架構設計」
        @pass 無權限項不出現
        @story US8.1
        @api WS /api/brain/ws -> 101
        """
        self.h.router_script.default = routed(("cost-finops", 0.95), ("architecture-design", 0.5))
        with TestClient(self.h.app) as client, self.connect(client, "dev") as ws:
            hello(ws)
            user_message(ws, "估算一下")
            clarify = read_turn(ws)[-1]
        labels = [c["label"] for c in clarify["payload"]["candidates"]]
        self.assertNotIn("成本分析", labels)
        self.assertIn("架構設計", labels)

    def test_new_free_text_cancels_the_pending_recommend(self):
        """
        @purpose FR4.1：recommend 尚未結束又送新句 → 舊反問失效（同一時間只有一組有效）。
        @given 已有待選的 recommend
        @step 再送一句並收到新反問後，用舊 candidateId 以外的流程選新候選 | 新的選定成功；dispatch 1 次
        @step 之後再選一次 | INVALID_REQUEST（沒有待選反問）
        @pass 兩套反問不同時有效
        @story US8.1
        @api WS /api/brain/ws -> 101
        """
        self.h.router_script.default = routed(("cost-finops", 0.9))
        with TestClient(self.h.app) as client, self.connect(client) as ws:
            hello(ws)
            user_message(ws, "弄一下")
            read_turn(ws)
            user_message(ws, "再弄一下")
            second = read_turn(ws)[-1]
            ws.send_json(
                {"v": 1, "type": "select_clarify_candidate", "payload": {"candidateId": second["payload"]["candidates"][0]["id"]}}
            )
            self.assertEqual(types_of(read_turn(ws)), ["work_items", "token", "done"])
            ws.send_json({"v": 1, "type": "select_clarify_candidate", "payload": {"candidateId": "c1"}})
            assert_non_turn_error(self, recv_json(ws), "INVALID_REQUEST")
        self.assertEqual(len(self.h.orchestrator.dispatch_calls), 1)

    # -- FR2.2 入口結構化交辦 ---------------------------------------------------

    def _entry_pick(self, ws, capability, text="我想做「成本分析」"):
        ws.send_json(
            {"v": 1, "type": "user_message", "payload": {"text": text, "page": "entry", "capability": capability}}
        )

    def test_entry_pick_skips_routing_and_dispatches_the_capability(self):
        """
        @purpose FR2.2：入口點選子服務 → 不呼叫路由、不反問，直接以該能力交辦；日誌 action=delegate。
        @given 擁有 C1 的使用者
        @step 送 user_message(capability=cost-finops) | work_items、token、done；router 呼叫 0 次；dispatch 1 次且能力為 cost-finops
        @pass 跳過意圖猜測
        @story US8.1
        @api WS /api/brain/ws -> 101
        """
        with self.assertLogs("cloud360.brain_gateway", level="INFO") as logs:
            with TestClient(self.h.app) as client, self.connect(client) as ws:
                hello(ws)
                self._entry_pick(ws, "cost-finops")
                turn = read_turn(ws)
        self.assertEqual(types_of(turn), ["work_items", "token", "done"])
        self.assertEqual(self.h.router_script.calls, [])
        calls = self.h.orchestrator.dispatch_calls
        self.assertEqual([i.capability for i in calls[0].decision.intents], ["cost-finops"])
        self.assertIn("action=delegate", "\n".join(logs.output))

    def test_entry_pick_without_the_story_is_refused_without_dispatch(self):
        """
        @purpose FR2.2／NFR4 的 deny 側：沒有 C1 的角色用結構化欄位也不能交辦成本分析。
        @given Developer（無 C1）
        @step 送 user_message(capability=cost-finops) | token（固定說明）、done；dispatch 0 次
        @pass 權限在伺服器端再檢查一次
        @story US8.1
        @api WS /api/brain/ws -> 101
        """
        from services.brain_gateway import ENTRY_FORBIDDEN_MESSAGE

        with TestClient(self.h.app) as client, self.connect(client, "dev") as ws:
            hello(ws)
            self._entry_pick(ws, "cost-finops")
            turn = read_turn(ws)
        self.assertEqual(types_of(turn), ["token", "done"])
        self.assertEqual(turn[0]["payload"]["text"], ENTRY_FORBIDDEN_MESSAGE)
        self.assertEqual(self.h.orchestrator.dispatch_calls, [])

    def test_entry_pick_rejects_a_capability_outside_the_closed_set(self):
        """
        @purpose 契約：capability 是封閉集合；不在集合內的值被契約驗證擋下（INVALID_REQUEST，非輪次錯誤）。
        @given 已連線
        @step 送 capability="iac-generate" | error(INVALID_REQUEST)，turnId=null；dispatch 0 次
        @pass 值域被鎖住
        @story US8.1
        @api WS /api/brain/ws -> 101
        """
        with TestClient(self.h.app) as client, self.connect(client) as ws:
            hello(ws)
            self._entry_pick(ws, "iac-generate")
            assert_non_turn_error(self, recv_json(ws), "INVALID_REQUEST")
        self.assertEqual(self.h.orchestrator.dispatch_calls, [])


if __name__ == "__main__":
    unittest.main()
