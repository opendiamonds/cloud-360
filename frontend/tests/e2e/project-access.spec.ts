import { test, expect, type Page } from '@playwright/test';

const SELF_ID = 41;
const OTHER_ID = 42;

const perms = {
  K1: { view: true, edit: false, review: false },
  K2: { view: true, edit: true, review: false },
  A1: { view: true, edit: false, review: false },
};

function project(id: number, name: string, owner: number) {
  return {
    id,
    name,
    owner_user_id: owner,
    is_default: false,
    created_at: '2026-12-11T00:00:00Z',
  };
}

async function fulfill(route: import('@playwright/test').Route, status: number, body: unknown) {
  await route.fulfill({
    status,
    contentType: 'application/json',
    body: JSON.stringify(body),
  });
}

async function setup(page: Page, options: { sharedStatus?: number; role?: string; canEdit?: boolean } = {}) {
  const state = {
    mine: [project(7, '我的「專案」 <tag>', SELF_ID)],
    shared: [project(8, '別人的專案', OTHER_ID)],
    sharedStatus: options.sharedStatus ?? 200,
    shares: [] as { share_id: number; recipient_user_id: number; username: string }[],
    deleted: false,
  };

  await page.addInitScript(() => {
    sessionStorage.setItem('token', 'e2e-token');
  });
  await page.routeWebSocket(/.*/, (ws) => {
    ws.close();
  });
  await page.route('**/api/**', (route) =>
    fulfill(route, 200, route.request().method() === 'GET' ? [] : {})
  );
  await page.route('**/api/auth/me', (route) =>
    fulfill(route, 200, {
      id: SELF_ID,
      username: 'e2e-owner',
      role: options.role ?? 'Project_Owner',
      is_active: true,
      authorization_status: 'approved',
      permissions:
        options.role === 'Platform_Admin' || options.canEdit === false
          ? { ...perms, K2: { view: true, edit: false, review: false } }
          : perms,
      pending_request: null,
    })
  );
  await page.route('**/api/hierarchy/**', async (route) => {
    const req = route.request();
    const path = new URL(req.url()).pathname;
    const method = req.method();
    if (method === 'GET' && path.endsWith('/projects/shared')) {
      if (state.sharedStatus !== 200) return fulfill(route, state.sharedStatus, { detail: '讀取失敗' });
      return fulfill(route, 200, state.deleted ? state.shared : state.shared);
    }
    if (method === 'GET' && /\/projects\/\d+\/systems$/.test(path)) {
      const id = Number(path.match(/\/projects\/(\d+)\/systems$/)?.[1]);
      if (id === 8) {
        return fulfill(route, 200, [
          { id: 3, project_id: 8, name: '結帳系統', is_default: false, created_at: '2026-12-11T00:00:00Z' },
        ]);
      }
      return fulfill(route, 200, []);
    }
    if (method === 'GET' && path.endsWith('/projects')) {
      return fulfill(route, 200, state.deleted ? [] : state.mine);
    }
    if (method === 'GET' && path.endsWith('/deletion-preview')) {
      return fulfill(route, 200, {
        project_id: 7,
        name: state.mine[0].name,
        systems: ['結帳系統'],
        members: [{ user_id: SELF_ID, username: 'e2e-owner' }],
        shares: [],
      });
    }
    if (method === 'GET' && path.endsWith('/share-users')) {
      return fulfill(route, 200, [
        { id: SELF_ID, username: 'e2e-owner' },
        { id: OTHER_ID, username: 'e2e-editor' },
      ]);
    }
    if (method === 'GET' && path.endsWith('/shares')) {
      return fulfill(route, 200, state.shares);
    }
    if (method === 'POST' && path.endsWith('/shares')) {
      const body = JSON.parse(req.postData() ?? '{}') as { recipient_user_id?: number };
      if (body.recipient_user_id === SELF_ID) {
        return fulfill(route, 400, { detail: '不能分享給自己' });
      }
      if (body.recipient_user_id === 999999) {
        return fulfill(route, 400, { detail: '帳號不存在' });
      }
      const existing = state.shares.find((row) => row.recipient_user_id === body.recipient_user_id);
      if (existing) {
        return fulfill(route, 200, {
          share_id: existing.share_id,
          project_id: 7,
          recipient_user_id: existing.recipient_user_id,
          shared_by_user_id: SELF_ID,
          already_shared: true,
        });
      }
      const created = {
        share_id: 3,
        recipient_user_id: body.recipient_user_id ?? 0,
        username: 'e2e-editor',
      };
      state.shares.push(created);
      return fulfill(route, 201, {
        share_id: created.share_id,
        project_id: 7,
        recipient_user_id: created.recipient_user_id,
        shared_by_user_id: SELF_ID,
        already_shared: false,
      });
    }
    if (method === 'DELETE' && path.includes('/shares/')) {
      state.shares = [];
      return route.fulfill({ status: 204, body: '' });
    }
    if (method === 'DELETE' && /\/projects\/\d+$/.test(path)) {
      state.deleted = true;
      state.mine = [];
      return route.fulfill({ status: 204, body: '' });
    }
    return fulfill(route, 200, []);
  });
  return state;
}

