let currentJobId=null;
let currentJobRedirect=null;
let autoRefreshStarted=false;

function selectedKeys(){
  return Array.from(document.querySelectorAll('input[name="device_key"]:checked')).map(cb=>cb.value);
}
function updateSelectedCount(){
  const el=document.getElementById("selectedCount");
  if(el) el.innerText=selectedKeys().length;
}
function disableActionButtons(disabled){
  document.querySelectorAll(".requires-data").forEach(btn=>btn.disabled=disabled);
}
function toggleAll(source){
  document.querySelectorAll('input[name="device_key"]').forEach(box=>{
    if(box.closest("tr").style.display!=="none") box.checked=source.checked;
  });
  updateSelectedCount();
  updateStateCounts();
}
function clearSelection(){
  document.querySelectorAll('input[name="device_key"]').forEach(box=>box.checked=false);
  updateSelectedCount();
}
function selectState(state){
  let count = 0;
  document.querySelectorAll('input[name="device_key"]').forEach(box=>{
    box.checked=(box.dataset.state===state);
    if(box.checked) count++;
  });
  updateSelectedCount();
  flashSelection(count, state);
}
function flashSelection(count, state){
  const el=document.getElementById("selectionFlash");
  if(!el) return;
  el.innerText = `Selected ${count} ${state}`;
  el.style.opacity = "1";
  setTimeout(()=>{ el.style.opacity = ".75"; }, 1800);
}

function updateStateCounts(){
  const counts = {};
  let total = 0;
  document.querySelectorAll("#deviceTable tbody tr").forEach(row=>{
    const st = row.dataset.state || "Unknown";
    counts[st] = (counts[st] || 0) + 1;
    total++;
  });
  document.querySelectorAll("[data-count-state]").forEach(el=>{
    const st = el.dataset.countState;
    el.innerText = st === "ALL" ? total : (counts[st] || 0);
  });
}

