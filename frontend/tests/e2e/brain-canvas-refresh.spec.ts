import { test, expect, type Page, type Route, type WebSocketRoute } from '@playwright/test';
import * as F from '../../src/brain/testing/wsFrames';
import type { components } from '../../src/types/api';

/**
 * 大腦改完目前開啟的架構圖後，工作區畫布跟著更新；使用者也改過時先問，不覆蓋任何一份。
 *
 * 全部網路請求都被攔截，不打真實後端與 AI；大腦訊框由 `wsFrames.ts` 的建構器產生。資料皆為虛構。
 *
 * **名稱穩定性（合併後不可改）**：TCMS 案例名稱為 `<describe> › <test>`。
 */

const M = 'e2e-canvas-refresh';
const FULL = { view: true, edit: true, review: false };
const SAVED = `已存回架構圖${M}-圖1`;
const CONFLICT = '大腦已更新這張圖，但你也改過。請選擇要留下哪一份，選好之前不會自動儲存。';
const FAILED = '大腦已更新這張圖，但讀不到新版。';

type DiagramStub = components['schemas']['MyDiagramItem'];

const xmlOf = (name: string) => `<mxGraphModel><root><mxCell id="${name}"/></root></mxGraphModel>`;
const stub = (id: number): DiagramStub => ({
  id,
  title: `${M}-圖${id}`,
  is_owner: true,
  system_id: 100,
  updated_at: '2026-12-01T00:00:00Z',
  diagram_status: 'ready',
});

/** draw.io 替身：記下收到的圖，並讓測試送出「使用者改了圖」。 */
const FAKE_DRAWIO = `<!doctype html><html><body><script>
window.__loads = [];
window.addEventListener('message', function (e) {
  try { var d = JSON.parse(e.data); if (d.action === 'load') window.__loads.push(d.xml); } catch (err) {}
});
window.__edit = function (xml) { parent.postMessage(JSON.stringify({ event: 'autosave', xml: xml }), '*'); };
parent.postMessage(JSON.stringify({ event: 'init' }), '*');
</script></body></html>`;

async function json(route: Route, status: number, body: unknown) {
  try {
    await route.fulfill({ status, contentType: 'application/json', body: JSON.stringify(body) });
  } catch {
    // 頁面已離開：忽略。
  }
}

type Item = Parameters<typeof F.workItemsFrame>[number];
const design = (status: '處理中' | '完成', sideEffect = 'none', diagramId = 1): Item =>
  F.workItem('w-1', `架構設計：架構圖 #${diagramId}`, status, 'architecture-design', null, null, sideEffect);

class World {
  /** 伺服器上每張圖的內容。 */
  xml: Record<number, string> = { 1: xmlOf('one'), 2: xmlOf('two') };
  puts: { id: number; xml: string }[] = [];
  reads: number[] = [];
  readFails = false;
  ws: WebSocketRoute | null = null;
  constructor(readonly page: Page) {}

  push(...items: Item[]) {
    this.ws?.send(F.encodeFrame(F.workItemsFrame(...items)));
  }

  /** 大腦開始改圖 1，等畫面收到。 */
  async start() {
    this.push(design('處理中'));
    await expect(this.page.getByText('處理中').first()).toBeVisible();
  }

  /** 大腦把圖存回伺服器，再通知頁面。 */
  finish(diagramId = 1) {
    this.xml[diagramId] = xmlOf('brain');
    this.push(design('完成', SAVED, diagramId));
  }

  frame() {
    const frame = this.page.frames().find((f) => f.url().startsWith('https://embed.diagrams.net'));
    if (!frame) throw new Error('draw.io 替身尚未載入');
    return frame;
  }

  lastLoad = () =>
    this.frame().evaluate(() => (window as unknown as { __loads: string[] }).__loads.at(-1));

  edit = (xml: string) =>
    this.frame().evaluate((x) => (window as unknown as { __edit: (x: string) => void }).__edit(x), xml);
}

