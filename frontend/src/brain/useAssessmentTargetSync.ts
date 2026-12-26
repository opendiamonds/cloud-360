/**
 * useAssessmentTargetSync — `/assessment` 與作業對象的雙向同步掛點（`BR97.5`、`BR97.6`）
 *
 * 判斷與 `/workspace` 共用：核心 `useTargetSyncCore` 與純函式 `decideInitialAlignment` 皆在
 * `useWorkspaceTargetSync.ts`（`NFR2.141`：快照先到、後到由同一份判斷承載）。本頁差異只在輸入：
 * 選定的圖以網址參數為初始值（`BR97.5` (1)），之後以最後一次選擇為準；未儲存內容＝
 * `hasUnsavedAssessmentWork`（security-design §六之三），優化中視同有未儲存內容且提示的「開啟這張圖」停用；
 * 就緒＝圖清單請求已結束。
 */

import type { BrainConnection } from './brainSession';
import { useTargetSyncCore, type OwnedDiagram, type TargetSync } from './useWorkspaceTargetSync';
import { OPTIMIZING_REASON, hasUnsavedAssessmentWork } from '../utils/unsavedWork';

interface AssessmentSyncInput {
  selectedDiagramId: number | null;
  urlDiagramId: number | null;
  diagrams: readonly OwnedDiagram[];
  uploadedXml: string | null;
  optimizeDraft: unknown;
  optimizing: boolean;
  openDiagram: (id: number) => void;
}

export function useAssessmentTargetSync(conn: BrainConnection, input: AssessmentSyncInput): TargetSync {
  return useTargetSyncCore(conn, {
    currentDiagramId: input.selectedDiagramId,
    urlDiagramId: input.urlDiagramId,
    diagrams: input.diagrams,
    unsaved: hasUnsavedAssessmentWork(input.uploadedXml, input.optimizeDraft, input.optimizing),
    openBlockedReason: input.optimizing ? OPTIMIZING_REASON : null,
    unsavedCanvas: input.selectedDiagramId === null && input.uploadedXml !== null,
    openDiagram: input.openDiagram,
  });
}
