/**
 * workId.ts — 未存檔的工作編號（BR4.7）
 *
 * 每份空白畫布一個隨機編號，後端以它分辨不同的工作；存檔後改用圖的編號。
 * 使用 `crypto.getRandomValues`：`crypto.randomUUID` 只在加密連線或 localhost 才有，
 * 以 http 開啟的測試環境會讀不到。
 */
export function newWorkId(): string {
  const bytes = crypto.getRandomValues(new Uint8Array(16));
  return Array.from(bytes, (byte) => byte.toString(16).padStart(2, '0')).join('');
}
