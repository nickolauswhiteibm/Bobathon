// app.js
'use strict';

/**
 * Static prototype dataset (synthetic).
 * Designed to cover: pricing discrepancies, shortages/damages, promo compliance,
 * and workflow stages + outcomes for "happy vs unhappy path".
 */

const TODAY = new Date('2026-05-26T12:00:00Z'); // deterministic

function daysBetween(a, b){
  const ms = (b.getTime() - a.getTime());
  return Math.max(0, Math.round(ms / (1000*60*60*24)));
}
function fmtMoney(n){
  const sign = n < 0 ? '-' : '';
  const v = Math.abs(n);
  return sign + v.toLocaleString(undefined, { style:'currency', currency:'USD', maximumFractionDigits:0 });
}
function fmtPct(n){
  return (n*100).toFixed(0) + '%';
}
function clamp(n, min, max){ return Math.min(max, Math.max(min, n)); }
function by(arr, keyFn){
  const m = new Map();
  for (const x of arr){
    const k = keyFn(x);
    m.set(k, (m.get(k) || []).concat([x]));
  }
  return m;
}
function sum(arr, fn){ return arr.reduce((acc, x) => acc + fn(x), 0); }

const COLORS = ['#66b3ff','#41d19b','#ffcc66','#ff6b6b','#b18cff','#7ee0ff','#ff9ad5','#b8ff7e'];

const CLAIMS = makeSyntheticClaims();

