import { test, expect, type Locator, type Page, type Route } from '@playwright/test';
import AxeBuilder from '@axe-core/playwright';
import type { components } from '../../src/types/api';

/**
 * 工作區設計對話框的產圖只使用目前這份工作，結果與對話也只寫回這份工作
 * （US3.6；BR2.4、BR4.1～BR4.3、BR4.6、BR4.7）。使用者是沒有大腦權限的編輯者。
 *
 * 全部網路請求都被攔截，不打真實後端與 AI；形狀沿用 `diagram-drafts.spec.ts`。
 * 以 `hold()` 控制回應的先後，不用固定秒數等待。資料皆為虛構。
 *
 * **名稱穩定性（合併後不可改）**：TCMS 案例名稱為 `<describe> › <test>`。
 */

const M = 'e2e-work';
const SELF_ID = 5301;
const FULL = { view: true, edit: true, review: false };
const PERMS = { A1: FULL, A3: FULL };
const GENERATING = '產圖中，完成後即可切換';
const CHAT_LOADING = '正在讀取這張圖的對話…';
const CHAT_FAILED = '讀不到這張圖的對話。';
const SAVED_ID = 9;

type DiagramStub = components['schemas']['MyDiagramItem'];
type Body = Record<string, unknown>;

const xmlOf = (id: number) => `<mxGraphModel><root><mxCell id="diagram-${id}"/></root></mxGraphModel>`;
const NEW_XML = '<mxGraphModel><root><mxCell id="generated"/></root></mxGraphModel>';
const chatOf = (id: number) => [
  { role: 'user', content: `${M}-圖${id}的對話` },
  { role: 'assistant', content: `${M}-圖${id}的回覆`, speaker: 'design' },
];
const stub = (id: number): DiagramStub => ({
  id,
  title: `${M}-圖${id}`,
  is_owner: true,
  system_id: 100,
  updated_at: '2026-12-01T00:00:00Z',
  diagram_status: 'ready',
});

const FAKE_DRAWIO = `<!doctype html><html><body><script>
parent.postMessage(JSON.stringify({ event: 'init' }), '*');
</script></body></html>`;

const generatedStream = [
  { type: 'message', speaker: 'design', content: `${M}-設計說明` },
  { type: 'complete', status: 'passed', overall_score: 90, xml: NEW_XML },
]
  .map((event) => `data: ${JSON.stringify(event)}\n\n`)
  .join('');

async function json(route: Route, status: number, body: unknown) {
  try {
    await route.fulfill({ status, contentType: 'application/json', body: JSON.stringify(body) });
  } catch {
    // 頁面已離開：忽略。
  }
}

class World {
  diagrams = [1, 2, 3].map(stub);
  generateBodies: Body[] = [];
  puts: { id: number; body: Body }[] = [];
  posts: Body[] = [];
  chatPuts: { id: number; body: Body }[] = [];
  /** 讀取圖與對話的請求，依序記為 `diagram-2`、`chat-2`。 */
  reads: string[] = [];
  failing = new Set<string>();
  generateReply: (route: Route) => Promise<void> = (route) =>
    route.fulfill({ status: 200, contentType: 'text/event-stream', body: generatedStream });
  private gates = new Map<string, Promise<void>>();

  /** 扣住某個請求的回應，直到呼叫回傳的函式。鍵為 `bootstrap`、`diagram-2`、`chat-2`、`generate`、`delete`。 */
  hold(key: string): () => void {
    let release: () => void = () => undefined;
    this.gates.set(key, new Promise<void>((resolve) => { release = resolve; }));
    return () => {
      this.gates.delete(key);
      release();
    };
  }

  /** 等放行；回傳這個請求送達時是否設定為失敗。 */
  async pass(key: string): Promise<boolean> {
    if (/^(diagram|chat)-/.test(key)) this.reads.push(key);
    const failed = this.failing.has(key);
    await this.gates.get(key);
    return failed;
  }
}

const idIn = (route: Route) =>
  Number(new URL(route.request().url()).pathname.match(/diagrams\/(\d+)/)?.[1]);
const bodyOf = (route: Route) => JSON.parse(route.request().postData() ?? '{}') as Body;

