// Record the real browser UI and freshly executed lab commands. Long waits are
// outside the selected scenes. This resets this lab's synthetic fixture data.
const {chromium} = require('playwright');
const {execFile} = require('node:child_process');
const {promisify} = require('node:util');
const fs = require('node:fs');
const path = require('node:path');
const cards = require('./cards.cjs');
const exec = promisify(execFile);
const ROOT = path.resolve(__dirname, '..');
const CAPTURE = path.join(ROOT, '.runtime/video-captures');
const BASE = 'http://127.0.0.1:8585';
const GOLD = 'trino_federation.iceberg.gold.orders_enriched';
const REVENUE = 'trino_federation.iceberg.gold.daily_revenue';
const manifest = {recordedAt: new Date().toISOString(), scenes: [], commands: [], states: {}};
let page, context, browser, t0;
const sleep = ms => new Promise(resolve => setTimeout(resolve, ms));
fs.mkdirSync(CAPTURE, {recursive:true});

async function command(label, executable, args) {
  console.log('RUN', label);
  try {
    const result = await exec(executable, args, {cwd:ROOT, maxBuffer:20*1024*1024});
    fs.writeFileSync(path.join(CAPTURE, label+'.log'), result.stdout+result.stderr);
    manifest.commands.push({label, executable, args, exitCode:0});
    return result.stdout.trim();
  } catch(error) {
    fs.writeFileSync(path.join(CAPTURE, label+'.log'), (error.stdout||'')+(error.stderr||''));
    throw error;
  }
}
const lab = (label, ...args) => command(label,'python3',['lab.py',...args]);
const trino = (label, sql) => command(label,'docker',['compose','exec','-T','trino','trino','--user','demo','--output-format','ALIGNED','--execute',sql]);
const totalsSQL = fs.readFileSync(path.join(ROOT,'sql/totals.sql'),'utf8');
async function verify(label,state) {
  const output=await lab(label,'verify','--state',state);
  manifest.states[label]=JSON.parse(fs.readFileSync(path.join(ROOT,'.runtime','federation-'+state+'.json')));
  return output.split('\n').filter(line=>line.startsWith('PASS:')).join('\n');
}
async function cursor() {
  await page.evaluate(() => {
    if(document.getElementById('demo-pointer')) return;
    const dot=document.createElement('div'); dot.id='demo-pointer';
    dot.style.cssText='position:fixed;top:0;left:0;width:16px;height:16px;border:2px solid white;border-radius:50%;background:#1578e8;box-shadow:0 0 0 2px #1578e880;z-index:2147483647;pointer-events:none;transform:translate(-40px,-40px)';
    document.body.append(dot);
    document.addEventListener('mousemove', e=>{dot.style.transform=`translate(${e.clientX-8}px,${e.clientY-8}px)`});
    document.addEventListener('mousedown', ()=>dot.animate([{boxShadow:'0 0 0 0 #1578e888'},{boxShadow:'0 0 0 22px #1578e800'}],{duration:500}));
  });
}
async function click(locator) {
  await locator.waitFor({state:'visible'});
  const box=await locator.boundingBox();
  if(box) await page.mouse.move(box.x+box.width/2,box.y+box.height/2,{steps:20});
  await sleep(250); await locator.click(); await sleep(900);
}
async function show(html) { await page.setContent(html); await cursor(); await sleep(250); }
async function go(suffix) {
  await page.goto(BASE+suffix,{waitUntil:'domcontentloaded'});
  await page.getByTestId('dropdown-profile').waitFor();
  await sleep(1600); await cursor();
}
async function scene(id,chapter,duration,captions,action=async()=>{}) {
  console.log('SCENE',id);
  const start=(Date.now()-t0)/1000;
  await action();
  await sleep(Math.max(0,duration*1000-(Date.now()-t0-start*1000)));
  const actual=(Date.now()-t0)/1000-start;
  manifest.scenes.push({id,chapter,start,duration:actual,captions});
  await page.screenshot({path:path.join(CAPTURE,id+'.png')});
  fs.writeFileSync(path.join(CAPTURE,'manifest.json'),JSON.stringify(manifest,null,2));
}
async function fitLineage() {
  await click(page.getByTestId('fit-screen'));
  await click(page.getByRole('menuitem',{name:'Fit to screen',exact:true}));
}
async function contractQuality() {
  await go('/table/'+GOLD+'/contract');
  await page.getByText('Quality Status :',{exact:true}).scrollIntoViewIfNeeded();
  await sleep(800);
}