async function open(page: Page, initial: Item[] = []): Promise<World> {
  const world = new World(page);
  await page.addInitScript(() => sessionStorage.setItem('token', 'e2e-canvas-refresh-token'));
  // 後註冊者優先：先放兜底，再放具體端點。
  await page.route('**/api/**', (route) =>
    json(route, 200, route.request().method() === 'GET' ? [] : {}),
  );
  await page.route('**/api/auth/me', (route) =>
    json(route, 200, {
      id: 5401,
      username: `${M}-alice`,
      role: 'Project_Architect',
      is_active: true,
      authorization_status: 'approved',
      permissions: { K1: FULL, A1: FULL, A3: FULL },
      pending_request: null,
    }),
  );
  await page.route('**/api/collab/diagrams', (route) => json(route, 200, [stub(1), stub(2)]));
  await page.route(/\/api\/collab\/diagrams\/\d+$/, (route) => {
    const id = Number(new URL(route.request().url()).pathname.split('/').pop());
    if (route.request().method() === 'PUT') {
      const xml = String((JSON.parse(route.request().postData() ?? '{}') as { xml_data?: string }).xml_data);
      world.puts.push({ id, xml });
      world.xml[id] = xml;
      return json(route, 200, { status: 'success', diagram_status: 'ready' });
    }
    world.reads.push(id);
    if (world.readFails) return json(route, 500, { detail: 'stub' });
    return json(route, 200, { ...stub(id), xml_data: world.xml[id], shared_user_ids: [], can_edit: true, can_review: false });
  });
  await page.route('**/api/collab/workspace/bootstrap', (route) =>
    json(route, 200, {
      diagram: { ...stub(1), xml_data: world.xml[1], shared_user_ids: [] },
      messages: [],
      can_edit: true,
      can_review: false,
    }),
  );
  await page.route('https://embed.diagrams.net/**', (route) =>
    route.fulfill({ status: 200, contentType: 'text/html', body: FAKE_DRAWIO }),
  );
  await page.routeWebSocket('**/api/collab/ws/**', () => undefined);
  await page.routeWebSocket(/\/api\/brain\/ws(\?.*)?$/, (ws) => {
    world.ws = ws;
    ws.onMessage((raw) => {
      if ((JSON.parse(String(raw)) as { type: string }).type !== 'hello') return;
      const target = F.workTargetFrame('shared', '10', '100', '1', 'p', 's', `${M}-圖1`);
      for (const f of F.snapshotFrames(target, initial)) ws.send(f);
    });
  });
  await page.goto('/workspace');
  await expect(page.getByTestId('brain-context-bar').first()).not.toHaveAttribute('data-state', 'connecting');
  await expect.poll(() => world.lastLoad().catch(() => undefined)).toBe(xmlOf('one'));
  return world;
}

const notice = (page: Page) => page.getByTestId('brain-canvas-notice');
const badge = (page: Page, text: string) => page.getByText(text, { exact: true });
/** 超過畫布自動儲存的 1.2 秒延遲。 */
const afterAutosave = (page: Page) => page.waitForTimeout(1600);

/** 大腦存回後：先提醒、不自動儲存；按「載入新版」才換掉畫布。 */
async function expectAskThenLoad(world: World) {
  const { page } = world;
  const before = world.puts.length;
  world.finish();
  await expect(notice(page)).toContainText(CONFLICT);
  expect(await world.lastLoad()).toBe(xmlOf('one'));
  await world.edit(xmlOf('mine-2'));
  await afterAutosave(page);
  expect(world.puts).toHaveLength(before);
  await notice(page).getByRole('button', { name: '載入新版' }).click();
  await expect.poll(world.lastLoad).toBe(xmlOf('brain'));
  await expect(notice(page)).toHaveCount(0);
  await expect(badge(page, '已儲存')).toBeVisible();
}