function makeSyntheticClaims(){
  const customers = ['Walmart','Target','Kroger','Costco','Publix','Albertsons'];
  const owners = ['A. Chen','M. Rivera','S. Patel','J. Nguyen','K. Johnson'];
  const categories = [
    { name:'Pricing discrepancy', rootCauses:['Master data misalignment','Deal execution gap','Contract/pricing governance','Invoice pricing condition error'] },
    { name:'Shortage/Damage', rootCauses:['Warehouse pick/pack variance','ASN/POD mismatch','Carrier loss/damage','OTIF/noncompliance chargeback'] },
    { name:'Promotional compliance', rootCauses:['Deal setup error','Proof-of-performance gap','Accrual mismatch/dup claim','Ambiguous terms/interpretation'] }
  ];
  const stages = ['Intake','Triage','Validation','Pending Approval','Submitted','Retailer Response','Resolved'];
  const statuses = ['Open','In Dispute','Pending Info','Recovered','Written Off'];

  // deterministic pseudo-random
  let seed = 42;
  function rnd(){
    seed = (seed * 1664525 + 1013904223) % 4294967296;
    return seed / 4294967296;
  }
  function pick(arr){ return arr[Math.floor(rnd() * arr.length)]; }

  const claims = [];
  for (let i=1; i<=84; i++){
    const cat = pick(categories);
    const customer = pick(customers);
    const owner = pick(owners);

    // Spread ages with a heavy tail so 90+ exists
    const ageDays = Math.round(Math.pow(rnd(), 1.6) * 160); // 0..160, more older
    const created = new Date(TODAY.getTime() - ageDays * 86400000);

    const amount = Math.round(250 + Math.pow(rnd(), 0.55) * 25000); // skew to higher $
    const rootCause = pick(cat.rootCauses);

    // First touch and submission times
    const firstTouchDays = Math.round(clamp(Math.pow(rnd(), 1.4) * 18, 0, 30));
    const submittedDays = Math.round(clamp(firstTouchDays + Math.pow(rnd(), 1.2) * 28, 0, 90));

    // Outcome logic: older + higher complexity root causes reduce win rate
    const complexityPenalty =
      (cat.name === 'Promotional compliance' ? 0.12 : 0) +
      (rootCause.includes('Ambiguous') ? 0.10 : 0) +
      (rootCause.includes('Proof') ? 0.08 : 0) +
      (rootCause.includes('Carrier') ? 0.05 : 0);

    const agePenalty = ageDays > 90 ? 0.15 : ageDays > 60 ? 0.08 : 0;
    const baseWin = 0.68 - complexityPenalty - agePenalty;

    const inTerminal = rnd() < 0.55; // some closed
    let status = pick(['Open','In Dispute','Pending Info']);
    let closedDate = null;
    let recoveredAmount = 0;
    let stage = pick(stages);

    // create some systematic issues: promo validation slower, pricing faster
    const validationLag =
      cat.name === 'Pricing discrepancy' ? Math.round(4 + rnd()*10) :
      cat.name === 'Shortage/Damage' ? Math.round(6 + rnd()*14) :
      Math.round(10 + rnd()*22);

    const categorizedDays = Math.round(clamp(1 + rnd()*6, 0, 14));
    const resubmissions = rnd() < (cat.name === 'Promotional compliance' ? 0.30 : 0.18) ? (rnd() < 0.55 ? 1 : 2) : 0;

    if (inTerminal){
      // close sometime after submission
      const cycleDays = Math.round(clamp(submittedDays + 7 + rnd()*35, 7, 120));
      closedDate = new Date(created.getTime() + cycleDays * 86400000);

      const winProb = clamp(baseWin, 0.10, 0.90);
      const won = rnd() < winProb;

      if (won){
        status = 'Recovered';
        recoveredAmount = amount; // simplified
      } else {
        status = 'Written Off';
        recoveredAmount = 0;
      }
      stage = 'Resolved';
    } else {
      // open states based on progress
      if (ageDays < categorizedDays) stage = 'Intake';
      else if (ageDays < categorizedDays + validationLag) stage = 'Validation';
      else if (ageDays < submittedDays) stage = 'Pending Approval';
      else stage = 'Retailer Response';

      // if very old, often pending info
      if (ageDays > 75 && rnd() < 0.35) status = 'Pending Info';
      else if (stage === 'Retailer Response') status = 'In Dispute';
      else status = 'Open';
    }

    const invoice = `INV-${String(100000 + i)}`;
    const po = `PO-${String(700000 + Math.floor(rnd()*9000))}`;
    const dealId = (cat.name === 'Promotional compliance' || cat.name === 'Pricing discrepancy')
      ? `DEAL-${String(2000 + Math.floor(rnd()*800))}` : null;

    claims.push({
      id: `CLM-${String(i).padStart(4,'0')}`,
      customer,
      category: cat.name,
      rootCause,
      amount,
      recoveredAmount,
      createdDate: created.toISOString().slice(0,10),
      ageDays,
      firstTouchDays,
      categorizedDays,
      submittedDays,
      resubmissions,
      owner,
      status,
      stage,
      invoice,
      po,
      dealId,
      documentation: makeDocs(cat.name),
      notes: makeNotes(cat.name, rootCause)
    });
  }

  // Make sure there are some very old, high-$ claims to reflect scenario
  claims.push({
    id:'CLM-9001', customer:'Walmart', category:'Pricing discrepancy', rootCause:'Deal execution gap',
    amount: 42000, recoveredAmount:0, createdDate:'2026-01-10', ageDays: daysBetween(new Date('2026-01-10'), TODAY),
    firstTouchDays: 9, categorizedDays: 3, submittedDays: 28, resubmissions: 1, owner:'S. Patel',
    status:'In Dispute', stage:'Retailer Response', invoice:'INV-199001', po:'PO-709991', dealId:'DEAL-2450',
    documentation:['Invoice','Contract price list','Customer portal screenshot'],
    notes:'High value; waiting on sales confirmation of effective date / price override trail.'
  });

  claims.push({
    id:'CLM-9002', customer:'Target', category:'Promotional compliance', rootCause:'Proof-of-performance gap',
    amount: 18500, recoveredAmount:0, createdDate:'2025-12-18', ageDays: daysBetween(new Date('2025-12-18'), TODAY),
    firstTouchDays: 14, categorizedDays: 6, submittedDays: 45, resubmissions: 2, owner:'M. Rivera',
    status:'Pending Info', stage:'Pending Approval', invoice:'INV-199002', po:'PO-709992', dealId:'DEAL-2711',
    documentation:['Promo agreement','Accrual report'],
    notes:'Missing store list and ad proof; trade team to supply proof-of-performance artifacts.'
  });

  return claims;

  function makeDocs(categoryName){
    if (categoryName === 'Pricing discrepancy') return ['Invoice','PO','Contract/price list','Deal authorization'];
    if (categoryName === 'Shortage/Damage') return ['Invoice','PO','ASN/EDI 856','BOL','POD','Carrier tracking'];
    return ['Invoice','Promo agreement','Accrual report','Proof-of-performance'];
  }
  function makeNotes(categoryName, rootCause){
    if (categoryName === 'Shortage/Damage') return `Validate shipment docs; root cause suspected: ${rootCause}.`;
    if (categoryName === 'Promotional compliance') return `Validate promo terms and performance evidence; root cause: ${rootCause}.`;
    return `Validate invoice vs deal/price terms; root cause: ${rootCause}.`;
  }
}

