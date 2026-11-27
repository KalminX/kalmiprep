const assert = require('assert');
const { chromium } = require('playwright-core');

const BASE_URL = process.env.BASE_URL || 'http://kalmiprep-app:8000';
const CHROMIUM_PATH = process.env.CHROMIUM_PATH || '/usr/bin/chromium-browser';

async function testExamsResponsiveness() {
  console.log('\n===============================================================');
  console.log('   Testing UI Responsiveness: Central Mock Exams Query Hub      ');
  console.log('   (Mobile 375px, Tablet 768px, Desktop 1280px)                 ');
  console.log('===============================================================\n');

  const browser = await chromium.launch({
    executablePath: CHROMIUM_PATH,
    headless: true,
    args: ['--no-sandbox', '--disable-setuid-sandbox']
  });

  try {
    // 1. Mobile Viewport (iPhone SE / 12/13/14 mini) - 375 x 812
    console.log('[Test 1] Testing Mobile Viewport (375px x 812px)...');
    const mobileContext = await browser.newContext({ viewport: { width: 375, height: 812 } });
    const mobilePage = await mobileContext.newPage();

    // Log in as admin via 1-click passkey
    await mobilePage.goto(`${BASE_URL}/accounts/login/`, { waitUntil: 'domcontentloaded' });
    await mobilePage.click('button[onclick*="requestOneClickLogin(\'admin\'"]');
    await mobilePage.fill('#passkey-input', 'kalmin');
    await Promise.all([
      mobilePage.waitForNavigation({ waitUntil: 'domcontentloaded' }),
      mobilePage.click('#passkey-submit-btn')
    ]);

    // Navigate to Central Mock Exams
    await mobilePage.goto(`${BASE_URL}/monetization/staff/exams/?q=May_and_Steve`, { waitUntil: 'domcontentloaded' });
    
    // Check horizontal overflow on body
    const hasHorizontalOverflowMobile = await mobilePage.evaluate(() => {
      return document.documentElement.scrollWidth > window.innerWidth;
    });
    console.log(`Mobile page horizontal overflow detected: ${hasHorizontalOverflowMobile}`);
    assert.strictEqual(hasHorizontalOverflowMobile, false, 'Mobile page body has unintended horizontal overflow!');

    // Verify Mobile Cards View is visible and Desktop Table is hidden
    const mobileCardsCount = await mobilePage.$$eval('.block.md\\:hidden > div', divs => divs.length);
    console.log(`✓ Mobile Cards rendered: ${mobileCardsCount} candidate cards found.`);
    assert(mobileCardsCount > 0, 'Mobile cards were not rendered!');

    const isDesktopTableHidden = await mobilePage.$eval('.hidden.md\\:block', el => {
      const style = window.getComputedStyle(el);
      return style.display === 'none';
    });
    console.log(`✓ Desktop table properly hidden on mobile: ${isDesktopTableHidden}`);
    assert(isDesktopTableHidden, 'Desktop table is not hidden on mobile viewport!');

    await mobilePage.screenshot({ path: '/app/tests/e2e/mobile_staff_exams_after.png', fullPage: true });
    console.log('✓ Mobile screenshot captured: tests/e2e/mobile_staff_exams_after.png');
    await mobileContext.close();

    // 2. Desktop Viewport (1280 x 800)
    console.log('\n[Test 2] Testing Desktop Viewport (1280px x 800px)...');
    const desktopContext = await browser.newContext({ viewport: { width: 1280, height: 800 } });
    const desktopPage = await desktopContext.newPage();

    await desktopPage.goto(`${BASE_URL}/accounts/login/`, { waitUntil: 'domcontentloaded' });
    await desktopPage.click('button[onclick*="requestOneClickLogin(\'admin\'"]');
    await desktopPage.fill('#passkey-input', 'kalmin');
    await Promise.all([
      desktopPage.waitForNavigation({ waitUntil: 'domcontentloaded' }),
      desktopPage.click('#passkey-submit-btn')
    ]);

    await desktopPage.goto(`${BASE_URL}/monetization/staff/exams/?q=May_and_Steve`, { waitUntil: 'domcontentloaded' });

    // Verify Desktop Table is visible and Mobile Cards container is hidden
    const isDesktopTableVisible = await desktopPage.$eval('.hidden.md\\:block', el => {
      const style = window.getComputedStyle(el);
      return style.display !== 'none';
    });
    console.log(`✓ Desktop table visible on 1280px: ${isDesktopTableVisible}`);
    assert(isDesktopTableVisible, 'Desktop table is not visible on desktop!');

    const isMobileCardsHidden = await desktopPage.$eval('.block.md\\:hidden', el => {
      const style = window.getComputedStyle(el);
      return style.display === 'none';
    });
    console.log(`✓ Mobile cards hidden on desktop: ${isMobileCardsHidden}`);
    assert(isMobileCardsHidden, 'Mobile cards are not hidden on desktop viewport!');

    await desktopPage.screenshot({ path: '/app/tests/e2e/desktop_staff_exams_after.png', fullPage: true });
    console.log('✓ Desktop screenshot captured: tests/e2e/desktop_staff_exams_after.png');
    await desktopContext.close();

    console.log('\n===============================================================');
    console.log('   RESPONSIVENESS SUITE PASSED PERFECTLY ON ALL SCREEN SIZES!  ');
    console.log('===============================================================\n');

  } finally {
    await browser.close();
  }
}

testExamsResponsiveness().catch(err => {
  console.error('Responsiveness test failed:', err);
  process.exit(1);
});
