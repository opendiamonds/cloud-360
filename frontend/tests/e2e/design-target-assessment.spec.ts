import { test, expect, type Page, type Route, type WebSocketRoute } from '@playwright/test';
import AxeBuilder from '@axe-core/playwright';
import * as F from '../../src/brain/testing/wsFrames';
import type { components } from '../../src/types/api';

/**
 * 架構評估的「優化」只使用目前這張圖，結果也只存回這張圖（US3.6；BR4.1、BR4.2、BR4.4、BR4.5）。
 *
 * 全部網路請求都被攔截，不打真實後端與 AI；形狀沿用 `diagram-drafts.spec.ts`。
 * 以 `hold()` 控制回應的先後，不用固定秒數等待。資料皆為虛構。
 *
 * **名稱穩定性（合併後不可改）**：TCMS 案例名稱為 `<describe> › <test>`。
 */

const M = 'e2e-target';
const SELF_ID = 5201;
const FULL = { view: true, edit: true, review: false };
const PERMS = { K1: FULL, K2: FULL, K3: FULL, K4: FULL, A1: FULL, A3: FULL };
const COLLAB = '/api/architecture/generate-wa-collab';
const LOADING = '正在讀取這張圖';
const OPTIMIZING = '優化中，完成後即可切換';

type DiagramStub = components['schemas']['MyDiagramItem'];
type Body = Record<string, unknown>;

const xmlOf = (id: number) => `<mxGraphModel><root><mxCell id="diagram-${id}"/></root></mxGraphModel>`;
const NEW_XML = '<mxGraphModel><root><mxCell id="optimized"/></root></mxGraphModel>';
const DIAGRAMS: DiagramStub[] = [1, 2, 3].map((id) => ({
  id,
  title: `${M}-圖${id}`,
  is_owner: true,
  system_id: 100,
  updated_at: '2026-12-01T00:00:00Z',
  diagram_status: 'ready',
}));

/** 每張圖各有一份低分的評核，讓「優化」可用；分數與標題都看得出屬於哪張圖。 */
const reviewOf = (id: number) => ({
  id: id * 100,
  diagram_id: id,
  status: 'complete',
  overall_score: 50 + id,
  provider: 'aws',
  scores: { source_of_truth: 'offline_lens', overall_score: 50 + id, risk_counts: { HIGH_RISK: 1 } },
  findings: [
    { code: `F-${id}`, pillar: 'security', severity: 'high', title: `${M}-發現${id}`, message: '說明' },
  ],
  suggestions_text: `${M}-建議${id}`,
});

const optimizedStream = () =>
  `data: ${JSON.stringify({
    type: 'complete',
    status: 'passed',
    overall_score: 90,
    high_risk_count: 0,
    xml: NEW_XML,
    draft_review: { overall_score: 90, high_risk_count: 0, findings: [], provider: 'aws', passed: true },
  })}\n\n`;

async function json(route: Route, status: number, body: unknown) {
  try {
    await route.fulfill({ status, contentType: 'application/json', body: JSON.stringify(body) });
  } catch {
    // 頁面已離開：忽略。
  }
}

class World {
  optimizeBodies: Body[] = [];
  commits: Body[] = [];
  reviewReads: number[] = [];
  diagramReads: number[] = [];
  /** 下一次優化的回應；預設為成功。 */
  optimizeReply: (route: Route) => Promise<void> = (route) =>
    route.fulfill({ status: 200, contentType: 'text/event-stream', body: optimizedStream() });
  failing = new Set<string>();
  ws: WebSocketRoute | null = null;
  private gates = new Map<string, Promise<void>>();

  /** 扣住某個請求的回應，直到呼叫回傳的函式。鍵為 `diagram-2`、`reviews-2`、`optimize`。 */
  hold(key: string): () => void {
    let release: () => void = () => undefined;
    this.gates.set(key, new Promise<void>((resolve) => { release = resolve; }));
    return () => {
      this.gates.delete(key);
      release();
    };
  }

  async pass(key: string): Promise<void> {
    await this.gates.get(key);
  }

  /** 伺服器通知作業對象改為某張圖。 */
  announceTarget(id: number): void {
    this.ws?.send(
      F.encodeFrame(F.workTargetFrame('shared', '10', '100', String(id), `${M}-專案`, `${M}-系統`, `${M}-圖${id}`))
    );
  }
}