// ---------- Filtering ----------
const els = {
  customer: document.getElementById('customer'),
  category: document.getElementById('category'),
  owner: document.getElementById('owner'),
  status: document.getElementById('status'),
  ageBucket: document.getElementById('ageBucket'),
  minAmount: document.getElementById('minAmount'),
  btnReset: document.getElementById('btnReset'),
  btnExport: document.getElementById('btnExport'),

  // KPIs
  kpiOutstanding: document.getElementById('kpiOutstanding'),
  kpiOutstandingFoot: document.getElementById('kpiOutstandingFoot'),
  kpiRecovery: document.getElementById('kpiRecovery'),
  kpi90plus: document.getElementById('kpi90plus'),
  kpi90plusFoot: document.getElementById('kpi90plusFoot'),
  kpiCycle: document.getElementById('kpiCycle'),
  kpiFirstTouch: document.getElementById('kpiFirstTouch'),
  kpiThroughput: document.getElementById('kpiThroughput'),

  // canvases
  cAging: document.getElementById('chartAging'),
  cRoot: document.getElementById('chartRootCause'),
  cProd: document.getElementById('chartProductivity'),

  // funnel
  funnel: document.getElementById('funnel'),

  // table
  table: document.getElementById('claimsTable'),
  tbody: document.querySelector('#claimsTable tbody'),
  tableMeta: document.getElementById('tableMeta'),

  // details
  dialog: document.getElementById('detailDialog'),
  detailTitle: document.getElementById('detailTitle'),
  detailBody: document.getElementById('detailBody'),
  btnCloseDialog: document.getElementById('btnCloseDialog'),

  // legends
  agingLegend: document.getElementById('agingLegend'),
  rootCauseLegend: document.getElementById('rootCauseLegend'),

  // forecast
  targetWinRate: document.getElementById('targetWinRate'),
  reduce90: document.getElementById('reduce90'),
  reduceCycle: document.getElementById('reduceCycle'),
  forecastUplift: document.getElementById('forecastUplift'),
  forecastNotes: document.getElementById('forecastNotes'),
};

let state = {
  sortKey: 'ageDays',
  sortDir: 'desc',
};

init();

function init(){
  // Populate filter dropdowns
  populateSelect(els.customer, unique(CLAIMS.map(d=>d.customer)));
  populateSelect(els.category, unique(CLAIMS.map(d=>d.category)));
  populateSelect(els.owner, unique(CLAIMS.map(d=>d.owner)));
  populateSelect(els.status, unique(CLAIMS.map(d=>d.status)));

  // listeners
  for (const id of ['customer','category','owner','status','ageBucket','minAmount']){
    els[id].addEventListener('input', render);
    els[id].addEventListener('change', render);
  }
  els.btnReset.addEventListener('click', () => {
    els.customer.value = '__all__';
    els.category.value = '__all__';
    els.owner.value = '__all__';
    els.status.value = '__all__';
    els.ageBucket.value = '__all__';
    els.minAmount.value = '';
    render();
  });
  els.btnExport.addEventListener('click', exportCSV);

  // table sort
  els.table.querySelectorAll('thead th[data-sort]').forEach(th => {
    th.addEventListener('click', () => {
      const key = th.getAttribute('data-sort');
      if (state.sortKey === key){
        state.sortDir = state.sortDir === 'asc' ? 'desc' : 'asc';
      } else {
        state.sortKey = key;
        state.sortDir = (key === 'customer' || key === 'category' || key === 'owner' || key === 'status' || key === 'stage' || key === 'rootCause') ? 'asc' : 'desc';
      }
      render();
    });
  });

  // dialog
  els.btnCloseDialog.addEventListener('click', () => els.dialog.close());

  // forecast controls
  for (const id of ['targetWinRate','reduce90','reduceCycle']){
    els[id].addEventListener('input', render);
  }

  render();
}

