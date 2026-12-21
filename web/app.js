/* 橘子小说清理器 前端 —— 纯 vanilla JS，样式全部走 Tailwind 类，不改 DOM 结构之外的样式 */

/* ------------------------------- 图标（Lucide 线性图标） ------------------------------- */
const ICONS = {
  shield: '<path d="M20 13c0 5-3.5 7.5-7.66 8.95a1 1 0 0 1-.67-.01C7.5 20.5 4 18 4 13V6a1 1 0 0 1 1-1c2 0 4.5-1.2 6.24-2.72a1.17 1.17 0 0 1 1.52 0C14.51 3.81 17 5 19 5a1 1 0 0 1 1 1z"/><path d="m9 12 2 2 4-4"/>',
  sparkles: '<path d="m12 3-1.9 5.8a2 2 0 0 1-1.287 1.288L3 12l5.8 1.9a2 2 0 0 1 1.288 1.287L12 21l1.9-5.8a2 2 0 0 1 1.287-1.288L21 12l-5.8-1.9a2 2 0 0 1-1.288-1.287Z"/>',
  copy: '<rect x="8" y="8" width="14" height="14" rx="2"/><path d="M4 16c-1.1 0-2-.9-2-2V4c0-1.1.9-2 2-2h10c1.1 0 2 .9 2 2"/>',
  layers: '<path d="m12.83 2.18a2 2 0 0 0-1.66 0L2.6 6.08a1 1 0 0 0 0 1.83l8.58 3.91a2 2 0 0 0 1.66 0l8.58-3.9a1 1 0 0 0 0-1.83Z"/><path d="m22 17.65-9.17 4.16a2 2 0 0 1-1.66 0L2 17.65"/><path d="m22 12.65-9.17 4.16a2 2 0 0 1-1.66 0L2 12.65"/>',
  'file-plus': '<path d="M15 2H6a2 2 0 0 0-2 2v16a2 2 0 0 0 2 2h12a2 2 0 0 0 2-2V7Z"/><path d="M14 2v4a2 2 0 0 0 2 2h4"/><path d="M9 15h6"/><path d="M12 12v6"/>',
  'folder-open': '<path d="m6 14 1.45-2.9A2 2 0 0 1 9.24 10H20a2 2 0 0 1 1.94 2.5l-1.55 6a2 2 0 0 1-1.94 1.5H4a2 2 0 0 1-2-2V5c0-1.1.9-2 2-2h3.93a2 2 0 0 1 1.66.9l.82 1.2a2 2 0 0 0 1.66.9H18a2 2 0 0 1 2 2v2"/>',
  'folder-search': '<path d="M10 10.5a1.5 1.5 0 1 0 3 0 1.5 1.5 0 0 0-3 0"/><path d="m13 13 2 2"/><path d="M20 20a2 2 0 0 0 2-2V8a2 2 0 0 0-2-2h-7.9a2 2 0 0 1-1.69-.9L9.6 3.9A2 2 0 0 0 7.93 3H4a2 2 0 0 0-2 2v13a2 2 0 0 0 2 2Z"/>',
  x: '<path d="M18 6 6 18"/><path d="m6 6 12 12"/>',
  trash: '<path d="M3 6h18"/><path d="M19 6v14a2 2 0 0 1-2 2H7a2 2 0 0 1-2-2V6"/><path d="M8 6V4a2 2 0 0 1 2-2h4a2 2 0 0 1 2 2v2"/><path d="M10 11v6"/><path d="M14 11v6"/>',
  play: '<path d="M6 3v18l15-9Z"/>',
  eye: '<path d="M2 12s3-7 10-7 10 7 10 7-3 7-10 7-10-7-10-7Z"/><circle cx="12" cy="12" r="3"/>',
  refresh: '<path d="M3 12a9 9 0 0 1 9-9 9.75 9.75 0 0 1 6.74 2.74L21 8"/><path d="M21 3v5h-5"/><path d="M21 12a9 9 0 0 1-9 9 9.75 9.75 0 0 1-6.74-2.74L3 16"/><path d="M3 21v-5h5"/>',
  check: '<path d="M20 6 9 17l-5-5"/>',
  alert: '<path d="m21.73 18-8-14a2 2 0 0 0-3.48 0l-8 14A2 2 0 0 0 4 21h16a2 2 0 0 0 1.73-3Z"/><path d="M12 9v4"/><path d="M12 17h.01"/>',
  chevron: '<path d="m9 18 6-6-6-6"/>',
};

function icon(name, cls = "h-4 w-4") {
  return `<svg class="${cls}" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2"
    stroke-linecap="round" stroke-linejoin="round" aria-hidden="true">${ICONS[name] || ""}</svg>`;
}
function mountIcons(root = document) {
  root.querySelectorAll("[data-icon]").forEach((el) => {
    el.innerHTML = icon(el.dataset.icon, el.dataset.iconSize || "h-4 w-4");
  });
}

/* ------------------------------- 基础工具 ------------------------------- */
const $ = (s, r = document) => r.querySelector(s);
const $$ = (s, r = document) => [...r.querySelectorAll(s)];

