import { useState, useRef, useEffect, useCallback } from 'react';
import { useLocation, useNavigate } from 'react-router-dom';
import { IacEntryControl } from '../components/iac/IacEntryControl';
import { rememberPendingGenerate } from '../iac/pendingGenerate';
import { ChatBox } from '../components/ChatBox';
import type { ChatStatus, Message } from '../components/ChatBox';
import { DrawioCanvas } from '../components/DrawioCanvas';
import type { DiagramSaveStatus, DrawioCanvasRef } from '../components/DrawioCanvas';
import { useLayoutNav } from '../components/NavChromeContext';
import { ShareModal } from '../components/ShareModal';
import { useAuth } from '../context/auth-context';
import { useCollaboration } from '../hooks/useCollaboration';
import { apiUrl } from '../config/api';
import { isCanvasDirty } from '../utils/unsavedWork';
import { newWorkId } from '../utils/workId';
import { isNewDiagramHandoff } from '../projects/workspaceHandoff';
import { useBrainAssistant } from '../brain/brainAssistant';
import { useBrainSession } from '../brain/brainSession';
import { useBrainDiagramSaved } from '../brain/useBrainDiagramSaved';
import { useWorkspaceTargetSync } from '../brain/useWorkspaceTargetSync';
import { ContextBar } from '../components/brain/ContextBar';
import { CanvasUpdateNotice } from '../components/brain/CanvasUpdateNotice';
import type { CanvasUpdateState } from '../components/brain/CanvasUpdateNotice';
import { SyncNotice } from '../components/brain/SyncNotice';
import { WorkspaceBrainPanel } from '../components/brain/WorkspaceBrainPanel';
import type { components } from '../types/api';

/**
 * 261116-brain-create-diagram 修訂 1（審查 R-06）：識別欄位與 `diagram_status` 取自產生的
 * `MyDiagramItem`（`GET /api/collab/diagrams` 的回應），且 `diagram_status` 為必填——後端改名
 * 或漏回該欄時 `tsc -b` 會紅燈，而不是讓「（草稿）」標示靜默消失。`xml_data`／`shared_user_ids`
 * 只在明細（`DiagramDetail`）出現，維持選填。
 */
type Diagram = Pick<
  components['schemas']['MyDiagramItem'],
  'id' | 'title' | 'is_owner' | 'diagram_status' | 'updated_at'
> & {
  xml_data?: components['schemas']['DiagramDetail']['xml_data'];
  shared_user_ids?: components['schemas']['DiagramDetail']['shared_user_ids'];
};

type ToastType = 'success' | 'error';

type ToastState = {
  message: string;
  type: ToastType;
  /** 成功／失敗下方說明 */
  hint?: string;
  /** 顯示 Story 對齊的 CTA stub */
  showCtas?: boolean;
} | null;

/** 畫面上的對話屬於哪張圖（`null` 為未存檔的工作），以及是否讀完（BR4.3）。 */
type ChatState = { status: ChatStatus; diagramId: number | null };

/** 舊資料的圖可能以 URL 編碼儲存。 */
const decodeDiagramXml = (raw: string): string => {
  if (!/^%3c/i.test(raw)) return raw;
  try {
    return decodeURIComponent(raw);
  } catch {
    return raw;
  }
};

const SWITCH_REASON_ID = 'workspace-switch-reason';

const API_COLLAB = apiUrl('/api/collab');

/** 全部重置寫回 DB 用的空白畫布 */
const EMPTY_DIAGRAM_XML =
  '<mxGraphModel><root><mxCell id="0"/><mxCell id="1" parent="0"/></root></mxGraphModel>';

const DEFAULT_WELCOME: Message = {
  role: 'assistant',
  content:
    '嗨！我是您的 AI 雲端架構助理 👋\n請描述您想建立的雲端架構，例如：\n✨ 混合雲：建立一個橫跨 AWS (Web/API)、Azure (運算) 與 GCP (BigQuery 分析) 的跨雲多雲架構\n✨ AWS：建立一個包含 WAF、ALB 與 Aurora 的高可用架構\n✨ GCP：建立一個使用 GKE、Cloud SQL 與 BigQuery 的數據分析拓樸\n✨ Azure：建立一個包含 AKS、Azure SQL Database 與 Key Vault 的雲端架構',
};

/** 將後端錯誤對齊 User Story 失敗文案 */
function formatGenerateError(raw: string): string {
  if (/region|區域|不支援|not supported|unavailable|resource conflict|不相容/i.test(raw)) {
    return '資源衝突：所選區域不支援該服務';
  }
  return raw.trim() || '生成失敗';
}