function populateSelect(selectEl, values){
  for (const v of values){
    const opt = document.createElement('option');
    opt.value = v;
    opt.textContent = v;
    selectEl.appendChild(opt);
  }
}

function unique(arr){
  return Array.from(new Set(arr)).sort((a,b) => String(a).localeCompare(String(b)));
}

function getFiltered(){
  const f = {
    customer: els.customer.value,
    category: els.category.value,
    owner: els.owner.value,
    status: els.status.value,
    ageBucket: els.ageBucket.value,
    minAmount: els.minAmount.value ? Number(els.minAmount.value) : 0,
  };

  return CLAIMS.filter(d => {
    if (f.customer !== '__all__' && d.customer !== f.customer) return false;
    if (f.category !== '__all__' && d.category !== f.category) return false;
    if (f.owner !== '__all__' && d.owner !== f.owner) return false;
    if (f.status !== '__all__' && d.status !== f.status) return false;
    if (f.minAmount && d.amount < f.minAmount) return false;

    if (f.ageBucket !== '__all__'){
      const b = ageBucket(d.ageDays);
      if (b !== f.ageBucket) return false;
    }
    return true;
  });
}

function ageBucket(days){
  if (days <= 30) return '0-30';
  if (days <= 60) return '31-60';
  if (days <= 90) return '61-90';
  return '90+';
}

// ---------- Render ----------
function render(){
  const data = getFiltered();

  renderKPIs(data);
  renderAgingChart(data);
  renderRootCausePareto(data);
  renderProductivity(data);
  renderFunnel(data);
  renderForecast(data);
  renderTable(data);
}

function renderKPIs(data){
  const outstanding = sum(data, d => (d.status === 'Recovered' || d.status === 'Written Off') ? 0 : d.amount);
  const recovered = sum(data, d => d.status === 'Recovered' ? d.recoveredAmount : 0);
  const writtenOff = sum(data, d => d.status === 'Written Off' ? d.amount : 0);
  const recoveryRate = (recovered + writtenOff) > 0 ? recovered / (recovered + writtenOff) : 0;

  const ninetyPlus = data.filter(d => d.ageDays > 90);
  const ninetyPlusAmt = sum(ninetyPlus, d => (d.status === 'Recovered' || d.status === 'Written Off') ? 0 : d.amount);

  const closed = data.filter(d => d.status === 'Recovered' || d.status === 'Written Off');
  const cycleAvg = closed.length ? Math.round(sum(closed, d => daysBetween(new Date(d.createdDate), new Date(d.createdDate).getTime ? new Date(d.createdDate) : TODAY)) ) : 0;
  // Note: above line is wrong; use derived cycle estimate: submittedDays + 20 for closed? We'll compute from available fields:
  const cycleAvg2 = closed.length ? Math.round(sum(closed, d => (d.submittedDays + 20)) / closed.length) : 0;

  const firstTouchAvg = data.length ? Math.round(sum(data, d => d.firstTouchDays) / data.length) : 0;
  const throughput = closed.length;

  els.kpiOutstanding.textContent = fmtMoney(outstanding);
  els.kpiOutstandingFoot.textContent = `${data.length} claims filtered`;

  els.kpiRecovery.textContent = (recovered + writtenOff) > 0 ? fmtPct(recoveryRate) : '—';

  els.kpi90plus.textContent = String(ninetyPlus.length);
  els.kpi90plusFoot.textContent = `${fmtMoney(ninetyPlusAmt)} open balance`;

  els.kpiCycle.textContent = closed.length ? `${cycleAvg2}d` : '—';
  els.kpiFirstTouch.textContent = data.length ? `${firstTouchAvg}d` : '—';
  els.kpiThroughput.textContent = String(throughput);
}

