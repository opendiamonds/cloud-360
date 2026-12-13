import type { IacStep } from './iacTypes';

export const IAC_GROUP_LABEL = '基礎建設';

export const IAC_NAV_ITEMS: {
  step: IacStep;
  storyId: 'D1' | 'D2' | 'D3';
  path: string;
  label: string;
}[] = [
  { step: 'generate', storyId: 'D1', path: '/iac/generate', label: 'Terraform 產出' },
  { step: 'scan', storyId: 'D2', path: '/iac/scan', label: 'IaC 安全掃描' },
  { step: 'secrets', storyId: 'D3', path: '/iac/secrets', label: 'Secret／敏感值' },
];

export function iacNavItem(step: string | undefined) {
  return IAC_NAV_ITEMS.find((item) => item.step === step);
}

/** 導頁時應帶上脈絡列架構圖的路徑（讀 `?diagramId=`）。成本頁用 estimate，不在此列。 */
function acceptsDiagramQuery(path: string): boolean {
  return path.startsWith('/iac/') || path === '/assessment' || path.startsWith('/assessment?');
}

/**
 * 從大腦入口／推薦導向會吃架構圖的頁面時，帶上脈絡列目前選定的圖（與 Workspace「產生 IaC」相同的 `?diagramId=`）。
 * 涵蓋全部 `/iac/…`（Terraform／掃描／Secret）與 `/assessment`；沒有有效圖 id、或不支援的路徑則原樣回傳。
 */
export function iacPathWithDiagram(path: string, diagramId: string | null | undefined): string {
  if (!acceptsDiagramQuery(path)) return path;
  if (diagramId == null || diagramId === '') return path;
  const id = Number(diagramId);
  if (!Number.isInteger(id) || id <= 0) return path;
  const hash = path.indexOf('#');
  const withoutHash = hash >= 0 ? path.slice(0, hash) : path;
  const frag = hash >= 0 ? path.slice(hash) : '';
  const sep = withoutHash.includes('?') ? '&' : '?';
  return `${withoutHash}${sep}diagramId=${id}${frag}`;
}