export const WorkspacePage = () => {
  const { token, canArch, can, user } = useAuth();
  const navigate = useNavigate();
  const location = useLocation();
  // 部署後追加（2026-11-15；本階段新增、已核可 scope／requirements 尚未涵蓋）：從專案總覽「在工作區建立
  // 架構圖」進來時開空白畫布，不還原上次開的圖——否則使用者落在舊圖上，存檔是更新舊圖而不是建新圖，
  // 也就不會依作業對象掛到系統。只在第一次 render 讀取；bootstrap 結束後清掉導覽 state，重新整理不再觸發。
  const startNewDiagramRef = useRef(isNewDiagramHandoff(location.state));
  const { sidebarCollapsed, setSidebarCollapsed } = useLayoutNav();
  const canEditArch = canArch('edit');
  const canReviewArch = canArch('review');
  const canViewOnly = canArch('view') && !canEditArch;
  const canA3Edit = can('A3', 'edit');
  const canA3View = can('A3', 'view');
  const canViewD1 = can('D1', 'view');
  const canvasRef = useRef<DrawioCanvasRef>(null);
  const uploadInputRef = useRef<HTMLInputElement | null>(null);

  const [xml, setXml] = useState<string>('');
  const [diagrams, setDiagrams] = useState<Diagram[]>([]);
  const [currentDiagramId, setCurrentDiagramId] = useState<number | null>(null);
  const [isShareModalOpen, setIsShareModalOpen] = useState(false);
  const [isShared, setIsShared] = useState(false);
  const [bootstrapDone, setBootstrapDone] = useState(false);
  const [deletingDiagram, setDeletingDiagram] = useState(false);

  const { isConnected, broadcastXml } = useCollaboration({
    workspaceId: currentDiagramId ? currentDiagramId.toString() : '',
    token,
    onReceiveXml: (newXml) => {
      if (newXml) {
        setXml(newXml);
      }
    },
  });

  const [isGenerating, setIsGenerating] = useState(false);
  const [progress, setProgress] = useState<string>('');
  const [toast, setToast] = useState<ToastState>(null);
  const [selectedProvider, setSelectedProvider] = useState<'aws' | 'azure' | 'gcp' | 'compound'>('compound');
  const [messages, setMessages] = useState<Message[]>([DEFAULT_WELCOME]);
  const [chat, setChat] = useState<ChatState>({ status: 'loading', diagramId: null });
  const [clearingChat, setClearingChat] = useState(false);
  /** 未存檔時，產圖以這個編號指明是哪一份工作；每份空白畫布一個（BR4.7）。 */
  const [workId, setWorkId] = useState(newWorkId);
  const [saveStatus, setSaveStatus] = useState<DiagramSaveStatus>('no-file');
  const [canvasLayoutEpoch, setCanvasLayoutEpoch] = useState(0);

  // U14：大腦掛點（脈絡列、同步提示）只在 K1 view 時掛載；無 K1 時不開連線，
  // 同步掛點的全部入口為 no-op（security-design §六之二、nfr-design R-05）。
  // 工作區在有 K1 時左側直接嵌入大腦小助手對話框（展開時右下角浮動小圖隱藏，收合時右下角浮動小圖恢復顯示）；
  // 無 K1 時保留原本的 ChatBox。
  const brain = useBrainSession();
  const brainEnabled = brain.enabled;
  const {
    workspacePanelCollapsed: chatCollapsed,
    setWorkspacePanelCollapsed: setChatCollapsed,
  } = useBrainAssistant();
  // 首次對齊要開的圖交給既有 handleLoadDiagram（定義在下方）；以 ref 轉送，只在事件回呼內被讀取。
  const loadDiagramRef = useRef<(id: number) => void>(() => undefined);
  const openDiagramForBrain = useCallback((id: number) => loadDiagramRef.current(id), []);
  const brainSync = useWorkspaceTargetSync(brain, {
    currentDiagramId,
    diagrams,
    saveStatus,
    xml,
    openDiagram: openDiagramForBrain,
  });
  const onBrainPageReady = brainSync.onPageReady;
  const markBrainOrigin = brainSync.markOrigin;

  const toggleChatCollapsed = useCallback(() => {
    setChatCollapsed(!chatCollapsed);
    // 等寬度 transition 後再通知 draw.io 重算 viewport
    window.setTimeout(() => setCanvasLayoutEpoch((n) => n + 1), 320);
  }, [chatCollapsed, setChatCollapsed]);

  // Sidebar 收合獨立於 Chat；變更時同樣 bump layoutEpoch
  useEffect(() => {
    window.setTimeout(() => setCanvasLayoutEpoch((n) => n + 1), 320);
  }, [sidebarCollapsed]);

  const handleCanvasExit = useCallback(() => {
    // no-file 但畫布已有 XML（例如 AI 剛產圖尚未建檔）也視為有風險離開。
    // U14：判定抽成 utils/unsavedWork.ts 的 isCanvasDirty（原樣抽出，與大腦同步掛點共用一份）。
    const dirty = isCanvasDirty(saveStatus, xml);
    if (dirty) {
      if (!window.confirm('有未儲存的變更，確定要退出編輯模式？')) {
        return;
      }
    }
    setSidebarCollapsed(false);
    window.setTimeout(() => setCanvasLayoutEpoch((n) => n + 1), 320);
  }, [saveStatus, xml, setSidebarCollapsed]);

  /** 避免 generate 閉包讀到過期的 diagram id */
  const currentDiagramIdRef = useRef<number | null>(null);
  const diagramsRef = useRef<Diagram[]>([]);
  const canvasAutosaveTimer = useRef<ReturnType<typeof setTimeout> | null>(null);
  /** 每次換到另一份工作就加一；較晚到達的回應以它判斷是否已被後來的選擇取代。 */
  const openSeqRef = useRef(0);
  /** 換圖的圖面還沒讀到時，為那次讀取的序號；圖面換好就清除。 */
  const pendingOpenRef = useRef<number | null>(null);
  /** 最近刪除的圖；換圖失敗時不能退回這張圖。 */
  const deletedDiagramIdRef = useRef<number | null>(null);
  /** 換圖期間保留原本那份對話；新的圖讀不到時還原。 */
  const chatBeforeSwitchRef = useRef<{ messages: Message[]; diagramId: number | null } | null>(null);
  /** 伺服器上這張圖最後已知的內容；重讀後不同，才是大腦真的改了這張圖。 */
  const serverXmlRef = useRef('');
  /** 畫布現況，供非同步流程在等待之後讀取。 */
  const canvasStateRef = useRef({ xml, saveStatus });
  /** 大腦的新版與畫布還沒決定留下哪一份之前，不自動儲存，以免蓋掉新版。 */
  const holdAutosaveRef = useRef(false);
  /** 大腦改圖期間使用者也改過；即使已自動儲存，也要先問再換掉畫布。 */
  const editedWhileBrainWorksRef = useRef(false);
  const [canvasUpdate, setCanvasUpdate] = useState<CanvasUpdateState | null>(null);
  const [loadingBrainVersion, setLoadingBrainVersion] = useState(false);
  const brainDesigning = brain.workItems.some(
    (item) =>
      item.capability === 'architecture-design' &&
      (item.status === '處理中' || item.status === '等待中'),
  );
  /** 離開頁面後，產圖結果只存圖、不寫對話（BR4.6）。 */
  const mountedRef = useRef(true);

  useEffect(() => {
    mountedRef.current = true;
    return () => {
      mountedRef.current = false;
    };
  }, []);

  useEffect(() => {
    currentDiagramIdRef.current = currentDiagramId;
  }, [currentDiagramId]);

  useEffect(() => {
    diagramsRef.current = diagrams;
  }, [diagrams]);

  useEffect(() => {
    canvasStateRef.current = { xml, saveStatus };
  }, [xml, saveStatus]);

  useEffect(() => {
    if (brainDesigning) editedWhileBrainWorksRef.current = false;
  }, [brainDesigning]);

  /** 畫布與伺服器已一致（或換成另一份工作）：清掉提示並恢復自動儲存。 */
  const resetCanvasUpdate = (serverXml: string) => {
    serverXmlRef.current = serverXml;
    holdAutosaveRef.current = false;
    editedWhileBrainWorksRef.current = false;
    setCanvasUpdate(null);
  };

  const authHeaders = useCallback(
    () => ({
      Authorization: `Bearer ${token}`,
      'Content-Type': 'application/json',
    }),
    [token]
  );

  /** U14（functional-design R-06 前半）：回傳 { ok, list }，僅 response.ok 分支 ok＝true；既有呼叫端忽略回傳值。 */
  const fetchDiagrams = async (): Promise<{ ok: boolean; list: Diagram[] }> => {
    try {
      const response = await fetch(`${API_COLLAB}/diagrams`, {
        headers: { Authorization: `Bearer ${token}` },
      });
      if (response.ok) {
        const data = await response.json();
        setDiagrams(data);
        return { ok: true, list: Array.isArray(data) ? data : [] };
      }
    } catch (err) {
      console.error('Failed to load diagram list', err);
    }
    return { ok: false, list: [] };
  };

  /** A4：將 messages 寫回該 user×diagram */
  const persistChat = async (diagramId: number, msgs: Message[]) => {
    try {
      await fetch(`${API_COLLAB}/diagrams/${diagramId}/chat`, {
        method: 'PUT',
        headers: authHeaders(),
        body: JSON.stringify({ messages: msgs }),
      });
    } catch (err) {
      console.error('Failed to persist chat', err);
    }
  };

  const setLastOpened = async (diagramId: number | null) => {
    try {
      await fetch(`${API_COLLAB}/workspace/last-opened`, {
        method: 'PUT',
        headers: authHeaders(),
        body: JSON.stringify({ diagram_id: diagramId }),
      });
    } catch (err) {
      console.error('Failed to update last-opened', err);
    }
  };

  /** 讀取一張圖的對話；讀完前與失敗時都不能送出，也不會寫回（BR4.3）。 */
  const loadChatForDiagram = async (diagramId: number) => {
    const seq = openSeqRef.current;
    setMessages([]);
    setChat({ status: 'loading', diagramId });
    let loaded: Message[] | null = null;
    try {
      const response = await fetch(`${API_COLLAB}/diagrams/${diagramId}/chat`, {
        headers: { Authorization: `Bearer ${token}` },
      });
      if (response.ok) {
        const data = await response.json();
        loaded =
          Array.isArray(data.messages) && data.messages.length > 0
            ? data.messages
            : [DEFAULT_WELCOME];
      }
    } catch (err) {
      console.error('Failed to load chat', err);
    }
    if (seq !== openSeqRef.current) return;
    if (loaded) setMessages(loaded);
    setChat({ status: loaded ? 'ready' : 'failed', diagramId });
  };

  /** 換成一份空白、未存檔的新工作。 */
  const startBlankWork = () => {
    openSeqRef.current += 1;
    chatBeforeSwitchRef.current = null;
    currentDiagramIdRef.current = null;
    setXml('');
    resetCanvasUpdate('');
    setCurrentDiagramId(null);
    setIsShared(false);
    setSaveStatus('no-file');
    setMessages([DEFAULT_WELCOME]);
    setChat({ status: 'ready', diagramId: null });
    setWorkId(newWorkId());
  };

  /** A1 Phase 2：已有 diagram_id 時自動 PUT XML（不自動建新圖） */
  const autosaveDiagramXml = async (diagramId: number, xmlData: string) => {
    setSaveStatus('saving');
    try {
      const title =
        diagramsRef.current.find((d) => d.id === diagramId)?.title || '未命名架構圖';
      const response = await fetch(`${API_COLLAB}/diagrams/${diagramId}`, {
        method: 'PUT',
        headers: authHeaders(),
        body: JSON.stringify({
          xml_data: xmlData,
          title,
        }),
      });
      if (!response.ok) {
        console.error('Autosave diagram failed', response.status);
        setSaveStatus('unsaved');
        return false;
      }
      if (diagramId === currentDiagramIdRef.current) serverXmlRef.current = xmlData;
      fetchDiagrams();
      setSaveStatus('saved');
      return true;
    } catch (err) {
      console.error('Autosave diagram failed', err);
      setSaveStatus('unsaved');
      return false;
    }
  };

  /** draw.io iframe autosave → 廣播 WS；有 diagram_id 時 debounce 寫 DB */
  const handleCanvasAutosave = (savedXml: string) => {
    if (!canEditArch) return;
    setXml(savedXml);
    broadcastXml(savedXml);

    const diagramId = currentDiagramIdRef.current;
    if (!diagramId) {
      setSaveStatus('no-file');
      return;
    }

    setSaveStatus('unsaved');
    if (brainDesigning) editedWhileBrainWorksRef.current = true;
    if (holdAutosaveRef.current) return;
    if (canvasAutosaveTimer.current) {
      clearTimeout(canvasAutosaveTimer.current);
    }
    canvasAutosaveTimer.current = setTimeout(() => {
      void autosaveDiagramXml(diagramId, savedXml);
    }, 1200);
  };

  /** 大腦存過圖：重讀目前的圖，有變才更新畫布；使用者也改過時改為詢問。`force` 為使用者選了「載入新版」。 */
  const refreshFromBrain = async (force: boolean) => {
    const diagramId = currentDiagramIdRef.current;
    if (diagramId === null) return;
    holdAutosaveRef.current = true;
    if (canvasAutosaveTimer.current) clearTimeout(canvasAutosaveTimer.current);
    let latest: string | null = null;
    try {
      const response = await fetch(`${API_COLLAB}/diagrams/${diagramId}`, {
        headers: { Authorization: `Bearer ${token}` },
      });
      if (response.ok) latest = decodeDiagramXml((await response.json()).xml_data || '');
    } catch (err) {
      console.error('Failed to refresh diagram', err);
    }
    // 已換成別張圖時不套用；換圖失敗而留在原圖時仍要更新。
    if (diagramId !== currentDiagramIdRef.current || !mountedRef.current) return;
    if (latest === null) {
      setCanvasUpdate((prev) => prev ?? 'failed');
      return;
    }
    const canvas = canvasStateRef.current;
    if (!force && latest === serverXmlRef.current) {
      // 大腦沒有改到這張圖：補上剛才暫停的自動儲存。
      holdAutosaveRef.current = canvasUpdate !== null;
      if (!holdAutosaveRef.current && canvas.saveStatus === 'unsaved' && canEditArch) {
        void autosaveDiagramXml(diagramId, canvas.xml);
      }
      return;
    }
    const edited =
      canvas.xml !== latest &&
      (editedWhileBrainWorksRef.current || isCanvasDirty(canvas.saveStatus, canvas.xml));
    if (edited && !force) {
      setCanvasUpdate('conflict');
      setSaveStatus('unsaved');
      return;
    }
    setXml(latest);
    setSaveStatus('saved');
    resetCanvasUpdate(latest);
    brain.announce('畫布已更新為大腦改好的架構圖');
    void fetchDiagrams();
  };

  useBrainDiagramSaved(brain.workItems, () => void refreshFromBrain(false));

  const settleCanvasUpdate = async (keepMine: boolean) => {
    const diagramId = currentDiagramIdRef.current;
    if (diagramId === null) return;
    setLoadingBrainVersion(true);
    try {
      if (!keepMine) {
        await refreshFromBrain(true);
        return;
      }
      const seq = openSeqRef.current;
      const mine = canvasStateRef.current.xml;
      const saved = await autosaveDiagramXml(diagramId, mine);
      if (seq !== openSeqRef.current) return;
      if (saved) resetCanvasUpdate(mine);
      else showToast('儲存架構圖失敗', 'error', { autoDismissMs: 4000 });
    } finally {
      setLoadingBrainVersion(false);
    }
  };

  /** 還沒選擇留下哪一份時，離開或評核會蓋掉其中一份，先請使用者選。 */
  const mustSettleCanvas = () => {
    if (canvasUpdate === null) return false;
    showToast('請先選擇要留下哪一份架構圖', 'error', { autoDismissMs: 4000 });
    return true;
  };

  const confirmLeavingCanvas = () =>
    canvasUpdate === null ||
    window.confirm('你對這張圖的修改還沒有儲存，換圖後就會消失。確定要換嗎？');

  const showComingSoon = (feature: string) => {
    setToast({
      message: `${feature}即將推出`,
      type: 'success',
      hint: '此功能尚在規劃中，請先繼續對話編輯或手動儲存架構圖。',
      showCtas: false,
    });
  };

  // A4：進入工作區 bootstrap（還原上次圖 + 聊天）
  useEffect(() => {
    if (!token) return;

    // U14（performance-design §四）：就緒時交給大腦同步掛點的值以區域變數明確傳入（setState 尚未 commit，不讀 ref）。
    let listResult: { ok: boolean; list: Diagram[] } = { ok: false, list: [] };
    let openedDiagramId: number | null = null;
    let openedStatus: DiagramSaveStatus = 'no-file';
    let openedXml = '';
    // 讀取期間使用者已開啟別張圖時，不再套用上次的圖與對話。
    const seq = openSeqRef.current;
    const superseded = () => seq !== openSeqRef.current;
    const bootstrap = async () => {
      try {
        listResult = await fetchDiagrams();
        const response = await fetch(`${API_COLLAB}/workspace/bootstrap`, {
          headers: { Authorization: `Bearer ${token}` },
        });
        if (!response.ok) return;
        const data = await response.json();
        if (superseded()) return;
        const startNew = startNewDiagramRef.current;
        if (data.diagram && !startNew) {
          setXml(data.diagram.xml_data || '');
          serverXmlRef.current = decodeDiagramXml(data.diagram.xml_data || '');
          markBrainOrigin('bootstrap');
          setCurrentDiagramId(data.diagram.id);
          openedDiagramId = data.diagram.id;
          openedXml = data.diagram.xml_data || '';
          openedStatus = data.diagram.xml_data ? 'saved' : 'unsaved';
          setSaveStatus(data.diagram.xml_data ? 'saved' : 'unsaved');
          setIsShared(
            !data.diagram.is_owner ||
              (data.diagram.shared_user_ids && data.diagram.shared_user_ids.length > 0)
          );
        } else {
          setSaveStatus('no-file');
        }
        // 還原的對話屬於上次那張圖；開空白畫布時不帶入。
        if (!startNew && Array.isArray(data.messages) && data.messages.length > 0) {
          setMessages(data.messages);
        }
      } catch (err) {
        console.error('Workspace bootstrap failed', err);
      } finally {
        if (startNewDiagramRef.current) {
          startNewDiagramRef.current = false;
          navigate('/workspace', { replace: true, state: null });
        }
        setBootstrapDone(true);
        if (!superseded()) setChat({ status: 'ready', diagramId: openedDiagramId });
        // BR97.5 的就緒閘門：bootstrap 結束（圖清單請求已先結束）。
        onBrainPageReady({
          ...(superseded()
            ? {}
            : { openedDiagramId, unsaved: isCanvasDirty(openedStatus, openedXml) }),
          openedBy: openedDiagramId === null ? null : 'bootstrap',
          diagrams: listResult.list,
          listOk: listResult.ok,
        });
      }
    };

    bootstrap();
  }, [token, onBrainPageReady, markBrainOrigin, navigate]);

  const showToast = (
    message: string,
    type: ToastType,
    opts?: { hint?: string; showCtas?: boolean; autoDismissMs?: number }
  ) => {
    setToast({
      message,
      type,
      hint: opts?.hint,
      showCtas: opts?.showCtas,
    });
    const ms = opts?.autoDismissMs;
    if (ms && ms > 0) {
      setTimeout(() => setToast(null), ms);
    }
  };

  /** 開不了另一張圖：留在原本的圖，對話也還原。 */
  const keepCurrentDiagram = () => {
    const currentId = currentDiagramIdRef.current;
    const previous = chatBeforeSwitchRef.current;
    chatBeforeSwitchRef.current = null;
    showToast('讀不到這張圖', 'error', { autoDismissMs: 4000 });
    if (currentId !== null && currentId === deletedDiagramIdRef.current) {
      startBlankWork();
      void setLastOpened(null);
      return;
    }
    if (previous && previous.diagramId === currentId) {
      setMessages(previous.messages);
      setChat({ status: 'ready', diagramId: currentId });
    } else if (currentId !== null) {
      setChat({ status: 'failed', diagramId: currentId });
    } else {
      setMessages([DEFAULT_WELCOME]);
      setChat({ status: 'ready', diagramId: null });
    }
  };

  const handleLoadDiagram = async (id: number) => {
    if (isGenerating) return; // 產圖中不換圖（BR4.1）
    openSeqRef.current += 1;
    const seq = openSeqRef.current;
    const superseded = () => seq !== openSeqRef.current;
    pendingOpenRef.current = seq;
    if (chat.status === 'ready') {
      chatBeforeSwitchRef.current = { messages, diagramId: chat.diagramId };
    }
    setMessages([]);
    setChat({ status: 'loading', diagramId: id });
    let opened = false;
    try {
      const response = await fetch(`${API_COLLAB}/diagrams/${id}`, {
        headers: { Authorization: `Bearer ${token}` },
      });
      if (superseded()) return;
      if (response.ok) {
        const data = await response.json();
        if (superseded()) return;
        if (data.xml_data !== undefined && data.id !== deletedDiagramIdRef.current) {
          const loadedXml = decodeDiagramXml(data.xml_data || '');
          opened = true;
          pendingOpenRef.current = null;
          chatBeforeSwitchRef.current = null;
          setXml(loadedXml);
          resetCanvasUpdate(loadedXml);
          brainSync.markOrigin('user');
          currentDiagramIdRef.current = data.id;
          setCurrentDiagramId(data.id);
          setSaveStatus('saved');
          setIsShared(
            !data.is_owner || (data.shared_user_ids && data.shared_user_ids.length > 0)
          );
          await loadChatForDiagram(data.id);
          if (superseded()) return;
          await setLastOpened(data.id);
        }
      }
    } catch (err) {
      console.error('Failed to load diagram', err);
    }
    if (superseded()) return;
    pendingOpenRef.current = null;
    if (!opened) keepCurrentDiagram();
  };

  useEffect(() => {
    loadDiagramRef.current = (id: number) => {
      void handleLoadDiagram(id);
    };
  });

  const handleNewDiagram = async () => {
    if (!canEditArch) {
      showToast('僅檢視／審核權限無法建立架構圖', 'error', { autoDismissMs: 4000 });
      return;
    }
    if (isGenerating || !confirmLeavingCanvas()) return;
    startBlankWork();
    await setLastOpened(null);
  };

  const handleDeleteDiagram = async () => {
    const diagramId = currentDiagramIdRef.current;
    if (!diagramId || isGenerating) return;
    const meta = diagramsRef.current.find((d) => d.id === diagramId);
    if (meta && !meta.is_owner) {
      showToast('僅擁有者可刪除架構圖', 'error', { autoDismissMs: 4000 });
      return;
    }
    if (!canEditArch) {
      showToast('僅檢視／審核權限無法刪除架構圖', 'error', { autoDismissMs: 4000 });
      return;
    }
    const title = meta?.title || `#${diagramId}`;
    if (
      !window.confirm(
        `確定刪除架構圖「${title}」？\n該圖的評核紀錄與聊天也會一併刪除，且無法復原。`,
      )
    ) {
      return;
    }
    setDeletingDiagram(true);
    try {
      const res = await fetch(`${API_COLLAB}/diagrams/${diagramId}`, {
        method: 'DELETE',
        headers: authHeaders(),
      });
      if (!res.ok) {
        const detail = await res.text();
        throw new Error(detail || `刪除失敗（HTTP ${res.status}）`);
      }
      deletedDiagramIdRef.current = diagramId;
      // 刪除期間使用者已開啟或正在讀取別張圖時，不動目前的畫面；讀取失敗由 keepCurrentDiagram 處理。
      const stillCurrent =
        currentDiagramIdRef.current === diagramId &&
        pendingOpenRef.current !== openSeqRef.current;
      if (stillCurrent) startBlankWork();
      // BR97.6 ③：被刪的圖等於作業對象的圖時，同步掛點送保留上兩層、diagramId 為 null 的設定。
      brainSync.onDiagramDeleted(diagramId);
      if (stillCurrent) await setLastOpened(null);
      await fetchDiagrams();
      showToast('架構圖已刪除', 'success', {
        hint: '相關評核與聊天已一併清除。',
        autoDismissMs: 3000,
      });
    } catch (e) {
      showToast(e instanceof Error ? e.message : '刪除架構圖失敗', 'error', {
        autoDismissMs: 4000,
      });
    } finally {
      setDeletingDiagram(false);
    }
  };

  const goWellArchitected = async () => {
    if (!canA3View && !canA3Edit) {
      showToast('權限不足：需要 Well-Architected 評核權限', 'error', {
        autoDismissMs: 4000,
      });
      return;
    }

    if (mustSettleCanvas()) return;
    let diagramId = currentDiagramIdRef.current;
    if (!diagramId) {
      if (!xml) {
        showToast('請先生成或開啟一張架構圖再評核', 'error', {
          autoDismissMs: 4000,
        });
        return;
      }
      if (!canEditArch) {
        showToast('請先儲存或選擇一張架構圖再評核', 'error', {
          autoDismissMs: 4000,
        });
        return;
      }
      // 未建檔：先引導命名儲存，成功後直接進評估儀表板
      diagramId = await saveDiagram(xml, {
        successMessage: '已儲存，正在進入評估儀表板…',
      });
      if (!diagramId) return;
    } else if (xml && canEditArch) {
      // 已有檔案：盡量把最新圖面寫回再評核
      await autosaveDiagramXml(diagramId, xml);
    }

    setToast(null);
    navigate(`/assessment?diagramId=${diagramId}`);
  };

  const openTerraform = async () => {
    if (!canViewD1 || mustSettleCanvas()) return;
    let diagramId = currentDiagramIdRef.current;
    if (!diagramId) {
      if (!xml || !canEditArch) {
        navigate('/iac/generate');
        return;
      }
      diagramId = await saveDiagram(xml, { successMessage: '已儲存，正在產生 IaC…' });
      if (!diagramId) return;
    } else if (xml && canEditArch) {
      await autosaveDiagramXml(diagramId, xml);
    }
    setToast(null);
    rememberPendingGenerate(diagramId);
    navigate(`/iac/generate?diagramId=${diagramId}`);
  };

  const appendAgentMessage = (
    base: Message[],
    speaker: 'design' | 'review' | 'system',
    chunk: string,
  ): Message[] => {
    const last = base[base.length - 1];
    if (
      last &&
      last.role === 'assistant' &&
      last.speaker === speaker &&
      speaker !== 'system'
    ) {
      const next = [...base];
      next[next.length - 1] = {
        ...last,
        content: last.content + chunk,
      };
      return next;
    }
    return [...base, { role: 'assistant', content: chunk, speaker }];
  };

  const handleGenerate = async (prompt: string) => {
    if (!canArch('edit')) {
      showToast('權限不足：需要架構圖「編輯」權限才能與 AI 對話產圖', 'error', {
        autoDismissMs: 4000,
      });
      return;
    }
    if (isGenerating || chat.status !== 'ready') return;
    setIsGenerating(true);
    setToast(null);
    setProgress('');
    // 開始時就固定這次的對象；未存檔的工作若在產圖中存檔，對象是新存的那張圖（BR4.2）。
    const startDiagramId = currentDiagramIdRef.current;
    const resultDiagramId = () => startDiagramId ?? currentDiagramIdRef.current;
    const persistResultChat = async (msgs: Message[]) => {
      const diagramId = resultDiagramId();
      if (diagramId !== null && mountedRef.current) await persistChat(diagramId, msgs);
    };

    const newMessages: Message[] = [...messages, { role: 'user', content: prompt }];
    let finalMessages: Message[] = [
      ...newMessages,
      { role: 'assistant', content: '', speaker: 'design' },
    ];
    setMessages(finalMessages);

    let generatedXml: string | null = null;
    let streamError: string | null = null;
    let completeStatus: 'passed' | 'failed' | 'no_diagram' | null = null;
    let completeScore: number | null = null;
    let completed = false;

    try {
      const response = await fetch(apiUrl('/api/architecture/generate-wa-collab'), {
        method: 'POST',
        headers: {
          'Content-Type': 'application/json',
          Authorization: `Bearer ${token}`,
        },
        body: JSON.stringify({
          messages: newMessages,
          current_xml: xml || undefined,
          ...(startDiagramId !== null ? { diagram_id: startDiagramId } : { work_id: workId }),
        }),
      });

      if (!response.ok) {
        let detail = '生成失敗';
        try {
          const errBody = await response.json();
          if (typeof errBody.detail === 'string') detail = errBody.detail;
        } catch {
          /* ignore */
        }
        throw new Error(detail);
      }

      const reader = response.body?.getReader();
      const decoder = new TextDecoder();
      let buffer = '';

      if (reader) {
        while (true) {
          const { done, value } = await reader.read();
          if (done) break;

          buffer += decoder.decode(value, { stream: true });
          const lines = buffer.split('\n');
          buffer = lines.pop() || '';

          for (const line of lines) {
            if (!line.startsWith('data: ')) continue;
            try {
              const data = JSON.parse(line.slice(6));
              if (data.type === 'message') {
                const speaker =
                  data.speaker === 'review'
                    ? 'review'
                    : data.speaker === 'system'
                      ? 'system'
                      : 'design';
                if (
                  finalMessages.length &&
                  finalMessages[finalMessages.length - 1].role === 'assistant' &&
                  !finalMessages[finalMessages.length - 1].content.trim() &&
                  finalMessages[finalMessages.length - 1].speaker === 'design' &&
                  speaker !== 'design'
                ) {
                  finalMessages = finalMessages.slice(0, -1);
                }
                finalMessages = appendAgentMessage(
                  finalMessages,
                  speaker,
                  String(data.content || ''),
                );
                setMessages(finalMessages);
              } else if (data.type === 'progress') {
                setProgress(String(data.content || ''));
              } else if (data.type === 'xml_preview' || data.type === 'xml') {
                // 直接呈現於畫布（不經「套用預覽」）
                let rawXml = String(data.content || data.xml || '');
                if (rawXml.startsWith('%3C') || rawXml.startsWith('%3c')) {
                  try {
                    rawXml = decodeURIComponent(rawXml);
                  } catch {
                    // ignore
                  }
                }
                generatedXml = rawXml;
                setXml(generatedXml);
                setProgress('');
              } else if (data.type === 'score') {
                const score = Number(data.overall_score);
                const round = data.round ?? '?';
                const passed = Boolean(data.passed);
                const hr =
                  typeof data.high_risk_count === 'number'
                    ? data.high_risk_count
                    : null;
                finalMessages = appendAgentMessage(
                  finalMessages,
                  'system',
                  `第 ${round} 輪評核：${Number.isFinite(score) ? Math.round(score) : '—'} 分` +
                    (hr != null ? `、高風險 ${hr} 項` : '') +
                    (passed ? '（已無高風險）' : '（仍有高風險）'),
                );
                setMessages(finalMessages);
              } else if (data.type === 'complete') {
                completed = true;
                completeStatus =
                  data.status === 'passed' ||
                  data.status === 'failed' ||
                  data.status === 'no_diagram'
                    ? data.status
                    : null;
                if (typeof data.overall_score === 'number') {
                  completeScore = data.overall_score;
                }
                if (typeof data.xml === 'string' && data.xml) {
                  let rawXml = data.xml;
                  if (rawXml.startsWith('%3C') || rawXml.startsWith('%3c')) {
                    try {
                      rawXml = decodeURIComponent(rawXml);
                    } catch {
                      // ignore
                    }
                  }
                  generatedXml = rawXml;
                  setXml(rawXml);
                }
                setProgress('');
              } else if (data.type === 'error') {
                streamError = formatGenerateError(
                  String(data.content || data.message || ''),
                );
                setProgress('');
              }
            } catch {
              // ignore invalid JSON line
            }
          }
        }
      }

      // 串流提早結束，沒有圖也沒有完成事件：視為失敗。
      if (!streamError && !completed && !generatedXml) throw new Error('生成失敗');

      if (streamError) {
        setToast({
          message: streamError,
          type: 'error',
          hint: '請於對話框修改參數後重試。',
          showCtas: true,
        });
      } else if (completeStatus === 'no_diagram') {
        await persistResultChat(finalMessages);
      } else if (generatedXml) {
        const diagramId = resultDiagramId();
        const scoreHint =
          completeScore != null
            ? ` lens 總分 ${Math.round(completeScore)}。`
            : '';
        if (diagramId) {
          const ok = await autosaveDiagramXml(diagramId, generatedXml);
          await persistResultChat(finalMessages);
          if (completeStatus === 'passed') {
            setToast({
              message: '✔ 架構圖已無高風險',
              type: 'success',
              hint: `${scoreHint}${ok ? '已寫入畫布並存檔。' : '已寫入畫布，但自動存檔失敗，請手動儲存。'}`,
              showCtas: true,
            });
          } else if (completeStatus === 'failed') {
            setToast({
              message: '仍有高風險（需人工調整）',
              type: 'error',
              hint: `${scoreHint}目前最佳圖已寫入畫布，可繼續對話或至 Assessment 點「優化」。`,
              showCtas: true,
            });
          } else {
            setToast({
              message: '✔ 架構草圖已生成',
              type: 'success',
              hint: ok
                ? '已自動存檔至資料庫。'
                : '產圖成功，但自動存檔失敗，請點「儲存架構圖」重試。',
              showCtas: true,
            });
          }
        } else {
          setSaveStatus('no-file');
          setToast({
            message:
              completeStatus === 'passed'
                ? '✔ 架構圖已無高風險'
                : completeStatus === 'failed'
                  ? '仍有高風險（需人工調整）'
                  : '✔ 架構草圖已生成',
            type: completeStatus === 'failed' ? 'error' : 'success',
            hint: `${scoreHint}圖面已呈現。尚未建檔時可點「儲存架構圖」或「儲存並評核」。`,
            showCtas: true,
          });
        }
      } else {
        await persistResultChat(finalMessages);
      }
    } catch (err) {
      const errMsg = formatGenerateError(
        err instanceof Error ? err.message : '生成失敗',
      );
      setMessages((prev) => {
        const last = prev[prev.length - 1];
        if (last?.role === 'assistant' && !last.content.trim()) {
          return prev.slice(0, -1);
        }
        return prev;
      });
      setToast({
        message: errMsg,
        type: 'error',
        hint: '請於對話框修改參數後重試。',
        showCtas: true,
      });
    } finally {
      setIsGenerating(false);
    }
  };

  const handleLoadComplete = () => {
    // 產圖成功 Toast 已由 handleGenerate 處理，避免重複彈窗
  };

  /** 清掉伺服器上這張圖的對話，回傳清空後要顯示的內容；伺服器拒絕時拋錯，畫面保留原樣（BR2.4）。 */
  const clearServerChat = async (diagramId: number): Promise<Message[]> => {
    const response = await fetch(`${API_COLLAB}/diagrams/${diagramId}/chat`, {
      method: 'DELETE',
      headers: { Authorization: `Bearer ${token}` },
    });
    if (!response.ok) throw new Error(`HTTP ${response.status}`);
    const data = await response.json();
    return Array.isArray(data.messages) && data.messages.length > 0
      ? data.messages
      : [DEFAULT_WELCOME];
  };

  /** A4：清空對話（確認後）；有 diagram_id 則呼叫 DELETE，不清 XML */
  const handleClearChat = async () => {
    const ok = window.confirm(
      '確定要清空此架構圖的對話紀錄嗎？\n（不會刪除架構圖本身）'
    );
    if (!ok) return;

    if (currentDiagramId) {
      const seq = openSeqRef.current;
      setClearingChat(true);
      try {
        const cleared = await clearServerChat(currentDiagramId);
        if (seq === openSeqRef.current) setMessages(cleared);
        showToast('對話已清空', 'success', { autoDismissMs: 3000 });
      } catch (err) {
        console.error('Failed to clear chat', err);
        showToast('清空對話失敗', 'error', { autoDismissMs: 4000 });
      } finally {
        setClearingChat(false);
      }
      return;
    }

    setMessages([DEFAULT_WELCOME]);
    setToast(null);
  };

  /** A1 Phase 2：全部重置 — 清畫布 + 對話；有 id 則寫回空白 XML 並清 chat */
  const handleFullReset = async () => {
    const ok = window.confirm(
      '確定要全部重置嗎？\n將清空畫布與對話紀錄。\n（不會刪除架構圖檔案，但會清空圖面內容）'
    );
    if (!ok) return;

    setToast(null);

    if (currentDiagramId) {
      const seq = openSeqRef.current;
      let chatCleared = false;
      setClearingChat(true);
      try {
        // 先清對話：伺服器拒絕時，圖與對話都保留原樣。
        const cleared = await clearServerChat(currentDiagramId);
        chatCleared = true;
        if (seq === openSeqRef.current) setMessages(cleared);
        if (!(await autosaveDiagramXml(currentDiagramId, EMPTY_DIAGRAM_XML))) {
          throw new Error('Failed to clear diagram');
        }
        if (seq === openSeqRef.current) {
          setXml(EMPTY_DIAGRAM_XML);
          resetCanvasUpdate(EMPTY_DIAGRAM_XML);
        }
        showToast('已全部重置', 'success', {
          hint: '畫布與對話已清空。',
          autoDismissMs: 3000,
        });
      } catch (err) {
        console.error('Full reset failed', err);
        showToast('全部重置失敗', 'error', {
          hint: chatCleared ? '對話已清空，圖面未清空。' : undefined,
          autoDismissMs: 4000,
        });
      } finally {
        setClearingChat(false);
      }
    } else {
      setXml('');
      setMessages([DEFAULT_WELCOME]);
      setSaveStatus('no-file');
      showToast('已全部重置', 'success', {
        hint: '畫布與對話已清空。',
        autoDismissMs: 3000,
      });
    }
  };

  const saveDiagram = async (
    currentXml: string,
    // finalize（261116-brain-create-diagram 契約 C2／FR6.2）：只有「儲存架構圖」按鈕傳 true，
    // 把草稿轉為正式；評核前寫回與自動存檔不傳，打開草稿不會讓它變成正式。
    opts?: { successMessage?: string; finalize?: boolean }
  ): Promise<number | null> => {
    if (!canEditArch) {
      showToast('僅檢視／審核權限無法儲存架構圖', 'error', { autoDismissMs: 4000 });
      return null;
    }
    if (!currentXml) {
      showToast('沒有可儲存的架構圖', 'error', { autoDismissMs: 4000 });
      return null;
    }
    const seq = openSeqRef.current;
    // 只有讀完、而且屬於這張圖的對話才寫回（BR4.3）；`null` 為未存檔的工作。
    const chatBelongsTo = (id: number | null) => chat.status === 'ready' && chat.diagramId === id;
    try {
      if (currentDiagramIdRef.current) {
        const id = currentDiagramIdRef.current;
        setSaveStatus('saving');
        const response = await fetch(`${API_COLLAB}/diagrams/${id}`, {
          method: 'PUT',
          headers: authHeaders(),
          body: JSON.stringify({
            xml_data: currentXml,
            title:
              diagramsRef.current.find((d) => d.id === id)?.title || '未命名架構圖',
            ...(opts?.finalize ? { finalize: true } : {}),
          }),
        });
        if (response.ok) {
          showToast(opts?.successMessage || '架構圖更新成功', 'success', {
            autoDismissMs: 3000,
          });
          setSaveStatus('saved');
          if (seq === openSeqRef.current) resetCanvasUpdate(currentXml);
          fetchDiagrams();
          if (chatBelongsTo(id)) await persistChat(id, messages);
          return id;
        }
        throw new Error('更新失敗');
      }

      const title = window.prompt('請為這個架構圖命名：', '新架構圖');
      if (!title) return null;
      setSaveStatus('saving');
      // build-and-test F1（2026-11-12；本階段新增、已核可 scope／requirements 尚未涵蓋）：
      // 目前作業對象是一個系統時，新圖存檔即掛到該系統，大腦才找得到系統下的圖。
      // 伺服器判定資格；不合格時整個請求失敗（不存成未掛載的圖），錯誤訊息照實呈現。
      const targetSystemId = brain.target?.systemId ?? null;
      const targetSystemName = brain.target?.systemName ?? null;
      const response = await fetch(`${API_COLLAB}/diagrams`, {
        method: 'POST',
        headers: authHeaders(),
        body: JSON.stringify({
          xml_data: currentXml,
          title,
          ...(targetSystemId !== null ? { system_id: Number(targetSystemId) } : {}),
        }),
      });
      if (!response.ok && targetSystemId !== null) {
        const data = await response.json().catch(() => null);
        const detail = data && typeof data.detail === 'string' ? data.detail : null;
        setSaveStatus('no-file');
        showToast('儲存架構圖失敗：無法掛到目前作業對象的系統', 'error', {
          hint: detail ?? '請在脈絡列確認作業對象後再存一次。',
          autoDismissMs: 6000,
        });
        return null;
      }
      if (response.ok) {
        const data = await response.json();
        // 存檔期間使用者已開啟別張圖時，圖照常存下，但不把畫面換過去。
        const stillCurrent = seq === openSeqRef.current;
        if (stillCurrent) {
          setCurrentDiagramId(data.id);
          currentDiagramIdRef.current = data.id;
          resetCanvasUpdate(currentXml);
          setChat((prev) => (prev.diagramId === null ? { ...prev, diagramId: data.id } : prev));
          setSaveStatus('saved');
        }
        showToast(opts?.successMessage || '架構圖建立成功', 'success', {
          hint:
            data.system_id !== null && data.system_id !== undefined
              ? `已掛到系統「${targetSystemName || '目前作業對象'}」`
              : undefined,
          autoDismissMs: 3000,
        });
        fetchDiagrams();
        if (chatBelongsTo(null)) await persistChat(data.id, messages);
        if (stillCurrent) await setLastOpened(data.id);
        return data.id as number;
      }
      setSaveStatus('no-file');
      throw new Error('建立失敗');
    } catch {
      setSaveStatus(currentDiagramIdRef.current ? 'unsaved' : 'no-file');
      showToast('儲存架構圖失敗', 'error', { autoDismissMs: 4000 });
      return null;
    }
  };

  const handleUploadDiagramFile = async (file: File | null) => {
    if (!file || isGenerating) return;
    if (!canEditArch) {
      showToast('僅檢視／審核權限無法上傳架構圖', 'error', { autoDismissMs: 4000 });
      return;
    }
    try {
      const text = await file.text();
      if (!text.trim()) {
        showToast('檔案內容為空', 'error', { autoDismissMs: 4000 });
        return;
      }
      setXml(text);
      setSaveStatus(currentDiagramIdRef.current ? 'unsaved' : 'no-file');
      showToast('架構圖已上傳至畫布', 'success', {
        hint: currentDiagramIdRef.current
          ? '尚未寫入資料庫，請確認後儲存。'
          : '尚未建檔。可點「儲存架構圖」或「儲存並評核」。',
        autoDismissMs: 3500,
      });
    } catch {
      showToast('讀取檔案失敗', 'error', { autoDismissMs: 4000 });
    } finally {
      if (uploadInputRef.current) uploadInputRef.current.value = '';
    }
  };

  const handleSaveDiagram = async (currentXml: string) => {
    await saveDiagram(currentXml, { finalize: true });
  };

  const switchDescribedBy = isGenerating ? SWITCH_REASON_ID : undefined;

  return (
    <div className="flex h-full w-full flex-col">
    {/*
      U14（BR97.1）：作業對象列（可切換共享）與同步提示；只在 K1 view 時掛載。部署後追加「全站大腦小助手」
      （2026-11-15）：原本的收合「問大腦」面板（[EP1]=A）由全站浮動小助手取代，本頁既有的設計對話區不動。
    */}
    {brainEnabled && (
      <>
        <ContextBar sharingToggle />
        <SyncNotice sync={brainSync} />
        {canvasUpdate !== null && (
          <CanvasUpdateNotice
            state={canvasUpdate}
            busy={loadingBrainVersion}
            onLoad={() => void settleCanvasUpdate(false)}
            onKeep={() => void settleCanvasUpdate(true)}
          />
        )}
      </>
    )}
    <div className="relative flex flex-1 min-h-0 w-full overflow-hidden">
      {toast?.type === 'error' && (
        <div className={`absolute top-8 ${chatCollapsed ? 'left-12' : 'left-[420px]'} right-0 z-50 flex justify-center pointer-events-none px-4 transition-[left] duration-300`}>
        <div className="pointer-events-auto bg-white/90 backdrop-blur-xl border border-red-100 px-6 py-4 rounded-2xl shadow-[0_12px_40px_rgba(239,68,68,0.15)] flex flex-col gap-3 animate-[slideInDown_0.4s_ease-out] max-w-lg w-[min(92vw,28rem)]">
          <div className="flex items-center gap-4">
            <div className="w-10 h-10 bg-red-50 text-red-500 rounded-full flex items-center justify-center shrink-0">
              <svg className="w-5 h-5" fill="none" viewBox="0 0 24 24" stroke="currentColor">
                <path
                  strokeLinecap="round"
                  strokeLinejoin="round"
                  strokeWidth={2}
                  d="M12 9v2m0 4h.01m-6.938 4h13.856c1.54 0 2.502-1.667 1.732-3L13.732 4c-.77-1.333-2.694-1.333-3.464 0L3.34 16c-.77 1.333.192 3 1.732 3z"
                />
              </svg>
            </div>
            <div className="flex-1 min-w-0">
              <span className="font-semibold text-gray-800 tracking-wide text-sm block">
                {toast.message}
              </span>
              {toast.hint && (
                <p className="text-xs text-gray-500 mt-1">{toast.hint}</p>
              )}
            </div>
            <button
              onClick={() => setToast(null)}
              className="text-gray-400 hover:text-gray-700 ml-2 p-1 rounded-md hover:bg-gray-100 transition-colors shrink-0"
            >
              <svg className="w-4 h-4" fill="none" viewBox="0 0 24 24" stroke="currentColor">
                <path
                  strokeLinecap="round"
                  strokeLinejoin="round"
                  strokeWidth={2}
                  d="M6 18L18 6M6 6l12 12"
                />
              </svg>
            </button>
          </div>
          {toast.showCtas && (
            <div className="flex gap-2 pl-14">
              <button
                onClick={() => setToast(null)}
                className="flex-1 py-2 bg-brand-50 text-brand-700 text-xs font-bold rounded-lg hover:bg-brand-100"
              >
                於對話框重試
              </button>
              <button
                onClick={() => showComingSoon('聯絡平台架構師')}
                className="flex-1 py-2 bg-gray-100 text-gray-700 text-xs font-bold rounded-lg hover:bg-gray-200"
              >
                聯絡架構師（即將推出）
              </button>
            </div>
          )}
        </div>
        </div>
      )}

      {toast?.type === 'success' && (
        <div className={`absolute inset-y-0 ${chatCollapsed ? 'left-12' : 'left-[420px]'} right-0 z-50 flex items-center justify-center pointer-events-none px-4 transition-[left] duration-300`}>
        <div className="pointer-events-auto bg-white/95 backdrop-blur-2xl border border-white text-gray-900 px-10 py-8 rounded-[2rem] shadow-[0_24px_80px_rgba(37,99,235,0.15)] flex flex-col items-center gap-5 animate-[fadeInUp_0.4s_ease-out] max-w-md w-[min(92vw,24rem)]">
          <div className="relative">
            <div className="absolute inset-0 bg-green-200 rounded-full blur-xl opacity-60 animate-pulse"></div>
            <div className="w-16 h-16 bg-gradient-to-br from-green-400 to-emerald-600 text-white rounded-2xl flex items-center justify-center relative z-10 shadow-lg shadow-green-500/30">
              <svg className="w-8 h-8" fill="none" viewBox="0 0 24 24" stroke="currentColor">
                <path
                  strokeLinecap="round"
                  strokeLinejoin="round"
                  strokeWidth={3}
                  d="M5 13l4 4L19 7"
                />
              </svg>
            </div>
          </div>
          <div className="text-center">
            <h3 className="text-xl font-bold tracking-tight text-gray-900">
              {toast.message}
            </h3>
            <p className="text-sm text-gray-500 mt-2 font-medium">
              {toast.hint || '現在您可以對圖面進行微調。'}
            </p>
          </div>
          {toast.showCtas ? (
            <div className="flex flex-col gap-2 mt-2 w-full">
              <button
                onClick={() => setToast(null)}
                className="w-full py-3 bg-brand-50 text-brand-700 text-sm font-bold rounded-xl hover:bg-brand-100 transition-colors"
              >
                繼續對話編輯
              </button>
              <div className="flex gap-2">
                <button
                  onClick={() => showComingSoon('IaC 代碼生成')}
                  className="flex-1 py-3 bg-gradient-to-r from-brand-600 to-indigo-600 text-white text-sm font-bold rounded-xl shadow-md hover:shadow-lg transition-all"
                >
                  生成 IaC 代碼
                </button>
                <button
                  onClick={() => void goWellArchitected()}
                  className="flex-1 py-3 bg-indigo-50 text-indigo-700 text-sm font-bold rounded-xl hover:bg-indigo-100 transition-colors"
                >
                  {currentDiagramId ? 'Well-Architected' : '儲存並評核'}
                </button>
              </div>
            </div>
          ) : (
            <button
              onClick={() => setToast(null)}
              className="w-full py-3 bg-brand-50 text-brand-700 text-sm font-bold rounded-xl hover:bg-brand-100"
            >
              關閉
            </button>
          )}
        </div>
        </div>
      )}

      {brainEnabled ? (
        <WorkspaceBrainPanel
          collapsed={chatCollapsed}
          onToggleCollapsed={toggleChatCollapsed}
        />
      ) : (
        <ChatBox
          messages={messages}
          onGenerate={handleGenerate}
          onClearChat={handleClearChat}
          onFullReset={handleFullReset}
          isGenerating={isGenerating}
          progress={progress}
          chatStatus={chat.status}
          onRetryChat={() => {
            if (chat.diagramId !== null) void loadChatForDiagram(chat.diagramId);
          }}
          busy={clearingChat || deletingDiagram}
          generatingReasonId={SWITCH_REASON_ID}
          canEdit={canEditArch}
          canReview={canReviewArch}
          userDisplayName={user?.username}
          collapsed={chatCollapsed}
          onToggleCollapsed={toggleChatCollapsed}
        />
      )}
      <div className="flex-1 flex flex-col min-w-0 relative h-full">
      <DrawioCanvas
        ref={canvasRef}
        xml={xml}
        layoutEpoch={canvasLayoutEpoch}
        readOnly={!canEditArch}
        diagramTitle={
          currentDiagramId
            ? diagrams.find((d) => d.id === currentDiagramId)?.title || '未命名架構圖'
            : '未命名架構圖'
        }
        saveStatus={saveStatus}
        onLoadComplete={handleLoadComplete}
        onAutosave={canEditArch ? handleCanvasAutosave : undefined}
        onSaveClick={canEditArch ? handleSaveDiagram : undefined}
        onExit={handleCanvasExit}
        onShareClick={
          canEditArch
            ? () => {
                if (!currentDiagramId) {
                  showToast('請先儲存圖表後再分享', 'error', { autoDismissMs: 4000 });
                  return;
                }
                setIsShareModalOpen(true);
              }
            : undefined
        }
        onReviewClick={
          canReviewArch
            ? () => showComingSoon('架構圖審核')
            : undefined
        }
        headerBanner={
          canViewOnly ? (
            <div className="shrink-0 px-6 py-2 bg-amber-50 border-b border-amber-200 text-amber-900 text-xs font-semibold text-center">
              {canReviewArch
                ? '審核模式：可開啟他人分享的架構圖並審核；無法編輯畫布或與 AI 對話'
                : '僅檢視：只能開啟他人分享給您的架構圖；無法編輯或與 AI 對話'}
            </div>
          ) : undefined
        }
        headerCenter={
          <div
            data-testid="workspace-diagram-switcher"
            className="flex items-center gap-2 bg-gray-50 px-3 py-1.5 rounded-xl border border-gray-200/80 max-w-full overflow-x-auto"
          >
            <div className="flex items-center gap-1.5 shrink-0 bg-white px-2 py-1 rounded-lg border border-gray-200 shadow-xs">
              <span className="text-[11px] font-bold text-gray-500">雲端平台:</span>
              <select
                className="bg-transparent border-none text-xs font-bold text-indigo-700 outline-none cursor-pointer focus:ring-0"
                value={selectedProvider}
                onChange={(e) => setSelectedProvider(e.target.value as 'aws' | 'azure' | 'gcp' | 'compound')}
                title="切換架構圖雲端平台模式"
              >
                <option value="compound">✨ 混合雲 (Compound)</option>
                <option value="aws">AWS Cloud</option>
                <option value="azure">Microsoft Azure</option>
                <option value="gcp">Google Cloud (GCP)</option>
              </select>
            </div>
            <IacEntryControl
              canView={canViewD1}
              onOpen={() => {
                void openTerraform();
              }}
            />
            <div className="w-px h-4 bg-gray-200 mx-0.5 shrink-0" />
            {isGenerating && (
              <p
                id={SWITCH_REASON_ID}
                data-testid="workspace-switch-reason"
                className="text-xs text-gray-600 whitespace-nowrap shrink-0"
              >
                產圖中，完成後即可切換
              </p>
            )}
            <select
              className="bg-transparent border-none text-sm font-semibold text-gray-800 outline-none cursor-pointer focus:ring-0 w-44 shrink-0 disabled:opacity-40 disabled:cursor-not-allowed"
              aria-label="選擇架構圖"
              disabled={isGenerating}
              aria-describedby={switchDescribedBy}
              value={currentDiagramId || ''}
              onChange={(e) => {
                if (confirmLeavingCanvas()) void handleLoadDiagram(Number(e.target.value));
              }}
            >
              <option value="" disabled>
                {bootstrapDone
                  ? canViewOnly
                    ? '-- 請選擇分享給您的架構圖 --'
                    : '-- 請選擇歷史架構圖 --'
                  : '載入中…'}
              </option>
              {diagrams.map((d) => (
                <option
                  key={d.id}
                  value={d.id}
                  data-testid="workspace-diagram-option"
                  data-draft={d.diagram_status === 'draft' ? 'true' : undefined}
                >
                  {d.is_owner ? d.title : `👥 ${d.title}`}
                  {d.diagram_status === 'draft' ? '（草稿）' : ''} (
                  {d.updated_at ? new Date(d.updated_at).toLocaleDateString() : '—'})
                </option>
              ))}
            </select>
            <div className="w-px h-4 bg-gray-200 mx-0.5 shrink-0" />
            <button
              onClick={handleNewDiagram}
              disabled={!canEditArch || isGenerating}
              aria-describedby={switchDescribedBy}
              aria-label="建立新架構圖"
              className="text-gray-400 hover:text-brand-600 p-1.5 rounded-lg hover:bg-white transition-colors flex items-center justify-center disabled:opacity-30 disabled:pointer-events-none shrink-0"
              title={canEditArch ? '建立新架構圖' : '僅檢視／審核無法新建'}
            >
              <svg className="w-4 h-4" fill="none" viewBox="0 0 24 24" stroke="currentColor">
                <path
                  strokeLinecap="round"
                  strokeLinejoin="round"
                  strokeWidth={2.5}
                  d="M12 4v16m8-8H4"
                />
              </svg>
            </button>
            <button
              type="button"
              onClick={() => void handleDeleteDiagram()}
              disabled={
                !currentDiagramId ||
                deletingDiagram ||
                isGenerating ||
                !canEditArch ||
                diagrams.find((d) => d.id === currentDiagramId)?.is_owner === false
              }
              className="text-gray-400 hover:text-red-600 p-1.5 rounded-lg hover:bg-red-50 transition-colors flex items-center justify-center disabled:opacity-30 disabled:pointer-events-none shrink-0"
              title={
                !currentDiagramId
                  ? '請先選擇要刪除的架構圖'
                  : diagrams.find((d) => d.id === currentDiagramId)?.is_owner === false
                    ? '僅擁有者可刪除'
                    : deletingDiagram
                      ? '刪除中…'
                      : '刪除目前架構圖'
              }
              aria-label="刪除架構圖"
              aria-describedby={switchDescribedBy}
            >
              {deletingDiagram ? (
                <svg className="w-4 h-4 animate-spin" fill="none" viewBox="0 0 24 24">
                  <circle
                    className="opacity-25"
                    cx="12"
                    cy="12"
                    r="10"
                    stroke="currentColor"
                    strokeWidth="4"
                  />
                  <path
                    className="opacity-75"
                    fill="currentColor"
                    d="M4 12a8 8 0 018-8V0C5.373 0 0 5.373 0 12h4zm2 5.291A7.962 7.962 0 014 12H0c0 3.042 1.135 5.824 3 7.938l3-2.647z"
                  />
                </svg>
              ) : (
                <svg className="w-4 h-4" fill="none" viewBox="0 0 24 24" stroke="currentColor">
                  <path
                    strokeLinecap="round"
                    strokeLinejoin="round"
                    strokeWidth={2}
                    d="M19 7l-.867 12.142A2 2 0 0116.138 21H7.862a2 2 0 01-1.995-1.858L5 7m5 4v6m4-6v6m1-10V4a1 1 0 00-1-1h-4a1 1 0 00-1 1v3M4 7h16"
                  />
                </svg>
              )}
            </button>
            <input
              ref={uploadInputRef}
              type="file"
              accept=".drawio,.xml,application/xml,text/xml"
              className="hidden"
              onChange={(e) => {
                void handleUploadDiagramFile(e.target.files?.[0] ?? null);
              }}
            />
            <button
              type="button"
              onClick={() => uploadInputRef.current?.click()}
              disabled={!canEditArch || isGenerating}
              aria-describedby={switchDescribedBy}
              className="text-[11px] font-bold text-gray-600 bg-white hover:bg-gray-100 border border-gray-200 px-2 py-1 rounded-lg transition-colors whitespace-nowrap shrink-0 disabled:opacity-30 disabled:pointer-events-none"
              title={canEditArch ? '上傳 .drawio／.xml 至畫布' : '僅檢視／審核無法上傳'}
            >
              上傳架構圖
            </button>
            <div className="w-px h-4 bg-gray-200 mx-0.5 shrink-0" />
            <div
              className="flex items-center gap-1.5 px-1 shrink-0"
              title={isConnected && isShared ? '已啟用多人協作' : '目前為單機模式'}
            >
              <div
                className={`w-2 h-2 rounded-full ${
                  isConnected && isShared
                    ? 'bg-green-500 animate-pulse shadow-[0_0_8px_rgba(34,197,94,0.6)]'
                    : 'bg-gray-300'
                }`}
              />
              <span className="text-[11px] font-medium text-gray-500 whitespace-nowrap">
                {isConnected && isShared ? '協作中' : '單機'}
              </span>
            </div>
            {(canA3View || canA3Edit) && (
              <>
                <div className="w-px h-4 bg-gray-200 mx-0.5 shrink-0" />
                <button
                  type="button"
                  onClick={() => void goWellArchitected()}
                  className="text-[11px] font-bold text-indigo-700 bg-indigo-50 hover:bg-indigo-100 px-2 py-1 rounded-lg transition-colors whitespace-nowrap shrink-0"
                  title={
                    currentDiagramId
                      ? '對目前架構圖執行 Well-Architected 評核'
                      : '先儲存架構圖，再進入 Well-Architected 評核'
                  }
                >
                  {currentDiagramId ? 'Well-Architected' : '儲存並評核'}
                </button>
              </>
            )}
          </div>
        }
      />
      </div>

      <ShareModal
        isOpen={isShareModalOpen}
        onClose={() => setIsShareModalOpen(false)}
        diagramId={currentDiagramId}
        token={token || ''}
      />
    </div>
    </div>
  );
};
