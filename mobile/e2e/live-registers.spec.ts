import { expect, test, type APIRequestContext, type Page } from '@playwright/test';

const api = 'http://127.0.0.1:8001/api/v1';
const password = '!OrderFit browser test 8837';
const customerName = 'শাপলা Trading';

async function post(request: APIRequestContext, path: string, data: object, token?: string) {
  const response = await request.post(api + path, {
    headers: token ? { Authorization: `Bearer ${token}`, 'Idempotency-Key': crypto.randomUUID() } : undefined,
    data,
  });
  expect(response.ok(), `POST ${path} returned ${response.status()}`).toBe(true);
  return response.json();
}

async function signIn(page: Page, email: string, secret = password) {
  await page.getByRole('textbox', { name: 'Email', exact: true }).fill(email);
  await page.getByLabel('Password', { exact: true }).filter({ visible: true }).fill(secret);
  await page.getByRole('button', { name: 'Sign in securely' }).click();
}

async function englishSignIn(page: Page) {
  await page.goto('/sign-in');
  await page.getByRole('button', { name: 'বাংলা', exact: true }).click();
  await expect(page.getByRole('textbox', { name: 'ইমেইল', exact: true })).toBeVisible();
  await page.getByRole('button', { name: 'English', exact: true }).click();
  await expect(page.getByRole('textbox', { name: 'Email', exact: true })).toBeVisible();
}

async function mailbox(request: APIRequestContext, email: string) {
  const response = await request.get('http://127.0.0.1:8001/__e2e/mailbox', { params: { recipient: email } });
  expect(response.ok(), 'Synthetic mailbox is enabled on the local API').toBe(true);
  return await response.json() as { subject: string; content: string }[];
}

async function followMailLink(page: Page, request: APIRequestContext, email: string, path: string) {
  let link: string | undefined;
  await expect.poll(async () => {
    const messages = await mailbox(request, email);
    link = messages.flatMap(({ content }) => content.split(/\s+/))
      .find((entry) => entry.startsWith(`http://127.0.0.1:4173/auth/${path}#token=`));
    return !!link;
  }, { timeout: 20_000 }).toBe(true);
  await page.goto(link!);
  await expect(page).toHaveURL(new RegExp(`/auth/${path}$`));
}

