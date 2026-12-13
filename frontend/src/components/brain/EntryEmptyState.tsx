import React from 'react';
import { useAuth } from '../../context/auth-context';

const EXAMPLE_ARCHITECTURE = '幫我畫一張電商網站的雲端架構圖';
const EXAMPLE_REVIEW = '幫我檢查這份架構符不符合 Well-Architected';
const EXAMPLE_COST = '這份架構每個月大概要花多少錢？';
const EXAMPLE_TERRAFORM = '幫我把這張架構圖產出 Terraform';
const EXAMPLE_SCAN = '幫我掃描這份 Terraform 有沒有安全問題';
const EXAMPLE_SECRETS = '幫我把草稿裡的敏感值改成 Secret 引用';

const AGENT_PROMPTS = [
  { id: 'architecture', storyId: 'A1', title: '架構設計', text: EXAMPLE_ARCHITECTURE, arch: true },
  { id: 'review', storyId: 'A3', title: '架構檢視', text: EXAMPLE_REVIEW, arch: false },
  { id: 'cost', storyId: 'C1', title: '成本分析', text: EXAMPLE_COST, arch: false },
  { id: 'terraform', storyId: 'D1', title: 'Terraform 產出', text: EXAMPLE_TERRAFORM, arch: false },
  { id: 'scan', storyId: 'D2', title: 'IaC 安全掃描', text: EXAMPLE_SCAN, arch: false },
  { id: 'secrets', storyId: 'D3', title: 'Secret／敏感值', text: EXAMPLE_SECRETS, arch: false },
] as const;

/**
 * 問候下面的提示詞。每次渲染都依目前使用者的檢視權限重算：
 * 權限被加上就出現，被拿掉就消失。對話開始之後仍留在入口上。
 * 點一句把文字填入輸入列並聚焦，不送出。
 */
export const EntryEmptyState: React.FC<{ onPick: (text: string) => void }> = ({ onPick }) => {
  const { can, canArch } = useAuth();
  const prompts = AGENT_PROMPTS.filter((prompt) =>
    prompt.arch ? canArch('view') : can(prompt.storyId, 'view'),
  );

  return (
    <div data-testid="brain-empty-state" className="rounded-2xl border border-gray-200 bg-white p-4">
      <p className="text-base font-semibold text-gray-900">你好，想請大腦幫你做什麼？</p>
      {prompts.length > 0 && (
        <ul className="mt-3 flex flex-col gap-2">
          {prompts.map((prompt) => (
            <li key={prompt.id}>
              <button
                type="button"
                data-testid={`brain-empty-card-${prompt.id}`}
                onClick={() => onPick(prompt.text)}
                className="w-full rounded-xl border border-gray-200 px-3 py-2 text-left hover:border-brand-300 hover:bg-brand-50"
              >
                <span className="block text-xs font-semibold text-gray-500">{prompt.title}</span>
                <span className="block text-sm text-gray-900">{prompt.text}</span>
              </button>
            </li>
          ))}
        </ul>
      )}
      <p className="mt-3 text-sm text-gray-600">或直接說出你要做什麼</p>
    </div>
  );
};
