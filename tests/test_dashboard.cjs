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
const page=await browser.newPage();const errors=[];page.on('pageerror',e=>errors.push(e.message));
await page.goto(url);
await page.getByRole('button',{name:'新周期'}).click();
await page.locator('#f-id').fill('UI-001');await page.locator('#f-title').fill('Cart UI Test');await page.locator('#f-target').fill('local-demo');await page.locator('#f-requirement').fill('AC-01: subtotal');await page.getByRole('button',{name:'保存'}).click();
await page.getByRole('button',{name:'关联用例'}).click();
await page.getByText('TC-CART-001 · P0').click();
await page.getByRole('button',{name:'保存'}).click();
await page.locator('#dialog').waitFor({state:'hidden'});
const plan={objective:'fixture',scope:'fixture',build:'fixture build',strategy:'local simulation',test_data:'synthetic',environment_notes:'mock',out_of_scope:[],criteria:[{id:'AC-01',description:'subtotal fixture',required:true,impact:3,likelihood:3,risk_reason:'fixture'}],entry_checks:[{name:'fixture ready',ready:true,evidence:'local service ready'}],dimensions:{}};
for(const k of ['positive','negative','boundary','state','permissions','recovery','nonfunctional'])plan.dimensions[k]={disposition:k==='positive'?'covered':'not_applicable',cases:k==='positive'?['TC-CART-001']:[],reason:'synthetic fixture scope'};
const planFile=join(root,'plan.json');writeFileSync(planFile,JSON.stringify(plan));qa('set-plan','UI-001',planFile);qa('review-plan','UI-001','--notes','fixture plan reviewed');
await page.getByRole('row').filter({hasText:'TC-CART-001'}).getByRole('button',{name:'执行中'}).click();
await page.getByRole('button',{name:'保存'}).click();
await page.getByRole('row').filter({hasText:'TC-CART-001'}).getByRole('button',{name:'通过',exact:true}).click();
await page.locator('#f-actual').fill('Synthetic dashboard fixture: expected 53.');
await page.locator('#f-obs-1').fill('Fixture step one');await page.locator('#f-obs-2').fill('Fixture step two');
await page.getByRole('button',{name:'保存'}).click();
await page.getByText('Evidence files required').waitFor();
// Synthetic UI fixture only: these are screenshots proving the manager's image workflow,
// not a real cart application or a claim of a product test.
for(let i=1;i<=2;i++){await page.screenshot({path:join(root,'.qa/cycles/UI-001/evidence/a1-'+i+'.png')});await page.locator('#f-ref-'+i).fill('cycles/UI-001/evidence/a1-'+i+'.png')}
await page.getByRole('button',{name:'保存'}).click();
await page.locator('#dialog').waitFor({state:'hidden'});
assert.equal(qa('view','UI-001').entries[0].status,'passed');
qa('status','UI-001','TC-CART-001','retest','--actual','new build');
await page.locator('td .badge.retest').waitFor();
qa('status','UI-001','TC-CART-001','running');
const a2=[];for(let n=1;n<=2;n++){const ref='cycles/UI-001/evidence/a2-'+n+'.png';await page.screenshot({path:join(root,'.qa',ref)});a2.push({step:n,observed:'fixture',ok:true,evidence:[ref]})}
const json=join(root,'assertions.json');writeFileSync(json,JSON.stringify(a2));qa('status','UI-001','TC-CART-001','passed','--actual','Fixture evidence after rebuild','--assertions-file',json,'--evidence',a2[0].evidence[0],'--evidence',a2[1].evidence[0]);
await page.locator('td .badge.passed').waitFor();
await page.getByRole('button',{name:'归档周期'}).click();await page.getByRole('button',{name:'保存'}).click();await page.locator('#dialog').waitFor({state:'hidden'});
assert.equal(qa('view','UI-001').cycle.phase,'closed');
assert.deepEqual(errors,[]);
console.log('Dashboard UI, evidence validation, CLI-to-UI refresh and archive: PASS');
}finally{if(browser)await browser.close();if(server)server.kill();rmSync(root,{recursive:true,force:true})}
})().catch(e=>{console.error(e);process.exitCode=1});
