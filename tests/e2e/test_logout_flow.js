const assert = require('assert');
const { chromium } = require('playwright-core');

const BASE_URL = process.env.BASE_URL || 'http://kalmiprep-app:8000';
const CHROMIUM_PATH = process.env.CHROMIUM_PATH || '/usr/bin/chromium-browser';

async function testLogoutFlow() {
  console.log('Testing Admin Login and Logout Flow...');
  const browser = await chromium.launch({
    executablePath: CHROMIUM_PATH,
    headless: true,
    args: ['--no-sandbox', '--disable-setuid-sandbox']
  });

  const context = await browser.newContext({ viewport: { width: 1280, height: 800 } });
  const page = await context.newPage();

  try {
    // 1. Visit Login Page
    console.log('1. Visiting /accounts/login/ ...');
    await page.goto(`${BASE_URL}/accounts/login/`, { waitUntil: 'domcontentloaded' });

    // 2. Test 1-Click Login Passkey Pop-up Modal
    console.log('2. Clicking 1-Click Admin Login button...');
    await page.click('button[onclick*="requestOneClickLogin(\'admin\'"]');
    await page.waitForSelector('#login-passkey-modal:not(.hidden)', { timeout: 3000 });
    console.log('✓ 1-Click Passkey Pop-up Modal displayed!');

    console.log('2b. Testing invalid passkey rejection in modal...');
    await page.fill('#passkey-input', 'wrongpass');
    await page.click('#passkey-submit-btn');
    await page.waitForSelector('#passkey-error:not(.hidden)', { timeout: 3000 });
    console.log('✓ Invalid passkey correctly rejected with error message inside modal!');

    console.log('2c. Entering valid passkey "kalmin" to activate 1-click admin login...');
    await page.fill('#passkey-input', 'kalmin');
    await Promise.all([
      page.waitForNavigation({ waitUntil: 'domcontentloaded' }),
      page.click('#passkey-submit-btn')
    ]);

    const postLoginUrl = page.url();
    console.log(`Post-login URL: ${postLoginUrl}`);

    // Verify navbar shows admin
    const userBtn = await page.waitForSelector('#user-menu-btn', { timeout: 5000 });
    const userText = await userBtn.textContent();
    console.log(`Navbar logged in as: ${userText.trim()}`);
    assert(userText.includes('admin'), 'Expected admin in navbar');

    // Open user menu
    console.log('3. Opening user dropdown menu...');
    await page.click('#user-menu-btn');
    await page.waitForSelector('#user-dropdown-menu:not(.hidden)', { timeout: 3000 });
    console.log('User dropdown opened.');

    // Click Log Out
    console.log('4. Clicking Log Out form submit...');
    await Promise.all([
      page.waitForNavigation({ waitUntil: 'domcontentloaded' }),
      page.click('#user-dropdown-menu button[type="submit"]')
    ]);

    const postLogoutUrl = page.url();
    console.log(`Post-logout URL: ${postLogoutUrl}`);

    // Check navbar state
    const bodyText = await page.textContent('body');
    const hasLoginBtn = await page.$('a[href*="/accounts/login/"]');
    const stillHasUserBtn = await page.$('#user-menu-btn');
    console.log(`Has Log In button: ${hasLoginBtn !== null}`);
    console.log(`Still has user menu button: ${stillHasUserBtn !== null}`);

    if (stillHasUserBtn) {
      const stillText = await page.textContent('#user-menu-btn');
      console.log(`Still shows user menu text: "${stillText.trim()}"`);
    }

    assert(stillHasUserBtn === null, 'ERROR: User menu button still visible after logging out!');
    assert(hasLoginBtn !== null, 'ERROR: Log In button not visible after logging out!');
    console.log('✓ Successfully logged out and verified guest state in navbar!');

  } finally {
    await browser.close();
  }
}

testLogoutFlow().catch((err) => {
  console.error('Test failed with error:', err);
  process.exit(1);
});
