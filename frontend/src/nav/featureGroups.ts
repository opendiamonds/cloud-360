import { IAC_GROUP_LABEL, IAC_NAV_ITEMS } from '../iac/iacNav';
import type { StoryAction } from '../context/auth-context';

/**
 * 功能分組的單一來源（261213-brain-entry-ux，NFR4）。
 *
 * 側欄（`Sidebar.tsx`）的「架構／成本／基礎建設」三組與入口頁的大功能卡片、子服務清單都讀這裡，
 * 所以 `/` 上看到的與側欄一致、權限判定走同一組 `can`／`canArch`，不另寫一份。
 *
 * 範圍刻意收斂：專案管理與系統管理**不**列為入口的大功能（FR1.1），這裡只在 `EXCLUDED_BRAIN_ENTRY_GROUPS`
 * 以標記表達，沒有它們的服務項目。後端推薦目錄（`backend/services/brain_entry_services.py`）的路徑、story id
 * 與慣用名必須與這裡逐項一致，由 `backend/tests/test_brain_entry_recommend.py` 的漂移測試把關。
 */

export type BrainCapability = 'architecture-design' | 'well-architected-review' | 'cost-finops';

export type FeatureGroupId = 'architecture' | 'cost' | 'iac';

export interface FeatureService {
  /** 與後端目錄的 `service_id` 相同。 */
  id: string;
  groupId: FeatureGroupId;
  /** 大腦對話中的慣用名（OQ1 已決議，與 `CAPABILITY_NAMES` 一致）。 */
  brainName: string;
  /** 側欄上的標籤（與入口慣用名不同的地方保持原樣，側欄可見行為不變）。 */
  navLabel: string;
  path: string;
  /** 以 `can(storyId, 'view')` 判定；架構設計改走 `canArch('view')`（見 `archView`）。 */
  storyId: string;
  archView?: true;
  /** 可由大腦交辦的能力；導頁項為 `null`。 */
  capability: BrainCapability | null;
  dispatchable: boolean;
  /** IaC 頁籤（沿用既有 `nav-iac-<step>` testid）。 */
  iacStep?: string;
}

export interface FeatureGroup {
  id: FeatureGroupId;
  label: string;
  services: readonly FeatureService[];
}

export interface Permissions {
  can: (storyId: string, action?: StoryAction) => boolean;
  canArch: (action?: StoryAction) => boolean;
}

const ARCHITECTURE_SERVICES: readonly FeatureService[] = [
  {
    id: 'architecture-design',
    groupId: 'architecture',
    brainName: '架構設計',
    navLabel: '架構圖生成',
    path: '/workspace',
    storyId: 'A1',
    archView: true,
    capability: 'architecture-design',
    dispatchable: true,
  },
  {
    id: 'architecture-review',
    groupId: 'architecture',
    brainName: '架構檢視',
    navLabel: '評估儀表板',
    path: '/assessment',
    storyId: 'A3',
    capability: 'well-architected-review',
    dispatchable: true,
  },
];

const COST_SERVICES: readonly FeatureService[] = [
  {
    id: 'cost-analysis',
    groupId: 'cost',
    brainName: '成本分析',
    navLabel: '預估成本',
    path: '/cost',
    storyId: 'C1',
    capability: 'cost-finops',
    dispatchable: true,
  },
];

/** 基礎建設三項直接取自 `IAC_NAV_ITEMS`（側欄同一來源）；IaC 沒有大腦能力，一律導頁。 */
const IAC_SERVICES: readonly FeatureService[] = IAC_NAV_ITEMS.map((item) => ({
  id: `iac-${item.step}`,
  groupId: 'iac',
  brainName: item.label,
  navLabel: item.label,
  path: item.path,
  storyId: item.storyId,
  capability: null,
  dispatchable: false,
  iacStep: item.step,
}));

export const FEATURE_GROUPS: readonly FeatureGroup[] = [
  { id: 'architecture', label: '架構', services: ARCHITECTURE_SERVICES },
  { id: 'cost', label: '成本', services: COST_SERVICES },
  { id: 'iac', label: IAC_GROUP_LABEL, services: IAC_SERVICES },
];

/** 入口不當大功能呈現的側欄群組（FR1.1）；僅作標記，沒有服務項目。 */
export const EXCLUDED_BRAIN_ENTRY_GROUPS: readonly { id: string; label: string; excludeFromBrainEntry: true }[] = [
  { id: 'projects', label: '專案管理', excludeFromBrainEntry: true },
  { id: 'admin', label: '系統管理', excludeFromBrainEntry: true },
];

export function canSeeService(service: FeatureService, perms: Permissions): boolean {
  return service.archView ? perms.canArch('view') : perms.can(service.storyId, 'view');
}

export function permittedServices(group: FeatureGroup, perms: Permissions): FeatureService[] {
  return group.services.filter((service) => canSeeService(service, perms));
}

export interface PermittedGroup {
  group: FeatureGroup;
  services: FeatureService[];
}

/** 至少有一個有權限服務的大功能，依側欄順序。 */
export function permittedGroups(perms: Permissions): PermittedGroup[] {
  return FEATURE_GROUPS.map((group) => ({ group, services: permittedServices(group, perms) })).filter(
    (entry) => entry.services.length > 0,
  );
}

export function groupById(id: string): FeatureGroup | undefined {
  return FEATURE_GROUPS.find((group) => group.id === id);
}

/** 入口點選可交辦子服務時送出的句子（結構化 capability 另帶，閘道不再猜意圖）。 */
export function entryPickText(service: FeatureService): string {
  return `我想做「${service.brainName}」`;
}
