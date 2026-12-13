import React, { useEffect, useRef } from 'react';
import { useBrainAssistant } from '../../brain/brainAssistant';
import { useBrainSession } from '../../brain/brainSession';
import { useBrainTranscript } from '../../brain/brainTranscript';
import { BrainInput } from './BrainInput';
import { ConnectionNotice } from './ConnectionNotice';
import { ConversationView } from './ConversationView';

interface WorkspaceBrainPanelProps {
  collapsed: boolean;
  onToggleCollapsed: () => void;
}

/**
 * WorkspaceBrainPanel — 工作區左側嵌入式大腦小助手對話面板
 *
 * 展開時嵌入工作區左側（與入口頁、右下角浮動小助手共享同一條連線、同一份對話紀錄與草稿），
 * 此時右下角浮動大腦小圖會自動隱藏；收合時左側縮為細條，右下角恢復顯示大腦小圖可繼續對話。
 */
export const WorkspaceBrainPanel: React.FC<WorkspaceBrainPanelProps> = ({
  collapsed,
  onToggleCollapsed,
}) => {
  const conn = useBrainSession();
  const { draft, setDraft } = useBrainAssistant();
  const { state } = useBrainTranscript();
  const scrollRef = useRef<HTMLDivElement>(null);
  const seg = state.segments[conn.readSegment];
  const itemCount = seg.items.length;
  const lastTextLength =
    itemCount > 0 && seg.items[itemCount - 1].kind === 'brain'
      ? (seg.items[itemCount - 1] as { text: string }).text.length
      : 0;

  useEffect(() => {
    if (!collapsed && scrollRef.current) {
      scrollRef.current.scrollTop = scrollRef.current.scrollHeight;
    }
  }, [collapsed, itemCount, lastTextLength, conn.awaitingReply]);

  if (collapsed) {
    return (
      <div
        data-testid="workspace-brain-panel-collapsed"
        className="flex flex-col h-full w-12 shrink-0 bg-[#fcfdff] border-r border-gray-200/60 relative z-10 shadow-[8px_0_30px_rgba(0,0,0,0.015)]"
      >
        <div className="flex flex-col items-center gap-3 py-4 h-full">
          <button
            type="button"
            data-testid="workspace-brain-expand"
            onClick={onToggleCollapsed}
            className="w-9 h-9 rounded-xl bg-white border border-gray-200 text-brand-600 hover:bg-brand-50 hover:border-brand-200 shadow-sm flex items-center justify-center transition-colors"
            title="展開大腦小助手面板"
            aria-label="展開對話面板"
          >
            <svg className="w-4 h-4" fill="none" viewBox="0 0 24 24" stroke="currentColor">
              <path
                strokeLinecap="round"
                strokeLinejoin="round"
                strokeWidth={2.5}
                d="M13 5l7 7-7 7M5 5l7 7-7 7"
              />
            </svg>
          </button>
          <div className="flex-1 flex items-center justify-center min-h-0" aria-hidden>
            <span
              className="text-[11px] font-bold tracking-widest text-gray-400 select-none"
              style={{ writingMode: 'vertical-rl' }}
            >
              大腦小助手
            </span>
          </div>
          {conn.awaitingReply && (
            <div
              className="w-2.5 h-2.5 rounded-full bg-brand-500 animate-pulse mb-2"
              title="大腦回覆中"
            />
          )}
          {itemCount > 0 && (
            <span className="mb-2 text-[10px] font-bold text-gray-400 tabular-nums">
              {itemCount}
            </span>
          )}
        </div>
      </div>
    );
  }

  return (
    <section
      aria-label="大腦小助手"
      data-testid="workspace-brain-panel"
      className="flex flex-col h-full bg-[#fcfdff] border-r border-gray-200/60 w-[420px] shrink-0 relative z-10 shadow-[8px_0_30px_rgba(0,0,0,0.015)]"
    >
      {/* Header */}
      <div className="h-16 flex items-center justify-between px-5 border-b border-gray-100 bg-white/80 backdrop-blur-md shrink-0 gap-2">
        <div className="min-w-0">
          <h2 className="text-[16px] font-bold text-gray-900 tracking-tight">大腦小助手</h2>
          <p className="text-xs text-gray-500 mt-0.5 font-medium truncate">
            雲端架構設計與跨能力協作對話
          </p>
        </div>
        <button
          type="button"
          data-testid="workspace-brain-collapse"
          onClick={onToggleCollapsed}
          className="ml-0.5 w-8 h-8 rounded-lg text-gray-500 hover:text-brand-700 hover:bg-brand-50 border border-transparent hover:border-brand-100 flex items-center justify-center transition-colors shrink-0"
          title="收合對話面板，放大架構圖（右下角可透過大腦小圖繼續對話）"
          aria-label="收合對話面板"
        >
          <svg className="w-4 h-4" fill="none" viewBox="0 0 24 24" stroke="currentColor">
            <path
              strokeLinecap="round"
              strokeLinejoin="round"
              strokeWidth={2.5}
              d="M11 19l-7-7 7-7m8 14l-7-7 7-7"
            />
          </svg>
        </button>
      </div>

      {/* Conversation Area */}
      <div ref={scrollRef} className="flex-1 min-h-0 overflow-y-auto px-4 py-4 scroll-smooth">
        <ConversationView
          emptyState={
            <div className="rounded-xl border border-dashed border-gray-200 bg-white/80 p-4 text-xs text-gray-600 leading-relaxed">
              直接輸入你想建立或調整的雲端架構需求，例如「幫我畫一個高可用 AWS 電商架構」或「加上 Redis 快取與 WAF」。
            </div>
          }
        />
      </div>

      {/* Input Area */}
      <div className="flex flex-col gap-2 border-t border-gray-100 bg-white px-4 py-3 shadow-[0_-10px_40px_rgba(0,0,0,0.02)]">
        <ConnectionNotice />
        <BrainInput value={draft} onChange={setDraft} />
        <div className="text-center text-[11px] text-gray-400">
          AI 可能會產生錯誤資訊，請自行核對圖面細節。
        </div>
      </div>
    </section>
  );
};