async function setup(page: Page): Promise<World> {
  const world = new World();
  await page.addInitScript(() => sessionStorage.setItem('token', 'e2e-target-token'));
  // 後註冊者優先：先放兜底，再放具體端點。
  await page.route('**/api/**', (route) =>
    json(route, 200, route.request().method() === 'GET' ? [] : {})
  );
  await page.route('**/api/auth/me', (route) =>
    json(route, 200, {
      id: SELF_ID,
      username: `${M}-alice`,
      role: 'Project_Architect',
      is_active: true,
      authorization_status: 'approved',
      permissions: PERMS,
      pending_request: null,
    })
  );
  await page.route('**/api/collab/diagrams', (route) => json(route, 200, DIAGRAMS));
  await page.route(/\/api\/collab\/diagrams\/\d+$/, async (route) => {
    const id = Number(new URL(route.request().url()).pathname.split('/').pop());
    world.diagramReads.push(id);
    const failed = world.failing.has(`diagram-${id}`);
    await world.pass(`diagram-${id}`);
    if (failed) return json(route, 500, { detail: 'stub' });
    const diagram = DIAGRAMS.find((d) => d.id === id);
    return json(route, 200, { ...diagram, xml_data: xmlOf(id), shared_user_ids: [], can_edit: true, can_review: false });
  });
  await page.route(/\/api\/architecture\/reviews\?/, async (route) => {
    const id = Number(new URL(route.request().url()).searchParams.get('diagram_id') ?? 0);
    if (!id) return json(route, 200, []);
    world.reviewReads.push(id);
    const failed = world.failing.has(`reviews-${id}`);
    await world.pass(`reviews-${id}`);
    return failed ? json(route, 500, { detail: 'stub' }) : json(route, 200, [reviewOf(id)]);
  });
  await page.route(/\/api\/architecture\/reviews\/\d+$/, (route) =>
    json(route, 200, reviewOf(Number(new URL(route.request().url()).pathname.split('/').pop()) / 100))
  );
  await page.route('**/api/architecture/reviews/detect-provider', (route) =>
    json(route, 200, { provider: 'aws' })
  );
  await page.route('**/api/architecture/reviews/commit-collab', (route) => {
    const body = JSON.parse(route.request().postData() ?? '{}') as Body;
    world.commits.push(body);
    return json(route, 200, reviewOf(Number(body.diagram_id)));
  });
  await page.route(`**${COLLAB}`, async (route) => {
    world.optimizeBodies.push(JSON.parse(route.request().postData() ?? '{}') as Body);
    await world.pass('optimize');
    await world.optimizeReply(route);
  });
  await page.route('https://viewer.diagrams.net/**', (route) =>
    route.fulfill({ status: 200, contentType: 'text/html', body: '<!doctype html><title>viewer</title>' })
  );
  await page.routeWebSocket('**/api/collab/ws/**', () => undefined);
  await page.routeWebSocket(/\/api\/brain\/ws(\?.*)?$/, (ws) => {
    world.ws = ws;
    ws.onMessage((raw) => {
      if ((JSON.parse(String(raw)) as { type: string }).type !== 'hello') return;
      for (const frame of F.snapshotFrames()) ws.send(frame);
    });
  });
  return world;
}

const optimize = (page: Page) => page.getByRole('button', { name: /^優化(中…)?$/ });
const picker = (page: Page) => page.locator('select', { has: page.locator('option[value="1"]') });
const optimizeReason = (page: Page) => page.getByTestId('assessment-optimize-reason');
const heading = (page: Page) => page.getByText('新舊架構圖比對');

/** 在不重新載入頁面的情況下前往新的網址。 */
async function goToUrl(page: Page, id: number) {
  await page.evaluate((target) => {
    window.history.pushState({ key: `nav-${target}-${Date.now()}` }, '', `/assessment?diagramId=${target}`);
    window.dispatchEvent(new PopStateEvent('popstate', { state: window.history.state }));
  }, id);
  await expect(page).toHaveURL(new RegExp(`diagramId=${id}$`));
}

async function openByBrain(page: Page, world: World, id: number) {
  world.announceTarget(id);
  await expect(page.getByTestId('brain-sync-notice')).toContainText(`${M}-圖${id}`);
  await page.getByTestId('brain-sync-open-diagram').click();
}

type Switch = (page: Page, world: World, id: number) => Promise<void>;
const SWITCHES: [string, Switch][] = [
  ['選單', async (page, _world, id) => void (await picker(page).selectOption(String(id)))],
  ['網址', (page, _world, id) => goToUrl(page, id)],
  ['大腦提示', openByBrain],
];

