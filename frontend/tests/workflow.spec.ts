import {test, expect} from '@playwright/test';

test('React → FastAPI persisted workflow and review', async ({page, request})=>{
  await page.goto('/');
  await page.getByRole('button',{name:'Run Foundry'}).click();
  await expect(page.getByText('Describe the requirement in at least 20 characters.')).toBeVisible();
  const before=await (await request.get('/api/test/stats')).json();
  async function submit(description:string){
    await page.goto('/');
    await page.getByLabel('Coding requirement',{exact:true}).fill(description);
    await page.getByLabel('Acceptance criteria',{exact:false}).fill('Return the input plus one.');
    await page.getByRole('button',{name:'Run Foundry'}).dblclick();
    await expect(page).toHaveURL(/\/runs\/[0-9a-f-]+$/);
    return page.url().split('/').pop()!;
  }
  const approved=await submit('Implement an integer increment function.');
  await expect(page.getByRole('button',{name:'Approve',exact:true})).toBeVisible();
  await expect(page.getByLabel('Generated code',{exact:true})).toContainText('return x + 1');
  for (const width of [1440,390]) {
    await page.setViewportSize({width,height:900});
    expect(await page.evaluate(()=>document.documentElement.scrollWidth<=window.innerWidth)).toBe(true);
    await page.screenshot({path:`test-results/workspace-${width}.png`,fullPage:true});
  }
  await page.reload();
  await expect(page.getByRole('button',{name:'Approve',exact:true})).toBeVisible();
  expect((await (await request.get('/api/test/stats')).json()).run).toBe(before.run+1);
  await page.getByRole('button',{name:'Approve',exact:true}).click();
  await expect(page.locator('.status')).toHaveText('Completed');
  await page.getByRole('button',{name:'Open by request ID'}).click();
  await page.getByLabel('Request ID',{exact:true}).fill(approved);
  await page.getByRole('button',{name:'Open run',exact:true}).click();
  await expect(page.locator('.status')).toHaveText('Completed');
  const rejected=await submit('Implement a second integer increment function.');
  await expect(page.getByRole('button',{name:'Reject',exact:true})).toBeVisible();
  await page.getByRole('button',{name:'Reject',exact:true}).click();
  await expect(page.locator('.status')).toHaveText('Failed');
  const repeated=await request.post(`/api/runs/${rejected}/review`,{data:{approved:true}});
  expect(repeated.status()).toBe(409);
  await page.goto('/runs/00000000-0000-4000-8000-000000000000');
  await expect(page.getByRole('alert')).toContainText('No checkpoint');
  await submit('FAIL generation of an integer increment function.');
  await expect(page.locator('.status')).toHaveText('Failed');
  await expect(page.locator('.stages .current')).toContainText('Architecture');
  await expect(page.locator('body')).not.toContainText('fixture-private-value');
});

for(const width of [1440,390]){
  test(`layout at ${width}px`,async({page})=>{
    await page.setViewportSize({width,height:900});
    await page.goto('/');
    await expect(page.getByRole('heading',{name:'What should we build?'})).toBeVisible();
    expect(await page.evaluate(()=>document.documentElement.scrollWidth<=window.innerWidth)).toBe(true);
    await page.screenshot({path:`test-results/new-run-${width}.png`,fullPage:true});
  });
}