test.describe('大腦改圖後更新工作區畫布', () => {
  /**
   * @purpose 大腦存好目前這張圖後，畫布自動換成新版，之後儲存的也是新版
   * @api GET /api/collab/diagrams/{diagram_id} -> 200 | 重新讀取圖
   * @ui /workspace | 畫布、儲存架構圖
   * @given 開著圖 1，沒有未儲存的修改，大腦正在改圖 1
   * @step 大腦完成並存回 | 畫布換成新版，狀態為「已儲存」，沒有提示
   * @step 按「儲存架構圖」 | 送出的是新版，不是舊圖
   * @pass 使用者不需重新整理，也不會用舊圖蓋掉新版
   * @story US3.6
   * @note 回歸：大腦存回後畫布停在舊圖，之後儲存或評核會蓋掉新版；沒有錯誤訊息。既有測試只分別驗證大腦對話與畫布，沒有案例驗證存回之後的畫布
   */
  test('沒有未儲存的修改時自動換成新版', async ({ page }) => {
    const world = await open(page);
    await world.start();
    world.finish();
    await expect.poll(world.lastLoad).toBe(xmlOf('brain'));
    await expect(badge(page, '已儲存')).toBeVisible();
    await expect(notice(page)).toHaveCount(0);
    await page.getByTestId('workspace-save-diagram-button').click();
    await expect.poll(() => world.puts).toEqual([{ id: 1, xml: xmlOf('brain') }]);
  });

  /**
   * @purpose 使用者也改過同一張圖時先問，選好之前不自動儲存
   * @api GET /api/collab/diagrams/{diagram_id} -> 200 | 重新讀取圖
   * @ui /workspace | 提示列的「載入新版」
   * @given 大腦正在改圖 1，使用者也改了圖 1、還沒儲存
   * @step 大腦完成並存回 | 畫布保留使用者的修改並出現提示，超過自動儲存的時間也沒有送出儲存
   * @step 按「載入新版」 | 畫布換成新版，提示消失
   * @pass 兩份都沒有在使用者不知情下被蓋掉
   * @story US3.6
   */
  test('使用者的修改還沒儲存時先提醒，可載入新版', async ({ page }) => {
    const world = await open(page);
    await world.start();
    await world.edit(xmlOf('mine'));
    await expect(badge(page, '未儲存')).toBeVisible();
    await expectAskThenLoad(world);
  });

  /**
   * @purpose 使用者也改過同一張圖時先問，選好之前不自動儲存
   * @api GET /api/collab/diagrams/{diagram_id} -> 200 | 重新讀取圖
   * @ui /workspace | 提示列的「載入新版」
   * @given 大腦正在改圖 1，使用者也改了圖 1、而且已自動儲存
   * @step 大腦完成並存回 | 畫布保留使用者的修改並出現提示，超過自動儲存的時間也沒有送出儲存
   * @step 按「載入新版」 | 畫布換成新版，提示消失
   * @pass 兩份都沒有在使用者不知情下被蓋掉
   * @story US3.6
   */
  test('使用者的修改在大腦改圖期間已自動儲存時先提醒，可載入新版', async ({ page }) => {
    const world = await open(page);
    await world.start();
    await world.edit(xmlOf('mine'));
    await expect.poll(() => world.puts.length).toBe(1);
    await expectAskThenLoad(world);
  });

  /**
   * @purpose 使用者選擇留下自己的修改時，存回自己的那一份並恢復自動儲存
   * @api PUT /api/collab/diagrams/{diagram_id} -> 200 | 存回使用者的圖
   * @ui /workspace | 提示列的「保留我的修改」
   * @given 提示已出現
   * @step 按「保留我的修改」 | 送出 1 次 `PUT`，內容是使用者的圖；提示變為 0 則
   * @step 再改一次 | 自動送出第 2 次 `PUT`，內容是最新的修改
   * @pass 使用者的選擇有生效
   * @story US3.6
   */
  test('可保留自己的修改並恢復自動儲存', async ({ page }) => {
    const world = await open(page);
    await world.start();
    await world.edit(xmlOf('mine'));
    await expect(badge(page, '未儲存')).toBeVisible();
    world.finish();
    await notice(page).getByRole('button', { name: '保留我的修改' }).click();
    await expect.poll(() => world.puts).toEqual([{ id: 1, xml: xmlOf('mine') }]);
    await expect(notice(page)).toHaveCount(0);
    await world.edit(xmlOf('mine-2'));
    await expect.poll(() => world.puts.at(-1)?.xml).toBe(xmlOf('mine-2'));
  });

  /**
   * @purpose 還沒選擇留下哪一份時，評核不會把畫布寫回去，換圖前也會確認
   * @ui /workspace | Well-Architected、歷史架構圖選單
   * @given 提示已出現
   * @step 按「Well-Architected」 | 留在工作區並請使用者先選擇，沒有送出儲存
   * @step 選另一張圖，在確認視窗按取消 | 仍停在圖 1
   * @pass 沒有任何路徑悄悄蓋掉或丟掉其中一份
   * @story US3.6
   */
  test('選好之前不能評核，換圖前先確認', async ({ page }) => {
    const world = await open(page);
    await world.start();
    await world.edit(xmlOf('mine'));
    await expect(badge(page, '未儲存')).toBeVisible();
    world.finish();
    await expect(notice(page)).toBeVisible();
    await page.getByRole('button', { name: 'Well-Architected' }).last().click();
    await expect(page.getByText('請先選擇要留下哪一份架構圖')).toBeVisible();
    expect(page.url()).toContain('/workspace');
    page.once('dialog', (dialog) => void dialog.dismiss());
    await page.locator('select', { has: page.locator('option[value="2"]') }).selectOption('2');
    expect(world.reads).toEqual([1]);
    await expect(notice(page)).toBeVisible();
    expect(world.puts).toEqual([]);
  });

  /**
   * @purpose 讀不到新版時說明並可重試，不用舊圖蓋掉新版
   * @api GET /api/collab/diagrams/{diagram_id} -> 500 | 讀取失敗
   * @ui /workspace | 提示列的「載入新版」
   * @given 大腦已存回圖 1，但讀取圖失敗
   * @step 等待結果 | 出現讀不到新版的提示，修改圖也不會自動儲存
   * @step 恢復後按「載入新版」 | 畫布換成新版
   * @pass 失敗看得到、可重試
   * @story US3.6
   */
  test('讀不到新版時可重試', async ({ page }) => {
    const world = await open(page);
    await world.start();
    world.readFails = true;
    world.finish();
    await expect(notice(page)).toContainText(FAILED);
    await world.edit(xmlOf('mine'));
    await afterAutosave(page);
    expect(world.puts).toEqual([]);
    world.readFails = false;
    await notice(page).getByRole('button', { name: '載入新版' }).click();
    await expect.poll(world.lastLoad).toBe(xmlOf('brain'));
    await expect(notice(page)).toHaveCount(0);
  });

  /**
   * @purpose 大腦沒有改到目前這張圖時，畫布與自動儲存都不受影響
   * @ui /workspace | 畫布
   * @given 開著圖 1，連線時帶來一筆先前已完成的工作
   * @step 連線完成 | 重新讀取圖的請求為 0 次
   * @step 大腦只回問題、沒有存圖 | 重新讀取圖的請求仍為 0 次
   * @step 有未儲存的修改時，大腦存好圖 2 | 提示為 0 則，圖 1 的修改照常自動儲存 1 次
   * @pass 不誤報、不打斷
   * @story US3.6
   */
  test('大腦沒有改到這張圖時不受影響', async ({ page }) => {
    const old = F.workItem('w-0', '架構設計：架構圖 #1', '完成', 'architecture-design', null, null, SAVED);
    const world = await open(page, [old]);
    world.push(old, design('處理中'));
    await expect(page.getByText('處理中').first()).toBeVisible();
    world.push(old, design('完成'));
    await expect(page.getByText('處理中')).toHaveCount(0);
    expect(world.reads).toEqual([]);
    world.push(old, F.workItem('w-2', '架構設計：架構圖 #2', '處理中'));
    await expect(page.getByText('處理中').first()).toBeVisible();
    await world.edit(xmlOf('mine'));
    await expect(badge(page, '未儲存')).toBeVisible();
    world.xml[2] = xmlOf('brain');
    world.push(old, F.workItem('w-2', '架構設計：架構圖 #2', '完成', 'architecture-design', null, null, SAVED));
    await expect.poll(() => world.puts).toEqual([{ id: 1, xml: xmlOf('mine') }]);
    await expect(notice(page)).toHaveCount(0);
    expect(await world.lastLoad()).toBe(xmlOf('one'));
  });
});