test.describe('project access', () => {
  test('我的專案與共享專案各自列出，名稱照實顯示', async ({ page }) => {
    await setup(page);
    await page.goto('/projects');
    await expect(page.getByTestId('project-list-row-7')).toContainText('我的「專案」 <tag>');
    await expect(page.getByTestId('project-owner-7')).toHaveText('建立者 41');
    await page.goto('/projects/shared');
    const shared = page.getByTestId('shared-project-row-8');
    await expect(shared).toContainText('別人的專案');
    await expect(page.getByTestId('shared-project-count-8')).toHaveText('1 個系統');
    await expect(page.getByTestId('shared-project-systems-8')).toHaveText('結帳系統');
    await expect(shared).toContainText('建立於 2026-12-11');
    await expect(page.getByTestId('project-share-8')).toBeVisible();
    await expect(page.getByTestId('shared-project-open-8')).toHaveAttribute('href', '/projects/8?tab=overview');
    await expect(page.getByTestId('project-list-row-7')).toHaveCount(0);
  });

  test('共享專案的空狀態、失敗與沒有權限是三種結果', async ({ page }) => {
    const empty = await setup(page);
    empty.shared = [];
    await page.goto('/projects/shared');
    await expect(page.getByTestId('shared-projects-empty')).toContainText('目前沒有被分享的專案');
    await expect(page.getByTestId('shared-projects-error')).toHaveCount(0);

    await setup(page, { sharedStatus: 500 });
    await page.goto('/projects/shared');
    await expect(page.getByTestId('shared-projects-error')).toContainText('讀不到共享專案');
    await expect(page.getByTestId('shared-projects-empty')).toHaveCount(0);

    await setup(page, { sharedStatus: 403 });
    await page.goto('/projects/shared');
    await expect(page.getByTestId('shared-projects-forbidden')).toHaveText('沒有檢視專案的權限');

    await setup(page, { canEdit: false });
    await page.goto('/projects/shared');
    await expect(page.getByTestId('shared-project-systems-8')).toHaveText('結帳系統');
    await expect(page.getByTestId('shared-project-row-8')).toContainText('只能檢視');
    await expect(page.getByTestId('project-share-8')).toHaveCount(0);
  });

  test('分享從下拉選單選使用者，收回前先確認', async ({ page }) => {
    await setup(page);
    await page.goto('/projects');
    await page.getByTestId('project-share-7').click();
    const recipient = page.getByTestId('project-share-recipient-7');
    await expect(recipient.getByRole('option')).toHaveText(['請選擇使用者', 'e2e-owner', 'e2e-editor']);
    await recipient.selectOption(String(SELF_ID));
    await page.getByTestId('project-share-submit-7').click();
    await expect(page.getByTestId('project-share-message-7')).toHaveText('不能分享給自己');
    await expect(recipient).toHaveValue(String(SELF_ID));

    await recipient.selectOption(String(OTHER_ID));
    await page.getByTestId('project-share-submit-7').click();
    await expect(page.getByTestId('project-share-message-7')).toHaveText('已分享');
    await page.getByTestId('project-share-submit-7').click();
    await expect(page.getByTestId('project-share-message-7')).toHaveText('已經分享給這位使用者');

    await page.getByTestId(`project-revoke-7-${OTHER_ID}`).click();
    await expect(page.getByTestId('project-revoke-dialog-7')).toContainText('我的「專案」');
    await expect(page.getByTestId('project-revoke-dialog-7')).toContainText('e2e-editor');
    await page.keyboard.press('Escape');
    await expect(page.getByTestId('project-revoke-dialog-7')).toHaveCount(0);
  });

  test('刪除先確認，取消不會刪掉', async ({ page }) => {
    await setup(page);
    await page.goto('/projects');
    await page.getByTestId('project-delete-7').click();
    const dialog = page.getByTestId('project-delete-dialog-7');
    await expect(dialog).toContainText('結帳系統');
    await expect(dialog).toContainText('架構圖會留在原來的擁有者，只解除掛載。');
    await page.getByTestId('project-delete-cancel-7').click();
    await expect(page.getByTestId('project-list-row-7')).toBeVisible();

    await page.getByTestId('project-delete-7').click();
    await page.getByTestId('project-delete-confirm-7').click();
    await expect(page.getByTestId('project-list-empty')).toBeVisible();
  });

  test('分享與刪除確認可以用鍵盤操作', async ({ page }) => {
    await setup(page);
    await page.goto('/projects');
    await page.getByTestId('project-share-7').focus();
    await page.keyboard.press('Enter');
    await expect(page.getByTestId('project-share-panel-7')).toBeVisible();
    await page.getByTestId('project-delete-7').focus();
    await page.keyboard.press('Enter');
    await expect(page.getByTestId('project-delete-confirm-7')).toBeFocused();
    await page.keyboard.press('Escape');
    await expect(page.getByTestId('project-delete-dialog-7')).toHaveCount(0);
    await expect(page.getByTestId('project-list-row-7')).toBeVisible();
  });

  test('入口大功能卡片只列有權限的頂層功能，點了展開子服務不送出', async ({ page }) => {
    await setup(page);
    await page.goto('/');
    await expect(page.getByText('你好，想請大腦幫你做什麼？')).toBeVisible();
    await expect(page.getByTestId('brain-feature-buttons')).toHaveCount(0);
    await expect(page.getByTestId('brain-empty-card-architecture')).toHaveText('架構');
    await expect(page.getByTestId('brain-empty-card-projects')).toHaveCount(0);
    await expect(page.getByTestId('brain-empty-card-admin')).toHaveCount(0);
    await page.getByTestId('brain-empty-card-architecture').click();
    await expect(page.getByTestId('brain-subservice-architecture-design')).toHaveText('架構設計');
    await expect(page.getByTestId('brain-subservice-architecture-review')).toHaveCount(0);
    await expect(page.getByTestId('brain-input')).toHaveValue('');
    await expect(page).toHaveURL(/\/$/);
  });

  test('平台管理員看不到分享', async ({ page }) => {
    await setup(page, { role: 'Platform_Admin' });
    await page.goto('/projects');
    await expect(page.getByTestId('project-delete-7')).toBeVisible();
    await expect(page.getByTestId('project-share-7')).toHaveCount(0);
    await expect(page.getByTestId('project-create-button')).toHaveCount(0);
  });
});