/** `opened` 為上次開啟的圖；`null` 代表空白畫布。 */
async function setup(page: Page, opened: number | null): Promise<World> {
  const world = new World();
  await page.addInitScript(() => sessionStorage.setItem('token', 'e2e-work-token'));
  // 命名新圖與各種確認一律同意。
  page.on('dialog', (dialog) => void dialog.accept(dialog.type() === 'prompt' ? `${M}-新圖` : undefined));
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
  await page.route('**/api/collab/diagrams', (route) => {
    if (route.request().method() !== 'POST') return json(route, 200, world.diagrams);
    world.posts.push(bodyOf(route));
    world.diagrams = [...world.diagrams, stub(SAVED_ID)];
    return json(route, 200, { id: SAVED_ID, system_id: null });
  });
  await page.route(/\/api\/collab\/diagrams\/\d+$/, async (route) => {
    const id = idIn(route);
    const method = route.request().method();
    if (method === 'PUT') {
      world.puts.push({ id, body: bodyOf(route) });
      if (world.failing.has('diagram-put')) return json(route, 500, { detail: 'stub' });
      return json(route, 200, { status: 'success', diagram_status: 'ready' });
    }
    if (method === 'DELETE') {
      await world.pass('delete');
      world.diagrams = world.diagrams.filter((d) => d.id !== id);
      return json(route, 200, { status: 'success' });
    }
    if (await world.pass(`diagram-${id}`)) return json(route, 500, { detail: 'stub' });
    return json(route, 200, { ...stub(id), xml_data: xmlOf(id), shared_user_ids: [], can_edit: true, can_review: false });
  });
  await page.route(/\/api\/collab\/diagrams\/\d+\/chat$/, async (route) => {
    const id = idIn(route);
    const method = route.request().method();
    if (method === 'PUT') {
      world.chatPuts.push({ id, body: bodyOf(route) });
      return json(route, 200, {});
    }
    if (method === 'DELETE') {
      return world.failing.has('chat-delete')
        ? json(route, 500, { detail: 'stub' })
        : json(route, 200, { messages: [] });
    }
    if (await world.pass(`chat-${id}`)) return json(route, 500, { detail: 'stub' });
    return json(route, 200, { messages: chatOf(id) });
  });
  await page.route('**/api/collab/workspace/bootstrap', async (route) => {
    if (await world.pass('bootstrap')) return json(route, 500, { detail: 'stub' });
    return json(route, 200, {
      diagram: opened === null ? null : { ...stub(opened), xml_data: xmlOf(opened), shared_user_ids: [] },
      messages: opened === null ? [] : chatOf(opened),
      can_edit: true,
      can_review: false,
    });
  });
  await page.route('**/api/architecture/generate-wa-collab', async (route) => {
    world.generateBodies.push(bodyOf(route));
    await world.pass('generate');
    await world.generateReply(route);
  });
  await page.route('https://embed.diagrams.net/**', (route) =>
    route.fulfill({ status: 200, contentType: 'text/html', body: FAKE_DRAWIO })
  );
  await page.routeWebSocket('**/api/collab/ws/**', () => undefined);
  return world;
}

const picker = (page: Page) => page.locator('select', { has: page.locator('option[value="1"], option[value="3"]') });
const input = (page: Page) => page.locator('form textarea');
const button = (page: Page, name: string) => page.getByRole('button', { name, exact: true });
const save = (page: Page) => page.getByTestId('workspace-save-diagram-button');
const switchers = (page: Page): Locator[] => [
  picker(page),
  button(page, '建立新架構圖'),
  button(page, '刪除架構圖'),
  button(page, '上傳架構圖'),
];
const clearers = (page: Page): Locator[] => [button(page, '清空對話'), button(page, '全部重置')];

/** 沒有大腦權限：左側是設計對話框；讀完才算就緒。 */
async function open(page: Page) {
  await page.goto('/workspace');
  await expect(page.getByText('AI 架構助理', { exact: true })).toBeVisible();
  await expect(input(page)).toBeEnabled();
  await expect(picker(page).locator('option[value="3"]')).toBeAttached();
}

