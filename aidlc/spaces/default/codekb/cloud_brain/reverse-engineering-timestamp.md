# Reverse Engineering Timestamp

## Run Record

- Date: 2026-12-13
- Commit: 20c581b9213c42bbe9f307d1df8a40af9a9db179

本次是 STALE store 上的 focused／Minimal 掃描（intent `261213-brain-entry-ux`）。`analyzed.paths` 僅含本輪深讀路徑；先前 full scan 的 `./` 與原 shallow 一併降級進 `shallow.paths`。`kind: partial`，不含 `./`。

## Scope of Analysis

```yaml
scope_version: 1
kind: partial
intent: 261213-brain-entry-ux
fingerprint: d1c77c9a715076806ca8b358dc932630e4bd17a6
analyzed:
  paths:
    - frontend/src/components/brain/
    - frontend/src/brain/
    - frontend/src/components/Sidebar.tsx
    - frontend/src/App.tsx
    - frontend/src/projects/
    - frontend/src/pages/SharedProjectsPage.tsx
    - frontend/src/pages/ProjectDetailPage.tsx
    - backend/services/intent_routing.py
    - backend/services/intent_routing_decisions.py
    - backend/services/intent_routing_port.py
    - backend/services/intent_routing_predicate.py
    - backend/services/intent_routing_types.py
    - backend/services/intent_routing_config.py
    - backend/services/intent_routing_context.py
    - backend/services/brain_gateway.py
    - backend/services/brain_gateway_rules.py
    - backend/services/project_access.py
    - backend/services/hierarchy_facade.py
    - backend/services/work_orchestrator_rules.py
    - backend/services/work_orchestrator.py
  components:
    - 專案階層
    - 分享面
    - 大腦閘道與對話
    - Web 殼層
shallow:
  paths:
    - ./
    - backend/tests/
    - backend/tests_pg/
    - backend/tests_redis/
    - frontend/tests/
    - backend/services/diagram_builder.py
    - backend/cost/
    - backend/iac/
    - backend/mcp_bridge/
    - backend/lenses/
    - backend/prompts/
    - backend/scripts/
    - scripts/
    - frontend/src/components/cost/
    - frontend/src/components/memory/
    - frontend/src/components/iac/
    - frontend/src/pages/WorkspacePage.tsx
    - frontend/src/pages/CostPage.tsx
    - frontend/src/pages/AssessmentPage.tsx
    - frontend/src/pages/MemoryPage.tsx
    - frontend/src/pages/IacPage.tsx
    - frontend/src/pages/AdminPage.tsx
    - .github/workflows/
    - deploy/
    - schema.sql
    - schema_rbac.sql
    - backend/services/membership_facade.py
    - backend/services/membership_service.py
    - backend/services/hierarchy_router.py
    - backend/services/hierarchy_service.py
```