async function api(path, body) {
  const res = await fetch(path, {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify(body || {}),
  });
  const text = await res.text();
  let data = null;
  try {
    data = text ? JSON.parse(text) : {};
  } catch {
    data = null;
  }
  if (!res.ok) {
    let msg = data && data.error ? String(data.error) : text || res.statusText;
    msg = msg.trim().split("\n").filter(Boolean).pop() || msg;
    throw new Error(msg);
  }
  return data || {};
}

let toastTimer = null;
function toast(msg, kind = "info") {
  const el = $("#toast");
  el.innerHTML = `<div class="flex items-start gap-2">
      <span class="${kind === "error" ? "text-danger" : "text-primary"} mt-0.5">${icon(kind === "error" ? "alert" : "check")}</span>
      <span class="whitespace-pre-wrap">${escapeHtml(msg)}</span></div>`;
  el.classList.remove("hidden");
  clearTimeout(toastTimer);
  toastTimer = setTimeout(() => el.classList.add("hidden"), 4200);
}

function escapeHtml(s) {
  return String(s).replace(/[&<>"']/g, (c) => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" }[c]));
}

function confirmDialog({ title, body, list = "", okText = "确认" }) {
  return new Promise((resolve) => {
    const dlg = $("#dialog");
    $("#dialog-title").textContent = title;
    $("#dialog-body").textContent = body;
    $("#dialog-list").textContent = list;
    $("#dialog-list").classList.toggle("hidden", !list);
    $("#dialog-ok").textContent = okText;
    dlg.classList.remove("hidden");
    dlg.classList.add("flex");
    const done = (v) => {
      dlg.classList.add("hidden");
      dlg.classList.remove("flex");
      $("#dialog-ok").onclick = null;
      $("#dialog-cancel").onclick = null;
      resolve(v);
    };
    $("#dialog-ok").onclick = () => done(true);
    $("#dialog-cancel").onclick = () => done(false);
  });
}

/* ------------------------------- 状态 ------------------------------- */
const RULES = [
  ["drop_ad_lines", "删除广告 / 推广行"],
  ["drop_url_lines", "删除含网址 / 邮箱的行"],
  ["drop_symbol_lines", "删除纯符号分隔行"],
  ["strip_pagination", "清除“本章未完 / 下一页”"],
  ["remove_garble", "清除乱码字符"],
  ["strip_spaces", "去行首尾空白 / 全角空格"],
  ["fix_chapter_titles", "规范化章节标题"],
  ["remove_cjk_spaces", "去汉字之间的空格"],
  ["dedup_paragraphs", "删除全文重复段落"],
  ["remove_all_blank", "删除所有空行"],
];

const state = {
  tab: "clean",
  picking: false,
  opt: null,
  clean: { files: [], task: null, busy: false },
  dup: { groups: [], task: null, busy: false, expanded: new Set(), focus: null },
  ver: { groups: [], task: null, busy: false, expanded: new Set(), focus: null, filter: "all" },
};

const preview = { gi: null, sides: [], cache: {} };

const FILTERS = [
  ["all", "全部"],
  ["keep", "保留"],
  ["pending", "待确认"],
  ["manual", "需要你决定"],
  ["drop", "可移除"],
];

function verCat(r, g) {
  if (g.manual) return "manual";
  if (r.keep) return "keep";
  if (r.pending) return "pending";
  return "drop";
}

function pct(v) {
  return v == null || isNaN(v) ? "—" : Math.round(v * 100) + "%";
}

const WAYS = [
  ["backup", "移到备份文件夹（推荐，可随时找回）"],
  ["trash", "移到系统回收站"],
  ["delete", "直接永久删除"],
];

/* ------------------------------- 页签 ------------------------------- */
function setTab(tab) {
  state.tab = tab;
  $$(".tab-btn").forEach((b) => {
    const on = b.dataset.tab === tab;
    b.classList.toggle("tab-active", on);
    b.classList.toggle("text-muted", !on);
  });
  $$("[data-panel]").forEach((p) => p.classList.toggle("hidden", p.dataset.panel !== tab));
}

/* ------------------------------- ① 清理 ------------------------------- */
function renderRules() {
  const box = $("#rules");
  const opt = state.opt || {};
  box.innerHTML = RULES.map(
    ([key, label]) => `
    <label class="flex cursor-pointer items-center gap-2 text-sm">
      <input type="checkbox" data-rule="${key}" class="peer sr-only" ${opt[key] !== false ? "checked" : ""} />
      <span class="box"></span><span>${label}</span>
    </label>`
  ).join("");
  $("#keep-enc").checked = opt.keep_original_encoding === true;
  $("#extra-words").value = (opt.extra_words || []).join("、");
}

function currentRules() {
  const out = {};
  $$("[data-rule]").forEach((el) => (out[el.dataset.rule] = el.checked));
  out.keep_original_encoding = $("#keep-enc").checked;
  out.extra_words = $("#extra-words").value.split(/[、,，\s]+/).filter(Boolean);
  return out;
}