function filterState(state){
  document.querySelectorAll("#deviceTable tbody tr").forEach(row=>{
    row.style.display=(state==="ALL"||row.dataset.state===state)?"":"none";
  });
}
function filterText(){
  let filter=document.getElementById("filterBox").value.toLowerCase();
  document.querySelectorAll("#deviceTable tbody tr").forEach(row=>{
    row.style.display=row.innerText.toLowerCase().includes(filter)?"":"none";
  });
}
function showJobPanel(title){
  document.getElementById("inlineJobPanel").style.display="block";
  document.getElementById("jobPanelTitle").innerText=title;
  document.getElementById("jobStatus").innerText="starting";
  document.getElementById("jobCurrent").innerText="";
  document.getElementById("jobPercent").innerText="0%";
  document.getElementById("progressBar").style.width="0%";
  document.getElementById("jobLog").innerText="";
  document.getElementById("resultsBody").innerHTML="";
}
async function startJob(endpoint,payload,title,redirectUrl=null){
  currentJobRedirect=redirectUrl;
  showJobPanel(title);
  disableActionButtons(true);
  try{
    const response=await fetch(endpoint,{method:"POST",headers:{"Content-Type":"application/json"},body:JSON.stringify(payload||{})});
    const data=await response.json();
    if(!data.ok){
      document.getElementById("jobStatus").innerText="failed";
      document.getElementById("jobCurrent").innerText=data.error||"Unable to start job.";
      disableActionButtons(false);
      return;
    }
    currentJobId=data.job_id;
    pollJob();
  }catch(err){
    document.getElementById("jobStatus").innerText="failed";
    document.getElementById("jobCurrent").innerText=err;
    disableActionButtons(false);
  }
}
async function pollJob(){
  if(!currentJobId) return;
  const response=await fetch("/job-status/"+currentJobId);
  const data=await response.json();

  document.getElementById("jobStatus").innerText=data.status;
  document.getElementById("jobCurrent").innerText=data.current||"";
  document.getElementById("jobPercent").innerText=data.percent+"%";
  document.getElementById("progressBar").style.width=data.percent+"%";

  const log=document.getElementById("jobLog");
  log.innerText=data.log.join("\n");
  log.scrollTop=log.scrollHeight;

  const resultsBody=document.getElementById("resultsBody");
  resultsBody.innerHTML="";
  data.results.forEach(item=>{
    const row=document.createElement("tr");
    row.innerHTML=`<td>${escapeHtml(item.target||"")}</td>
                   <td>${item.ok?'<span class="pill state-bounce">OK</span>':'<span class="pill state-wrong">Failed</span>'}</td>
                   <td class="mono">${escapeHtml(item.message||"")}</td>`;
    resultsBody.appendChild(row);
  });

  if(data.status==="complete"||data.status==="failed"){
    disableActionButtons(false);
    if(currentJobRedirect && data.status==="complete"){
      const redirectTarget=currentJobRedirect;
      currentJobRedirect=null;
      setTimeout(()=>{
        window.location.href=redirectTarget + (redirectTarget.includes("?") ? "&" : "?") + "refresh=" + Date.now();
      },1200);
    } else if(data.reload_dashboard) {
      setTimeout(()=>window.location.href="/",1200);
    }
    return;
  }
  setTimeout(pollJob,1000);
}
function startRefresh(){
  startJob("/start-refresh-job", {}, "Device Availability Analysis", "/device-recovery");
}
function startValidate(){
  const keys=selectedKeys();
  if(keys.length===0) return alert("Select at least one AP to validate.");
  startJob("/start-validate-job",{device_keys:keys},"Validate Selected Ports","/device-recovery");
}
function startBounce(){
  const keys=selectedKeys();
  if(keys.length===0) return alert("Select at least one AP port to bounce.");
  const delay=prompt("Bounce delay in seconds? Use 0 for immediate no-shut.","0");
  if(delay===null) return;
  const confirmText=prompt("Type BOUNCE to shut/no-shut selected AP switchports.");
  if(confirmText!=="BOUNCE") return alert("No action taken.");
  startJob("/start-bounce-job",{device_keys:keys,confirm_text:confirmText,delay_seconds:parseInt(delay||"0")},"Bounce Selected Ports","/device-recovery");
}
function startDelete(){
  const keys=selectedKeys();
  if(keys.length===0) return alert("Select at least one AP/device to delete.");
  const confirmText=prompt("Type DELETE to remove selected records from Catalyst Center.");
  if(confirmText!=="DELETE") return alert("No action taken.");
  startJob("/start-delete-job",{device_keys:keys,confirm_text:confirmText},"Delete Selected Devices","/device-recovery");
}
function exportXlsx(){window.location.href="/export";}
function sortTable(tableId,colIndex,header){
  const table=document.getElementById(tableId);
  const tbody=table.tBodies[0];
  const rows=Array.from(tbody.rows);
  const cur=header.getAttribute("data-sort")||"none";
  const dir=cur==="asc"?"desc":"asc";
  table.querySelectorAll("th").forEach(th=>th.setAttribute("data-sort","none"));
  header.setAttribute("data-sort",dir);
  rows.sort((a,b)=>{
    let av=a.cells[colIndex]?.innerText.trim()||"";
    let bv=b.cells[colIndex]?.innerText.trim()||"";
    return dir==="asc"?av.localeCompare(bv,undefined,{numeric:true,sensitivity:"base"}):bv.localeCompare(av,undefined,{numeric:true,sensitivity:"base"});
  });
  rows.forEach(row=>tbody.appendChild(row));
}
function escapeHtml(value){
  return String(value).replaceAll("&","&amp;").replaceAll("<","&lt;").replaceAll(">","&gt;").replaceAll('"',"&quot;").replaceAll("'","&#039;");
}
window.addEventListener("DOMContentLoaded",()=>{
  document.querySelectorAll('input[name="device_key"]').forEach(cb=>cb.addEventListener("change",updateSelectedCount));
  updateSelectedCount();
  updateStateCounts();

  const host=document.querySelector("[data-has-rows]");
  const hasRows=Number((host&&host.dataset.hasRows)||"0");
  const autoKey="ccocInitialRefreshDone_v510";

  if(hasRows===0 && !autoRefreshStarted && sessionStorage.getItem(autoKey)!=="1"){
    autoRefreshStarted=true;
    sessionStorage.setItem(autoKey,"1");
    disableActionButtons(true);
    startRefresh();
  }
});

