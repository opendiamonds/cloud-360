import React from 'react';

interface BrainIconProps {
  className?: string;
}

/**
 * 雲端星芒 SVG 圖示（單一真實來源：供側欄「Cloud Copilot」、頁首標題與右下角浮動按鈕共用）。
 */
export const BrainIcon: React.FC<BrainIconProps> = ({ className = 'w-5 h-5' }) => (
  <svg
    className={className}
    viewBox="0 0 24 24"
    fill="none"
    stroke="currentColor"
    strokeWidth={1.9}
    strokeLinecap="round"
    strokeLinejoin="round"
    aria-hidden="true"
  >
    <path d="M17.5 19H7a4.5 4.5 0 0 1-.8-8.93A5.5 5.5 0 0 1 16.8 9.2 3.8 3.8 0 0 1 17.5 19Z" />
    <path
      d="M19.5 3.2 20.2 5l1.8.7-1.8.7-.7 1.8-.7-1.8-1.8-.7 1.8-.7.7-1.8Z"
      fill="currentColor"
      stroke="none"
    />
  </svg>
);