function renderCleanList() {
  const box = $("#clean-list");
  const files = state.clean.files;
  $("#clean-count").textContent = `已选 ${files.length} 个文件`;
  if (!files.length) {
    box.innerHTML = `<p class="px-2 py-1 text-muted">还没有添加文件。</p>`;
    return;
  }
  box.innerHTML = files
    .map(
      (f, i) => `<div class="group flex items-center gap-2 rounded-md px-2 py-1 hover:bg-card">
        <span class="text-muted">${icon("check", "h-3.5 w-3.5")}</span>
        <span class="min-w-0 flex-1 truncate" title="${escapeHtml(f)}">${escapeHtml(f)}</span>
        <button data-del="${i}" class="rounded p-1 text-muted opacity-0 hover:bg-slate-100 group-hover:opacity-100">${icon("x", "h-3.5 w-3.5")}</button>
      </div>`
    )
    .join("");
}

async function pickPaths(kind) {
  // 系统的选择窗口可能被浏览器挡住，所以先给出可读的提示，超时也一定会有反馈
  if (state.picking) {
    toast("选择窗口已经打开了，先把那个窗口关掉再点。", "error");
    return null;
  }
  state.picking = true;
  toast("已打开系统的选择窗口。如果没看到，按 Alt+Tab 或看一下任务栏。", "info");
  try {
    const r = await api("/api/pick", { kind });
    if (r.error) {
      toast(r.error, "error");
      return null;
    }
    return r.paths && r.paths.length ? r.paths : null;
  } catch (e) {
    toast("打开选择窗口失败：" + (e.message || e) + "\n可以直接在上面的输入框里粘贴文件夹路径。", "error");
    return null;
  } finally {
    state.picking = false;
  }
}

async function addPaths(kind) {
  const paths = await pickPaths(kind);
  if (!paths) return;
  const set = new Set(state.clean.files);
  paths.forEach((p) => set.add(p));
  state.clean.files = [...set];
  renderCleanList();
}

async function cleanPreview() {
  if (!state.clean.files.length) return toast("先添加要清理的文件", "error");
  $("#clean-status").textContent = "正在生成预览…";
  try {
    const r = await api("/api/clean/preview", { paths: state.clean.files, rules: currentRules() });
    $("#clean-preview").textContent = r.text;
    $("#clean-status").textContent = "预览完成";
  } catch (e) {
    $("#clean-status").textContent = "预览失败";
    toast(String(e.message || e), "error");
  }
}

async function cleanRun() {
  if (!state.clean.files.length) return toast("先添加要清理的文件", "error");
  const r = await api("/api/clean/run", {
    paths: state.clean.files,
    rules: currentRules(),
    out_dir: $("#out-dir").value.trim(),
  });
  state.clean.task = r.task;
  state.clean.busy = true;
  $("#clean-status").textContent = "正在清理…";
  pollTask("clean");
}

/* ------------------------------- ② ③ 表格 ------------------------------- */
function sizeText(n) {
  const u = ["B", "KB", "MB", "GB"];
  let i = 0;
  while (n >= 1024 && i < u.length - 1) { n /= 1024; i++; }
  return i === 0 ? `${Math.round(n)} B` : `${n.toFixed(1)} ${u[i]}`;
}

function renderVerFilters(st) {
  const host = $("#ver-filters");
  if (!host) return;
  const counts = { all: 0, keep: 0, pending: 0, manual: 0, drop: 0 };
  st.groups.forEach((g) => g.rows.forEach((r) => counts[verCat(r, g)]++));
  counts.all = counts.keep + counts.pending + counts.manual + counts.drop;
  host.innerHTML = FILTERS.map(([k, label]) =>
    `<button type="button" data-filter="${k}" class="chip ${st.filter === k ? "chip-on" : ""}">${label} ${counts[k]}</button>`
  ).join("");
}