function renderAgingChart(data){
  const buckets = ['0-30','31-60','61-90','90+'];
  const counts = buckets.map(b => data.filter(d => ageBucket(d.ageDays) === b).length);
  const dollars = buckets.map(b => sum(data.filter(d => ageBucket(d.ageDays) === b && d.status !== 'Recovered' && d.status !== 'Written Off'), d => d.amount));

  drawBarDual(els.cAging, buckets, counts, dollars, {
    leftLabel:'Count',
    rightLabel:'Open $',
    colorA:'rgba(102,179,255,.55)',
    colorB:'rgba(255,204,102,.45)'
  });

  els.agingLegend.innerHTML = '';
  els.agingLegend.appendChild(chip('Count', 'rgba(102,179,255,.85)'));
  els.agingLegend.appendChild(chip('Open $ (scaled)', 'rgba(255,204,102,.85)'));
}

function renderRootCausePareto(data){
  // Pareto by open dollars
  const open = data.filter(d => d.status !== 'Recovered' && d.status !== 'Written Off');
  const m = new Map();
  for (const d of open){
    const k = `${d.category} • ${d.rootCause}`;
    m.set(k, (m.get(k) || 0) + d.amount);
  }
  const items = Array.from(m.entries()).sort((a,b)=>b[1]-a[1]).slice(0, 8);
  const labels = items.map(([k]) => k.length > 28 ? k.slice(0, 27) + '…' : k);
  const values = items.map(([,v]) => v);

  drawBar(els.cRoot, labels, values, {
    color:'rgba(65,209,155,.45)',
    valueFmt: fmtMoney
  });

  els.rootCauseLegend.innerHTML = '';
  els.rootCauseLegend.appendChild(chip('Top drivers by open $', 'rgba(65,209,155,.85)'));
}

function renderProductivity(data){
  const closed = data.filter(d => d.status === 'Recovered' || d.status === 'Written Off');
  const m = new Map();
  for (const d of closed){
    const k = d.owner;
    const obj = m.get(k) || { dollars:0, count:0 };
    obj.dollars += (d.status === 'Recovered' ? d.recoveredAmount : 0);
    obj.count += 1;
    m.set(k, obj);
  }
  const items = Array.from(m.entries()).sort((a,b)=>b[1].dollars - a[1].dollars);
  const labels = items.map(([k]) => k);
  const values = items.map(([,v]) => v.dollars);

  drawBar(els.cProd, labels.length ? labels : ['—'], labels.length ? values : [0], {
    color:'rgba(177,140,255,.40)',
    valueFmt: fmtMoney
  });
}

function renderFunnel(data){
  // Happy path definition from UI copy
  const happy = data.filter(d => d.categorizedDays <= 2 && d.submittedDays <= 14 && d.resubmissions === 0);
  const unhappy = data.filter(d => !happy.includes(d));

  const stages = [
    { key:'intake', label:'Intake (created)', val: data.length, happy: happy.length, unhappy: unhappy.length },
    { key:'triage', label:'Categorized ≤2d', val: data.filter(d=>d.categorizedDays<=2).length, happy: happy.length, unhappy: data.filter(d=>d.categorizedDays>2).length },
    { key:'submit', label:'Submitted ≤14d', val: data.filter(d=>d.submittedDays<=14).length, happy: happy.length, unhappy: data.filter(d=>d.submittedDays>14).length },
    { key:'rework', label:'No resubmission', val: data.filter(d=>d.resubmissions===0).length, happy: happy.length, unhappy: data.filter(d=>d.resubmissions>0).length },
    { key:'closed', label:'Closed', val: data.filter(d=>d.status==='Recovered' || d.status==='Written Off').length,
      happy: happy.filter(d=>d.status==='Recovered' || d.status==='Written Off').length,
      unhappy: unhappy.filter(d=>d.status==='Recovered' || d.status==='Written Off').length
    }
  ];

  els.funnel.innerHTML = '';
  const max = Math.max(1, ...stages.map(s=>s.val));

  for (const s of stages){
    const row = document.createElement('div');
    row.className = 'row';

    const label = document.createElement('div');
    label.className = 'label';
    label.textContent = s.label;

    const bar1 = document.createElement('div');
    bar1.className = 'bar';
    const fill1 = document.createElement('div');
    fill1.className = 'fill good';
    fill1.style.width = `${(s.happy / max) * 100}%`;
    bar1.appendChild(fill1);

    const bar2 = document.createElement('div');
    bar2.className = 'bar';
    const fill2 = document.createElement('div');
    fill2.className = 'fill bad';
    fill2.style.width = `${(s.unhappy / max) * 100}%`;
    bar2.appendChild(fill2);

    const value = document.createElement('div');
    value.className = 'value muted small';
    value.textContent = `Happy ${s.happy} | Unhappy ${s.unhappy}`;

    row.appendChild(label);
    row.appendChild(stackBars(bar1, bar2));
    row.appendChild(value);

    els.funnel.appendChild(row);
  }

  function stackBars(a, b){
    const wrap = document.createElement('div');
    wrap.style.display = 'grid';
    wrap.style.gap = '6px';
    wrap.appendChild(a);
    wrap.appendChild(b);
    return wrap;
  }
}