/** 送出一句要求，等到第 n 個產圖請求送達。 */
async function send(page: Page, world: World, text: string) {
  const before = world.generateBodies.length;
  await input(page).fill(text);
  await input(page).press('Control+Enter');
  await expect.poll(() => world.generateBodies.length).toBe(before + 1);
  return world.generateBodies[before];
}

const generated = (page: Page) => expect(input(page)).toBeEnabled();

/** 停用的原因要看得到，也要能由報讀軟體讀到。 */
async function expectBlocked(page: Page, controls: Locator[], text: string) {
  await expect(page.getByText(text, { exact: true }).first()).toBeVisible();
  for (const control of controls) {
    await expect(control).toBeDisabled();
    await expect(control).toHaveAccessibleDescription(text);
  }
}

async function expectNoAxeViolations(page: Page) {
  const results = await new AxeBuilder({ page })
    .withTags(['wcag2a', 'wcag2aa', 'wcag21a', 'wcag21aa'])
    .include('[data-testid="workspace-diagram-switcher"]')
    .include('[data-testid="workspace-chat-composer"]')
    .analyze();
  expect(results.violations.map((v) => `${v.id}: ${v.nodes.map((n) => n.target.join(' ')).join(', ')}`)).toEqual([]);
}

/** 在不重新載入頁面的情況下離開工作區。 */
async function leave(page: Page) {
  await page.evaluate(() => {
    window.history.pushState({ key: 'leave' }, '', '/assessment');
    window.dispatchEvent(new PopStateEvent('popstate', { state: window.history.state }));
  });
  await expect(page.getByRole('heading', { name: '評估儀表板' })).toBeVisible();
}