function renderGroupTable(kind, keepView) {
  const st = state[kind];
  const host = $(`#${kind}-table`);
  const isVer = kind === "ver";
  // 表格是内部滚动的，重建 innerHTML 会把滚动位置清零，所以先记下来
  const oldWrap = host.querySelector(".thead-wrap");
  const oldScroll = oldWrap ? oldWrap.scrollTop : 0;
  if (!st.groups.length) {
    host.innerHTML = `<div class="flex flex-col items-center justify-center gap-2 rounded-lg border border-line bg-bg py-14 text-sm text-muted">
        ${icon("folder-search", "h-6 w-6")}<span>还没扫描。点左上角「选择文件夹并扫描」。</span></div>`;
    $(`#${kind}-summary`).textContent = "未扫描";
    return;
  }
  const head = isVer
    ? `<th class="w-[28%]">文件 / 分组</th><th class="num w-[8%]">字数</th><th class="num w-[7%]">章数</th>
       <th class="num w-[10%]">最后一章</th><th class="w-[15%]">修改时间</th><th class="w-[32%]">结论</th>`
    : `<th class="w-[48%]">文件 / 分组</th><th class="num w-[12%]">大小</th><th class="w-[22%]">修改时间</th><th class="w-[18%]">处理</th>`;

  const groupEntries = st.groups.map((g, gi) => ({ g, gi }));
  if (isVer && st.filter !== "all") {
    groupEntries.forEach(({ g, gi }) => { g._visible = g.rows.some((r) => verCat(r, g) === st.filter); });
  } else {
    groupEntries.forEach(({ g }) => { g._visible = true; });
  }
  const visible = groupEntries.filter(({ g }) => g._visible);
  renderVerFilters(st);

  const rows = visible.map(({ g, gi }) => {
    const open = st.expanded.has(gi);
    const best = g.rows.find((r) => r.keep) || g.rows[0] || {};
    const stats = isVer
      ? `<td class="num text-muted">${best.chars ?? "—"}</td>
         <td class="num text-muted">${best.chapters || "—"}</td>
         <td class="num text-muted">${best.last_num ? "第" + best.last_num + "章" : "—"}</td>
         <td class="whitespace-nowrap text-muted">${best.mtime || "—"}</td>`
      : `<td class="num text-muted">${best.size != null ? sizeText(best.size) : "—"}</td>
         <td class="whitespace-nowrap text-muted">${best.mtime || "—"}</td>`;
    const groupRow = `<tr class="row-group cursor-pointer" data-group="${gi}">
      <td>
        <div class="flex items-center gap-2">
          <span class="text-muted transition-transform ${open ? "rotate-90" : ""}">${icon("chevron", "h-3.5 w-3.5")}</span>
          <span class="min-w-0 truncate">${escapeHtml(g.label)}</span>
        </div>
      </td>
      ${stats}
      <td><div class="flex flex-wrap items-center gap-1">
        ${(() => {
          if (g.manual) return `<span class="tag tag-wait">需要你决定</span>`;
          const nWait = g.rows.filter((r) => r.pending && !r.keep).length;
          const nDrop = g.rows.filter((r) => !r.keep && !r.pending).length;
          return (
            (nDrop ? `<span class="tag tag-drop">${nDrop} 个移除</span>` : "") +
            (nWait ? `<span class="tag tag-wait">${nWait} 个待确认</span>` : "")
          );
        })()}
      </div></td>
    </tr>`;

    let visibleRows = g.rows.map((r, ri) => ({ r, ri }));
    if (isVer && st.filter !== "all") {
      visibleRows = visibleRows.filter(({ r }) => verCat(r, g) === st.filter);
    }
    const childRows = open && visibleRows.length
      ? visibleRows
          .map(
            ({ r, ri }) => `<tr class="row-child ${r.keep ? "keep" : r.pending ? "wait" : "drop"} cursor-pointer" data-group="${gi}" data-row="${ri}">
        <td>
          <div class="flex items-center gap-2">
            <span class="box ${r.keep ? "border-primary bg-primary" : ""}">
              ${r.keep ? `<span class="text-white">${icon("check", "h-3 w-3")}</span>` : ""}
            </span>
            <span class="min-w-0 flex-1 truncate ${r.keep ? "" : "text-muted"}" title="${escapeHtml(r.path)}">${escapeHtml(r.name)}</span>
            ${
              g.manual
                ? `<button type="button" class="btn-reveal" data-reveal="${escapeHtml(r.path)}" title="打开文件所在位置，自己比一比" aria-label="打开文件所在位置">${icon("folder-open", "h-3.5 w-3.5")}</button>`
                : ""
            }
            ${
              isVer
                ? `<button type="button" class="btn-reveal" data-preview="${gi}" title="并排预览对照" aria-label="预览对照">${icon("eye", "h-3.5 w-3.5")}</button>`
                : ""
            }
          </div>
        </td>
        ${
          isVer
            ? `<td class="num">${r.chars}</td><td class="num">${r.chapters || "—"}</td>
               <td class="num">${r.last_num ? "第" + r.last_num + "章" : "—"}</td><td class="whitespace-nowrap">${r.mtime}</td>`
            : `<td class="num">${sizeText(r.size)}</td><td class="whitespace-nowrap">${r.mtime}</td>`
        }
        <td>${
          r.keep
            ? `<span class="tag tag-keep">保留</span>`
            : r.pending
            ? `<span class="block text-xs leading-snug line-clamp-2 text-ink" title="${escapeHtml(r.reason || "")}">${escapeHtml(r.reason || "待确认")}</span>`
            : `<span class="block text-xs leading-snug line-clamp-2 text-muted" title="${escapeHtml("移除 · " + (r.reason || "旧版"))}">移除 · ${escapeHtml(r.reason || "旧版")}</span>`
        }
        ${r.sim_label ? `<span class="mt-0.5 block text-[11px] text-muted">${escapeHtml(r.sim_label)} · 覆盖率 ${pct(r.sim_cover)} · 重合度 ${pct(r.sim_jac)}</span>` : ""}</td>
      </tr>`
          )
          .join("")
      : "";

    return groupRow + childRows;
  });

  host.innerHTML = `<div class="thead-wrap"><table class="tbl"><thead><tr>${head}</tr></thead><tbody>${rows.join("")}</tbody></table></div>`;

  // 恢复原来的滚动位置；如果是点某一组，就把它滚到框中间，而不是跳回第一本
  const wrap = host.querySelector(".thead-wrap");
  if (wrap) {
    wrap.scrollTop = oldScroll;
    if (keepView && keepView.gi != null) {
      const tr = wrap.querySelector(`tr[data-group="${keepView.gi}"]`);
      if (tr) {
        const wr = wrap.getBoundingClientRect();
        const tr2 = tr.getBoundingClientRect();
        wrap.scrollTop = Math.max(0, wrap.scrollTop + (tr2.top - wr.top) - (wrap.clientHeight - tr2.height) / 2);
      }
    }
  }

  const total = st.groups.reduce((a, g) => a + g.rows.length, 0);
  const kept = st.groups.reduce((a, g) => a + g.rows.filter((r) => r.keep).length, 0);
  const wait = st.groups.reduce((a, g) => a + g.rows.filter((r) => r.pending && !r.keep).length, 0);
  const removed = st.groups.reduce((a, g) => a + g.rows.filter((r) => !r.keep && !r.pending).length, 0);
  const waste = st.groups.reduce((a, g) => a + g.rows.filter((r) => !r.keep && !r.pending).reduce((b, r) => b + (r.size || 0), 0), 0);
  const manualGroups = st.groups.filter((g) => g.manual).length;
  $(`#${kind}-summary`).textContent =
    st.busy
      ? "正在扫描…"
      : `${st.groups.length} 组 · ${total} 个文件    保留 ${kept}${wait ? `    待确认 ${wait}（不会删）` : ""}${manualGroups ? `    ${manualGroups} 组需要你决定` : ""}    可移除 ${removed}    可省 ${sizeText(waste)}`;
}

