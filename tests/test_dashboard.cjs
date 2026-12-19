// Optional UI regression: npm install playwright and a Chromium browser.
const {chromium}=require('playwright');
const {mkdtempSync,writeFileSync,rmSync}=require('fs');
const {tmpdir}=require('os');const {join,resolve}=require('path');
const {spawn,execFileSync}=require('child_process');
const assert=require('assert');
(async()=>{
const root=mkdtempSync(join(tmpdir(),'qa-ui-')),script=resolve(__dirname,'../scripts/qa.py');
const python=process.env.PYTHON||'python3';
const qa=(...a)=>JSON.parse(execFileSync(python,[script,'--project',root,...a],{encoding:'utf8'}));
let server,browser;
try{
qa('init');qa('import-cases',resolve(__dirname,'../assets/templates/cases.json'));
server=spawn(python,[script,'--project',root,'serve','--port','0']);
const url=await new Promise((ok,no)=>{server.stdout.once('data',b=>ok(b.toString().trim()));server.stderr.once('data',b=>no(Error(b.toString())));server.once('exit',c=>no(Error('Server exited '+c)));setTimeout(()=>no(Error('server timeout')),5000).unref()});
browser=await chromium.launch({headless:true,...(process.env.CHROMIUM?{executablePath:process.env.CHROMIUM}:{}),args:['--no-sandbox']});
const page=await browser.newPage({locale:'zh-CN',viewport:{width:1440,height:1000}});const errors=[];page.on('pageerror',e=>errors.push(e.message));
await page.goto(url+'?lang=zh-CN');
await page.locator('#language').selectOption('en');
await page.getByRole('heading',{name:'Start a test cycle'}).waitFor();
await page.locator('#theme').selectOption('dark');
assert.equal(await page.locator('html').getAttribute('data-theme'),'dark');
await page.reload();
await page.getByRole('heading',{name:'Start a test cycle'}).waitFor();
assert.equal(await page.locator('html').getAttribute('lang'),'en');
assert.equal(await page.locator('html').getAttribute('data-theme'),'dark');
await page.locator('#language').selectOption('zh-CN');
await page.locator('#theme').selectOption('light');
await page.locator('#new').click();
await page.locator('#f-id').fill('UI-001');await page.locator('#f-title').fill('Cart UI Test');await page.locator('#f-target').fill('local-demo');await page.locator('#f-requirement').fill('AC-01: subtotal');await page.getByRole('button',{name:'保存'}).click();
await page.getByRole('button',{name:'关联用例'}).click();
await page.getByText('TC-CART-001 · P0').click();
await page.getByRole('button',{name:'保存'}).click();
await page.locator('#dialog').waitFor({state:'hidden'});
await page.locator('#rows tr').filter({hasText:'TC-CART-001'}).waitFor();
await page.locator('#language').selectOption('en');
await page.getByRole('tab',{name:'Test cases'}).waitFor();
await page.locator('td .badge.pending').filter({hasText:'Pending'}).waitFor();
await page.locator('#search').fill('TC-CART-001');
await page.locator('#select-all').check();
assert.match(await page.locator('#filter-info').innerText(),/Selected 1/);
await page.locator('#language').selectOption('zh-CN');
await page.getByText('已选 1',{exact:false}).waitFor();
assert.equal(await page.locator('#search').inputValue(),'TC-CART-001');
await page.locator('#select-all').uncheck();await page.locator('#search').fill('');
await page.locator('[data-tab="entries"]').focus();await page.keyboard.press('ArrowRight');
assert.equal(await page.locator('[data-tab="plan"]').getAttribute('aria-selected'),'true');
await page.locator('[data-tab="entries"]').click();
if(process.env.QA_SCREENSHOTS){await page.locator('#toast').waitFor({state:'hidden'});await page.screenshot({path:join(process.env.QA_SCREENSHOTS,'dashboard-zh.png'),fullPage:true,animations:'disabled'});await page.locator('#language').selectOption('en');await page.locator('#theme').selectOption('dark');await page.screenshot({path:join(process.env.QA_SCREENSHOTS,'dashboard-en-dark.png'),fullPage:true,animations:'disabled'});await page.locator('#language').selectOption('zh-CN');await page.locator('#theme').selectOption('light');}
await page.setViewportSize({width:390,height:844});
assert(await page.evaluate(()=>document.documentElement.scrollWidth<=window.innerWidth));
if(process.env.QA_SCREENSHOTS)await page.screenshot({path:join(process.env.QA_SCREENSHOTS,'dashboard-mobile.png'),fullPage:true,animations:'disabled'});
await page.setViewportSize({width:1440,height:1000});
const plan={objective:'fixture',scope:'fixture',build:'fixture build',strategy:'local simulation',test_data:'synthetic',environment_notes:'mock',out_of_scope:[],criteria:[{id:'AC-01',description:'subtotal fixture',required:true,impact:3,likelihood:3,risk_reason:'fixture'}],entry_checks:[{name:'fixture ready',ready:true,evidence:'local service ready'}],dimensions:{}};
for(const k of ['positive','negative','boundary','state','permissions','recovery','nonfunctional'])plan.dimensions[k]={disposition:k==='positive'?'covered':'not_applicable',cases:k==='positive'?['TC-CART-001']:[],reason:'synthetic fixture scope'};
const planFile=join(root,'plan.json');writeFileSync(planFile,JSON.stringify(plan));qa('set-plan','UI-001',planFile);qa('review-plan','UI-001','--notes','fixture plan reviewed');
await page.getByRole('row').filter({hasText:'TC-CART-001'}).getByRole('button',{name:'执行中'}).click();
await page.getByRole('button',{name:'保存'}).click();
await page.getByRole('row').filter({hasText:'TC-CART-001'}).getByRole('button',{name:'通过',exact:true}).click();
await page.locator('#f-actual').fill('Synthetic dashboard fixture: expected 53.');
await page.locator('#f-obs-1').fill('Fixture step one');await page.locator('#f-obs-2').fill('Fixture step two');
await page.getByRole('button',{name:'保存'}).click();
await page.locator('#error').filter({hasText:'Pass/fail requires actual result and existing evidence'}).waitFor();
// Synthetic UI fixture only: these are screenshots proving the manager's image workflow,
// not a real cart application or a claim of a product test.
for(let i=1;i<=2;i++){await page.screenshot({path:join(root,'.qa/cycles/UI-001/evidence/a1-'+i+'.png')});await page.locator('#f-ref-'+i).fill('cycles/UI-001/evidence/a1-'+i+'.png')}
await page.getByRole('button',{name:'保存'}).click();
await page.locator('#dialog').waitFor({state:'hidden'});
assert.equal(qa('view','UI-001').entries[0].status,'passed');
await page.getByRole('row').filter({hasText:'TC-CART-001'}).getByRole('button',{name:'详情'}).click();
await page.waitForFunction(()=>[...document.querySelectorAll('.evidence-img')].length===2&&[...document.querySelectorAll('.evidence-img')].every(i=>i.complete&&i.naturalWidth>0));
await page.locator('#cancel').click();
qa('status','UI-001','TC-CART-001','retest','--actual','new build');
await page.locator('td .badge.retest').waitFor();
qa('status','UI-001','TC-CART-001','running');
const a2=[];for(let n=1;n<=2;n++){const ref='cycles/UI-001/evidence/a2-'+n+'.png';await page.screenshot({path:join(root,'.qa',ref)});a2.push({step:n,observed:'fixture',ok:true,evidence:[ref]})}
const json=join(root,'assertions.json');writeFileSync(json,JSON.stringify(a2));qa('status','UI-001','TC-CART-001','passed','--actual','Fixture evidence after rebuild','--assertions-file',json,'--evidence',a2[0].evidence[0],'--evidence',a2[1].evidence[0]);
await page.locator('td .badge.passed').waitFor();
await page.getByRole('button',{name:'归档周期'}).click();await page.getByRole('button',{name:'保存'}).click();await page.locator('#dialog').waitFor({state:'hidden'});
assert.equal(qa('view','UI-001').cycle.phase,'closed');
const hub=spawn(python,[script,"hub","--port","0"]);
try{
 const hubUrl=await new Promise((ok,no)=>{hub.stdout.once("data",b=>ok(b.toString().trim()));hub.stderr.once("data",b=>no(Error(b.toString())));hub.once("exit",c=>no(Error("Hub exited "+c)));setTimeout(()=>no(Error("hub timeout")),5000).unref()});
 await page.goto(hubUrl+"?lang=en&theme=dark");
 await page.getByRole("heading",{name:"My test projects"}).waitFor();
 await page.locator(".project-card").filter({hasText:root}).waitFor();
 await page.locator("#search").fill("No-such-project-999");await page.getByText("No matching projects").waitFor();
 await page.locator("#search").fill("");await page.locator("#language").selectOption("zh-CN");
 await page.getByRole("heading",{name:"我的测试项目"}).waitFor();
 if(process.env.QA_SCREENSHOTS)await page.screenshot({path:join(process.env.QA_SCREENSHOTS,"hub-zh-dark.png"),fullPage:true,animations:'disabled'});
 await page.getByRole("button",{name:"打开看板"}).click();
 await page.locator("#workspace").waitFor();
 assert.equal(await page.locator("html").getAttribute("lang"),"zh-CN");
 assert.equal(await page.locator("html").getAttribute("data-theme"),"dark");
}finally{hub.kill()}
assert.deepEqual(errors,[]);
console.log('Dashboard UI, evidence validation, CLI-to-UI refresh and archive: PASS');
}finally{if(browser)await browser.close();if(server)server.kill();rmSync(root,{recursive:true,force:true})}
})().catch(e=>{console.error(e);process.exitCode=1});
