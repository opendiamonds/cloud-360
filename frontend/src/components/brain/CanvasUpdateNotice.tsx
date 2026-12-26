import React from 'react';

/** `conflict`：大腦與使用者都改過；`failed`：大腦已更新，但讀不到新版。 */
export type CanvasUpdateState = 'conflict' | 'failed';

interface Props {
  state: CanvasUpdateState;
  busy: boolean;
  onLoad: () => void;
  onKeep: () => void;
}

const TEXT: Record<CanvasUpdateState, string> = {
  conflict: '大腦已更新這張圖，但你也改過。請選擇要留下哪一份，選好之前不會自動儲存。',
  failed: '大腦已更新這張圖，但讀不到新版。請再載入一次，載入之前不會自動儲存。',
};

const BUTTON = 'font-semibold text-brand-700 hover:underline disabled:opacity-40 disabled:no-underline';

/** 大腦改了目前開啟的圖、但不能直接換掉畫布時的提示。 */
export const CanvasUpdateNotice: React.FC<Props> = ({ state, busy, onLoad, onKeep }) => (
  <div
    role="status"
    data-testid="brain-canvas-notice"
    className="flex flex-wrap items-center gap-3 bg-amber-50 border-b border-amber-100 px-4 py-2 text-sm text-amber-800"
  >
    <span>{TEXT[state]}</span>
    <button type="button" onClick={onLoad} disabled={busy} className={BUTTON}>
      載入新版
    </button>
    <button type="button" onClick={onKeep} disabled={busy} className={BUTTON}>
      保留我的修改
    </button>
  </div>
);