test('registration, verification, password reset, session revocation and logout', async ({ page, request, context, browserName }) => {
  test.skip(browserName !== 'chromium', 'The full authentication journey runs once per suite.');
  const email = `e2e-${crypto.randomUUID()}.user@example.test`;
  const newPassword = '!OrderFit browser replacement 4276';
  await englishSignIn(page);
  await page.getByRole('button', { name: 'Create account' }).click();
  await page.getByLabel('Business name', { exact: true }).fill('Browser registration');
  await page.getByRole('textbox', { name: 'Email', exact: true }).fill(email);
  await page.getByLabel('Password (at least 12 characters)', { exact: true }).fill(password);
  await page.getByRole('button', { name: 'Create account' }).click();
  await expect(page.getByText('Account created. Sign in with your email and password.')).toBeVisible();
  await page.getByRole('button', { name: 'Sign in securely' }).click();
  await signIn(page, email, 'An invalid password');
  await expect(page.getByText('Email or password did not match')).toBeVisible();
  await signIn(page, email);
  await expect(page).toHaveURL(/4173\/$/);
  const sessionCookie = (await context.cookies('http://127.0.0.1:4173'))
    .find((cookie) => cookie.name === 'orderfit_session');
  expect(sessionCookie?.httpOnly).toBe(true);
  expect(await page.evaluate(() => localStorage.getItem('orderfit.session'))).toBeNull();
  await page.goto('/orders');
  await expect(page.getByLabel('Search orders by reference or customer')).toBeVisible();
  await page.reload();
  await expect(page.getByLabel('Search orders by reference or customer')).toBeVisible();
  await page.goto('/more/settings');
  const previousSession = await post(request, '/auth/mobile/signin', { email, password });
  await page.getByLabel('Password', { exact: true }).fill(password);
  await page.getByRole('button', { name: 'Send verification link' }).click();
  await followMailLink(page, request, email, 'verify-email');
  await page.getByRole('button', { name: 'Verify email' }).click();
  await expect(page.getByText('Your email is verified.')).toBeVisible();
  await page.goto('/more');
  await page.getByRole('button', { name: 'Sign out', exact: true }).click();
  await expect(page).toHaveURL(/\/sign-in$/);

  await page.getByRole('button', { name: 'Forgot password?' }).click();
  await expect(page).toHaveURL(/\/auth\/forgot-password$/);
  await expect(page.getByRole('button', { name: 'Sign in securely' })).toHaveCount(0);
  const resetEmail = page.getByRole('textbox', { name: 'Email', exact: true });
  await resetEmail.fill(email);
  await expect(resetEmail).toHaveValue(email);
  await page.getByRole('button', { name: 'Send reset link' }).click();
  await expect(page.getByText(/If the account has a verified email address/)).toBeVisible();
  await followMailLink(page, request, email, 'reset-password');
  await page.getByLabel('New password', { exact: true }).fill(newPassword);
  await page.getByLabel('Confirm new password', { exact: true }).fill(newPassword + ' mismatch');
  await page.getByRole('button', { name: 'Reset password', exact: true }).click();
  await expect(page.getByText('The new passwords do not match.')).toBeVisible();
  await page.getByLabel('Confirm new password', { exact: true }).fill(newPassword);
  await page.getByRole('button', { name: 'Reset password', exact: true }).click();
  await expect(page.getByText('Your password changed. Sign in with your new password.')).toBeVisible();
  const revoked = await request.get(api + '/auth/me', { headers: { Authorization: `Bearer ${previousSession.token}` } });
  expect(revoked.status()).toBe(401);
  await page.getByRole('button', { name: 'Back to sign in' }).click();
  await signIn(page, email, newPassword);
  await expect(page).toHaveURL(/4173\/$/);
  await page.goto('/more');
  await page.getByRole('button', { name: 'Sign out', exact: true }).click();
  await expect(page).toHaveURL(/\/sign-in$/);
  await page.goto('/orders');
  await expect(page).toHaveURL(/\/sign-in$/);
});

