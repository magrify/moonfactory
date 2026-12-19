// In the production repository, wire the test IDs in START_HERE to the real controls.
// Run against a local or staging build in a fresh, signed out test context.
const {test,expect}=require('playwright/test');
const target=process.env.MOONFACTORY_TEST_URL || 'http://localhost:3000/';
const id=(page,key)=>page.getByTestId(key);
const press=async(page,key,mobile)=>mobile?id(page,key).tap():id(page,key).click();
const prompt=page=>id(page,'active-prompt');
const y=p=>p.evaluate(()=>window.scrollY);
async function inPlace(p,opener,panel,mobile) {
  const at=await y(p);
  await press(p,opener,mobile);
  const surface=id(p,panel);
  await expect(surface).toBeVisible();
  await expect(surface).toBeInViewport();
  await expect(id(p,'composer')).toBeVisible();
  await surface.getByRole('button',{name:/^(close|cancel|done)$/i}).first().click();
  await expect(surface).toBeHidden();
  await expect(id(p,'composer')).toBeInViewport();
  expect(Math.abs(await y(p)-at)).toBeLessThan(80);
}
for(const [width,height] of [[320,680],[393,852],[430,932],[489,827],[1363,936]]){
 const mobile=width<741;
 test.describe('composer '+width,()=>{
  test.use({viewport:{width,height},hasTouch:mobile});
  test.beforeEach(async({page})=>{
    await page.goto(target,{waitUntil:'domcontentloaded'});
    await expect(id(page,'composer')).toBeVisible();
    await expect(id(page,'choose-model')).toContainText(/Seedance/i,{timeout:15000});
  });
  test('mode switches keep the editor mounted and retain individual drafts',async({page:p})=>{
    const drafts={video:'A red balloon',image:'Ivory vase',audio:'Gentle rain'};
    const seen=new Set();
    for(const mode of ['video','image','audio','video','audio','image']){
      await press(p,'mode-'+mode,mobile);
      for(const key of Object.keys(drafts)) await expect(id(p,'mode-'+key)).toBeVisible();
      await expect(id(p,'composer')).toBeInViewport();
      await expect(prompt(p)).toBeEditable();
      await expect(prompt(p)).toBeInViewport();
      if(seen.has(mode)) await expect(prompt(p)).toHaveValue(drafts[mode]);
      else {
       seen.add(mode);
       await prompt(p).fill(drafts[mode]);
      }
    }
  });
  test('one action, no duplicate upload block, no overflow',async({page:p})=>{
    await expect(id(p,'generate')).toHaveCount(1);
    await expect(id(p,'generate')).toBeInViewport();
    await expect(id(p,'add-media')).toBeVisible();
    await expect(p.locator('#dropzone:visible,#lane-ref-image-zone:visible,#lane-ref-audio-zone:visible,#tray-btn:visible')).toHaveCount(0);
    expect(await p.evaluate(()=>document.documentElement.scrollWidth<=innerWidth+1)).toBe(true);
    const boxes=await Promise.all(['choose-model','add-media','settings','generate'].map(key=>id(p,key).boundingBox()));
    for(const [i,b] of boxes.entries()){
      expect(b).toBeTruthy();
      expect(b.x).toBeGreaterThanOrEqual(0);
      expect(b.x+b.width).toBeLessThanOrEqual(width+1);
      for(const other of boxes.slice(i+1)){
        expect(b.x+b.width<=other.x+1||other.x+other.width<=b.x+1||b.y+b.height<=other.y+1||other.y+other.height<=b.y+1).toBe(true);
      }
    }
  });
  test('plus opens the real chooser and cancellation allows another attempt',async({page:p})=>{
    await prompt(p).fill('Retain this prompt');
    for(let i=0;i<2;i++){
      const [picker]=await Promise.all([p.waitForEvent('filechooser',{timeout:5000}),press(p,'add-media',mobile)]);
      await picker.setFiles([]);
      await expect(prompt(p)).toHaveValue('Retain this prompt');
    }
  });
  test('model and settings open at the composer without jumping down the page',async({page:p})=>{
    await inPlace(p,'choose-model','model-panel',mobile);
    await inPlace(p,'settings','settings-panel',mobile);
    const old=p.locator('#model-group:visible,#model-search:visible,#model:visible,#resolution:visible,#aspect:visible,#prompt-draft-model:visible,#video-control-seed:visible');
    expect(await old.evaluateAll(nodes=>nodes.filter(n=>!n.closest('[data-testid="composer"]')).map(n=>n.id))).toEqual([]);
  });
  test('Surprise me changes only the prompt, then Undo restores the draft',async({page:p})=>{
    const model=await id(p,'choose-model').innerText(), settings=await id(p,'settings').innerText();
    await prompt(p).fill('My original draft');
    for(let i=0;i<2;i++){
      const previous=await prompt(p).inputValue();
      await press(p,'surprise',mobile);
      await expect(prompt(p)).not.toHaveValue(previous);
      await expect(prompt(p)).not.toHaveValue('');
      await expect(id(p,'choose-model')).toHaveText(model);
      await expect(id(p,'settings')).toHaveText(settings);
      if(i===0){await press(p,'undo-surprise',mobile);await expect(prompt(p)).toHaveValue(previous)}
    }
  });
 });
}
