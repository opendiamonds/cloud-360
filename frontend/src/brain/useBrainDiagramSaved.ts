/**
 * useBrainDiagramSaved — 大腦把架構圖存回伺服器時通知頁面。
 *
 * 判斷依據是工作項的 `sideEffect` 由別的值變成非 `none`，不看「完成」：架構設計只回問題、沒有存圖時
 * 也會是「完成」。第一次見到的工作項只記錄、不通知，連線快照帶來的舊工作因此不會觸發。
 * `sideEffect` 也可能是「可能已存回」，且 `WorkItem` 沒有圖的編號，所以頁面必須重讀目前的圖來確認有沒有變。
 */
import { useEffect, useRef } from 'react';
import type { WorkItem } from './brainProtocol';

export function useBrainDiagramSaved(workItems: readonly WorkItem[], onSaved: () => void): void {
  const seenRef = useRef(new Map<string, string>());
  const onSavedRef = useRef(onSaved);
  useEffect(() => {
    onSavedRef.current = onSaved;
  });
  useEffect(() => {
    let saved = false;
    for (const item of workItems) {
      if (item.capability !== 'architecture-design') continue;
      const before = seenRef.current.get(item.workItemId);
      seenRef.current.set(item.workItemId, item.sideEffect);
      if (before !== undefined && before !== item.sideEffect && item.sideEffect !== 'none') saved = true;
    }
    if (saved) onSavedRef.current();
  }, [workItems]);
}
