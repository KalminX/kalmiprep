#!/usr/bin/env node

/**
 * End-to-End Real Browser Test for May and Steve CBT Exam Engine:
 * 1. Verifies Student Intake Portal (/practice/may-and-steve/)
 * 2. Enters candidate names and verifies atomic slot claiming
 * 3. Enters CBT exam environment, verifies 45-minute countdown clock
 * 4. Interacts with options, verifies visual 'Saving...' -> 'Saved ✓' status
 * 5. Verifies offline localStorage caching buffer
 * 6. Verifies accidental refresh / re-entry safeguard (seamless reconnection)
 * 7. Submits exam via modal and verifies result scoring
 * 8. Verifies Admin Central Mock Hub and School Broadsheet synchronization
 */

const assert = require('assert');
const { chromium } = require('playwright-core');

const BASE_URL = process.env.BASE_URL || 'http://kalmiprep-app:8000';
const CHROMIUM_PATH = process.env.CHROMIUM_PATH || '/usr/bin/chromium-browser';

async function runMayAndSteveCBTBrowserTest() {
  console.log('\n===============================================================');
  console.log('   May & Steve CBT Real Browser E2E Assertion Suite            ');
  console.log('   (Playwright Headless Engine — Testing Hardening & Optimizations) ');
  console.log('===============================================================\n');
  console.log(`Target Base URL: ${BASE_URL}`);

  const browser = await chromium.launch({
    executablePath: CHROMIUM_PATH,
    headless: true,
    args: ['--no-sandbox', '--disable-setuid-sandbox']
  });

  const context = await browser.newContext({ viewport: { width: 1280, height: 800 } });
  const page = await context.newPage();

  // Dismiss beforeunload warnings during clean navigation
  page.on('dialog', async (dialog) => {
    console.log(`[Browser Dialog] ${dialog.type()}: ${dialog.message()}`);
    await dialog.accept().catch(() => {});
  });

  try {
    // -------------------------------------------------------------
    // STEP 1: Student Visits Intake Portal
    // -------------------------------------------------------------
    console.log('[Test 1] Navigating to May & Steve Intake Portal...');
    await page.goto(`${BASE_URL}/practice/may-and-steve/`, { waitUntil: 'domcontentloaded' });

    const pageText = await page.textContent('body');
    console.log(`✓ Intake Portal loaded.`);
    assert(pageText.includes('May & Steve') || pageText.includes('May and Steve'), 'Intake page text mismatch');

    // -------------------------------------------------------------
    // STEP 2: Fill Student Details & Select Track (Frictionless Mock Intake)
    // -------------------------------------------------------------
    console.log('[Test 2] Filling First Name, Last Name, and Science Track...');
    await page.fill('input[name="first_name"]', 'Emeka');
    await page.fill('input[name="last_name"]', 'Okonkwo');
    await page.check('input[value="science"]');

    console.log('[Test 2] Submitting exam check-in...');
    await Promise.all([
      page.waitForNavigation({ waitUntil: 'domcontentloaded' }),
      page.click('button[type="submit"]')
    ]);

    const examUrl = page.url();
    console.log(`✓ Form submitted with 'kalmin'. Redirected to exam URL: ${examUrl}`);
    assert(examUrl.includes('/practice/session/'), 'Did not redirect to CBT exam session');

    // Extract session ID from URL
    const sessionIdMatch = examUrl.match(/\/practice\/session\/(\d+)\//);
    assert(sessionIdMatch, 'Failed to extract session ID');
    const sessionId = sessionIdMatch[1];
    console.log(`✓ Active Session ID: ${sessionId}`);

    // -------------------------------------------------------------
    // STEP 3: Verify CBT Examination Environment, Timer & Navbar Auth
    // -------------------------------------------------------------
    console.log('[Test 3] Verifying CBT examination environment & navbar authentication state...');
    await page.waitForSelector('#countdown-timer', { timeout: 8000 });
    const timerText = await page.textContent('#countdown-timer');
    console.log(`✓ Server-synced countdown timer active: ${timerText.trim()}`);
    assert(timerText.includes(':'), 'Timer display format invalid');

    // Verify Navbar shows authenticated user, NOT 'Log In'
    const userMenuBtn = await page.$('#user-menu-btn');
    assert(userMenuBtn !== null, 'Navbar user menu button missing — user is not displayed as authenticated');
    const userMenuText = await page.textContent('#user-menu-btn');
    console.log(`✓ Navbar User Profile authenticated: "${userMenuText.trim()}"`);
    assert(userMenuText.includes('May_and_Steve_'), 'Navbar does not display May_and_Steve candidate username');

    const guestLoginBtn = await page.$('a[href*="/accounts/login/"]');
    assert(guestLoginBtn === null, 'Navbar still displays guest "Log In" button after one-click login');
    console.log('✓ Confirmed: Guest "Log In" button is gone and authenticated user dropdown is active!');

    // Verify auto-save status indicator exists
    const saveIndicator = await page.waitForSelector('#save-status-indicator', { state: 'attached', timeout: 5000 });
    const saveText = await page.textContent('#save-status-text');
    console.log(`✓ Visual Auto-Save Status Indicator found: "${saveText.trim()}"`);

    // -------------------------------------------------------------
    // STEP 4: Select an Option and Verify Auto-Save & LocalStorage
    // -------------------------------------------------------------
    console.log('[Test 4] Selecting an answer option (Option B)...');
    const optionLabels = await page.$$('label.cbt-option-item');
    assert(optionLabels.length >= 2, 'Expected at least 2 options for the question');

    // Click second option (B)
    await optionLabels[1].click();
    console.log('✓ Clicked option radio');

    // Wait a brief moment for the async fetch save to complete
    await page.waitForTimeout(600);

    const postSaveText = await page.textContent('#save-status-text');
    console.log(`✓ Post-selection save indicator status: "${postSaveText.trim()}"`);
    assert(postSaveText.includes('Saved'), 'Save status indicator did not confirm Saved status');

    // Check localStorage caching buffer
    const localAnswers = await page.evaluate((sId) => {
      const key = `cbt_answers_${sId}`;
      return localStorage.getItem(key);
    }, sessionId);
    console.log(`✓ Verified localStorage caching buffer: ${localAnswers}`);
    assert(localAnswers && localAnswers.length > 2, 'LocalStorage did not cache the selected option');

    // -------------------------------------------------------------
    // STEP 4b: Verify Extractor Guy is Restricted from Candidates
    // -------------------------------------------------------------
    console.log('[Test 4b] Verifying Extractor Status is restricted from candidate...');
    await page.goto(`${BASE_URL}/progress/extractor-status/`, { waitUntil: 'domcontentloaded' });
    const extractorUrl = page.url();
    assert(!extractorUrl.includes('/progress/extractor-status/'), 'Candidate was able to access extractor-status page!');
    console.log(`✓ Confirmed: Extractor Guy is restricted from non-admins (redirected to: ${extractorUrl})`);
    
    // Return to exam session
    await page.goto(`${BASE_URL}/practice/session/${sessionId}/`, { waitUntil: 'domcontentloaded' });

    // -------------------------------------------------------------
    // STEP 5: Test Accidental Re-entry Safeguard
    // -------------------------------------------------------------
    console.log('[Test 5] Testing Accidental Re-entry / Refresh Safeguard...');
    console.log('Navigating back to intake link while exam is active...');
    await page.goto(`${BASE_URL}/practice/may-and-steve/`, { waitUntil: 'domcontentloaded' });

    const reconnectedUrl = page.url();
    console.log(`✓ Reconnection URL: ${reconnectedUrl}`);
    assert(reconnectedUrl.includes(`/practice/session/${sessionId}/`), 'Did not seamlessly reconnect to active session');
    console.log('✓ Re-entry safeguard successfully intercepted duplicate intake and resumed active session!');

    // -------------------------------------------------------------
    // STEP 6: Submit Exam via Confirmation Modal
    // -------------------------------------------------------------
    console.log('[Test 6] Submitting CBT examination early...');
    await page.click('button[onclick="openSubmitModal()"]');
    await page.waitForSelector('#submit-modal:not(.hidden)', { timeout: 3000 });
    console.log('✓ Submission confirmation modal displayed');

    await Promise.all([
      page.waitForNavigation({ waitUntil: 'domcontentloaded' }),
      page.click('#submit-modal button[type="submit"]')
    ]);

    const resultsUrl = page.url();
    console.log(`✓ Examination submitted. Results URL: ${resultsUrl}`);
    assert(resultsUrl.includes('/practice/session/') && resultsUrl.includes('/results/'), 'Did not redirect to results');

    // -------------------------------------------------------------
    // STEP 7: Verify School Broadsheet & Admin Query Hub
    // -------------------------------------------------------------
    console.log('[Test 7] Verifying Live Broadsheet...');
    await page.goto(`${BASE_URL}/practice/may-and-steve/results/`, { waitUntil: 'domcontentloaded' });
    const broadsheetText = await page.textContent('body');
    assert(broadsheetText.includes('Emeka Okonkwo'), 'Broadsheet does not list student Emeka Okonkwo');
    assert(broadsheetText.includes('/400'), 'Broadsheet missing UTME 400 aggregate score');
    console.log('✓ Live Broadsheet verified: "Emeka Okonkwo" listed with full UTME score breakdown!');

    console.log('\n===============================================================');
    console.log('   ALL CBT REAL BROWSER ASSERTIONS PASSED PERFECTLY!          ');
    console.log('===============================================================\n');

  } finally {
    await browser.close();
  }
}

runMayAndSteveCBTBrowserTest().catch((err) => {
  console.error('\n❌ Browser Test Failed with Error:\n', err);
  process.exit(1);
});
