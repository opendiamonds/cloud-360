import { test, expect, type Page } from '@playwright/test';

/**
 * 登入頁改為信箱欄，並在同一案走完第二因子後進入已登入狀態。
 * 攔截 HTTP，不連真實 Supabase／寄信。
 */

const USERNAME = 'e2e-mfa-user';

async function mockAuthApis(page: Page) {
  await page.route('**/api/auth/login', async (route) => {
    await route.fulfill({
      status: 200,
      contentType: 'application/json',
      body: JSON.stringify({
        next: 'challenge',
        challenge_id: 'challenge-e2e',
        access_token: null,
        token_type: null,
        username: null,
        role: null,
        authorization_status: null,
        verify_token: null,
      }),
    });
  });
  await page.route('**/api/auth/mfa/challenge', async (route) => {
    await route.fulfill({
      status: 200,
      contentType: 'application/json',
      body: JSON.stringify({
        next: 'session',
        access_token: 'e2e-mfa-token',
        token_type: 'bearer',
        username: USERNAME,
        role: 'Platform_Admin',
        authorization_status: 'approved',
        challenge_id: 'challenge-e2e',
        verify_token: null,
      }),
    });
  });
  await page.route('**/api/auth/me', async (route) => {
    await route.fulfill({
      status: 200,
      contentType: 'application/json',
      body: JSON.stringify({
        id: 9,
        username: USERNAME,
        email: `${USERNAME}@example.test`,
        mfa_enabled: true,
        role: 'Platform_Admin',
        is_active: true,
        authorization_status: 'approved',
        permissions: { K1: { view: true, edit: true, review: false } },
        pending_request: null,
      }),
    });
  });
}

test.describe('信箱登入與第二因子', () => {
  /**
   * @purpose 登入頁出現信箱欄，完成第二因子後進入已登入狀態
   * @api POST /api/auth/login -> 200 | next=challenge，無完整 access_token
   * @api POST /api/auth/mfa/challenge -> 200 | next=session 並帶 access_token
   * @api GET /api/auth/me -> 200 | 完整登入後探測
   * @ui /login | 登入頁：信箱欄、密碼欄、登入系統、六位數驗證碼
   * @ui / | 登入後入口頁
   * @given 未登入；登入與挑戰 API 以 route 攔截
   * @step 開啟 /login | 出現 login-email-input
   * @step 填信箱與密碼並送出 | 出現 mfa-totp-input
   * @step 送出六位數 123456 | 離開 /login
   * @pass 信箱欄可見，完成第二因子後進入已登入狀態且側欄仍顯示 username
   * @story US2.1
   */
  test('信箱欄送出後走完第二因子並登入', async ({ page }) => {
    await mockAuthApis(page);
    await page.goto('/login');
    await expect(page.getByTestId('login-email-input')).toBeVisible();
    await page.getByTestId('login-email-input').fill(`${USERNAME}@example.test`);
    await page.getByTestId('login-password-input').fill('e2e-password');
    await page.getByTestId('login-submit-button').click();
    await expect(page.getByTestId('mfa-totp-input')).toBeVisible();
    await page.getByTestId('mfa-totp-input').fill('123456');
    await page.getByTestId('mfa-submit-button').click();
    await expect(page).not.toHaveURL(/\/login$/);
    await expect(page.getByText(USERNAME)).toBeVisible();
  });
});