function startApUplinkRefresh(){
  startJob(
    "/start-ap-uplink-health-refresh-job",
    {},
    "AP Uplink Health Refresh",
    "/ap-uplink-health"
  );
}

function initApUplinkHealthPage(){
  const apUplinkHost=document.querySelector("[data-ap-uplink-rows]");
  if(!apUplinkHost) return;

  updateApUplinkSelectedCount();

  const rows=Number(apUplinkHost.dataset.apUplinkRows || "0");
  const lastRefresh=apUplinkHost.dataset.apUplinkLastRefresh || "";

  if(rows===0 && !lastRefresh){
    startApUplinkRefresh();
    return;
  }

  if(rows > 0 && lastRefresh){
    filterApUplinkBucket("AP Suspected");
  }
}

window.addEventListener("DOMContentLoaded", initApUplinkHealthPage);

function apUplinkSelectedTargets(){
  return Array.from(document.querySelectorAll('input[name="access_layer_target"]:checked')).map(cb=>cb.value);
}

function updateApUplinkSelectedCount(){
  const el=document.getElementById("apUplinkSelectedCount");
  if(el) el.innerText=apUplinkSelectedTargets().length;
}

function selectApUplinkApSuspected(){
  document.querySelectorAll('input[name="access_layer_target"]').forEach(cb=>{
    cb.checked = cb.dataset.bucket === "AP Suspected";
  });
  updateApUplinkSelectedCount();
}

function clearApUplinkSelection(){
  document.querySelectorAll('input[name="access_layer_target"]').forEach(cb=>cb.checked=false);
  updateApUplinkSelectedCount();
}

function applyApUplinkColumnFilters(){
  const table=document.getElementById("deviceTable");
  if(!table) return;

  const filters=Array.from(document.querySelectorAll(".column-filter")).map(input=>({
    col:Number(input.dataset.col),
    value:input.value.trim().toLowerCase()
  })).filter(item=>item.value);

  table.querySelectorAll("tbody tr").forEach(row=>{
    let visible=true;
    for(const f of filters){
      const cell=row.cells[f.col];
      const text=(cell ? cell.innerText : "").toLowerCase();
      if(!text.includes(f.value)){
        visible=false;
        break;
      }
    }
    row.style.display=visible ? "" : "none";
  });
}

function startApUplinkDiagnostics(){
  const targets=apUplinkSelectedTargets();
  if(targets.length===0) return alert("Select at least one AP Suspected target.");

  const confirmText=prompt(
    "TDR can briefly disrupt the selected AP links. Type TDR to run diagnostics/TDR on selected AP Suspected rows."
  );

  if(confirmText!=="TDR") return alert("No action taken.");

  startJob(
    "/start-ap-uplink-health-diagnostics-job",
    {target_keys: targets},
    "AP Uplink Diagnostics/TDR",
    "/ap-uplink-health"
  );
}

function filterApUplinkBucket(bucket){
  document.querySelectorAll("#deviceTable tbody tr").forEach(row=>{
    const rowBucket=row.dataset.bucket || "";
    row.style.display=(bucket==="ALL" || rowBucket===bucket) ? "" : "none";
  });
}

