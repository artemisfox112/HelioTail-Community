import {test, expect} from '@playwright/test';
test.describe('quota', () => {
  test.beforeEach(async ({page})=>{await page.goto('/')});
  test('can spend and reset', async ({page})=>{
    const balance=page.locator('output');
    await expect(balance).toHaveClass('total');
    await page.locator('#spend').click();
    await expect(balance).toHaveText('75');
    await page.locator('#reset').click();
    await expect(balance).toHaveText('100');
  });
  test('low and exhausted quota', async ({page})=>{
    const balance=page.locator('output');
    const spend=page.locator('#spend');
    for(let i=0;i<3;i++)await spend.click();
    await expect(balance).toHaveText('25');
    await expect(balance).toHaveClass(/low/);
    await spend.click();
    await expect(balance).toHaveText('0');
    await expect(balance).toHaveClass(/empty/);
    await expect(spend).toBeDisabled();
    await page.locator('#reset').click();
    await expect(spend).toBeEnabled();
    await expect(balance).toHaveText('100');
  });
  test('no overflow',async({page})=>{
    expect(await page.evaluate(()=>document.documentElement.scrollWidth <= innerWidth)).toBe(true);
  });
});
