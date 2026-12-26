import { parseChoiceOptions, type ChatChoiceOption } from '../utils/parseChoiceOptions';
import type { TranscriptItem } from './brainTranscript';

export interface ActiveBrainChoices {
  itemId: string;
  options: ChatChoiceOption[];
}

/**
 * 找出目前對話中「待使用者作答」的最後一則大腦選擇題訊息。
 *
 * 只看最後一則使用者訊息之後的大腦回覆：
 * - 若有未決的大腦反問（clarify 處於 default／picking），不額外顯示文字選擇題按鈕；
 * - 架構設計提問後，編排器常會再補送一則「架構設計在等你回覆上面的問題」提示，
 *   因此從最後一則 user 之後的 done 大腦訊息中，取最後一則含合法選擇題者。
 */
export function findActiveBrainChoices(items: readonly TranscriptItem[]): ActiveBrainChoices | null {
  let lastUserIdx = -1;
  for (let i = items.length - 1; i >= 0; i -= 1) {
    if (items[i].kind === 'user') {
      lastUserIdx = i;
      break;
    }
  }

  for (let i = items.length - 1; i > lastUserIdx; i -= 1) {
    const item = items[i];
    if (item.kind === 'clarify' && (item.state === 'default' || item.state === 'picking')) {
      return null;
    }
  }

  for (let i = items.length - 1; i > lastUserIdx; i -= 1) {
    const item = items[i];
    if (item.kind !== 'brain' || item.status !== 'done') continue;
    const options = parseChoiceOptions(item.text);
    if (options.length >= 2) {
      return { itemId: item.id, options };
    }
  }

  return null;
}