function bindTableEvents(kind) {
  const host = $(`#${kind}-table`);
  host.addEventListener("click", (ev) => {
    // 预览对照：并排打开这一组的开头/结尾
    const pv = ev.target.closest("[data-preview]");
    if (pv) {
      ev.stopPropagation();
      openPreview(Number(pv.dataset.preview));
      return;
    }
    // 「打开位置」不看文件内容、也不改结论，只是把资源管理器叫出来让用户自己比
    const rev = ev.target.closest("[data-reveal]");
    if (rev) {
      ev.stopPropagation();
      api("/api/reveal", { path: rev.dataset.reveal }).then((r) => {
        if (r && r.error) toast(r.error, "error");
      });
      return;
    }
    const tr = ev.target.closest("tr[data-group]");
    if (!tr) return;
    const st = state[kind];
    const gi = Number(tr.dataset.group);
    const g = st.groups[gi];
    if (!g) return;
    if (tr.classList.contains("row-child")) {
      const ri = Number(tr.dataset.row);
      // 点哪个版本就留哪个：这一组由你自己定了，待确认标记一并清掉
      g.rows.forEach((r, i) => {
        r.keep = i === ri;
        r.pending = false;
      });
      st.focus = { gi, ri };
      renderGroupTable(kind, { gi });
    } else {
      if (st.expanded.has(gi)) st.expanded.delete(gi);
      else st.expanded.add(gi);
      renderGroupTable(kind, { gi });
    }
  });
}

/* ------------------------------- 版本对照预览 ------------------------------- */
function closePreview() {
  const modal = $("#preview-modal");
  modal.classList.add("hidden");
  modal.classList.remove("flex");
  preview.gi = null;
}

async function openPreview(gi) {
  const g = state.ver.groups[gi];
  if (!g) return;
  preview.gi = gi;
  preview.sides = g.rows.map(() => "head");
  preview.cache = {};
  $("#preview-title").textContent = g.label;
  const modal = $("#preview-modal");
  modal.classList.remove("hidden");
  modal.classList.add("flex");
  const body = $("#preview-body");
  body.style.gridTemplateColumns = `repeat(${Math.min(g.rows.length, 3)}, minmax(0, 1fr))`;
  body.innerHTML = g.rows.map((r, ri) => previewCardShell(g, r, ri)).join("");
  g.rows.forEach((r, ri) => loadPreviewRow(g, ri));
}

function previewCardShell(g, r, ri) {
  const best = g.rows.find((x) => x.keep) || g.rows[0];
  const diff = best && best.chars != null ? best.chars - r.chars : 0;
  const diffTxt = diff > 0 ? `少 ${diff} 字` : diff < 0 ? `多 ${-diff} 字` : "字数持平";
  const sim = r.sim_label
    ? `<div class="mt-1 text-[11px] text-muted">${escapeHtml(r.sim_label)} · 覆盖率 ${pct(r.sim_cover)} · 重合度 ${pct(r.sim_jac)}</div>`
    : "";
  return `<div class="flex min-h-[300px] flex-col rounded-lg border border-line bg-bg">
    <div class="border-b border-line px-3 py-2.5">
      <div class="truncate text-sm font-medium" title="${escapeHtml(r.path)}">${escapeHtml(r.name)}</div>
      <div class="mt-0.5 text-[11px] text-muted">${r.chars} 字 · ${sizeText(r.size)} · ${diffTxt}</div>
      ${sim}
      <div class="mt-2 flex gap-1">
        <button type="button" class="chip pv-side ${preview.sides[ri] === "head" ? "chip-on" : ""}" data-side="${ri}" data-when="head">从头阅读</button>
        <button type="button" class="chip pv-side ${preview.sides[ri] === "tail" ? "chip-on" : ""}" data-side="${ri}" data-when="tail">结尾阅读</button>
      </div>
    </div>
    <div id="pv-body-${ri}" class="flex-1 overflow-auto whitespace-pre-wrap px-3 py-2 font-mono text-xs leading-6 text-muted">加载中…</div>
    <div class="border-t border-line p-2.5">
      <button type="button" class="btn btn-secondary w-full" data-preview-keep="${ri}">我已检查，保留这个</button>
    </div>
  </div>`;
}