(async()=>{
  await verify('baseline','baseline');
  const baselineTotals=await trino('baseline-totals',totalsSQL);
  browser=await chromium.launch({headless:true, ...(process.env.DEMO_CHROMIUM?{executablePath:process.env.DEMO_CHROMIUM}:{}), args:['--no-sandbox']});
  context=await browser.newContext({viewport:{width:1600,height:820},deviceScaleFactor:1,recordVideo:{dir:CAPTURE,size:{width:1600,height:820}}});
  t0=Date.now(); page=await context.newPage(); page.setDefaultTimeout(20000);
  // Sign in before the selected scenes; credentials never appear in the edit.
  await page.goto(BASE+'/signin',{waitUntil:'domcontentloaded'});
  await page.getByPlaceholder('Email',{exact:true}).fill('admin@open-metadata.org');
  await page.getByPlaceholder('Password',{exact:true}).fill('admin');
  await page.getByRole('button',{name:'Sign In',exact:true}).click();
  await page.waitForURL(url=>!url.pathname.includes('signin'));
  await sleep(1300);

  await show(cards.title());
  await scene('01-title','MySQL + PostgreSQL → Iceberg',10,[
    'Build persistent Iceberg tables from two operational databases, using Trino.',
    'Then use OpenMetadata to explore lineage, data quality, and contracts.']);
  await page.screenshot({path:path.join(__dirname,'thumbnail.png')});
  await show(cards.architecture());
  await scene('02-architecture','Architecture',18,[
    'MySQL stores orders. PostgreSQL stores customer records.',
    'Trino joins both sources and writes two Iceberg gold tables to MinIO.',
    'OpenMetadata discovers these assets through a single Trino service.']);
  await show(cards.terminal({kicker:'02 / Start with a passing baseline',title:'Six orders. SGD 430 in completed revenue.',command:'docker compose exec trino trino --file /lab/sql/totals.sql',output:baselineTotals,note:'Counts and totals above are fresh output from the running Trino instance.',metrics:[['6','source orders'],['6','gold orders'],['SGD 430','completed revenue']]}));
  await scene('03-baseline','Baseline data',15,[
    'The baseline has six orders. Four completed orders contribute SGD 430.',
    'Pending and cancelled orders do not contribute to recognized revenue.']);

  await go('/table/'+GOLD);
  await scene('04-discovery','Explore the gold table',16,[
    'The enriched orders table is an Iceberg asset, owned by Analytics Producers.',
    'Its customer name and country come from PostgreSQL. Email stays out of gold.'
  ],async()=>{await sleep(5000);await page.mouse.move(850,690);await page.mouse.wheel(0,390);await sleep(1600);});
  await go('/table/'+REVENUE);
  await click(page.getByText('Retail Gold Revenue',{exact:true}));
  await click(page.getByRole('tab',{name:/^Assets/}));
  await scene('05-product','The revenue data product',14,[
    'Retail Gold Revenue groups the two consumption tables for discovery.',
    'Its asset list also includes the four quality tests associated with enriched orders.'
  ]);

  await go('/table/'+REVENUE+'/lineage');
  await click(page.getByTestId('full-screen'));
  await fitLineage();
  await scene('06-table-lineage','Trace revenue back to its sources',18,[
    'Revenue comes from enriched orders, which joins MySQL orders to PostgreSQL customers.',
    'These three dependency edges come from transformation SQL actually executed by Trino.'
  ],async()=>{await page.mouse.move(660,420,{steps:30});await sleep(4000);await page.mouse.move(1120,420,{steps:30});});
  await scene('07-column-lineage','Follow the columns',20,[
    'Turn on the column layer to inspect how source fields feed the gold outputs.',
    'The amount column feeds SUM(amount) → revenue. The order ID feeds the completed count.'
  ],async()=>{
    await click(page.getByTestId('lineage-layer-btn'));
    await click(page.getByRole('button',{name:'Column',exact:true}));
    await page.keyboard.press('Escape');
    await click(page.getByTestId('fit-screen'));
    await click(page.getByRole('menuitem',{name:'Rearrange Nodes',exact:true}));
    await fitLineage();
  });

  await go('/table/'+GOLD+'/profiler');
  await scene('08-profile','Profile the materialized data',12,[
    'The profiler reads the Iceberg table through Trino: six rows and seven columns.',
    'This is table profiling; infrastructure monitoring is a separate concern.'
  ]);
  await go('/table/'+GOLD+'/profiler/data-quality');
  await scene('09-quality-baseline','Four quality checks pass',14,[
    'Order IDs must be unique, customer IDs and countries present, and amounts within range.',
    'All four checks pass against the baseline gold snapshot.'
  ],async()=>{await sleep(5000);await page.mouse.move(1050,700);await page.mouse.wheel(0,250);});
  await contractQuality();
  await scene('10-contract-baseline','A contract on enriched orders',16,[
    'The contract combines seven schema fields, an ownership rule, and four quality tests.',
    'Its schema, semantics, and quality components all pass.'
  ]);

  await lab('add-new-order','new-order');
  const before=await trino('new-order-before-refresh',totalsSQL);
  await show(cards.terminal({kicker:'03 / Native source write',title:'A new order arrives. Gold has not refreshed.',command:'python3 lab.py new-order\n$ docker compose exec trino trino --file /lab/sql/totals.sql',output:before,note:'Native MySQL write: order 108, completed, amount SGD 25.',metrics:[['7','MySQL orders'],['6','Iceberg orders'],['SGD 430','gold revenue before refresh']]}));
  await scene('11-new-before','A source write is not a gold refresh',14,[
    'A native MySQL application write adds order 108 for SGD 25.',
    'MySQL now has seven orders. Gold still has six and still totals SGD 430.'
  ]);
  await lab('refresh-new-order','refresh');
  await verify('updated','updated');
  const after=await trino('new-order-after-refresh',totalsSQL);
  await show(cards.terminal({kicker:'04 / Batch refresh',title:'The new order reaches persistent gold.',command:'python3 lab.py refresh\n$ docker compose exec trino trino --file /lab/sql/totals.sql',output:after,note:'verify --state updated passed: data, Iceberg files, lineage, profiling, quality, and contract.',metrics:[['7','gold orders'],['SGD 455','completed revenue'],['4 / 4','quality checks pass']]}));
  await scene('12-new-after','Refresh publishes the new order',16,[
    'Refresh reruns the transformations and OpenMetadata workflows. Waiting time is edited out.',
    'Gold now has seven orders and SGD 455 revenue. All four tests and the contract pass.'
  ]);

  await lab('reset-before-defect','demo');
  await verify('reset-baseline','baseline');
  await lab('add-source-defect','break-quality');
  const defect=await trino('defect-source-row','SELECT order_id, customer_id, amount, status FROM mysql.commerce.orders WHERE order_id = 107');
  await show(cards.terminal({kicker:'05 / A cross-system source defect',title:'Unknown customer. Negative amount.',command:'python3 lab.py break-quality',output:'Follow-up Trino query: MySQL order 107\n\n'+defect,note:'The baseline was restored before this event. Gold is unchanged until refresh.'}));
  await scene('13-defect-before','Introduce a source defect',14,[
    'After resetting the baseline, add order 107: customer 999 and amount minus SGD 10.',
    'The customer does not exist in PostgreSQL. The left join will preserve the defective order.'
  ]);
  await lab('refresh-source-defect','refresh');
  await verify('broken','broken');
  await go('/table/'+GOLD+'/profiler/data-quality');
  await scene('14-quality-failed','The defect reaches gold',18,[
    'After refresh, country-required and amount-range tests fail. Two other tests still pass.',
    'The defect has been published: gold revenue is now SGD 420.'
  ],async()=>{await sleep(6000);await page.mouse.move(1060,700);await page.mouse.wheel(0,260);});
  await contractQuality();
  await scene('15-contract-failed','The contract detects the failure',16,[
    'Schema and ownership still pass, but the quality expectations fail: two of four tests.',
    'This lab detects published bad data. A publication gate is not implemented.'
  ]);

  await lab('restore-baseline','demo');
  const recovered=await verify('recovered','baseline');
  await show(cards.terminal({kicker:'06 / Repair and recover',title:'Restore the sources. Refresh. Verify.',command:'python3 lab.py demo\n$ python3 lab.py verify --state baseline',output:recovered.replace(', Iceberg files,',',\nIceberg files,').replace(', quality,',',\nquality,'),metrics:[['6','gold orders'],['SGD 430','baseline revenue'],['4 / 4','quality checks pass']]}));
  await scene('16-recovery','Restore a passing baseline',14,[
    'Demo resets the synthetic source data and runs the complete pipeline again.',
    'The baseline is restored: six orders, SGD 430 revenue, and all checks passing.'
  ]);
  await go('/table/'+GOLD+'/profiler/data-quality');
  await scene('17-quality-recovered','Passing checks are recorded again',12,[
    'OpenMetadata now shows four successful checks on the recovered gold table.',
    'The existing contract also records a new successful validation.'
  ],async()=>{await page.mouse.move(1060,700);await page.mouse.wheel(0,220);});
  await show(cards.outro());
  await scene('18-outro','Run the lab yourself',12,[
    'Start with lab.py up, run lab.py demo, then verify the baseline.',
    'Explore the data product, follow its lineage, and repeat the source-change scenarios.'
  ]);

  manifest.elapsedRawSeconds=(Date.now()-t0)/1000;
  manifest.rawVideo=await page.video().path();
  await context.close(); await browser.close();
  fs.writeFileSync(path.join(CAPTURE,'manifest.json'),JSON.stringify(manifest,null,2));
  fs.writeFileSync(path.join(__dirname,'recording-evidence.json'),JSON.stringify({recordedAt:manifest.recordedAt,commands:manifest.commands,states:Object.fromEntries(Object.entries(manifest.states).map(([k,v])=>[k,{state:v.state,checkedAtEpochSeconds:v.checkedAtEpochSeconds,goldOrderCount:v.goldOrderCount,revenueSGD:v.revenueSGD,quality:v.quality,contract:v.contract.contractExecutionStatus}]))},null,2));
  console.log('RECORDING COMPLETE',manifest.rawVideo);
})().catch(async error=>{
  console.error(error);
  if(page) await page.screenshot({path:path.join(CAPTURE,'recording-error.png')}).catch(()=>{});
  if(context) {manifest.rawVideo=await page.video().path().catch(()=>null);await context.close().catch(()=>{});}
  if(browser) await browser.close().catch(()=>{});
  fs.writeFileSync(path.join(CAPTURE,'manifest.json'),JSON.stringify(manifest,null,2));
  if(manifest.commands.some(item=>item.label==='add-new-order')) {
    await lab('restore-after-recording-error','demo').catch(error=>console.error('Recovery failed:',error.message));
  }
  process.exitCode=1;
});
