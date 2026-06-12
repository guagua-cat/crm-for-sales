const state = {
  user: null,
  options: null,
};

const loginView = document.getElementById("loginView");
const appView = document.getElementById("appView");
const loginForm = document.getElementById("loginForm");
const visitForm = document.getElementById("visitForm");
const recordsPage = document.getElementById("recordsPage");
const recordList = document.getElementById("recordList");
const toast = document.getElementById("toast");

const province = document.getElementById("province");
const city = document.getElementById("city");
const hospital = document.getElementById("hospital");
const keyPanel = document.getElementById("keyPanel");
const needPanel = document.getElementById("needPanel");
const keyDiseaseArea = document.getElementById("keyDiseaseArea");
const needDiseaseArea = document.getElementById("needDiseaseArea");
const indication = document.getElementById("indication");
const diseaseType = document.getElementById("diseaseType");
const diseaseStage = document.getElementById("diseaseStage");

function showToast(message) {
  toast.textContent = message;
  toast.classList.add("show");
  clearTimeout(showToast.timer);
  showToast.timer = setTimeout(() => toast.classList.remove("show"), 2200);
}

async function api(path, options = {}) {
  const response = await fetch(path, {
    credentials: "same-origin",
    headers: { "Content-Type": "application/json", ...(options.headers || {}) },
    ...options,
  });
  const contentType = response.headers.get("Content-Type") || "";
  const body = contentType.includes("application/json") ? await response.json() : await response.text();
  if (!response.ok) {
    throw new Error(body.error || "请求失败");
  }
  return body;
}

function setOptions(select, items, placeholder) {
  select.innerHTML = "";
  const empty = document.createElement("option");
  empty.value = "";
  empty.textContent = placeholder;
  select.appendChild(empty);
  items.forEach((item) => {
    const option = document.createElement("option");
    option.value = item;
    option.textContent = item;
    select.appendChild(option);
  });
}

function currentPath() {
  return visitForm.elements.visitPath.value;
}

function setGroupDisabled(container, disabled) {
  container.querySelectorAll("input, select, textarea").forEach((control) => {
    control.disabled = disabled;
  });
}

function updatePath() {
  const isKeyMessage = currentPath() === "keyMessage";
  keyPanel.hidden = !isKeyMessage;
  needPanel.hidden = isKeyMessage;
  setGroupDisabled(keyPanel, !isKeyMessage);
  setGroupDisabled(needPanel, isKeyMessage);
  keyDiseaseArea.required = isKeyMessage;
  indication.required = isKeyMessage;
  document.getElementById("keyMessage").required = isKeyMessage;
  needDiseaseArea.required = !isKeyMessage;
  diseaseType.required = !isKeyMessage;
  diseaseStage.required = !isKeyMessage;
  document.getElementById("painPoint").required = !isKeyMessage;
}

function updateLocationOptions() {
  const provinces = Object.keys(state.user.provinces || {});
  setOptions(province, provinces, "请选择省份");
  updateCities();
}

function updateCities() {
  const cities = province.value ? Object.keys(state.user.provinces[province.value] || {}) : [];
  setOptions(city, cities, province.value ? "请选择城市" : "请先选择省份");
  city.disabled = !province.value;
  updateHospitals();
}

function updateHospitals() {
  const hospitals = province.value && city.value ? state.user.provinces[province.value][city.value] || [] : [];
  setOptions(hospital, hospitals, city.value ? "请选择医院" : "请先选择城市");
  hospital.disabled = !city.value;
}

function updateKeyOptions() {
  const areas = Object.keys(state.options.keyMessage);
  if (!keyDiseaseArea.options.length) setOptions(keyDiseaseArea, areas, "请选择疾病领域");
  const area = keyDiseaseArea.value || areas[0];
  keyDiseaseArea.value = area;
  setOptions(indication, state.options.keyMessage[area] || [], "请选择适应症");
}

function updateNeedOptions() {
  const areas = Object.keys(state.options.treatmentNeed);
  if (!needDiseaseArea.options.length) setOptions(needDiseaseArea, areas, "请选择疾病领域");
  const area = needDiseaseArea.value || areas[0];
  needDiseaseArea.value = area;
  const option = state.options.treatmentNeed[area] || { diseaseTypes: [], stages: [] };
  setOptions(diseaseType, option.diseaseTypes, "请选择具体疾病类型");
  setOptions(diseaseStage, option.stages, "请选择疾病阶段");
}

function resetVisitForm() {
  visitForm.reset();
  document.getElementById("visitDate").valueAsDate = new Date();
  updateLocationOptions();
  keyDiseaseArea.innerHTML = "";
  needDiseaseArea.innerHTML = "";
  updateKeyOptions();
  updateNeedOptions();
  visitForm.elements.visitPath.value = "keyMessage";
  updatePath();
}