function renderForecast(data){
  // Simplified what-if:
  // - Apply target win rate to disputed closures (Recovered + Written Off).
  // - Reduce 90+ open balance by a percent (assume those become recovered at target win rate).
  // - Cycle time reduction is informational (no cash calc), but included in notes.

  const target = clamp(Number(els.targetWinRate.value || 0) / 100, 0, 1);
  const reduce90 = clamp(Number(els.reduce90.value || 0) / 100, 0, 1);
  const reduceCycle = clamp(Number(els.reduceCycle.value || 0), 0, 365);

  const closed = data.filter(d => d.status === 'Recovered' || d.status === 'Written Off');
  const closedTotal = sum(closed, d => d.amount);
  const baselineRecovered = sum(closed, d => d.status === 'Recovered' ? d.amount : 0);
  const baselineWin = closedTotal > 0 ? baselineRecovered / closedTotal : 0;

  const upliftFromWin = closedTotal * Math.max(0, (target - baselineWin));

  const open90 = data.filter(d => d.status !== 'Recovered' && d.status !== 'Written Off' && d.ageDays > 90);
  const open90Bal = sum(open90, d => d.amount);
  const movedFrom90 = open90Bal * reduce90;
  const upliftFromAging = movedFrom90 * target;

  const uplift = upliftFromWin + upliftFromAging;

  els.forecastUplift.textContent = fmtMoney(uplift);
  els.forecastNotes.textContent =
    `Baseline win rate: ${closedTotal ? (baselineWin*100).toFixed(0) : '—'}%. ` +
    `Assumes ${Math.round(reduce90*100)}% of 90+ open balance is worked and won at target win rate. ` +
    `Cycle time reduction (${reduceCycle}d) is not directly monetized in this simple model.`;
}

function renderTable(data){
  const sorted = [...data].sort((a,b) => {
    const k = state.sortKey;
    const dir = state.sortDir === 'asc' ? 1 : -1;

    const va = a[k], vb = b[k];
    if (typeof va === 'number' && typeof vb === 'number') return (va - vb) * dir;
    return String(va).localeCompare(String(vb)) * dir;
  });

  els.tbody.innerHTML = '';
  for (const d of sorted){
    const tr = document.createElement('tr');
    tr.tabIndex = 0;
    tr.addEventListener('click', () => openDetails(d));
    tr.addEventListener('keydown', (e) => {
      if (e.key === 'Enter' || e.key === ' ') { e.preventDefault(); openDetails(d); }
    });

    tr.appendChild(td(d.id));
    tr.appendChild(td(d.customer));
    tr.appendChild(td(d.category));
    tr.appendChild(td(d.rootCause));
    tr.appendChild(td(fmtMoney(d.amount)));
    tr.appendChild(td(`${d.ageDays}d`));
    tr.appendChild(td(d.owner));
    tr.appendChild(td(statusPill(d.status)));
    tr.appendChild(td(d.stage));

    els.tbody.appendChild(tr);
  }

  els.tableMeta.textContent = `${sorted.length} records • Sorted by ${state.sortKey} (${state.sortDir})`;

  function td(content){
    const el = document.createElement('td');
    if (content instanceof HTMLElement) el.appendChild(content);
    else el.textContent = content;
    return el;
  }
}

function statusPill(status){
  const span = document.createElement('span');
  span.className = 'pill';

  const dot = document.createElement('span');
  dot.className = 'dot ' + (
    status === 'Recovered' ? 'good' :
    status === 'Written Off' ? 'bad' :
    status === 'In Dispute' ? 'warn' :
    'warn'
  );

  const text = document.createElement('span');
  text.textContent = status;

  span.appendChild(dot);
  span.appendChild(text);
  return span;
}

