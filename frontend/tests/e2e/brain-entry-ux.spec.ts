import { test, expect, type Page, type WebSocketRoute } from '@playwright/test';
import * as F from '../../src/brain/testing/wsFrames';

// 261213-brain-entry-ux — 入口大功能／子服務、自行輸入推薦與被分享專案可選的 e2e（FR1–FR4）。
//
// **全部走攔截層**（NFR1）：`page.routeWebSocket` 扮演大腦伺服器、`page.route` 樁化全部 HTTP。不碰真實後端、
// Redis、LLM 或 n8n；token 為固定假值。伺服器訊框只由 `src/brain/testing/wsFrames.ts` 的建構器產生
// （eslint tests 區塊擋下手寫訊框，EPN-19）。
//
// 形狀沿用 entry-page.spec.ts／object-picker.spec.ts 的攔截層，刻意不抽共用模組：不改已交付單元的 spec。

const M = 'e2e-brain-entry-ux';
const SELF_ID = 2612;
const OTHER_ID = 2613;
const VIEW_EDIT = { view: true, edit: true, review: false };
const ALL = ['K1', 'A1', 'A3', 'C1', 'D1', 'D2', 'D3', 'K2'];

type ClientFrame = { type: string; payload: Record<string, unknown> };

class BrainServer {
  frames: ClientFrame[] = [];
  /** 收到 user_message 時回的訊框（由測試設定）；沒設定就不回。 */
  onUserMessage: ((ws: WebSocketRoute) => void) | null = null;
  /** hello 後要送的快照；預設空作業對象。可覆寫以帶選定架構圖。 */
  helloFrames: string[] = F.snapshotFrames();

  async install(page: Page): Promise<void> {
    await page.routeWebSocket(/\/api\/brain\/ws(\?.*)?$/, (ws) => {
      ws.onMessage((raw) => {
        const data = JSON.parse(String(raw)) as ClientFrame;
        this.frames.push(data);
        if (data.type === 'hello') for (const f of this.helloFrames) ws.send(f);
        if (data.type === 'user_message') this.onUserMessage?.(ws);
      });
    });
  }

  framesOf(type: string): ClientFrame[] {
    return this.frames.filter((f) => f.type === type);
  }
}

const proj = (id: number, name: string, owner: number) => ({
  id,
  name,
  owner_user_id: owner,
  is_default: false,
  created_at: '2026-12-01T00:00:00Z',
});

interface SetupOptions {
  perms?: string[];
  mine?: ReturnType<typeof proj>[];
  shared?: ReturnType<typeof proj>[];
  systems?: Record<number, { id: number; project_id: number; name: string; is_default: boolean; created_at: string }[]>;
}

async function setup(page: Page, opts: SetupOptions = {}): Promise<BrainServer> {
  const server = new BrainServer();
  const body = (data: unknown) => ({ status: 200, contentType: 'application/json', body: JSON.stringify(data) });
  await page.addInitScript(() => sessionStorage.setItem('token', 'e2e-brain-entry-ux-token'));
  // 後註冊者優先：先放兜底，再放具體端點。
  await page.route('**/api/**', (route) =>
    route.fulfill(body(route.request().method() === 'GET' ? [] : {})),
  );
  await page.route('**/api/auth/me', (route) =>
    route.fulfill(
      body({
        id: SELF_ID,
        username: `${M}-alice`,
        role: 'Project_Architect',
        is_active: true,
        authorization_status: 'approved',
        permissions: Object.fromEntries((opts.perms ?? ALL).map((id) => [id, VIEW_EDIT])),
        pending_request: null,
      }),
    ),
  );
  await page.route(/\/api\/hierarchy\/projects(\?.*)?$/, (route) => route.fulfill(body(opts.mine ?? [])));
  await page.route(/\/api\/hierarchy\/projects\/shared(\?.*)?$/, (route) => route.fulfill(body(opts.shared ?? [])));
  await page.route(/\/api\/hierarchy\/projects\/(\d+)\/systems(\?.*)?$/, (route) => {
    const pid = Number(new URL(route.request().url()).pathname.split('/')[4]);
    return route.fulfill(body(opts.systems?.[pid] ?? []));
  });
  await page.route('**/api/collab/workspace/bootstrap', (route) => route.fulfill(body({ diagram: null, messages: [] })));
  await page.route('https://embed.diagrams.net/**', (route) =>
    route.fulfill({ status: 200, contentType: 'text/html', body: '<!doctype html><html><body></body></html>' }),
  );
  await page.routeWebSocket('**/api/collab/ws/**', () => undefined);
  await server.install(page);
  return server;
}