async function openReady(page: Page, id = 1) {
  await page.goto(`/assessment?diagramId=${id}`);
  await expect(page.getByText(`${M}-發現${id}`)).toBeVisible();
  await expect(optimize(page)).toBeEnabled();
}

async function expectNoAxeViolations(page: Page) {
  const results = await new AxeBuilder({ page })
    .withTags(['wcag2a', 'wcag2aa', 'wcag21a', 'wcag21aa'])
    .include('[data-testid="assessment-controls"]')
    .analyze();
  expect(results.violations.map((v) => `${v.id}: ${v.nodes.map((n) => n.target.join(' ')).join(', ')}`)).toEqual([]);
}

/** 控制項的停用原因要能由報讀軟體讀到。 */
async function expectDescribedBy(page: Page, control: ReturnType<typeof picker>, text: string) {
  await expect(control).toBeDisabled();
  await expect(control).toHaveAccessibleDescription(text);
  await expect(page.getByText(text, { exact: true }).first()).toBeVisible();
}

test.describe('架構評估的優化對象', () => {
  for (const [name, switchTo] of SWITCHES) {
    /**
     * @purpose 換圖後，新圖的內容與評核都讀完才能優化；畫面不留前一張圖的評核（BR4.4）
     * @api GET /api/collab/diagrams/{diagram_id} -> 200 | 回應由測試扣住
     * @api GET /api/architecture/reviews -> 200 | 回應由測試扣住
     * @ui /assessment | 選圖、優化
     * @given 圖 1 已讀完，可以優化
     * @step 換到圖 2，兩個回應都還沒到 | 優化停用，顯示「正在讀取這張圖」，看不到圖 1 的發現
     * @step 只讓評核先回來 | 優化仍停用
     * @step 再讓圖回來 | 優化可用，顯示圖 2 的發現
     * @step 按優化 | 送出圖 2 的編號與內容
     * @step 計算請求數 | 圖 2 的內容與評核各讀 1 次（NFR3.4）
     * @pass 兩項都讀完才能優化
     * @story US3.6 AC3.6.2
     */
    test(`以${name}換圖後，讀完新圖與評核才能優化`, async ({ page }) => {
      const world = await setup(page);
      await openReady(page);
      const releaseDiagram = world.hold('diagram-2');
      const releaseReviews = world.hold('reviews-2');
      await switchTo(page, world, 2);
      await expect(picker(page)).toHaveValue('2');
      await expectDescribedBy(page, optimize(page), LOADING);
      await expect(optimizeReason(page)).toHaveRole('status');
      await expect(page.getByText(`${M}-發現1`)).toHaveCount(0);
      releaseReviews();
      await expect(page.getByText(`${M}-發現2`)).toBeVisible();
      await expect(optimize(page)).toBeDisabled();
      releaseDiagram();
      await expect(optimize(page)).toBeEnabled();
      await optimize(page).click();
      await expect.poll(() => world.optimizeBodies.length).toBe(1);
      expect(world.optimizeBodies[0]).toMatchObject({ diagram_id: 2, current_xml: xmlOf(2) });
      expect(world.diagramReads.filter((id) => id === 2)).toHaveLength(1);
      expect(world.reviewReads.filter((id) => id === 2)).toHaveLength(1);
    });
  }

  /**
   * @purpose 連續換圖時，較晚到達的舊回應不被採用（BR4.4）
   * @api GET /api/collab/diagrams/{diagram_id} -> 200 | 圖 2 的回應最後才到
   * @ui /assessment | 選圖、優化
   * @given 圖 1 已讀完
   * @step 依序選圖 2、圖 3，圖 3 先讀完 | 顯示圖 3 的發現，優化可用
   * @step 圖 2 的回應到達 | 畫面不變
   * @step 按優化 | 送出圖 3 的編號、內容與發現
   * @pass 只採用最後選的圖
   * @story US3.6 AC3.6.2
   */
  test('連續換圖時只採用最後選的圖', async ({ page }) => {
    const world = await setup(page);
    await openReady(page);
    const releases = [world.hold('diagram-2'), world.hold('reviews-2')];
    await picker(page).selectOption('2');
    await picker(page).selectOption('3');
    await expect(page.getByText(`${M}-發現3`)).toBeVisible();
    await expect(optimize(page)).toBeEnabled();
    releases.forEach((release) => release());
    await page.evaluate(() => new Promise((resolve) => requestAnimationFrame(() => resolve(null))));
    await expect(page.getByText(`${M}-發現2`)).toHaveCount(0);
    await optimize(page).click();
    await expect.poll(() => world.optimizeBodies.length).toBe(1);
    expect(world.optimizeBodies[0]).toMatchObject({
      diagram_id: 3,
      current_xml: xmlOf(3),
      baseline_findings: [{ code: 'F-3' }],
    });
  });

  for (const [what, key, message] of [
    ['圖', 'diagram-2', '讀不到這張圖'],
    ['評核', 'reviews-2', '讀不到這張圖的評核'],
  ]) {
    /**
     * @purpose 讀取失敗時停用優化、說明原因，並可用鍵盤重試（NFR7.12、NFR9.1）
     * @api GET /api/collab/diagrams/{diagram_id} -> 500 | 讀取失敗
     * @api GET /api/architecture/reviews -> 500 | 讀取失敗
     * @ui /assessment | 優化旁的說明與重試
     * @given 圖 2 的內容或評核讀取失敗
     * @step 選圖 2 | 優化停用，警示說明讀不到什麼
     * @step 伺服器恢復後，以鍵盤按「重試」 | 說明消失，優化可用
     * @pass 不必重新整理就能恢復
     * @story US3.6 AC3.6.2
     */
    test(`讀不到${what}時說明原因並可用鍵盤重試`, async ({ page }) => {
      const world = await setup(page);
      await openReady(page);
      world.failing.add(key);
      await picker(page).selectOption('2');
      await expect(page.getByRole('alert').filter({ hasText: message })).toBeVisible();
      await expectDescribedBy(page, optimize(page), message);
      await expectNoAxeViolations(page);
      world.failing.clear();
      const retry = page.getByTestId('assessment-retry-button');
      await retry.focus();
      await page.keyboard.press('Enter');
      await expect(optimize(page)).toBeEnabled();
      await expect(retry).toHaveCount(0);
      await expect(page.getByText(`${M}-發現2`)).toBeVisible();
    });
  }

  /**
   * @purpose 正在看上傳的檔案時不能優化；清除後重新讀取這張圖的評核（BR4.5、NFR7.11）
   * @api GET /api/architecture/reviews -> 200 | 清除上傳後重新讀取
   * @ui /assessment | 上傳、清除、優化
   * @given 圖 1 已讀完
   * @step 上傳檔案 | 優化停用，說明要先存成架構圖
   * @step 清除上傳 | 重新讀取圖 1 的評核一次，讀完後優化可用
   * @pass 上傳的內容不會用來優化圖 1
   * @story US3.6 AC3.6.2
   */
  test('看上傳的檔案時不能優化，清除後重新讀取評核', async ({ page }) => {
    const world = await setup(page);
    await openReady(page);
    await page.locator('input[type="file"]').setInputFiles({
      name: `${M}.drawio`,
      mimeType: 'application/xml',
      buffer: Buffer.from('<mxGraphModel><root/></mxGraphModel>'),
    });
    await expectDescribedBy(page, optimize(page), '請先把上傳的檔案存成架構圖，再進行優化');
    const before = world.reviewReads.length;
    await page.getByTestId('assessment-clear-upload').click();
    await expect(optimize(page)).toBeEnabled();
    expect(world.reviewReads.slice(before)).toEqual([1]);
    await expect(page.getByText(`${M}-發現1`)).toBeVisible();
  });

  /**
   * @purpose 優化中不能換圖、上傳或刪除；期間的網址導覽作廢（BR4.1）
   * @api POST /api/architecture/generate-wa-collab -> 200 | 回應由測試扣住
   * @ui /assessment | 選圖、上傳、刪除、同步提示
   * @given 圖 1 的優化正在進行
   * @step 檢視選圖、上傳、刪除 | 停用，說明「優化中，完成後即可切換」
   * @step 大腦的作業對象改為圖 3 | 顯示提示，其中的「開啟」停用並說明原因
   * @step 網址改指向圖 2 | 仍是圖 1，不讀取圖 2
   * @step 優化完成 | 仍是圖 1 與它的新舊比對；選圖與提示的「開啟」恢復可用
   * @pass 優化從頭到尾都屬於圖 1
   * @story US3.6 AC3.6.2
   */
  test('優化中不能換到另一張圖', async ({ page }) => {
    const world = await setup(page);
    await openReady(page);
    const release = world.hold('optimize');
    await optimize(page).click();
    await expectDescribedBy(page, picker(page), OPTIMIZING);
    await expectDescribedBy(page, page.locator('input[type="file"]'), OPTIMIZING);
    await expectDescribedBy(page, page.getByRole('button', { name: '刪除架構圖' }), OPTIMIZING);
    await expect(page.getByRole('button', { name: '執行評核' })).toBeDisabled();
    await expectNoAxeViolations(page);
    world.announceTarget(3);
    const open = page.getByTestId('brain-sync-open-diagram');
    await expectDescribedBy(page, open, OPTIMIZING);
    await goToUrl(page, 2);
    await expect(picker(page)).toHaveValue('1');
    release();
    await expect(heading(page)).toBeVisible();
    await expect(picker(page)).toBeEnabled();
    await expect(picker(page)).toHaveValue('1');
    await expect(open).toBeEnabled();
    expect(world.reviewReads).not.toContain(2);
    await page.getByRole('button', { name: '儲存', exact: true }).click();
    await expect.poll(() => world.commits.length).toBe(1);
    expect(world.commits[0]).toMatchObject({ diagram_id: 1, xml_data: NEW_XML });
  });

  for (const [name, switchTo] of SWITCHES) {
    /**
     * @purpose 待確認的優化結果只屬於原本的圖；換圖就捨棄，換回來也不再出現（BR4.2、NFR7.10）
     * @ui /assessment | 新舊比對
     * @given 圖 1 的優化已完成，尚未儲存
     * @step 換到圖 2（大腦提示會先要求確認） | 新舊比對消失，顯示圖 2 的發現
     * @step 換回圖 1 | 沒有新舊比對，也沒有任何儲存
     * @pass 結果不會存到另一張圖
     * @story US3.6 AC3.6.2
     */
    test(`以${name}換圖會捨棄待確認的優化結果`, async ({ page }) => {
      const world = await setup(page);
      const confirms: string[] = [];
      page.on('dialog', (dialog) => {
        confirms.push(dialog.message());
        void dialog.accept();
      });
      await openReady(page);
      await optimize(page).click();
      await expect(heading(page)).toBeVisible();
      await switchTo(page, world, 2);
      await expect(page.getByText(`${M}-發現2`)).toBeVisible();
      await expect(heading(page)).toHaveCount(0);
      await picker(page).selectOption('1');
      await expect(optimize(page)).toBeEnabled();
      await expect(heading(page)).toHaveCount(0);
      expect(world.commits).toEqual([]);
      expect(confirms.length).toBe(name === '大腦提示' ? 1 : 0);
    });
  }

  for (const [what, reply, message] of [
    ['回報錯誤', (route: Route) => route.fulfill({
      status: 200,
      contentType: 'text/event-stream',
      body: `data: ${JSON.stringify({ type: 'error', content: '系統忙碌中，請稍後再試。' })}\n\n`,
    }), '系統忙碌中，請稍後再試。'],
    ['連線中斷', (route: Route) => route.abort('connectionreset'), null],
    ['沒有結果就結束', (route: Route) => route.fulfill({
      status: 200,
      contentType: 'text/event-stream',
      body: `data: ${JSON.stringify({ type: 'progress', content: '處理中' })}\n\n`,
    }), '優化失敗'],
    ['頁面版本較舊', (route: Route) => json(route, 422, {
      detail: '頁面已更新，請重新整理後再試',
      code: 'page_outdated',
    }), '頁面已更新，請重新整理後再試'],
  ] as [string, (route: Route) => Promise<void>, string | null][]) {
    /**
     * @purpose 優化沒有完成時，所有停用的操作都恢復，並顯示可讀的原因（NFR7.13、NFR8.1）
     * @api POST /api/architecture/generate-wa-collab -> 422 | 沒有指明圖的請求
     * @ui /assessment | 選圖、優化、錯誤訊息
     * @given 圖 1 可以優化
     * @step 優化失敗 | 顯示原因，不出現原始 JSON
     * @step 檢視操作 | 選圖與優化都可用，沒有新舊比對
     * @step 換到圖 2 | 正常讀取
     * @pass 失敗後可以繼續操作
     * @story US3.6 AC3.6.2
     */
    test(`優化${what}時恢復可操作`, async ({ page }) => {
      const world = await setup(page);
      world.optimizeReply = reply;
      await openReady(page);
      await optimize(page).click();
      const error = page.getByTestId('assessment-error');
      await expect(error).toBeVisible();
      if (message) await expect(error).toHaveText(message);
      await expect(picker(page)).toBeEnabled();
      await expect(optimize(page)).toBeEnabled();
      await expect(heading(page)).toHaveCount(0);
      await picker(page).selectOption('2');
      await expect(page.getByText(`${M}-發現2`)).toBeVisible();
    });
  }
});