test('live registers search across pages, cancel stale results and recover from a failed request', async ({ page, request }) => {
  const email = `e2e-${crypto.randomUUID()}@example.test`;
  const signup = await post(request, '/auth/mobile/signup', { email, password, business_name: 'Search fixtures' });
  const session = await post(request, '/auth/mobile/signin', { email, password });
  const business = `/businesses/${signup.memberships[0].business_id}`;
  const token = session.token as string;
  const customer = await post(request, business + '/customers', { name: customerName }, token);

  for (let i = 1; i <= 27; i++) {
    const day = String(i).padStart(2, '0');
    await post(request, business + '/orders', {
      public_ref: `E2E-ORDER-${day}`, customer_id: customer.id, order_date: `2026-11-${day}`,
      delivery_date: '2026-12-14', payment_days: 45, order_value_minor: '360000',
      supplier_cost: { amount_minor: '90000', event_date: '2026-12-01' },
    }, token);
  }
  await post(request, business + '/cash-postings', {
    direction: 'in', amount_minor: '120000', effective_date: '2026-11-25', reference: 'শাপলা statement',
  }, token);
  for (let i = 1; i <= 27; i++) {
    await post(request, business + '/cash-obligations', {
      direction: 'out', amount_minor: String(10_000 + i), due_date: '2027-01-15',
      description: `E2E payable ${String(i).padStart(2, '0')}`, source: 'Pagination test',
    }, token);
  }

  const pageErrors: string[] = [];
  page.on('pageerror', (error) => pageErrors.push(error.name));
  await englishSignIn(page);
  await signIn(page, email);
  await expect(page).toHaveURL(/4173\/$/);
  const directoryReads: string[] = [];
  page.on('request', (req) => {
    if (new URL(req.url()).pathname.endsWith('/customers')) directoryReads.push(req.method());
  });
  await page.goto('/orders');
  const search = page.getByRole('textbox', { name: 'Search orders by reference or customer' });
  await search.fill('শাপলা');
  await expect(page.getByText(/E2E-ORDER-27/)).toBeVisible();
  await expect(page.getByText(/E2E-ORDER-01/)).toHaveCount(0);
  const nextPage = page.waitForRequest((req) => {
    const url = new URL(req.url());
    return url.pathname.endsWith('/orders') && url.searchParams.has('cursor') && url.searchParams.get('q') === 'শাপলা';
  });
  await page.getByRole('button', { name: 'Load more orders' }).click();
  await nextPage;
  await expect(page.getByText(/E2E-ORDER-01/)).toBeVisible();
  expect(directoryReads).toEqual([]);

  let releaseDelayed: () => void = () => {};
  const delayed = new Promise<void>((resolve) => { releaseDelayed = resolve; });
  await page.route('**/orders?q=E2E-ORDER-12', async (route) => {
    await delayed;
    await route.continue().catch(() => { /* An obsolete request can already be cancelled. */ });
  });
  const started = page.waitForRequest('**/orders?q=E2E-ORDER-12');
  await search.fill('E2E-ORDER-12');
  try {
    await started;
    await search.fill('missing-reference');
    await expect(page.getByText('No results found')).toBeVisible();
  } finally {
    releaseDelayed();
  }
  await expect(page.getByText(/E2E-ORDER-12/)).toHaveCount(0);
  await page.route('**/orders?q=E2E-ORDER-17', (route) => route.abort());
  await search.fill('E2E-ORDER-17');
  await expect(page.getByRole('button', { name: 'Try again' })).toBeVisible();
  await page.unroute('**/orders?q=E2E-ORDER-17');
  await page.getByRole('button', { name: 'Try again' }).click();
  await expect(page.getByText(/E2E-ORDER-17/)).toBeVisible();
  await page.getByRole('button', { name: 'Clear search' }).click();
  await expect(search).toHaveValue('');

  for (const [width, height] of [[360, 800], [390, 844], [768, 1024], [1366, 768], [1440, 900], [1920, 1080]]) {
    await page.setViewportSize({ width, height });
    await expect(search).toBeVisible();
    await expect.poll(() => page.evaluate(() => document.documentElement.scrollWidth)).toBeLessThanOrEqual(width + 1);
  }

  await page.goto('/more/customers');
  await page.getByRole('button', { name: 'Add buyer' }).click();
  await page.getByLabel('Buyer name', { exact: true }).fill('Browser Buyer');
  await page.getByRole('button', { name: 'Save buyer' }).click();
  await page.getByLabel('Search customers', { exact: true }).fill('browser buyer');
  await expect(page.getByText('Browser Buyer', { exact: true })).toBeVisible();
  await expect(page.getByText(customerName, { exact: true })).toHaveCount(0);
  await page.goto('/cash');
  const obligationsNext = page.waitForRequest((req) => {
    const url = new URL(req.url());
    return url.pathname.endsWith('/obligations/search') && url.searchParams.has('cursor');
  });
  await page.getByRole('button', { name: 'Load more obligations' }).click();
  await obligationsNext;
  await expect(page.getByText(/^E2E payable/)).toHaveCount(27);
  const historyNext = page.waitForRequest((req) => {
    const url = new URL(req.url());
    return url.pathname.endsWith('/cash-obligations/history') && url.searchParams.has('cursor');
  });
  await page.getByRole('button', { name: 'Load more cash history' }).click();
  await historyNext;
  await page.getByLabel('Search transactions by reference or note').fill('শাপলা');
  await expect(page.getByText(/শাপলা statement/)).toBeVisible();
  expect(pageErrors).toEqual([]);
});