async function gotoReady(page: Page): Promise<void> {
  await page.goto('/');
  await expect(page.getByTestId('brain-context-bar').first()).not.toHaveAttribute('data-state', 'connecting');
}

const conv = (page: Page) => page.getByTestId('brain-conversation');

test.describe('261213 brain entry ux', () => {
  /**
   * @purpose 入口空狀態卡片是有權限的頂層大功能，點開立即列出該組有權限的子服務（大腦慣用名），專案管理與系統管理不是卡片（FR1.1、FR1.2、FR2.1）。
   * @ui / | brain-empty-card-architecture、brain-empty-card-cost、brain-empty-card-iac、brain-subservices、brain-subservice-*
   * @given 具 K1、A1、A3、C1、D1、D2、D3、K2 view；/api/brain/ws 假伺服器
   * @step 開啟入口 | 有架構、成本、基礎建設三張卡，沒有專案管理與系統管理卡；沒有舊的範例句
   * @step 點架構 | 子服務為「架構設計」「架構檢視」，且未送出任何 user_message
   * @step 點基礎建設 | 子服務為 Terraform 產出、IaC 安全掃描、Secret／敏感值，且標示導向頁面
   * @pass 大功能與子服務對得上共用導覽來源，點卡片不送出
   * @story US8.1
   */
  test('入口只列有權限的大功能並展開子服務', async ({ page }) => {
    const server = await setup(page);
    await gotoReady(page);
    await expect(page.getByTestId('brain-empty-card-architecture')).toHaveText('架構');
    await expect(page.getByTestId('brain-empty-card-cost')).toHaveText('成本');
    await expect(page.getByTestId('brain-empty-card-iac')).toHaveText('基礎建設');
    await expect(page.getByTestId('brain-empty-card-projects')).toHaveCount(0);
    await expect(page.getByTestId('brain-empty-card-admin')).toHaveCount(0);
    await expect(page.getByText('幫我畫一張電商網站的雲端架構圖')).toHaveCount(0);

    await page.getByTestId('brain-empty-card-architecture').click();
    await expect(page.getByTestId('brain-subservice-architecture-design')).toHaveText('架構設計');
    await expect(page.getByTestId('brain-subservice-architecture-review')).toHaveText('架構檢視');
    await expect(page.getByTestId('brain-subservice-cost-analysis')).toHaveCount(0);

    await page.getByTestId('brain-empty-card-iac').click();
    await expect(page.getByTestId('brain-subservice-iac-generate')).toContainText('Terraform 產出');
    await expect(page.getByTestId('brain-subservice-iac-scan')).toContainText('IaC 安全掃描');
    await expect(page.getByTestId('brain-subservice-iac-secrets')).toContainText('Secret／敏感值');
    await expect(page.getByTestId('brain-subservice-iac-scan')).toHaveAttribute('data-mode', 'navigate');
    await page.waitForTimeout(150);
    expect(server.framesOf('user_message')).toHaveLength(0);
  });

  /**
   * @purpose 沒有某項權限就看不到那個子服務；整組都沒有就不出現大功能卡（FR1.2、NFR4 的 deny 側）。
   * @ui / | brain-empty-card-*、brain-subservice-*
   * @given 只有 K1、A1、D2 view
   * @step 開啟入口並點架構 | 只有「架構設計」，沒有「架構檢視」；沒有成本卡
   * @step 點基礎建設 | 只有「IaC 安全掃描」
   * @pass 子服務清單等於權限交集
   * @story US8.1
   */
  test('子服務清單只含有權限的項目', async ({ page }) => {
    await setup(page, { perms: ['K1', 'A1', 'D2'] });
    await gotoReady(page);
    await expect(page.getByTestId('brain-empty-card-cost')).toHaveCount(0);
    await page.getByTestId('brain-empty-card-architecture').click();
    await expect(page.getByTestId('brain-subservice-architecture-design')).toBeVisible();
    await expect(page.getByTestId('brain-subservice-architecture-review')).toHaveCount(0);
    await page.getByTestId('brain-empty-card-iac').click();
    await expect(page.getByTestId('brain-subservice-iac-scan')).toBeVisible();
    await expect(page.getByTestId('brain-subservice-iac-generate')).toHaveCount(0);
    await expect(page.getByTestId('brain-subservice-iac-secrets')).toHaveCount(0);
  });

  /**
   * @purpose 點可交辦的子服務：以結構化 capability 交辦（不是靠猜意圖），清單收起（FR2.2）。
   * @ui / | brain-subservice-cost-analysis、brain-conversation
   * @given 假伺服器收到 user_message 後回一輪 token＋done
   * @step 點成本，再點「成本分析」 | 送出 1 則 user_message，capability=cost-finops、text=我想做「成本分析」、page=entry；子服務清單收起
   * @step 檢視對話 | 使用者那句與伺服器回覆都在
   * @pass 結構化欄位送出且只送一次
   * @story US8.1
   */
  test('點可交辦子服務送出結構化 capability', async ({ page }) => {
    const server = await setup(page);
    server.onUserMessage = (ws) => {
      for (const f of F.turnFrames('t-entry-1', `${M}-已交辦成本分析`)) ws.send(f);
    };
    await gotoReady(page);
    await page.getByTestId('brain-empty-card-cost').click();
    await page.getByTestId('brain-subservice-cost-analysis').click();
    await expect(page.getByTestId('brain-subservices')).toHaveCount(0);
    await expect(conv(page)).toContainText(`${M}-已交辦成本分析`);
    const sent = server.framesOf('user_message');
    expect(sent).toHaveLength(1);
    expect(sent[0].payload).toEqual({ text: '我想做「成本分析」', page: 'entry', capability: 'cost-finops' });
    await expect(conv(page)).toContainText('我想做「成本分析」');
  });

  /**
   * @purpose 基礎建設子服務沒有大腦能力：點了直接導向該頁，不送 user_message（FR2.3）。
   * @ui / | brain-subservice-iac-scan、/iac/scan
   * @given 具 D1、D2、D3 view；脈絡列尚無架構圖
   * @step 點基礎建設，再點「IaC 安全掃描」 | 網址變為 `/iac/scan`（無 diagramId）；user_message 0 則
   * @pass 導頁且不交辦
   * @story US8.1
   */
  test('基礎建設子服務導向對應頁面', async ({ page }) => {
    const server = await setup(page);
    await gotoReady(page);
    await page.getByTestId('brain-empty-card-iac').click();
    await page.getByTestId('brain-subservice-iac-scan').click();
    await expect(page).toHaveURL(/\/iac\/scan$/);
    expect(page.url()).not.toContain('diagramId=');
    expect(server.framesOf('user_message')).toHaveLength(0);
  });

  /**
   * @purpose 入口點基礎建設任一子服務時，自動套用脈絡列已選的架構圖（與 Workspace 產生 IaC 相同帶 `?diagramId=`）。
   * @ui / | brain-subservice-iac-generate、brain-subservice-iac-scan、brain-subservice-iac-secrets
   * @given 具 D1–D3 view；握手 work_target 的 diagramId 為 `42`
   * @step 依序點 Terraform 產出／IaC 安全掃描／Secret／敏感值 | 網址分別為對應路徑且 `?diagramId=42`；user_message 0 則
   * @pass 三個導頁項都帶上選定圖 id
   * @story US8.1
   */
  test('基礎建設導頁都帶上脈絡列選定的架構圖', async ({ page }) => {
    const server = await setup(page);
    server.helloFrames = F.snapshotFrames(
      F.workTargetFrame('shared', '1', '10', '42', '專案', '系統', '選定架構圖'),
    );
    await gotoReady(page);
    const cases = [
      ['iac-generate', /\/iac\/generate\?diagramId=42$/],
      ['iac-scan', /\/iac\/scan\?diagramId=42$/],
      ['iac-secrets', /\/iac\/secrets\?diagramId=42$/],
    ] as const;
    for (const [id, url] of cases) {
      await page.goto('/');
      await expect(page.getByTestId('brain-context-bar').first()).not.toHaveAttribute('data-state', 'connecting');
      await page.getByTestId('brain-empty-card-iac').click();
      await page.getByTestId(`brain-subservice-${id}`).click();
      await expect(page).toHaveURL(url);
    }
    expect(server.framesOf('user_message')).toHaveLength(0);
  });

  /**
   * @purpose 回絕子服務清單後焦點回輸入列；使用者開始自行輸入時，待選的清單即取消（FR2.5、FR4.1）。
   * @ui / | brain-subservices-dismiss、brain-input
   * @given 具全部權限
   * @step 點架構，再按「都不是，我再講一次」 | 清單消失、輸入列取得焦點、user_message 0 則
   * @step 再點架構，在輸入列打一個字 | 清單消失
   * @pass 兩種收起方式都成立
   * @story US8.1
   */
  test('回絕或開始輸入都會收起子服務清單', async ({ page }) => {
    const server = await setup(page);
    await gotoReady(page);
    await page.getByTestId('brain-empty-card-architecture').click();
    await page.getByTestId('brain-subservices-dismiss').click();
    await expect(page.getByTestId('brain-subservices')).toHaveCount(0);
    await expect(page.getByTestId('brain-input')).toBeFocused();
    await page.getByTestId('brain-empty-card-architecture').click();
    await expect(page.getByTestId('brain-subservices')).toBeVisible();
    await page.getByTestId('brain-input').fill('我');
    await expect(page.getByTestId('brain-subservices')).toHaveCount(0);
    expect(server.framesOf('user_message')).toHaveLength(0);
  });

  /**
   * @purpose 自行輸入意圖不明確時，伺服器回最多三個推薦；可交辦項選定後送 candidateId，導頁項直接前往該頁（FR4.1、FR2.3）。
   * @ui / | brain-clarify（data-kind=recommend）、brain-clarify-candidate-*
   * @given 假伺服器對使用者那句回 kind=recommend 的反問：成本分析、架構設計、IaC 安全掃描（path=/iac/scan）
   * @step 送一句 | 反問顯示提示「我不太確定你的意思，也許你想用這些功能」，候選 3 個，不顯示信心值 0.42
   * @step 按「成本分析」 | 送出 select_clarify_candidate{candidateId:c1}
   * @pass 推薦呈現與選定送出正確
   * @story US8.1
   */
  test('自行輸入得到最多三個推薦並可選定', async ({ page }) => {
    const server = await setup(page);
    server.onUserMessage = (ws) => {
      ws.send(
        F.encodeFrame(
          F.clarifyFrame('t-rec-1', 'recommend', [
            ['c1', '成本分析', 'cost-finops'],
            ['c2', '架構設計', 'architecture-design'],
            ['rec-iac-scan', 'IaC 安全掃描', 'iac-scan', { path: '/iac/scan' }],
          ]),
        ),
      );
    };
    await gotoReady(page);
    await page.getByTestId('brain-input').fill(`${M}-弄一下`);
    await page.getByTestId('brain-send').click();
    const group = page.locator('[data-testid="brain-clarify"][data-kind="recommend"]');
    await expect(group).toContainText('我不太確定你的意思，也許你想用這些功能');
    await expect(group.locator('[data-testid^="brain-clarify-candidate-"]')).toHaveCount(3);
    await expect(page.getByTestId('brain-entry-page')).not.toContainText('0.42');
    await group.getByTestId('brain-clarify-candidate-c1').click();
    const selects = server.framesOf('select_clarify_candidate');
    expect(selects).toHaveLength(1);
    expect(selects[0].payload).toMatchObject({ candidateId: 'c1' });
  });

  /**
   * @purpose 推薦裡的導頁項（IaC）：按下去記錄選擇並前往該頁，且帶上脈絡列已選架構圖；推薦組標為已處理，不再等伺服器回覆（FR2.3、FR4.2）。
   * @ui / | brain-clarify-candidate-rec-iac-scan、/iac/scan
   * @given 握手 diagramId=`42`；只含 IaC 安全掃描一項（path=/iac/scan）
   * @step 按「前往」 | 送出一次 `select_clarify_candidate` 且 `candidateId` 為 `rec-iac-scan`；網址為 `/iac/scan?diagramId=42`；**不得**再送第二次選定
   * @pass 網址帶選定圖且選定幀恰好 1 次
   * @story US8.1
   */
  test('推薦的導頁項直接前往該頁並帶上選定架構圖', async ({ page }) => {
    const server = await setup(page);
    server.helloFrames = F.snapshotFrames(
      F.workTargetFrame('shared', '1', '10', '42', '專案', '系統', '選定架構圖'),
    );
    server.onUserMessage = (ws) => {
      ws.send(
        F.encodeFrame(
          F.clarifyFrame('t-rec-2', 'recommend', [['rec-iac-scan', 'IaC 安全掃描', 'iac-scan', { path: '/iac/scan' }]]),
        ),
      );
    };
    await gotoReady(page);
    await page.getByTestId('brain-input').fill(`${M}-掃描 terraform`);
    await page.getByTestId('brain-send').click();
    const button = page.getByTestId('brain-clarify-candidate-rec-iac-scan');
    await expect(button).toHaveText('前往');
    await button.click();
    await expect(page).toHaveURL(/\/iac\/scan\?diagramId=42$/);
    const selects = server.framesOf('select_clarify_candidate');
    expect(selects).toHaveLength(1);
    expect(selects[0].payload).toMatchObject({ candidateId: 'rec-iac-scan' });
  });

  /**
   * @purpose 被分享（非自己建立）的專案與其系統可在「切換對象」選單被選為作業對象，不再因非擁有者而鎖住（FR3.1、FR3.2）。
   * @ui / | brain-context-switch-object、brain-object-project-*、brain-object-item-*
   * @given /api/hierarchy/projects 回自建專案 21；/api/hierarchy/projects/shared 回他人擁有的專案 22（系統 220）；具 K2 view＋edit
   * @step 開啟選單 | 專案 21 與 22 的 data-selectable 都是 true，22 沒有「大腦目前只能以你建立的專案為作業對象」說明
   * @step 展開 22 並點系統 220 | 送出 set_work_target，projectId=22、systemId=220
   * @pass 被分享專案與其系統都可選
   * @story US9.2
   */
  test('被分享專案與系統可選為作業對象', async ({ page }) => {
    const server = await setup(page, {
      mine: [proj(21, `${M}-自建專案`, SELF_ID)],
      shared: [proj(22, `${M}-被分享專案`, OTHER_ID)],
      systems: { 22: [{ id: 220, project_id: 22, name: `${M}-被分享系統`, is_default: false, created_at: '2026-12-02T00:00:00Z' }] },
    });
    await gotoReady(page);
    await page.getByTestId('brain-context-switch-object').click();
    await expect(page.getByTestId('brain-object-picker')).not.toHaveAttribute('data-state', 'loading');
    await expect(page.getByTestId('brain-object-project-21')).toHaveAttribute('data-selectable', 'true');
    await expect(page.getByTestId('brain-object-project-22')).toHaveAttribute('data-selectable', 'true');
    await expect(page.getByTestId('brain-object-not-owned-22')).toHaveCount(0);
    await page.getByTestId('brain-object-expand-22').click();
    await page.getByTestId('brain-object-item-220').click();
    await expect.poll(() => server.framesOf('set_work_target').length).toBe(1);
    expect(server.framesOf('set_work_target')[0].payload).toMatchObject({ projectId: '22', systemId: '220' });
  });
});