async function loadPreviewRow(g, ri) {
  const r = g.rows[ri];
  const side = preview.sides[ri];
  const key = r.path + "|" + side;
  if (!preview.cache[key]) {
    preview.cache[key] = await api("/api/preview", { path: r.path, side });
  }
  const data = preview.cache[key];
  const box = $(`#pv-body-${ri}`);
  if (!box) return;
  if (!data || data.error) {
    box.textContent = (data && data.error) || "读取失败";
    return;
  }
  box.innerHTML = data.lines.length
    ? data.lines.map((ln) => `<div>${escapeHtml(ln)}</div>`).join("")
    : "<div class='text-muted'>（没有可显示的正文）</div>";
}

function previewKeep(ri) {
  const g = state.ver.groups[preview.gi];
  if (!g) return;
  g.rows.forEach((r, i) => { r.keep = i === ri; r.pending = false; });
  closePreview();
  renderGroupTable("ver", { gi: preview.gi });
  toast("已改为保留这一本");
}

function bindPreviewModal() {
  $("#preview-close").onclick = closePreview;
  $("#preview-modal").addEventListener("click", (ev) => {
    if (ev.target === ev.currentTarget) closePreview();
  });
  $("#preview-body").addEventListener("click", (ev) => {
    const side = ev.target.closest("[data-side]");
    if (side) {
      const ri = Number(side.dataset.side);
      preview.sides[ri] = side.dataset.when;
      $$("[data-side]").forEach((b) => {
        const bRi = Number(b.dataset.side);
        b.classList.toggle("chip-on", bRi === ri && b.dataset.when === preview.sides[ri]);
      });
      const g = state.ver.groups[preview.gi];
      if (g) loadPreviewRow(g, ri);
      return;
    }
    const keep = ev.target.closest("[data-preview-keep]");
    if (keep) previewKeep(Number(keep.dataset.previewKeep));
  });
}

async function startGroupScan(kind, dirOverride) {
  const st = state[kind];
  if (st.busy) return;
  let dir = dirOverride != null ? String(dirOverride).trim() : "";
  if (!dir) {
    const picked = await pickPaths("folder");
    dir = picked && picked.length ? picked[0] : "";
  }
  const ignoreAds = kind === "dup" ? $("#dup-ignore-ads").checked : false;
  const deep = kind === "ver" ? !!$("#ver-deep")?.checked : false;
  const autoLow = kind === "ver" ? !!$("#ver-auto")?.checked : false;

  if (!dir) {
    st.busy = false;
    return;
  }

  st.busy = true;
  $(`#${kind}-status`).textContent = "正在检查文件夹…";
  try {
    let res = await api("/api/scan", { mode: kind, dir, ignore_ads: ignoreAds, deep, auto_low: autoLow });
    if (res.need_confirm) {
      st.busy = false;
      const secs = Math.max(1, Math.round(res.bytes / (40 * 1024 * 1024)));
      const ok = await confirmDialog({
        title: "扫描范围比较大",
        body: `要分析 ${res.files} 个文件，约 ${sizeText(res.bytes)}。\n普通硬盘大概要 ${secs} 秒到 ${Math.max(2, Math.round(secs / 2))} 分钟。\n\n进度条和数字在动就说明它在干活，随时可以取消。要继续吗？`,
        okText: "继续",
      });
      if (!ok) {
        $(`#${kind}-status`).textContent = "已取消";
        return;
      }
      st.busy = true;
      res = await api("/api/scan", { mode: kind, dir, ignore_ads: ignoreAds, confirm: true, deep, auto_low: autoLow });
    }
    if (res.error) throw new Error(res.error);

    st.groups = [];
    st.expanded = new Set();
    st.dir = dir;
    renderGroupTable(kind);
    const logEl = $(`#${kind}-log`);
    const stEl = $(`#${kind}-status`);
    const cancelEl = $(`#${kind}-cancel`);
    if (logEl) logEl.textContent = "";
    if (stEl) stEl.textContent = "正在列出文件…";
    if (cancelEl) cancelEl.disabled = false;
    st.task = res.task;
    pollTask(kind);
  } catch (e) {
    st.busy = false;
    $(`#${kind}-status`).textContent = "没能开始扫描";
    toast(String(e.message || e), "error");
  }
}

function scanTypedPath(kind) {
  const el = $(`#${kind}-path`);
  const v = el ? el.value.trim().replace(/^"+|"+$/g, "") : "";
  if (!v) return toast("先把文件夹路径粘贴到输入框里（资源管理器地址栏可以直接复制）", "error");
  startGroupScan(kind, v);
}

