import {test,expect} from '@playwright/test';

test('Failed verification retries the same run and initialization is marked',async({page})=>{
  await page.route('**/api/**',async route=>{
    const url=new URL(route.request().url());
    await route.fulfill({response:await route.fetch({url:'http://127.0.0.1:8003'+url.pathname})});
  });
  await page.goto('/');
  await page.getByLabel('Coding requirement',{exact:true}).fill('Implement a function to add two integers.');
  await page.getByLabel('Acceptance criteria',{exact:false}).fill('Return the exact input sum.');
  await page.getByRole('button',{name:'Run Foundry',exact:true}).click();
  await expect(page.locator('.status')).toHaveText('Failed');
  const url=page.url();
  await expect(page.locator('.stages li').filter({hasText:'Initialization'})).toContainText('Completed');
  await expect(page.getByRole('heading',{name:'Recover this run'})).toBeVisible();
  await page.getByLabel('Restart at',{exact:true}).selectOption('verification');
  await page.getByRole('button',{name:'Retry selected stage',exact:true}).click();
  await expect(page.getByRole('button',{name:'Approve',exact:true})).toBeVisible();
  expect(page.url()).toBe(url);
  await expect(page.getByLabel('Generated code',{exact:true})).toContainText('return a + b');
  await page.getByRole('button',{name:'Approve',exact:true}).click();
  await expect(page.locator('.status')).toHaveText('Completed');
  await expect(page.getByRole('heading',{name:'Recover this run'})).toHaveCount(0);
});
