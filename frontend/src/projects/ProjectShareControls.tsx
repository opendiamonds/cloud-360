import React, { useEffect, useRef, useState } from 'react';
import {
  ApiError,
  deleteProject,
  fetchDeletionPreview,
  listProjectShares,
  listShareUsers,
  revokeShare,
  shareProject,
  type DeletionPreviewOut,
  type ProjectOut,
  type ShareRowOut,
  type ShareUserOut,
} from './projectsApi';

type Props = {
  token: string;
  project: ProjectOut;
  canShare: boolean;
  canDelete: boolean;
  onRefresh: () => void;
};

function isTimeout(err: unknown): boolean {
  return err instanceof ApiError && err.message === '等待超過 10 秒';
}

export const ProjectShareControls: React.FC<Props> = ({
  token,
  project,
  canShare,
  canDelete,
  onRefresh,
}) => {
  const [shareOpen, setShareOpen] = useState(false);
  const [recipient, setRecipient] = useState('');
  const [users, setUsers] = useState<ShareUserOut[] | null>(null);
  const [shareMessage, setShareMessage] = useState('');
  const [shares, setShares] = useState<ShareRowOut[] | null>(null);
  const [revokeTarget, setRevokeTarget] = useState<ShareRowOut | null>(null);
  const [preview, setPreview] = useState<DeletionPreviewOut | null>(null);
  const [actionMessage, setActionMessage] = useState('');
  const confirmRef = useRef<HTMLButtonElement>(null);

  useEffect(() => {
    confirmRef.current?.focus();
  }, [preview, revokeTarget]);

  const refreshShares = () => {
    listProjectShares(token, project.id)
      .then(setShares)
      .catch((err: unknown) => {
        setShares([]);
        setShareMessage(err instanceof ApiError ? err.message : '讀取分享失敗');
      });
  };

  const openShare = () => {
    setShareOpen(true);
    setShareMessage('');
    setUsers(null);
    refreshShares();
    listShareUsers(token)
      .then(setUsers)
      .catch((err: unknown) => {
        setUsers([]);
        setShareMessage(err instanceof ApiError ? err.message : '讀取使用者失敗');
      });
  };

  const submitShare = () => {
    const recipientUserId = Number(recipient);
    if (!Number.isInteger(recipientUserId) || recipientUserId <= 0) {
      setShareMessage('請選擇使用者');
      return;
    }
    shareProject(token, project.id, recipientUserId)
      .then((result) => {
        setShareMessage(result.already_shared ? '已經分享給這位使用者' : '已分享');
        refreshShares();
      })
      .catch((err: unknown) => {
        if (isTimeout(err)) {
          setShareMessage('等待超過 10 秒，已重新載入，沒有再次送出');
          onRefresh();
          return;
        }
        setShareMessage(err instanceof ApiError ? err.message : '分享失敗');
      });
  };

  const confirmRevoke = () => {
    if (!revokeTarget) return;
    const target = revokeTarget;
    revokeShare(token, project.id, target.recipient_user_id)
      .then(() => {
        setRevokeTarget(null);
        setActionMessage(`已收回 ${project.name} 對 ${target.username} 的分享`);
        refreshShares();
        onRefresh();
      })
      .catch((err: unknown) => {
        if (isTimeout(err)) {
          setRevokeTarget(null);
          setActionMessage('等待超過 10 秒，已重新載入，沒有再次送出');
          onRefresh();
          return;
        }
        setActionMessage(err instanceof ApiError ? err.message : '收回失敗');
      });
  };

  const openDelete = () => {
    setActionMessage('');
    fetchDeletionPreview(token, project.id)
      .then(setPreview)
      .catch((err: unknown) => {
        setActionMessage(err instanceof ApiError ? err.message : '讀取刪除內容失敗');
      });
  };

  const confirmDelete = () => {
    deleteProject(token, project.id)
      .then(() => {
        setPreview(null);
        onRefresh();
      })
      .catch((err: unknown) => {
        if (isTimeout(err)) {
          setPreview(null);
          setActionMessage('等待超過 10 秒，已重新載入，沒有再次送出');
          onRefresh();
          return;
        }
        setActionMessage(err instanceof ApiError ? err.message : '刪除失敗');
      });
  };

  return (
    <div className="mt-2 flex flex-col gap-2">
      <p className="text-sm text-gray-600" data-testid={`project-owner-${project.id}`}>
        建立者 {project.owner_user_id}
      </p>
      <div className="flex flex-wrap gap-2">
        {canShare && (
          <button
            type="button"
            data-testid={`project-share-${project.id}`}
            className="rounded-xl border border-gray-200 px-3 py-1.5 text-sm font-bold text-gray-800"
            onClick={openShare}
          >
            分享
          </button>
        )}
        {canDelete && (
          <button
            type="button"
            data-testid={`project-delete-${project.id}`}
            className="rounded-xl border border-gray-200 px-3 py-1.5 text-sm font-bold text-gray-800"
            onClick={openDelete}
          >
            刪除
          </button>
        )}
      </div>
      {shareMessage && (
        <p className="text-sm text-gray-800" data-testid={`project-share-message-${project.id}`}>
          {shareMessage}
        </p>
      )}
      {actionMessage && (
        <p className="text-sm text-gray-800" data-testid={`project-action-message-${project.id}`}>
          {actionMessage}
        </p>
      )}
      {shareOpen && canShare && (
        <div className="rounded-xl border border-gray-100 p-3" data-testid={`project-share-panel-${project.id}`}>
          <label className="block text-sm text-gray-700" htmlFor={`share-recipient-${project.id}`}>
            分享給
          </label>
          <select
            id={`share-recipient-${project.id}`}
            data-testid={`project-share-recipient-${project.id}`}
            value={recipient}
            onChange={(event) => setRecipient(event.target.value)}
            className="mt-1 w-full rounded-lg border border-gray-200 bg-white px-2 py-1 text-sm"
          >
            <option value="">{users === null ? '載入使用者…' : '請選擇使用者'}</option>
            {(users ?? []).map((user) => (
              <option key={user.id} value={String(user.id)}>
                {user.username}
              </option>
            ))}
          </select>
          <button
            type="button"
            data-testid={`project-share-submit-${project.id}`}
            className="mt-2 rounded-xl bg-brand-600 px-3 py-1.5 text-sm font-bold text-white"
            onClick={submitShare}
          >
            送出分享
          </button>
          <ul className="mt-2 space-y-1">
            {(shares ?? []).map((share) => (
              <li key={share.share_id} className="flex items-center gap-2 text-sm text-gray-800">
                <span>{share.username}</span>
                <button
                  type="button"
                  data-testid={`project-revoke-${project.id}-${share.recipient_user_id}`}
                  className="rounded-lg border border-gray-200 px-2 py-1 text-sm"
                  onClick={() => setRevokeTarget(share)}
                >
                  收回
                </button>
              </li>
            ))}
          </ul>
        </div>
      )}
      {revokeTarget && (
        <div
          role="dialog"
          aria-modal="true"
          aria-labelledby={`revoke-title-${project.id}`}
          data-testid={`project-revoke-dialog-${project.id}`}
          className="rounded-xl border border-gray-200 bg-white p-3"
          onKeyDown={(event) => {
            if (event.key === 'Escape') setRevokeTarget(null);
          }}
        >
          <p id={`revoke-title-${project.id}`} className="text-sm text-gray-900">
            收回「{project.name}」對 {revokeTarget.username} 的分享？
          </p>
          <div className="mt-2 flex gap-2">
            <button
              type="button"
              className="rounded-xl border border-gray-200 px-3 py-1.5 text-sm"
              onClick={() => setRevokeTarget(null)}
            >
              取消
            </button>
            <button
              ref={confirmRef}
              type="button"
              data-testid={`project-revoke-confirm-${project.id}`}
              className="rounded-xl bg-brand-600 px-3 py-1.5 text-sm font-bold text-white"
              onClick={confirmRevoke}
            >
              確認收回
            </button>
          </div>
        </div>
      )}
      {preview && (
        <div
          role="dialog"
          aria-modal="true"
          aria-labelledby={`delete-title-${project.id}`}
          data-testid={`project-delete-dialog-${project.id}`}
          className="rounded-xl border border-gray-200 bg-white p-3"
          onKeyDown={(event) => {
            if (event.key === 'Escape') setPreview(null);
          }}
        >
          <p id={`delete-title-${project.id}`} className="text-sm font-bold text-gray-900">
            刪除「{preview.name}」之後不能復原。
          </p>
          <p className="mt-1 text-sm text-gray-800">
            系統：{preview.systems.length === 0 ? '沒有' : preview.systems.join('、')}
          </p>
          <p className="text-sm text-gray-800">
            成員：
            {preview.members.length === 0
              ? '沒有'
              : preview.members.map((member) => member.username).join('、')}
          </p>
          <p className="text-sm text-gray-800">
            分享：
            {preview.shares.length === 0
              ? '沒有'
              : preview.shares.map((share) => share.username).join('、')}
          </p>
          <p className="mt-1 text-sm text-gray-800">架構圖會留在原來的擁有者，只解除掛載。</p>
          <div className="mt-2 flex gap-2">
            <button
              type="button"
              data-testid={`project-delete-cancel-${project.id}`}
              className="rounded-xl border border-gray-200 px-3 py-1.5 text-sm"
              onClick={() => setPreview(null)}
            >
              取消
            </button>
            <button
              ref={confirmRef}
              type="button"
              data-testid={`project-delete-confirm-${project.id}`}
              className="rounded-xl bg-brand-600 px-3 py-1.5 text-sm font-bold text-white"
              onClick={confirmDelete}
            >
              確認刪除
            </button>
          </div>
        </div>
      )}
    </div>
  );
};