function renderShell() {
  loginView.hidden = Boolean(state.user);
  appView.hidden = !state.user;
  if (!state.user) return;
  document.getElementById("userName").textContent = state.user.name;
  document.getElementById("userRole").textContent = state.user.role === "admin" ? "管理员" : "医药代表";
  document.getElementById("userTitle").textContent = state.user.title;
  visitForm.hidden = state.user.role === "admin";
  if (state.user.role === "admin") switchTab("records");
}

function switchTab(tab) {
  document.querySelectorAll("#tabs button").forEach((button) => {
    button.classList.toggle("active", button.dataset.tab === tab);
  });
  visitForm.hidden = tab !== "form" || state.user.role === "admin";
  recordsPage.hidden = tab !== "records";
  if (tab === "records") loadVisits();
}

async function loadVisits() {
  const { visits } = await api("/api/visits");
  if (!visits.length) {
    recordList.innerHTML = '<div class="empty">暂无拜访记录</div>';
    return;
  }
  recordList.innerHTML = visits.map((item) => {
    const detail = item.visitPath === "传递关键信息"
      ? `${item.diseaseArea}｜${item.indication}｜${item.keyMessage}`
      : `${item.diseaseArea}｜${item.diseaseType}｜${item.diseaseStage}｜${item.painPoint}`;
    return `
      <article class="record-card">
        <strong>${escapeHtml(item.customerName)} · ${escapeHtml(item.hospital)}</strong>
        <span>${escapeHtml(item.visitDate)}｜${escapeHtml(item.province)} ${escapeHtml(item.city)}｜${escapeHtml(item.representative)}</span>
        <span>${escapeHtml(item.visitPath)}：${escapeHtml(detail)}</span>
      </article>
    `;
  }).join("");
}

function escapeHtml(value) {
  return String(value ?? "").replace(/[&<>"']/g, (char) => ({
    "&": "&amp;",
    "<": "&lt;",
    ">": "&gt;",
    '"': "&quot;",
    "'": "&#39;",
  })[char]);
}

function readVisitPayload() {
  const isKeyMessage = currentPath() === "keyMessage";
  return {
    visitDate: document.getElementById("visitDate").value,
    province: province.value,
    city: city.value,
    hospital: hospital.value,
    customerName: document.getElementById("customerName").value.trim(),
    visitPath: isKeyMessage ? "传递关键信息" : "讨论疾病领域治疗需求",
    diseaseArea: isKeyMessage ? keyDiseaseArea.value : needDiseaseArea.value,
    indication: isKeyMessage ? indication.value : "",
    keyMessage: isKeyMessage ? document.getElementById("keyMessage").value.trim() : "",
    diseaseType: isKeyMessage ? "" : diseaseType.value,
    diseaseStage: isKeyMessage ? "" : diseaseStage.value,
    painPoint: isKeyMessage ? "" : document.getElementById("painPoint").value.trim(),
  };
}

loginForm.addEventListener("submit", async (event) => {
  event.preventDefault();
  try {
    const { user } = await api("/api/login", {
      method: "POST",
      body: JSON.stringify({
        username: document.getElementById("username").value.trim(),
        password: document.getElementById("password").value,
      }),
    });
    state.user = user;
    state.options = (await api("/api/options")).options;
    renderShell();
    if (user.role !== "admin") resetVisitForm();
    showToast("登录成功");
  } catch (error) {
    showToast(error.message);
  }
});

visitForm.addEventListener("submit", async (event) => {
  event.preventDefault();
  if (!visitForm.reportValidity()) return;
  try {
    await api("/api/visits", { method: "POST", body: JSON.stringify(readVisitPayload()) });
    resetVisitForm();
    showToast("提交成功");
  } catch (error) {
    showToast(error.message);
  }
});

document.getElementById("logoutBtn").addEventListener("click", async () => {
  await api("/api/logout", { method: "POST", body: "{}" });
  state.user = null;
  renderShell();
  showToast("已退出");
});

document.getElementById("refreshBtn").addEventListener("click", loadVisits);
document.querySelectorAll("#tabs button").forEach((button) => button.addEventListener("click", () => switchTab(button.dataset.tab)));
document.querySelectorAll('input[name="visitPath"]').forEach((input) => input.addEventListener("change", updatePath));
province.addEventListener("change", updateCities);
city.addEventListener("change", updateHospitals);
keyDiseaseArea.addEventListener("change", updateKeyOptions);
needDiseaseArea.addEventListener("change", updateNeedOptions);

(async function boot() {
  try {
    state.options = (await api("/api/options")).options;
    const { user } = await api("/api/me");
    state.user = user;
    renderShell();
    if (user?.role !== "admin") resetVisitForm();
  } catch (error) {
    renderShell();
  }
})();