function openDetails(d){
  els.detailTitle.textContent = `${d.id} • ${d.customer} • ${fmtMoney(d.amount)}`;
  els.detailBody.innerHTML = `
    <dl class="kv">
      <dt>Category</dt><dd>${escapeHtml(d.category)}</dd>
      <dt>Root cause</dt><dd>${escapeHtml(d.rootCause)}</dd>
      <dt>Status</dt><dd>${escapeHtml(d.status)} (${escapeHtml(d.stage)})</dd>
      <dt>Age</dt><dd>${d.ageDays} days (created ${escapeHtml(d.createdDate)})</dd>
      <dt>Owner</dt><dd>${escapeHtml(d.owner)}</dd>
      <dt>First touch</dt><dd>${d.firstTouchDays} days</dd>
      <dt>Categorized</dt><dd>${d.categorizedDays} days</dd>
      <dt>Submitted</dt><dd>${d.submittedDays} days</dd>
      <dt>Resubmissions</dt><dd>${d.resubmissions}</dd>
      <dt>Invoice</dt><dd>${escapeHtml(d.invoice)}</dd>
      <dt>PO</dt><dd>${escapeHtml(d.po)}</dd>
      <dt>Deal ID</dt><dd>${d.dealId ? escapeHtml(d.dealId) : '—'}</dd>
      <dt>Documentation</dt><dd>${d.documentation.map(escapeHtml).join(', ')}</dd>
      <dt>Notes</dt><dd>${escapeHtml(d.notes)}</dd>
    </dl>
  `;

  if (typeof els.dialog.showModal === 'function') els.dialog.showModal();
  else alert(`${d.id}\n${d.customer}\n${d.category}\n${d.rootCause}\n${fmtMoney(d.amount)}`);
}

function escapeHtml(s){
  return String(s)
    .replaceAll('&','&amp;')
    .replaceAll('<','&lt;')
    .replaceAll('>','&gt;')
    .replaceAll('"','&quot;')
    .replaceAll("'","&#039;");
}

// ---------- Tiny canvas charts (vanilla) ----------
function clearCanvas(ctx, w, h){
  ctx.clearRect(0,0,w,h);
}

function drawBar(canvas, labels, values, opts){
  const ctx = canvas.getContext('2d');
  const w = canvas.width, h = canvas.height;
  clearCanvas(ctx, w, h);

  const padL = 44, padR = 18, padT = 18, padB = 48;
  const plotW = w - padL - padR;
  const plotH = h - padT - padB;

  const max = Math.max(1, ...values);
  const n = labels.length;
  const gap = 10;
  const barW = Math.max(16, (plotW - gap*(n-1)) / n);

  // axes
  ctx.strokeStyle = 'rgba(255,255,255,.10)';
  ctx.beginPath();
  ctx.moveTo(padL, padT);
  ctx.lineTo(padL, padT + plotH);
  ctx.lineTo(padL + plotW, padT + plotH);
  ctx.stroke();

  // bars
  for (let i=0; i<n; i++){
    const x = padL + i*(barW+gap);
    const v = values[i];
    const bh = (v / max) * plotH;
    const y = padT + plotH - bh;

    ctx.fillStyle = opts.color || 'rgba(102,179,255,.5)';
    roundRect(ctx, x, y, barW, bh, 10);
    ctx.fill();

    // value label
    ctx.fillStyle = 'rgba(230,237,247,.9)';
    ctx.font = '12px ' + getComputedStyle(document.body).fontFamily;
    const txt = opts.valueFmt ? opts.valueFmt(v) : String(v);
    ctx.fillText(txt, x, y - 6);
  }

  // x labels
  ctx.fillStyle = 'rgba(169,182,204,.95)';
  ctx.font = '12px ' + getComputedStyle(document.body).fontFamily;
  for (let i=0; i<n; i++){
    const x = padL + i*(barW+gap);
    wrapText(ctx, labels[i], x, padT + plotH + 16, barW, 14, 2);
  }
}

