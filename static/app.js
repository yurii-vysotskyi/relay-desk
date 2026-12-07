document.querySelectorAll('form[data-confirm]').forEach(form => form.addEventListener('submit', event => { if (!window.confirm(form.dataset.confirm)) event.preventDefault(); }));
const root = document.documentElement;
document.querySelector('#theme-toggle')?.addEventListener('click', () => {
  root.dataset.theme = root.dataset.theme === 'dark' ? 'light' : 'dark';
  try { localStorage.setItem('relay-theme', root.dataset.theme); } catch (_) {}
  updateCharts();
});
document.querySelector('#sidebar-toggle')?.addEventListener('click', () => {
  root.classList.toggle('sidebar-collapsed');
  try { localStorage.setItem('relay-sidebar', root.classList.contains('sidebar-collapsed') ? 'collapsed' : 'expanded'); } catch (_) {}
});
document.querySelector('#mobile-toggle')?.addEventListener('click', () => document.body.classList.toggle('mobile-nav-open'));
document.querySelectorAll('.toast').forEach(toast => {
  toast.querySelector('.toast-close')?.addEventListener('click', () => toast.remove());
  window.setTimeout(() => toast.remove(), 6000);
});
let charts = [];
function updateCharts() {
  const dataNode = document.querySelector('#chart-data');
  if (!dataNode || typeof Chart === 'undefined') return;
  charts.forEach(chart => chart.destroy()); charts = [];
  const data = JSON.parse(dataNode.textContent);
  const dark = root.dataset.theme === 'dark';
  const color = dark ? '#9a9daf' : '#858a9b';
  charts.push(new Chart(document.querySelector('#status-chart'), {
    type:'doughnut', data:{labels:data.statusDisplay, datasets:[{data:data.statusValues, backgroundColor:['#eb9a58','#7b82e8','#5bb995'], borderWidth:0, hoverOffset:4}]},
    options:{responsive:true, maintainAspectRatio:false, cutout:'76%', plugins:{legend:{display:false}, tooltip:{enabled:true}}}
  }));
  charts.push(new Chart(document.querySelector('#category-chart'), {
    type:'bar', data:{labels:data.categoryDisplay, datasets:[{data:data.categoryValues, backgroundColor:'#8587e6', hoverBackgroundColor:'#696de1', borderRadius:4, maxBarThickness:24}]},
    options:{responsive:true, maintainAspectRatio:false, plugins:{legend:{display:false}}, scales:{x:{ticks:{color, font:{size:10}, maxRotation:0, autoSkip:true}, grid:{display:false}, border:{display:false}}, y:{beginAtZero:true, ticks:{color, precision:0, maxTicksLimit:4, font:{size:10}}, grid:{color:dark ? '#292b37' : '#edeef2'}, border:{display:false}}}}
  }));
}
updateCharts();
const assistant = document.querySelector('#assistant');
if (assistant) {
  const button = document.querySelector('#analyze-button');
  const message = document.querySelector('#ai-message');
  const skeleton = document.querySelector('#ai-skeleton');
  const form = document.querySelector('#ai-review');
  const list = document.querySelector('#step-list');
  function renumber() { [...list.children].forEach((row, i) => row.querySelector('.step-number').textContent = i + 1); }
  function addStep(value='') {
    const row = document.createElement('div'); row.className = 'step-row';
    const number = document.createElement('span'); number.className='step-number';
    const check = document.createElement('input'); check.type='checkbox'; check.className='step-check'; check.setAttribute('aria-label', assistant.dataset.complete);
    const input = document.createElement('textarea'); input.rows=2; input.maxLength=1000; input.required=true; input.value=value; input.setAttribute('aria-label', assistant.dataset.edit);
    const remove = document.createElement('button'); remove.type='button'; remove.className='remove-step'; remove.textContent='×'; remove.setAttribute('aria-label', assistant.dataset.remove);
    remove.addEventListener('click', () => { row.remove(); renumber(); });
    check.addEventListener('change', () => row.classList.toggle('completed', check.checked));
    row.append(number,check,input,remove); list.append(row); renumber();
  }
  document.querySelector('#add-step').addEventListener('click', () => addStep());
  form.addEventListener('submit', event => {
    const steps = [...list.querySelectorAll('textarea')].map((input,i) => (i+1)+'. '+input.value.trim()).filter(Boolean);
    if (!steps.length || steps.join('\n').length > 5000) { event.preventDefault(); message.textContent = assistant.dataset.error; return; }
    form.elements.steps.value=steps.join('\n');
  });
  button.addEventListener('click', async () => {
    const label=button.innerHTML; button.disabled=true; button.textContent=assistant.dataset.loading;
    skeleton.hidden=false; message.textContent='';
    try {
      const response=await fetch(assistant.dataset.url,{method:'POST',headers:{'X-CSRFToken':assistant.dataset.csrf,'Accept':'application/json'}});
      if (!response.ok) { let detail={}; try { detail=await response.json(); } catch (_) {} throw new Error(response.status===429 ? assistant.dataset.rate : (detail.error || assistant.dataset.error)); }
      const data=(await response.json()).suggestion;
      form.elements.category.value=data.category; form.elements.priority.value=data.priority; form.elements.summary.value=data.summary;
      list.replaceChildren(); data.steps.forEach(step => addStep(step)); form.elements.customer_response.value=data.customer_response;
      form.hidden=false;
    } catch (error) { message.textContent=error.message || assistant.dataset.error; }
    finally { skeleton.hidden=true; button.disabled=false; button.innerHTML=label; }
  });
}
