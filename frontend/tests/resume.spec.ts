import {test, expect} from '@playwright/test';

test('Paused workflow resumes its identity after browser refresh', async ({page, request})=>{
  // Separate fixture API, so this test never invokes the configured live provider.
  await page.route('**/api/**', async route=>{
    const url=new URL(route.request().url());
    await route.fulfill({response:await route.fetch({url:'http://127.0.0.1:8002'+url.pathname})});
  });
  const before=await (await request.get('http://127.0.0.1:8002/api/test/stats')).json();
  await page.goto('/');
  await page.getByLabel('Coding requirement',{exact:true}).fill('PAUSE while implementing an increment function.');
  await page.getByLabel('Acceptance criteria',{exact:false}).fill('Return input plus one.');
  await page.getByRole('button',{name:'Run Foundry',exact:true}).click();
  await expect(page.locator('.status')).toHaveText('Paused');
  const url=page.url();
  await page.reload();
  await expect(page.getByRole('button',{name:'Resume run',exact:true})).toBeVisible();
  expect((await (await request.get('http://127.0.0.1:8002/api/test/stats')).json()).run).toBe(before.run+1);
  await page.getByRole('button',{name:'Resume run',exact:true}).click();
  await expect(page.getByRole('button',{name:'Approve',exact:true})).toBeVisible();
  await expect(page.getByLabel('Generated code',{exact:true})).toContainText('return x + 1');
  expect(page.url()).toBe(url);
  const after=await (await request.get('http://127.0.0.1:8002/api/test/stats')).json();
  expect(after.run).toBe(before.run+1);
  expect(after.review).toBe(before.review);
});