test.describe('工作區設計對話的對象', () => {
  /**
   * @purpose 未存檔的工作以工作編號產圖，存檔後改用圖的編號（BR4.7）
   * @api POST /api/architecture/generate-wa-collab -> 200 | 送出 work_id 或 diagram_id
   * @api POST /api/collab/diagrams -> 200 | 存成新圖
   * @ui /workspace | 設計對話框、儲存架構圖
   * @given 沒有大腦權限的編輯者，畫布是空白的
   * @step 送出兩句要求 | 兩次都送出同一個工作編號（8～64 個英數字或連字號），沒有圖的編號
   * @step 儲存架構圖後再送出一句 | 送出新圖的編號，沒有工作編號
   * @pass 每次產圖都指明是哪一份工作
   * @story US3.6 AC3.6.3
   */
  test('未存檔時以工作編號產圖，存檔後改用圖的編號', async ({ page }) => {
    const world = await setup(page, null);
    await open(page);
    const first = await send(page, world, `${M}-第一句`);
    expect(first.work_id).toMatch(/^[A-Za-z0-9-]{8,64}$/);
    expect(first).not.toHaveProperty('diagram_id');
    await generated(page);
    const second = await send(page, world, `${M}-第二句`);
    expect(second.work_id).toBe(first.work_id);
    await generated(page);
    await save(page).click();
    await expect.poll(() => world.posts.length).toBe(1);
    await expect(picker(page)).toHaveValue(String(SAVED_ID));
    const third = await send(page, world, `${M}-第三句`);
    expect(third.diagram_id).toBe(SAVED_ID);
    expect(third).not.toHaveProperty('work_id');
  });

  /**
   * @purpose 新增或刪除目前的圖之後，是另一份工作（BR4.7）
   * @api POST /api/architecture/generate-wa-collab -> 200 | 送出 work_id
   * @api DELETE /api/collab/diagrams/{diagram_id} -> 200 | 刪除圖 1
   * @ui /workspace | 新增、刪除
   * @given 畫布是空白的，已產過一次圖
   * @step 按新增後送出 | `work_id` 與第一次不同，內容不含先前的對話
   * @step 開啟圖 1 並刪除，再送出 | 沒有 `diagram_id`，`work_id` 與前兩次都不同
   * @pass 三份工作的編號互不相同
   * @story US3.6 AC3.6.3
   */
  test('新增或刪除目前的圖之後使用新的工作編號', async ({ page }) => {
    const world = await setup(page, null);
    await open(page);
    const first = await send(page, world, `${M}-第一份`);
    await generated(page);
    await button(page, '建立新架構圖').click();
    const second = await send(page, world, `${M}-第二份`);
    expect(JSON.stringify(second.messages)).not.toContain(`${M}-第一份`);
    await generated(page);
    await picker(page).selectOption('1');
    await expect(page.getByText(`${M}-圖1的對話`)).toBeVisible();
    await button(page, '刪除架構圖').click();
    await expect(page.getByText('架構圖已刪除')).toBeVisible();
    const third = await send(page, world, `${M}-第三份`);
    expect(third).not.toHaveProperty('diagram_id');
    const ids = [first.work_id, second.work_id, third.work_id];
    expect(ids.every((id) => typeof id === 'string')).toBe(true);
    expect(new Set(ids).size).toBe(3);
  });

  /**
   * @purpose 產圖中不能換圖、清空或重置，但可以儲存；結果與對話只寫回開始時的圖（BR4.1、BR4.2）
   * @api POST /api/architecture/generate-wa-collab -> 200 | 回應由測試扣住
   * @api PUT /api/collab/diagrams/{diagram_id} -> 200 | 儲存與存回結果
   * @ui /workspace | 換圖區、設計對話框、儲存架構圖
   * @given 開啟圖 1，產圖正在進行
   * @step 檢視選圖、新增、刪除、上傳、清空對話、全部重置 | 停用，說明「產圖中，完成後即可切換」
   * @step 按儲存架構圖 | 存回圖 1
   * @step 產圖完成 | 結果與對話存回圖 1，停用的操作都恢復
   * @pass 沒有任何寫入落在圖 1 以外
   * @story US3.6 AC3.6.2
   */
  test('產圖中不能換到另一張圖，結果只存回原本的圖', async ({ page }) => {
    const world = await setup(page, 1);
    await open(page);
    const release = world.hold('generate');
    const body = await send(page, world, `${M}-改圖`);
    expect(body).toMatchObject({ diagram_id: 1, current_xml: xmlOf(1) });
    await expectBlocked(page, [...switchers(page), ...clearers(page)], GENERATING);
    await expectNoAxeViolations(page);
    await save(page).click();
    await expect.poll(() => world.puts.length).toBe(1);
    release();
    await expect.poll(() => world.puts.at(-1)?.body.xml_data).toBe(NEW_XML);
    await expect.poll(() => JSON.stringify(world.chatPuts.at(-1)?.body)).toContain(`${M}-設計說明`);
    for (const control of [...switchers(page), ...clearers(page)]) await expect(control).toBeEnabled();
    expect([...world.puts, ...world.chatPuts].every((write) => write.id === 1)).toBe(true);
  });

  /**
   * @purpose 未存檔的工作在產圖中存檔時，結果存進新存的那張圖（BR4.2）
   * @api POST /api/collab/diagrams -> 200 | 產圖中存成新圖
   * @api PUT /api/collab/diagrams/{diagram_id} -> 200 | 存回結果
   * @ui /workspace | 儲存架構圖
   * @given 未存檔的畫布已有圖，第二次產圖正在進行
   * @step 儲存架構圖 | 建立新圖，選圖改為新圖的編號
   * @step 產圖完成 | 以新圖的編號存圖 1 次，內容是產圖結果；對話也存進同一個編號
   * @pass 結果沒有遺失
   * @story US3.6 AC3.6.2
   */
  test('產圖中存成新圖時，結果存進新圖', async ({ page }) => {
    const world = await setup(page, null);
    await open(page);
    await send(page, world, `${M}-第一句`);
    await generated(page);
    const release = world.hold('generate');
    await send(page, world, `${M}-第二句`);
    await save(page).click();
    await expect(picker(page)).toHaveValue(String(SAVED_ID));
    release();
    await expect.poll(() => world.puts.map((p) => [p.id, p.body.xml_data])).toEqual([[SAVED_ID, NEW_XML]]);
    await expect.poll(() => world.chatPuts.at(-1)?.id).toBe(SAVED_ID);
    await generated(page);
  });

  /**
   * @purpose 換圖後，等該圖的對話讀完才能送出；連續換圖只採用最後一張（BR4.3、NFR7.9）
   * @api GET /api/collab/diagrams/{diagram_id}/chat -> 200 | 圖 2 的回應最後才到
   * @api PUT /api/collab/diagrams/{diagram_id} -> 200 | 對話讀取中儲存
   * @ui /workspace | 選圖、設計對話框
   * @given 開啟圖 1
   * @step 選圖 2，圖與對話都還沒到 | 看不到圖 1 的對話，不能送出，顯示「正在讀取這張圖的對話…」
   * @step 圖 2 先到，按儲存架構圖 | 只存圖 2，不寫任何對話
   * @step 改選圖 3 並讀完，之後圖 2 的對話才到 | 只顯示圖 3 的對話
   * @step 送出一句 | 送出圖 3 的編號與對話，不含圖 1、圖 2 的對話
   * @step 計算請求數 | 圖 2、圖 3 的內容與對話各讀 1 次（NFR3.4）
   * @pass 每張圖的對話只跟著自己的圖
   * @story US3.6 AC3.6.2
   */
  test('對話讀完才能送出，連續換圖只採用最後一張', async ({ page }) => {
    const world = await setup(page, 1);
    await open(page);
    await expect(page.getByText(`${M}-圖1的對話`)).toBeVisible();
    const releaseDiagram = world.hold('diagram-2');
    const releaseChat = world.hold('chat-2');
    await picker(page).selectOption('2');
    await expectBlocked(page, [input(page), ...clearers(page)], CHAT_LOADING);
    await expect(page.getByRole('status').filter({ hasText: CHAT_LOADING })).toBeVisible();
    await expect(page.getByText(`${M}-圖1的對話`)).toHaveCount(0);
    releaseDiagram();
    await expect(picker(page)).toHaveValue('2');
    await save(page).click();
    await expect.poll(() => world.puts.map((p) => [p.id, p.body.xml_data])).toEqual([[2, xmlOf(2)]]);
    await expect(page.getByText('架構圖更新成功')).toBeVisible();
    await picker(page).selectOption('3');
    await expect(page.getByText(`${M}-圖3的對話`)).toBeVisible();
    releaseChat();
    await page.evaluate(() => new Promise((resolve) => requestAnimationFrame(() => resolve(null))));
    await expect(page.getByText(`${M}-圖2的對話`)).toHaveCount(0);
    expect(world.chatPuts).toEqual([]);
    expect([...world.reads].sort()).toEqual(['chat-2', 'chat-3', 'diagram-2', 'diagram-3']);
    const body = await send(page, world, `${M}-改圖`);
    expect(body.diagram_id).toBe(3);
    const sent = JSON.stringify(body.messages);
    expect(sent).toContain(`${M}-圖3的對話`);
    expect(sent).not.toMatch(new RegExp(`${M}-圖[12]的對話`));
  });

  /**
   * @purpose 對話讀取失敗時不能送出，可用鍵盤重試；期間儲存只存圖（BR4.3、NFR7.9、NFR9.1）
   * @api GET /api/collab/diagrams/{diagram_id}/chat -> 500 | 讀取失敗
   * @api PUT /api/collab/diagrams/{diagram_id} -> 200 | 儲存架構圖
   * @ui /workspace | 設計對話框、重試
   * @given 圖 2 的對話讀取失敗
   * @step 選圖 2 | 不能送出，警示「讀不到這張圖的對話。」；仍可選圖與儲存
   * @step 按儲存架構圖 | 只存圖，不寫對話
   * @step 伺服器恢復後，以鍵盤按「重試」 | 顯示圖 2 的對話，可以送出
   * @pass 原本的對話紀錄沒有被蓋掉
   * @story US3.6 AC3.6.2
   */
  test('讀不到對話時可用鍵盤重試，儲存只存圖', async ({ page }) => {
    const world = await setup(page, 1);
    await open(page);
    world.failing.add('chat-2');
    await picker(page).selectOption('2');
    await expect(page.getByRole('alert').filter({ hasText: CHAT_FAILED })).toBeVisible();
    await expectBlocked(page, [input(page), ...clearers(page)], CHAT_FAILED);
    await expect(picker(page)).toBeEnabled();
    await expectNoAxeViolations(page);
    await save(page).click();
    await expect(page.getByText('架構圖更新成功')).toBeVisible();
    expect(world.puts.map((p) => p.id)).toEqual([2]);
    expect(world.chatPuts).toEqual([]);
    world.failing.clear();
    const retry = button(page, '重試');
    await retry.focus();
    await page.keyboard.press('Enter');
    await expect(page.getByText(`${M}-圖2的對話`)).toBeVisible();
    await expect(input(page)).toBeEnabled();
    await expect(retry).toHaveCount(0);
  });

  /**
   * @purpose 開不了另一張圖時，留在原本的圖與它的對話（BR4.3）
   * @api GET /api/collab/diagrams/{diagram_id} -> 500 | 圖 2 讀取失敗
   * @ui /workspace | 選圖
   * @given 開啟圖 1
   * @step 選圖 2，讀取失敗 | 仍是圖 1 與圖 1 的對話，並提示讀不到
   * @step 送出一句 | 送出圖 1 的編號與對話
   * @pass 失敗的換圖不影響目前的工作
   * @story US3.6 AC3.6.2
   */
  test('開不了另一張圖時留在原本的圖', async ({ page }) => {
    const world = await setup(page, 1);
    await open(page);
    world.failing.add('diagram-2');
    await picker(page).selectOption('2');
    await expect(page.getByText('讀不到這張圖', { exact: true })).toBeVisible();
    await expect(picker(page)).toHaveValue('1');
    await expect(page.getByText(`${M}-圖1的對話`)).toBeVisible();
    const body = await send(page, world, `${M}-改圖`);
    expect(body.diagram_id).toBe(1);
    expect(JSON.stringify(body.messages)).toContain(`${M}-圖1的對話`);
  });

  /**
   * @purpose 進入工作區時，讀完上次的圖與對話才能送出；讀不到時以空白畫布開始（BR4.3、BR4.7）
   * @api GET /api/collab/workspace/bootstrap -> 500 | 讀取失敗
   * @api POST /api/architecture/generate-wa-collab -> 200 | 送出 work_id
   * @ui /workspace | 設計對話框
   * @given 上次開啟的是圖 1，讀取的回應由測試扣住
   * @step 進入工作區 | 不能送出，顯示「正在讀取這張圖的對話…」
   * @step 讀取失敗 | 可以送出，以新的工作編號產圖
   * @pass 讀取失敗不會卡住使用者
   * @story US3.6 AC3.6.3
   */
  test('進入工作區時讀完才能送出，讀不到時以空白畫布開始', async ({ page }) => {
    const world = await setup(page, 1);
    world.failing.add('bootstrap');
    const release = world.hold('bootstrap');
    await page.goto('/workspace');
    await expectBlocked(page, [input(page)], CHAT_LOADING);
    release();
    await expect(input(page)).toBeEnabled();
    const body = await send(page, world, `${M}-新圖`);
    expect(body.work_id).toMatch(/^[A-Za-z0-9-]{8,64}$/);
    expect(body).not.toHaveProperty('diagram_id');
  });

  for (const [name, done, failed] of [
    ['清空對話', '對話已清空', '清空對話失敗'],
    ['全部重置', '已全部重置', '全部重置失敗'],
  ]) {
    /**
     * @purpose 清空成功後，舊對話不再送給 AI（BR2.4）
     * @api DELETE /api/collab/diagrams/{diagram_id}/chat -> 200 | 清空
     * @api POST /api/architecture/generate-wa-collab -> 200 | 送出的內容
     * @ui /workspace | 清空對話、全部重置
     * @given 圖 1 有對話
     * @step 按清空並確認 | 舊對話消失
     * @step 送出一句 | 內容不含清空前的對話
     * @pass 下一次產圖只依新的要求
     * @story US3.6 AC3.6.2
     */
    test(`${name}後送出的內容不含舊對話`, async ({ page }) => {
      const world = await setup(page, 1);
      await open(page);
      await button(page, name).click();
      await expect(page.getByText(done)).toBeVisible();
      await expect(page.getByText(`${M}-圖1的對話`)).toHaveCount(0);
      const body = await send(page, world, `${M}-重新開始`);
      expect(JSON.stringify(body.messages)).not.toContain(`${M}-圖1的`);
      expect(body.diagram_id).toBe(1);
    });

    /**
     * @purpose 伺服器沒有清空對話時，畫面保留對話並提示失敗（BR2.4）
     * @api DELETE /api/collab/diagrams/{diagram_id}/chat -> 500 | 清空失敗
     * @ui /workspace | 清空對話、全部重置
     * @given 圖 1 有對話
     * @step 按清空並確認 | 提示失敗，圖 1 的對話仍在畫面上
     * @pass 畫面與伺服器的紀錄一致
     * @story US3.6 AC3.6.2
     */
    test(`${name}失敗時保留畫面上的對話`, async ({ page }) => {
      const world = await setup(page, 1);
      world.failing.add('chat-delete');
      await open(page);
      await button(page, name).click();
      await expect(page.getByText(failed)).toBeVisible();
      await expect(page.getByText(`${M}-圖1的對話`)).toBeVisible();
      await expect(input(page)).toBeEnabled();
    });
  }

  for (const [when, deleteFirst] of [
    ['之後', false],
    ['之前', true],
  ] as [string, boolean][]) {
    /**
     * @purpose 刪除途中改開的圖讀取失敗時，不停在已刪除的圖上（BR4.7）
     * @api DELETE /api/collab/diagrams/{diagram_id} -> 200 | 刪除圖 1
     * @api POST /api/architecture/generate-wa-collab -> 200 | 送出 work_id
     * @ui /workspace | 刪除、選圖
     * @given 開啟圖 1，刪除的回應還沒到；圖 2 讀不到
     * @step 改選圖 2，讀取失敗與刪除完成各以不同先後發生 | 換成空白畫布，可以送出
     * @step 送出一句 | 沒有 `diagram_id`，以工作編號產圖
     * @pass 之後的產圖與存檔都不會指向已刪除的圖
     * @story US3.6 AC3.6.2
     */
    test(`刪除在換圖失敗${when}完成時換成空白畫布`, async ({ page }) => {
      const world = await setup(page, 1);
      await open(page);
      const releaseDelete = world.hold('delete');
      const releaseOpen = world.hold('diagram-2');
      world.failing.add('diagram-2');
      await button(page, '刪除架構圖').click();
      await picker(page).selectOption('2');
      await expect.poll(() => world.reads).toContain('diagram-2');
      const finishDelete = async () => {
        releaseDelete();
        await expect(page.getByText('架構圖已刪除')).toBeVisible();
      };
      const failOpen = async () => {
        releaseOpen();
        await expect(page.getByText('讀不到這張圖', { exact: true })).toBeVisible();
      };
      if (deleteFirst) {
        await finishDelete();
        await failOpen();
      } else {
        await failOpen();
        await finishDelete();
      }
      await expect(input(page)).toBeEnabled();
      await expect(picker(page)).toHaveValue('');
      const body = await send(page, world, `${M}-新的工作`);
      expect(body).not.toHaveProperty('diagram_id');
      expect(body.work_id).toMatch(/^[A-Za-z0-9-]{8,64}$/);
    });
  }

  /**
   * @purpose 剛換到的圖還在讀取對話時就刪除它，不停在已刪除的圖上（BR4.7）
   * @api DELETE /api/collab/diagrams/{diagram_id} -> 200 | 刪除圖 2
   * @api POST /api/architecture/generate-wa-collab -> 200 | 送出 work_id
   * @ui /workspace | 選圖、刪除
   * @given 由圖 1 換到圖 2，圖面已換好，對話的回應還沒到
   * @step 刪除圖 2 | 換成空白畫布，可以送出
   * @step 圖 2 的對話這時才到，再送出一句 | 畫面沒有圖 2 的對話，以工作編號產圖
   * @pass 之後的產圖與存檔都不會指向已刪除的圖
   * @story US3.6 AC3.6.2
   */
  test('對話讀取中刪除剛換到的圖時換成空白畫布', async ({ page }) => {
    const world = await setup(page, 1);
    await open(page);
    const release = world.hold('chat-2');
    await picker(page).selectOption('2');
    await expect.poll(() => world.reads).toContain('chat-2');
    await button(page, '刪除架構圖').click();
    await expect(page.getByText('架構圖已刪除')).toBeVisible();
    await expect(input(page)).toBeEnabled();
    await expect(picker(page)).toHaveValue('');
    release();
    const body = await send(page, world, `${M}-新的工作`);
    await expect(page.getByText(`${M}-圖2的對話`)).toHaveCount(0);
    expect(body).not.toHaveProperty('diagram_id');
    expect(body.work_id).toMatch(/^[A-Za-z0-9-]{8,64}$/);
  });

  /**
   * @purpose 全部重置只完成一半時，說明哪一部分已清空（BR2.4）
   * @api DELETE /api/collab/diagrams/{diagram_id}/chat -> 200 | 對話已清空
   * @api PUT /api/collab/diagrams/{diagram_id} -> 500 | 圖面沒有清空
   * @ui /workspace | 全部重置
   * @given 圖 1 有對話；存圖會失敗
   * @step 按全部重置並確認 | 提示失敗，並說明對話已清空、圖面未清空
   * @step 檢視對話 | 圖 1 的對話已不在畫面上
   * @pass 畫面與提示都和伺服器的狀態一致
   * @story US3.6 AC3.6.2
   */
  test('全部重置只清空對話時說明圖面未清空', async ({ page }) => {
    const world = await setup(page, 1);
    world.failing.add('diagram-put');
    await open(page);
    await button(page, '全部重置').click();
    await expect(page.getByText('全部重置失敗')).toBeVisible();
    await expect(page.getByText('對話已清空，圖面未清空。')).toBeVisible();
    await expect(page.getByText(`${M}-圖1的對話`)).toHaveCount(0);
    await expect(input(page)).toBeEnabled();
  });

  /**
   * @purpose 產圖中離開工作區後，只把圖存回，不寫對話（BR4.6）
   * @api PUT /api/collab/diagrams/{diagram_id} -> 200 | 存回結果
   * @ui /workspace | 離開頁面
   * @given 開啟圖 1，產圖正在進行
   * @step 離開工作區，產圖才完成 | 結果存回圖 1，沒有寫入對話
   * @pass 之後新增的對話不會被蓋掉
   * @story US3.6 AC3.6.2
   */
  test('產圖中離開工作區後只存回圖', async ({ page }) => {
    const world = await setup(page, 1);
    await open(page);
    const release = world.hold('generate');
    await send(page, world, `${M}-改圖`);
    await leave(page);
    release();
    await expect.poll(() => world.puts.map((p) => [p.id, p.body.xml_data])).toEqual([[1, NEW_XML]]);
    // 再走一次網路往返，讓存圖之後的程式都執行過。
    await page.evaluate(() => fetch('/api/collab/diagrams').then((res) => res.text()));
    expect(world.chatPuts).toEqual([]);
  });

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
    }), '生成失敗'],
    ['頁面版本較舊', (route: Route) => json(route, 422, {
      detail: '頁面已更新，請重新整理後再試',
      code: 'page_outdated',
    }), '頁面已更新，請重新整理後再試'],
  ] as [string, (route: Route) => Promise<void>, string | null][]) {
    /**
     * @purpose 產圖沒有完成時，所有停用的操作都恢復，並顯示可讀的原因（NFR7.13、NFR8.1）
     * @api POST /api/architecture/generate-wa-collab -> 422 | 沒有指明圖的請求
     * @ui /workspace | 換圖區、設計對話框、錯誤提示
     * @given 開啟圖 1，產圖正在進行
     * @step 產圖失敗 | 換圖、清空與送出都恢復，顯示原因
     * @step 換到圖 2 | 正常讀取，沒有寫入任何圖
     * @pass 失敗後可以繼續操作
     * @story US3.6 AC3.6.2
     */
    test(`產圖${what}時恢復可操作`, async ({ page }) => {
      const world = await setup(page, 1);
      world.generateReply = reply;
      await open(page);
      const release = world.hold('generate');
      await send(page, world, `${M}-改圖`);
      await expect(picker(page)).toBeDisabled();
      release();
      await expect(input(page)).toBeEnabled();
      for (const control of [...switchers(page), ...clearers(page)]) await expect(control).toBeEnabled();
      if (message) await expect(page.getByText(message, { exact: true })).toBeVisible();
      await picker(page).selectOption('2');
      await expect(page.getByText(`${M}-圖2的對話`)).toBeVisible();
      expect(world.puts).toEqual([]);
    });
  }
});
