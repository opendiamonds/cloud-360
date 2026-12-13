import React from 'react';
import { useNavigate } from 'react-router-dom';
import { useAuth } from '../../context/auth-context';
import { useBrainSession } from '../../brain/brainSession';
import { iacPathWithDiagram } from '../../iac/iacNav';
import { entryPickText, permittedGroups, type FeatureService } from '../../nav/featureGroups';

interface Props {
  /** 目前展開子服務清單的大功能；null 為收合。由 `EntryPage` 持有，使用者再輸入時可一併收起（FR4.1）。 */
  openGroupId: string | null;
  onOpenGroup: (groupId: string | null) => void;
  /** 子服務清單被回絕：把焦點交還輸入列（FR2.5）。 */
  onDismiss: () => void;
}

/**
 * 問候下面的大功能入口（261213-brain-entry-ux FR1／FR2）。
 *
 * 卡片是使用者**有權限**的頂層大功能（架構、成本、基礎建設；專案管理與系統管理不列入，見
 * `nav/featureGroups.ts`），權限與側欄同一來源，每次渲染依目前使用者重算：權限被加上就出現，被拿掉就消失。
 * 點一個大功能立即展開該組的子服務清單——可交辦的以結構化 `capability` 交給大腦（跳過意圖猜測），
 * 其餘（基礎建設）導向對應頁面。沒有任何可用功能時顯示一句說明並保留輸入列。對話開始之後仍留在入口上。
 */
export const EntryEmptyState: React.FC<Props> = ({ openGroupId, onOpenGroup, onDismiss }) => {
  const { can, canArch } = useAuth();
  const conn = useBrainSession();
  const navigate = useNavigate();
  const groups = permittedGroups({ can, canArch });
  const open = groups.find((entry) => entry.group.id === openGroupId) ?? null;
  const ready = conn.status === 'ready';

  const pickService = (service: FeatureService) => {
    onOpenGroup(null);
    if (service.dispatchable && service.capability) {
      conn.sendUserMessage(entryPickText(service), { capability: service.capability });
      return;
    }
    navigate(iacPathWithDiagram(service.path, conn.target?.diagramId));
  };

  const dismiss = () => {
    onOpenGroup(null);
    onDismiss();
  };

  return (
    <div data-testid="brain-empty-state" className="rounded-2xl border border-gray-200 bg-white p-4">
      <p className="text-base font-semibold text-gray-900">你好，想請大腦幫你做什麼？</p>
      {groups.length > 0 ? (
        <ul className="mt-3 flex flex-wrap gap-2">
          {groups.map(({ group }) => (
            <li key={group.id}>
              <button
                type="button"
                data-testid={`brain-empty-card-${group.id}`}
                aria-expanded={openGroupId === group.id}
                onClick={() => onOpenGroup(openGroupId === group.id ? null : group.id)}
                className={`rounded-xl border px-4 py-2 text-left text-sm font-semibold hover:border-brand-300 hover:bg-brand-50 ${
                  openGroupId === group.id ? 'border-brand-300 bg-brand-50 text-brand-700' : 'border-gray-200 text-gray-900'
                }`}
              >
                {group.label}
              </button>
            </li>
          ))}
        </ul>
      ) : (
        <p data-testid="brain-empty-no-features" className="mt-3 text-sm text-gray-600">
          目前沒有開放給你的功能，請直接說出你要做什麼，或聯絡管理員調整權限。
        </p>
      )}
      {open && (
        <div
          role="group"
          aria-label={`請選擇${open.group.label}的功能`}
          data-testid="brain-subservices"
          data-group={open.group.id}
          className="mt-3 rounded-xl border border-gray-200 p-3 text-sm"
        >
          <p className="font-semibold text-gray-800">你想用{open.group.label}的哪一項？</p>
          <ul className="mt-2 space-y-1">
            {open.services.map((service) => (
              <li key={service.id}>
                <button
                  type="button"
                  data-testid={`brain-subservice-${service.id}`}
                  data-mode={service.dispatchable ? 'delegate' : 'navigate'}
                  disabled={service.dispatchable && !ready}
                  onClick={() => pickService(service)}
                  className="w-full rounded-lg border border-brand-200 px-3 py-1.5 text-left font-semibold text-brand-700 hover:bg-brand-50 disabled:opacity-50"
                >
                  {service.brainName}
                  {!service.dispatchable && <span className="ml-2 text-xs font-normal text-gray-500">前往頁面</span>}
                </button>
              </li>
            ))}
          </ul>
          <button
            type="button"
            data-testid="brain-subservices-dismiss"
            onClick={dismiss}
            className="mt-2 rounded-lg border border-dashed border-gray-400 px-2 py-1 text-gray-600"
          >
            都不是，我再講一次
          </button>
        </div>
      )}
      <p className="mt-3 text-sm text-gray-600">或直接說出你要做什麼</p>
    </div>
  );
};