test('cash settings, order edit, evaluation, what-if, acceptance and cancellation', async ({ page, request, browserName }) => {
  test.skip(browserName !== 'chromium', 'The financial write journey runs once per suite.');
  const email = `e2e-${crypto.randomUUID()}@example.test`;
  await post(request, '/auth/mobile/signup', { email, password, business_name: 'Financial browser tests' });
  await englishSignIn(page);
  await signIn(page, email);
  await expect(page).toHaveURL(/4173\/$/);
  const businessDay = new Intl.DateTimeFormat('en-CA', {
    timeZone: 'Asia/Dhaka', year: 'numeric', month: '2-digit', day: '2-digit',
  }).format(new Date());
  const today = new Date(`${businessDay}T00:00:00Z`);
  const date = (offset: number) => new Date(today.getTime() + offset * 86_400_000).toISOString().slice(0, 10);
  const field = (name: string) => page.getByRole('textbox', { name, exact: true });
  const button = (name: string) => page.getByRole('button', { name, exact: true });

  await page.goto('/more/settings');
  await field('Amount (BDT)').nth(0).fill('1000000');
  await field('Balance as of').fill(date(-1));
  await field('Source or reference').nth(0).fill('Synthetic opening cash');
  await field('Amount (BDT)').nth(1).fill('10000');
  await field('Effective date').fill(date(-1));
  await field('Source or reference').nth(1).fill('Synthetic reserve');
  await field('Records complete through').fill(date(60));
  await button('Save cash settings').click();
  await expect(page.getByText('Cash settings saved.', { exact: true })).toBeVisible();
  await page.reload();
  await expect(field('Amount (BDT)').first()).toHaveValue('1000000.00');

  await page.goto('/deals/new');
  await button('Add buyer').click();
  await field('Buyer name').fill('Synthetic Order Buyer');
  await button('Save buyer').click();
  await expect(page.getByText('Customer: Synthetic Order Buyer', { exact: true })).toBeVisible();
  for (const [label, value] of Object.entries({
    'Order code': 'E2E-WEB-FINANCE',
    'Order value': '160000',
    'Order date': date(0),
    'Delivery date': date(5),
    'Advance amount': '80000',
    'Advance date': date(2),
    'Remaining payment date': date(7),
  })) await field(label).fill(value);
  await button('Continue to costs').click();
  await field('Cost amount').fill('15000');
  await field('Transaction date').fill(date(3));
  await button('Next step').click();
  await page.getByRole('button', { name: /^(save (order|draft)|create order)/i }).click();
  await expect(page).toHaveURL(/\/deals\/[a-f0-9-]{36}/);
  const orderPath = new URL(page.url()).pathname;
  const workflowPath = orderPath + '/workflow';
  await button('Correct order').click();
  await field('Order code').fill('E2E-WEB-FINANCE-EDIT');
  await button('Save order changes').click();
  await expect(page.getByText(/E2E-WEB-FINANCE-EDIT/).first()).toBeVisible();
  await page.getByText(/I have reviewed and understood the warnings/i).click();
  await button('Confirm inputs').click();
  const readEvaluation = () => page.waitForResponse((response) =>
    response.status() === 200 && response.request().method() === 'GET' &&
    /\/evaluations\/[a-f0-9-]{36}$/.test(new URL(response.url()).pathname));
  const initial = readEvaluation();
  await button('Evaluate order').click();
  const firstResponse = await initial;
  const reread = readEvaluation();
  await page.reload();
  expect((await reread).url()).toBe(firstResponse.url());

  await page.goto(workflowPath);
  await button('Fit revised terms').click();
  await field('Proposed advance amount').fill('60000');
  const fit = page.waitForResponse((response) => response.request().method() === 'POST' &&
    new URL(response.url()).pathname.endsWith('/fit'));
  await button('Calculate Fit').click();
  expect((await fit).status()).toBe(200);
  await page.goto(orderPath);
  await button('Accept order').click();
  await expect(page).toHaveURL(/step=review/);
  const acceptance = page.waitForResponse((response) => response.request().method() === 'POST' &&
    new URL(response.url()).pathname.endsWith('/accept'));
  await button('Accept order').click();
  expect((await acceptance).status()).toBe(200);
  await page.goto(workflowPath);
  await expect(page.getByText('This order’s scheduled payments are included in future cash checks.')).toBeVisible();
  await button('Record full cancellation').click();
  await field('Effective date (YYYY-MM-DD)').fill(date(0));
  await field('Evidence').fill('Synthetic buyer cancellation');
  await button('Save cancellation').click();
  await expect(page.getByText(/Cancelled · Rev 1/)).toBeVisible();
});