async function pollTask(kind) {
  const st = state[kind];
  if (!st.task) return;
  let r;
  try {
    r = await fetch(`/api/progress?task=${st.task}`).then((x) => x.json());
  } catch {
    setTimeout(() => pollTask(kind), 600);
    return;
  }

  const bar = $(`#${kind}-bar`);
  const status = $(`#${kind}-status`);
  const log = $(`#${kind}-log`);

  const pct = `${r.total ? Math.min(100, (r.done / r.total) * 100) : 0}%`;
  if (bar) bar.style.width = pct;
  if (r.unit === "bytes") {
    const doneMb = (r.done / 1048576).toFixed(1);
    const totalMb = (r.total / 1048576).toFixed(1);
    if (status) status.textContent = `${r.label || "已分析"} ${doneMb} MB / ${totalMb} MB${r.eta != null ? ` · 约剩 ${r.eta} 秒` : ""}`;
  } else {
    if (status) status.textContent = `${r.label || "处理中"} ${r.done}/${r.total}${r.eta != null ? ` · 约剩 ${r.eta} 秒` : ""}`;
  }
  if (log && r.logs && r.logs.length) {
    log.textContent = r.logs.join("\n");
    log.scrollTop = log.scrollHeight;
  }

  if (r.state === "running") {
    st.timer = setTimeout(() => pollTask(kind), 450);
    return;
  }

  st.busy = false;
  st.task = null;
  if (bar) bar.style.width = r.state === "done" ? "100%" : "0%";
  const cancelBtn = $(`#${kind}-cancel`);
  if (cancelBtn) cancelBtn.disabled = true;

  if (r.state === "done") {
    if (kind === "clean") {
      const cs = $("#clean-status");
      if (cs) cs.textContent = "清理完成";
      const cp = $("#clean-preview");
      if (cp) cp.textContent = r.text || "";
      toast("清理完成，结果已写入输出目录");
      return;
    }
    st.groups = r.groups || [];
    // 需要你决定的组默认展开，省得再点一次
    const manualIdx = st.groups.map((g, i) => (g.manual ? i : -1)).filter((i) => i >= 0);
    st.expanded = new Set([
      ...(st.groups.length <= 30 ? st.groups.map((_, i) => i) : []),
      ...manualIdx,
    ]);
    renderGroupTable(kind);
    if (status) status.textContent = `扫描完成：${st.groups.length} 组`;
    toast(`扫描完成：${st.groups.length} 组`);
  } else if (r.state === "cancelled") {
    if (status) status.textContent = "已取消（没有改动任何文件）";
  } else {
    if (status) status.textContent = "出错了";
    toast(r.error || "扫描出错", "error");
  }
}

async function execGroup(kind) {
  const st = state[kind];
  const victims = st.groups.flatMap((g) => g.rows.filter((r) => !r.keep && !r.pending).map((r) => r.path));
  if (!victims.length) return toast("没有需要处理的文件"+ (st.groups.some((g) => g.rows.some((r) => r.pending)) ? "（标「待确认」的不会动，要删就点那一行改成移除）" : ""));
  const way = $(`#${kind}-way`).value;
  const size = st.groups.flatMap((g) => g.rows).filter((r) => !r.keep && !r.pending).reduce((a, r) => a + (r.size || 0), 0);
  const list = victims.slice(0, 10).map((p) => "  " + p.split("\\").pop()).join("\n");
  const nManual = st.groups.filter((g) => g.manual).length;
  const ok = await confirmDialog({
    title: "确认处理这些文件？",
    body: `共 ${victims.length} 个文件，约 ${sizeText(size)}\n方式：${WAYS.find((w) => w[0] === way)[1]}`
      + (nManual ? `\n\n另有 ${nManual} 组「需要你决定」，本次不会动。` : "")
      + `\n\n只有你点「确认」才会动手。`,
    list: victims.length > 10 ? list + `\n  …等共 ${victims.length} 个` : list,
    okText: way === "delete" ? "永久删除" : "确认",
  });
  if (!ok) return;

  $(`#${kind}-status`).textContent = "正在处理…";
  const r = await api("/api/exec", { paths: victims, way, root: st.dir });
  if (r.ok || r.ok === 0) {
    const failed = new Set((r.fails || []).map((f) => f[0]));
    st.groups.forEach((g) => (g.rows = g.rows.filter((row) => !failed.has(row.path) && (row.keep || !victims.includes(row.path)))));
    st.groups = st.groups.filter((g) => g.rows.length > 1);
    renderGroupTable(kind);
    toast(`完成：处理 ${r.ok} 个${r.fails && r.fails.length ? `，失败 ${r.fails.length} 个` : ""}${r.dest ? `\n已移到：${r.dest}` : ""}`);
    $(`#${kind}-status`).textContent = `已处理 ${r.ok} 个`;
  } else {
    toast(r.error || "处理失败", "error");
  }
}

