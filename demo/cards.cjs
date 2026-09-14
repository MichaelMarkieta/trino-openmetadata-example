const escape = (text) => String(text).replace(/[&<>"']/g, c => ({'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;',"'":'&#39;'}[c]));

function frame(content) {
  return `<!doctype html><html><head><meta charset="utf-8"><style>
  *{box-sizing:border-box}body{margin:0;background:#0b1628;color:#f1f6ff;font-family:Ubuntu,'DejaVu Sans',sans-serif}
  main{height:820px;padding:64px 78px;position:relative;overflow:hidden;background:radial-gradient(ellipse at 95% 0%,#15385b 0,transparent 55%)}
  .eyebrow{font-size:19px;letter-spacing:3px;text-transform:uppercase;color:#66e1ce;font-weight:600}
  h1{font-size:76px;line-height:1.1;letter-spacing:-2px;margin:35px 0 28px;font-weight:700}
  h2{font-size:43px;letter-spacing:-1px;margin:22px 0 36px}p{font-size:28px;line-height:1.55;color:#b9c9dd;margin:0}
  .accent{color:#66e1ce}.muted{color:#8ca3bf}.pills{display:flex;gap:16px;margin-top:36px}.pill{font-size:20px;border:1px solid #36526f;padding:13px 21px;border-radius:99px;color:#dce9f8}
  .footer{position:absolute;left:78px;bottom:50px;color:#839bb7;font-size:19px;letter-spacing:.4px}
  .diagram{display:flex;align-items:center;gap:28px;margin-top:55px}.sources{display:grid;gap:22px;width:330px}
  .node{border:1px solid #385770;border-radius:18px;padding:28px;background:#11233a;min-width:250px}
  .node b{display:block;font-size:30px;margin:10px 0}.node small{font-size:18px;color:#93adc9}.node code{font-size:19px;color:#c9d8e8}
  .arrow{font-size:44px;color:#66e1ce}.gold{border-color:#cfab63;background:#292a28}.meta{margin-top:34px;border:1px solid #467ecc;background:#122847;padding:23px 30px;border-radius:16px;font-size:23px;color:#c3d9f7}
  .terminal{background:#080f1c;border:1px solid #31445e;border-radius:15px;overflow:hidden;margin-top:22px;box-shadow:0 16px 45px #0004}
  .bar{display:flex;align-items:center;gap:9px;background:#15233a;padding:16px 23px;color:#9fb3ce;font-size:17px}.dot{width:11px;height:11px;border-radius:50%;background:#61768e}.bar span:last-child{margin-left:15px}
  .terminal section{padding:24px 29px}.command{font:22px/1.5 'DejaVu Sans Mono',monospace;color:#75e8d3;white-space:pre-wrap;margin:0 0 16px}
  pre{font:22px/1.55 'DejaVu Sans Mono',monospace;margin:0;color:#e1eaf6;white-space:pre-wrap}.note{font-size:21px;color:#95aec9;margin-top:18px}
  .result{display:flex;gap:22px;margin-top:33px}.metric{background:#102c32;border:1px solid #296e64;border-radius:16px;flex:1;padding:25px 30px}.metric strong{font-size:44px;color:#78e8d4;display:block}.metric span{font-size:20px;color:#b7d6d4}
  .steps{display:grid;gap:20px;margin-top:40px}.step{font-size:30px;padding:22px 28px;border:1px solid #324d68;border-radius:14px;background:#10223a}.step code{color:#75e8d3;font-size:27px}
  </style></head><body><main>${content}</main></body></html>`;
}

exports.title = () => frame(`<div class="eyebrow">A working data platform demo</div><h1>MySQL + PostgreSQL<br><span class="accent">to Iceberg with Trino</span></h1><p>Follow the data. Trace the lineage.<br>Watch quality checks detect a source defect.</p><div class="pills"><span class="pill">OpenMetadata</span><span class="pill">SQL lineage</span><span class="pill">Data contracts</span></div><div class="footer">Local Docker lab · Synthetic retail data · Captioned walkthrough</div>`);
exports.architecture = () => frame(`<div class="eyebrow">01 / How the lab works</div><h2>Two operational sources. One SQL engine.</h2><div class="diagram"><div class="sources"><div class="node"><small>RAW ORDERS</small><b>MySQL</b><code>commerce.orders</code></div><div class="node"><small>RAW CUSTOMERS</small><b>PostgreSQL</b><code>crm.customers</code></div></div><div class="arrow">→</div><div class="node"><small>FEDERATED SQL</small><b>Trino</b><code>Join → aggregate</code></div><div class="arrow">→</div><div class="node gold"><small>PERSISTENT GOLD</small><b>Apache Iceberg</b><code>orders_enriched<br>daily_revenue</code><p style="font-size:18px;margin-top:18px">Parquet files in MinIO</p></div></div><div class="meta"><b>OpenMetadata</b> &nbsp; discovers tables · profiles data · runs tests · captures SQL lineage</div><div class="footer">Gold refreshes in explicit batches. New source writes wait for the next transformation.</div>`);
exports.terminal = ({kicker,title,command,output,note='',metrics=[]}) => frame(`<div class="eyebrow">${escape(kicker)}</div><h2>${escape(title)}</h2><div class="terminal"><div class="bar"><span class="dot"></span><span class="dot"></span><span class="dot"></span><span>Recorded CLI output · trino-openmetadata-example</span></div><section><div class="command">$ ${escape(command)}</div><pre>${escape(output)}</pre></section></div>${note?`<div class="note">${escape(note)}</div>`:''}${metrics.length?`<div class="result">${metrics.map(([v,l])=>`<div class="metric"><strong>${escape(v)}</strong><span>${escape(l)}</span></div>`).join('')}</div>`:''}`);
exports.outro = () => frame(`<div class="eyebrow">Run the same lab</div><h1 style="font-size:63px">From source writes<br>to <span class="accent">observable gold data.</span></h1><div class="steps"><div class="step"><code>python3 lab.py up</code> &nbsp; Start the services</div><div class="step"><code>python3 lab.py demo</code> &nbsp; Build and validate the baseline</div><div class="step"><code>python3 lab.py verify --state baseline</code></div></div><div class="footer">Trino 483 · OpenMetadata 2.0.1 · All amounts in SGD · Full batch refresh</div>`);