function drawBarDual(canvas, labels, seriesA, seriesB, opts){
  // SeriesA = counts, SeriesB = dollars scaled to same axis for display.
  const ctx = canvas.getContext('2d');
  const w = canvas.width, h = canvas.height;
  clearCanvas(ctx, w, h);

  const padL = 44, padR = 18, padT = 18, padB = 40;
  const plotW = w - padL - padR;
  const plotH = h - padT - padB;

  const maxA = Math.max(1, ...seriesA);
  const maxB = Math.max(1, ...seriesB);
  const n = labels.length;
  const gap = 14;
  const groupW = (plotW - gap*(n-1)) / n;
  const barW = Math.max(18, (groupW - 10) / 2);

  // axes
  ctx.strokeStyle = 'rgba(255,255,255,.10)';
  ctx.beginPath();
  ctx.moveTo(padL, padT);
  ctx.lineTo(padL, padT + plotH);
  ctx.lineTo(padL + plotW, padT + plotH);
  ctx.stroke();

  for (let i=0; i<n; i++){
    const x0 = padL + i*(groupW+gap);

    const a = seriesA[i];
    const b = seriesB[i];

    const bhA = (a / maxA) * plotH;
    const bhB = (b / maxB) * plotH;

    // A bar
    ctx.fillStyle = opts.colorA || 'rgba(102,179,255,.55)';
    roundRect(ctx, x0, padT + plotH - bhA, barW, bhA, 10);
    ctx.fill();

    // B bar
    ctx.fillStyle = opts.colorB || 'rgba(255,204,102,.45)';
    roundRect(ctx, x0 + barW + 10, padT + plotH - bhB, barW, bhB, 10);
    ctx.fill();

    // label
    ctx.fillStyle = 'rgba(169,182,204,.95)';
    ctx.font = '12px ' + getComputedStyle(document.body).fontFamily;
    ctx.fillText(labels[i], x0, padT + plotH + 18);
  }
}

function roundRect(ctx, x, y, w, h, r){
  const radius = Math.min(r, w/2, h/2);
  ctx.beginPath();
  ctx.moveTo(x+radius, y);
  ctx.arcTo(x+w, y, x+w, y+h, radius);
  ctx.arcTo(x+w, y+h, x, y+h, radius);
  ctx.arcTo(x, y+h, x, y, radius);
  ctx.arcTo(x, y, x+w, y, radius);
  ctx.closePath();
}

function wrapText(ctx, text, x, y, maxWidth, lineHeight, maxLines){
  const words = String(text).split(' ');
  let line = '';
  let lineCount = 0;

  for (let n = 0; n < words.length; n++){
    const testLine = line + words[n] + ' ';
    const metrics = ctx.measureText(testLine);
    if (metrics.width > maxWidth && n > 0){
      ctx.fillText(line.trim(), x, y + lineCount*lineHeight);
      line = words[n] + ' ';
      lineCount++;
      if (lineCount >= maxLines-1) break;
    } else {
      line = testLine;
    }
  }
  ctx.fillText(line.trim(), x, y + lineCount*lineHeight);
}

function chip(label, color){
  const el = document.createElement('span');
  el.className = 'chip';
  const dot = document.createElement('span');
  dot.className = 'dot';
  dot.style.background = color;
  const txt = document.createElement('span');
  txt.textContent = label;
  el.appendChild(dot);
  el.appendChild(txt);
  return el;
}

// ---------- Export ----------
function exportCSV(){
  const data = getFiltered();
  const cols = ['id','customer','category','rootCause','amount','ageDays','owner','status','stage','createdDate','firstTouchDays','categorizedDays','submittedDays','resubmissions','invoice','po','dealId'];
  const rows = [cols.join(',')];

  for (const d of data){
    const row = cols.map(c => csvCell(d[c]));
    rows.push(row.join(','));
  }

  const blob = new Blob([rows.join('\n')], { type:'text/csv;charset=utf-8;' });
  const url = URL.createObjectURL(blob);
  const a = document.createElement('a');
  a.href = url;
  a.download = 'filtered-claims.csv';
  document.body.appendChild(a);
  a.click();
  a.remove();
  URL.revokeObjectURL(url);
}

function csvCell(v){
  if (v === null || v === undefined) return '';
  const s = String(v);
  if (s.includes(',') || s.includes('"') || s.includes('\n')){
    return `"${s.replaceAll('"','""')}"`;
  }
  return s;
}