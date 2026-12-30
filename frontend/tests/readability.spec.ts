import {test, expect} from '@playwright/test';

for (const width of [1440,390]) {
  test(`Readability at ${width}px`, async ({page})=>{
    await page.setViewportSize({width,height:1000});
    await page.goto('/');
    await expect(page.getByRole('heading',{name:'What should we build?'})).toBeVisible();
    expect(await page.locator('#description').evaluate(el=>parseFloat(getComputedStyle(el).fontSize))).toBeGreaterThanOrEqual(17);
    expect(await page.evaluate(()=>document.documentElement.scrollWidth<=innerWidth)).toBe(true);
    await page.screenshot({path:`test-results/readable-editor-${width}.png`,fullPage:true});
    await page.goto('/runs/eabc395b-3eba-4ca0-8f6d-3aaf1057d0d2');
    await expect(page.getByLabel('Generated code',{exact:true})).toContainText('add_positive_integers');
    expect(await page.locator('pre').evaluate(el=>parseFloat(getComputedStyle(el).fontSize))).toBeGreaterThanOrEqual(15);
    expect(await page.evaluate(()=>document.documentElement.scrollWidth<=innerWidth)).toBe(true);
    await page.screenshot({path:`test-results/readable-workspace-${width}.png`,fullPage:true});
  });
}