function diagnosticsBounceCandidateKeys(){
  const keys=[];
  document.querySelectorAll("table tbody tr").forEach(row=>{
    const cells=row.cells;
    if(!cells || cells.length < 8) return;
  });
  document.querySelectorAll('input[name="access_layer_target"]').forEach(cb=>{
    cb.checked=false;
  });

  const candidateRows=Array.from(document.querySelectorAll("#deviceTable tbody tr")).filter(row=>{
    const keyCell=row.querySelector('input[name="access_layer_target"]');
    if(!keyCell) return false;

    const key=keyCell.value;
    const diagRows=Array.from(document.querySelectorAll("table tbody tr"));
    return diagRows.some(dr=>{
      const text=dr.innerText || "";
      return text.includes(key.split("|")[0]) && text.includes("Bounce candidate");
    });
  });

  candidateRows.forEach(row=>{
    const cb=row.querySelector('input[name="access_layer_target"]');
    if(cb) cb.checked=true;
  });

  updateApUplinkSelectedCount();
}

function selectApUplinkBounceCandidates(){
  diagnosticsBounceCandidateKeys();
}

function startApUplinkBounce(){
  const targets=apUplinkSelectedTargets();
  if(targets.length===0) return alert("Select at least one diagnostics-confirmed bounce candidate.");

  const delay=prompt("Bounce delay in seconds? Use 0 for immediate no-shut.", "0");
  if(delay===null) return;

  const confirmText=prompt("Guardrail: Only diagnostics-confirmed bounce candidates should be bounced. Type BOUNCE to continue.");
  if(confirmText!=="BOUNCE") return alert("No action taken.");

  startJob(
    "/start-ap-uplink-health-bounce-job",
    {target_keys: targets, confirm_text: confirmText, delay_seconds: parseInt(delay || "0")},
    "AP Uplink Guarded Bounce",
    "/ap-uplink-health"
  );
}

function selectApUplinkActionApSuspected(){
  filterApUplinkBucket("AP Suspected");
  selectApUplinkApSuspected();
  const label=document.getElementById("activeQueueLabel");
  if(label) label.innerText="Showing Diagnostics Queue: AP Suspected.";
}

function selectApUplinkActionBounceCandidates(){
  selectApUplinkBounceCandidates();
  const label=document.getElementById("activeQueueLabel");
  if(label) label.innerText="Showing Remediation Queue: diagnostics-confirmed bounce candidates.";
}

function showExportBusy(label){
  const panel=document.getElementById("exportBusyPanel");
  const text=document.getElementById("exportBusyText");
  if(panel && text){
    text.innerText=label || "Generating export...";
    panel.style.display="block";
    setTimeout(()=>{
      text.innerText="Report download should be complete.";
    }, 2500);
    setTimeout(()=>{
      panel.style.display="none";
    }, 7000);
  }
}


const ccocActiveTriageStates = new Set();

function updateActiveTriageLabel(){
  const label=document.getElementById("activeTriageLabel");
  if(!label) return;

  if(ccocActiveTriageStates.size===0){
    label.innerText="Showing all unavailable devices.";
  } else {
    label.innerText="Showing: " + Array.from(ccocActiveTriageStates).join(", ");
  }
}

function applyTriageFilters(){
  const active=ccocActiveTriageStates;
  const rows=document.querySelectorAll("#deviceTable tbody tr");

  rows.forEach(row=>{
    const state=row.dataset.state || "";
    const visible=active.size===0 || active.has(state);
    row.style.display=visible ? "" : "none";

    const cb=row.querySelector('input[name="device_key"]');
    if(cb && active.size>0){
      cb.checked=visible;
    } else if(cb && active.size===0){
      cb.checked=false;
    }
  });

  document.querySelectorAll(".triage-card").forEach(card=>{
    const title=card.querySelector(".triage-card-title")?.innerText || "";
    card.classList.toggle("active", Array.from(active).some(state => state.includes(title)));
  });

  updateSelectedCount();
  updateActiveTriageLabel();
}

function toggleTriageState(state, button){
  if(ccocActiveTriageStates.has(state)){
    ccocActiveTriageStates.delete(state);
    if(button) button.classList.remove("active");
  } else {
    ccocActiveTriageStates.add(state);
    if(button) button.classList.add("active");
  }

  applyTriageFilters();
}

function clearTriageFilters(){
  ccocActiveTriageStates.clear();
  document.querySelectorAll(".triage-card").forEach(card=>card.classList.remove("active"));
  applyTriageFilters();
}