/* ------------------------------- 启动 ------------------------------- */
async function boot() {
  mountIcons();
  WAYS.forEach(([v, t]) => {
    ["dup", "ver"].forEach((k) => {
      const sel = $(`#${k}-way`);
      sel.insertAdjacentHTML("beforeend", `<option value="${v}">${t}</option>`);
    });
  });

  try {
    state.opt = await fetch("/api/state").then((r) => r.json());
  } catch {
    state.opt = {};
  }
  renderRules();
  // 上次扫描的结果还在，就直接显示，不用重扫
  ["dup", "ver"].forEach((k) => {
    const last = state.opt.last && state.opt.last[k];
    if (last && Array.isArray(last.groups)) {
      state[k].groups = last.groups;
      state[k].dir = last.dir || "";
      const n = last.groups.reduce((a, g) => a + (g.rows ? g.rows.length : 0), 0);
      const txt = `上次结果：${last.groups.length} 组 · ${n} 个文件`;
      $(`#${k}-status`).textContent = txt;
      const bar = $(`#${k}-bar`);
      if (bar) bar.style.width = "100%";
      if (last.logs && last.logs.length) $(`#${k}-log`).textContent = last.logs.join("\n");
    }
  });
  renderCleanList();
  renderGroupTable("dup");
  renderGroupTable("ver");
  bindTableEvents("dup");
  bindTableEvents("ver");
  bindPreviewModal();
  setTab("clean");

  $("#ver-filters").addEventListener("click", (ev) => {
    const b = ev.target.closest("[data-filter]");
    if (!b) return;
    state.ver.filter = b.dataset.filter;
    renderGroupTable("ver");
  });

  $$(".tab-btn").forEach((b) => b.addEventListener("click", () => setTab(b.dataset.tab)));

  // ① 清理
  $('[data-act="add-files"]').onclick = () => addPaths("files");
  $('[data-act="add-folder"]').onclick = () => addPaths("folder");
  $('[data-act="clean-clear"]').onclick = () => { state.clean.files = []; renderCleanList(); };
  $('[data-act="clean-remove"]').onclick = () => { state.clean.files = []; renderCleanList(); };
  $('[data-act="pick-out"]').onclick = async () => {
    const picked = await pickPaths("folder");
    if (picked && picked.length) $("#out-dir").value = picked[0];
  };
  $('[data-act="clean-preview"]').onclick = cleanPreview;
  $('[data-act="clean-run"]').onclick = cleanRun;
  $("#clean-list").addEventListener("click", (ev) => {
    const btn = ev.target.closest("[data-del]");
    if (!btn) return;
    state.clean.files.splice(Number(btn.dataset.del), 1);
    renderCleanList();
  });

  // ② 重复
  $('[data-act="dup-scan"]').onclick = () => startGroupScan("dup");
  $('[data-act="dup-cancel"]').onclick = () => api("/api/cancel", { task: state.dup.task });
  $('[data-act="dup-restore"]').onclick = () => {
    state.dup.groups.forEach((g) => g.rows.forEach((r) => (r.keep = r.auto_keep)));
    renderGroupTable("dup");
  };
  $('[data-act="dup-keep"]').onclick = () => {
    const f = state.dup.focus;
    if (!f) return toast("先在表里点一下要保留的那一行");
    const g = state.dup.groups[f.gi];
    g.rows.forEach((r, i) => (r.keep = i === f.ri));
    renderGroupTable("dup", { gi: f.gi });
  };
  $('[data-act="dup-exec"]').onclick = () => execGroup("dup");

  // ③ 版本
  $('[data-act="ver-scan"]').onclick = () => startGroupScan("ver");
  $('[data-act="ver-cancel"]').onclick = () => api("/api/cancel", { task: state.ver.task });
  $('[data-act="ver-restore"]').onclick = () => {
    state.ver.groups.forEach((g) =>
      g.rows.forEach((r) => {
        r.keep = r.auto_keep;
        r.pending = r.auto_pending;
      })
    );
    renderGroupTable("ver");
  };
  $('[data-act="ver-keep"]').onclick = () => {
    const f = state.ver.focus;
    if (!f) return toast("先在表里点一下要保留的那一行");
    const g = state.ver.groups[f.gi];
    g.rows.forEach((r, i) => (r.keep = i === f.ri));
    renderGroupTable("ver", { gi: f.gi });
  };
  $('[data-act="ver-exec"]').onclick = () => execGroup("ver");
  $('[data-act="ver-scan-path"]').onclick = () => scanTypedPath("ver");
  $('[data-act="dup-scan-path"]').onclick = () => scanTypedPath("dup");
  ["dup-path", "ver-path"].forEach((id) => {
    const el = $(`#${id}`);
    if (el) el.addEventListener("keydown", (e) => {
      if (e.key === "Enter") scanTypedPath(id.split("-")[0]);
    });
  });

  // 心跳：页面关掉后本地服务会自动退出
  const ping = () => fetch("/api/ping", { method: "POST", headers: { "Content-Type": "application/json" }, body: "{}" }).catch(() => {});
  ping();
  setInterval(ping, 10000);
  window.addEventListener("beforeunload", () => {
    try { navigator.sendBeacon("/api/quit"); } catch {}
  });

  // 调试/演示用：?tab=ver&autoscan=D:\某目录
  const qs = new URLSearchParams(location.search);
  const auto = qs.get("autoscan");
  const tab = qs.get("tab");
  if (tab) setTab(tab);
  if (auto) setTimeout(() => startGroupScan(tab || "ver", auto), 300);
  const ex = Number(qs.get("expand") || 0);
  if (ex > 0) {
    ["dup", "ver"].forEach((k) => {
      state[k].groups.slice(0, ex).forEach((_, i) => state[k].expanded.add(i));
      renderGroupTable(k);
    });
  }
}

document.addEventListener("DOMContentLoaded", boot);