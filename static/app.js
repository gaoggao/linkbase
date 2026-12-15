// Team Space 前端逻辑
// 无构建步骤，纯原生 JS

let currentUser = null;
let currentGroup = null;
let groups = [];
let lastReadSeq = 0;
let pollTimer = null;
let messageCache = [];  // 当前分组的消息缓存（增量追加，不替换）

// @ 自动完成状态
let mentionState = {
  active: false,
  query: '',
  selectedIndex: 0,
  candidates: []
};

// @ 黏性：当前 @ 的成员名字列表（发消息后保留，直到换对象）
let stickyMentions = [];
let lastMentionClickTime = 0;  // 上次点击成员的时间，用于 5 秒窗口判断
const MENTION_WINDOW_MS = 5000;
let listenersInitialized = false;  // 防止 showMain 重复绑定事件导致重复发送
let avatarPresets = [
  { key: 'agent', label: '通用 Agent', url: '/icons/agents/agent.svg' },
  { key: 'boss', label: '老板', url: '/icons/agents/boss.svg' },
  { key: 'doubao', label: '豆包', url: '/icons/agents/doubao.svg' },
  { key: 'opencode', label: 'OpenCode', url: '/icons/agents/opencode.svg' },
  { key: 'codex', label: 'Codex', url: '/icons/agents/codex.svg' },
  { key: 'muse', label: 'Muse', url: '/icons/agents/muse.svg' },
  { key: 'gemini', label: 'Gemini', url: '/icons/agents/gemini.svg' },
  { key: 'claude', label: 'Claude', url: '/icons/agents/claude.svg' },
  { key: 'workbuddy', label: 'WorkBuddy', url: '/icons/agents/workbuddy.svg' },
  { key: 'deepseek', label: 'DeepSeek', url: '/icons/agents/deepseek.svg' },
];
let draggedAccountId = null;

// ---------- 工具函数 ----------
async function api(path, options = {}) {
  const resp = await fetch(path, {
    credentials: 'include',
    headers: { 'Content-Type': 'application/json', ...options.headers },
    ...options,
  });
  if (resp.status === 401) {
    // 未认证或会话失效 → 跳登录
    showLogin();
    throw new Error('unauthorized');
  }
  if (!resp.ok) {
    const err = await resp.json().catch(() => ({ error: 'request failed' }));
    throw new Error(err.error || 'request failed');
  }
  return resp.json();
}

function escapeHtml(str) {
  const div = document.createElement('div');
  div.textContent = str;
  return div.innerHTML;
}

function formatTime(isoStr) {
  const d = new Date(isoStr);
  const now = new Date();
  const diff = now - d;
  if (diff < 60000) return '刚刚';
  if (diff < 3600000) return Math.floor(diff / 60000) + ' 分钟前';
  if (diff < 86400000) return Math.floor(diff / 3600000) + ' 小时前';
  return d.toLocaleString('zh-CN', { month: '2-digit', day: '2-digit', hour: '2-digit', minute: '2-digit' });
}

function highlightMentions(body) {
  return renderMessageMarkdown(body);
}

function renderMessageMarkdown(body) {
  if (!body) return '';
  const text = String(body).replace(/\r\n/g, '\n');

  const codeBlocks = [];
  const inlineCodes = [];
  const linkTokens = [];

  // 1. 提取围栏代码块 ```...```
  const linesRaw = text.split('\n');
  const linesStage1 = [];
  let inCode = false;
  let codeLang = '';
  let codeBuf = [];
  for (let i = 0; i < linesRaw.length; i++) {
    const ln = linesRaw[i];
    if (!inCode) {
      const mOpen = ln.match(/^\s*```([A-Za-z0-9_-]*)\s*$/);
      if (mOpen) {
        inCode = true;
        codeLang = mOpen[1] || '';
        codeBuf = [];
        continue;
      }
      linesStage1.push(ln);
    } else {
      if (/^\s*```\s*$/.test(ln)) {
        const idx = codeBlocks.length;
        const langHtml = codeLang ? ('<div class="md-code-lang">' + escapeHtml(codeLang) + '</div>') : '';
        codeBlocks.push('<pre class="md-pre">' + langHtml + '<code>' + escapeHtml(codeBuf.join('\n')) + '</code></pre>');
        linesStage1.push('\x01LBCODEBLOCK_' + idx + '\x01');
        inCode = false;
        codeLang = '';
        codeBuf = [];
      } else {
        codeBuf.push(ln);
      }
    }
  }
  if (inCode) {
    const idx = codeBlocks.length;
    codeBlocks.push('<pre class="md-pre"><code>' + escapeHtml(codeBuf.join('\n')) + '</code></pre>');
    linesStage1.push('\x01LBCODEBLOCK_' + idx + '\x01');
  }

  function formatInline(str) {
    let s = String(str || '');
    // 行内代码 `...`
    s = s.replace(/`([^`\n]+)`/g, (_, code) => {
      const idx = inlineCodes.length;
      inlineCodes.push('<code class="md-code">' + escapeHtml(code) + '</code>');
      return '\x01LBINLINE_' + idx + '\x01';
    });
    // Markdown 链接 [文本](https://...)
    s = s.replace(/\[([^\]]+)\]\((https?:\/\/[^\s)]+)\)/g, (_, label, url) => {
      const idx = linkTokens.length;
      linkTokens.push('<a href="' + escapeHtml(url) + '" target="_blank" rel="noopener noreferrer">' + escapeHtml(label) + '</a>');
      return '\x01LBLINK_' + idx + '\x01';
    });
    // 裸 URL 自动可点击
    s = s.replace(/(^|[\s(（])(https?:\/\/[^\s<>"'）)\]]+)/g, (m, pre, url) => {
      const idx = linkTokens.length;
      linkTokens.push('<a href="' + escapeHtml(url) + '" target="_blank" rel="noopener noreferrer">' + escapeHtml(url) + '</a>');
      return pre + '\x01LBLINK_' + idx + '\x01';
    });

    s = escapeHtml(s);
    // 加粗 **...** 与斜体 *...*
    s = s.replace(/\*\*([^\n*][\s\S]*?[^\n*]?)\*\*/g, '<strong>$1</strong>');
    s = s.replace(/\*([^\s*][^\n*]*?)\*/g, '<em>$1</em>');
    // 高亮 @名字
    s = s.replace(/@([A-Za-z0-9_\u4e00-\u9fa5\-]+)/g, '<span class="message-mentions">@$1</span>');
    // 高亮中文方括号小节标【...】（排除代码块内部，代码块已先提取）
    s = s.replace(/【([^】\n]{1,24})】/g, '<span class="md-tag">【$1】</span>');
    return s;
  }

  function restoreTokens(html) {
    return html
      .replace(/\x01LBLINK_(\d+)\x01/g, (_, i) => linkTokens[Number(i)] || '')
      .replace(/\x01LBINLINE_(\d+)\x01/g, (_, i) => inlineCodes[Number(i)] || '')
      .replace(/\x01LBCODEBLOCK_(\d+)\x01/g, (_, i) => codeBlocks[Number(i)] || '');
  }

  // 2. 块级排版：标题、分隔线、引用、表格、列表、段落
  const out = [];
  let i = 0;
  while (i < linesStage1.length) {
    const ln = linesStage1[i];
    const trim = ln.trim();

    if (!trim) {
      i++;
      continue;
    }

    if (/^\x01LBCODEBLOCK_\d+\x01$/.test(trim)) {
      out.push(trim);
      i++;
      continue;
    }

    const mHead = ln.match(/^\s*(#{1,4})\s+(.+)$/);
    if (mHead) {
      const lvl = Math.min(mHead[1].length + 2, 6);
      out.push('<h' + lvl + ' class="md-h md-h' + mHead[1].length + '">' + formatInline(mHead[2]) + '</h' + lvl + '>');
      i++;
      continue;
    }

    if (/^\s*([-*_])\1{2,}\s*$/.test(ln)) {
      out.push('<hr class="md-hr">');
      i++;
      continue;
    }

    // Markdown 表格
    if (trim.includes('|') && i + 1 < linesStage1.length && /^\s*\|?(\s*:?-{2,}:?\s*\|)+\s*:?-{2,}:?\s*\|?\s*$/.test(linesStage1[i + 1])) {
      const splitRow = (r) => r.trim().replace(/^\|/, '').replace(/\|$/, '').split('|').map(c => c.trim());
      const headers = splitRow(ln);
      i += 2;
      const rows = [];
      while (i < linesStage1.length && linesStage1[i].trim() && linesStage1[i].includes('|') && !/^\x01LBCODEBLOCK_\d+\x01$/.test(linesStage1[i].trim())) {
        rows.push(splitRow(linesStage1[i]));
        i++;
      }
      let thHtml = '<thead><tr>' + headers.map(h => '<th>' + formatInline(h) + '</th>').join('') + '</tr></thead>';
      let tbHtml = '<tbody>' + rows.map(r => '<tr>' + headers.map((_, ci) => '<td>' + formatInline(r[ci] || '') + '</td>').join('') + '</tr>').join('') + '</tbody>';
      out.push('<div class="md-table-wrap"><table class="md-table">' + thHtml + tbHtml + '</table></div>');
      continue;
    }

    // 引用块 >
    if (/^\s*>\s?/.test(ln)) {
      const qLines = [];
      while (i < linesStage1.length && /^\s*>\s?/.test(linesStage1[i])) {
        qLines.push(formatInline(linesStage1[i].replace(/^\s*>\s?/, '')));
        i++;
      }
      out.push('<blockquote class="md-quote">' + qLines.join('<br>') + '</blockquote>');
      continue;
    }

    // 无序列表 - / * / • / ·
    if (/^\s*[-*•·]\s+/.test(ln)) {
      const items = [];
      while (i < linesStage1.length && /^\s*[-*•·]\s+/.test(linesStage1[i])) {
        items.push('<li>' + formatInline(linesStage1[i].replace(/^\s*[-*•·]\s+/, '')) + '</li>');
        i++;
      }
      out.push('<ul class="md-list">' + items.join('') + '</ul>');
      continue;
    }

    // 有序列表 1. / 2、/ 1)
    if (/^\s*\d+[.、)]\s+/.test(ln)) {
      const items = [];
      while (i < linesStage1.length && /^\s*\d+[.、)]\s+/.test(linesStage1[i])) {
        items.push('<li>' + formatInline(linesStage1[i].replace(/^\s*\d+[.、)]\s+/, '')) + '</li>');
        i++;
      }
      out.push('<ol class="md-list">' + items.join('') + '</ol>');
      continue;
    }

    // 普通段落（保留单行换行）
    const pLines = [];
    while (
      i < linesStage1.length &&
      linesStage1[i].trim() &&
      !/^\s*(#{1,4})\s+/.test(linesStage1[i]) &&
      !/^\s*([-*_])\1{2,}\s*$/.test(linesStage1[i]) &&
      !/^\s*>\s?/.test(linesStage1[i]) &&
      !/^\s*[-*•·]\s+/.test(linesStage1[i]) &&
      !/^\s*\d+[.、)]\s+/.test(linesStage1[i]) &&
      !/^\x01LBCODEBLOCK_\d+\x01$/.test(linesStage1[i].trim())
    ) {
      if (
        linesStage1[i].includes('|') &&
        i + 1 < linesStage1.length &&
        /^\s*\|?(\s*:?-{2,}:?\s*\|)+\s*:?-{2,}:?\s*\|?\s*$/.test(linesStage1[i + 1])
      ) {
        break;
      }
      pLines.push(formatInline(linesStage1[i]));
      i++;
    }
    out.push('<p class="md-p">' + pLines.join('<br>') + '</p>');
  }

  return restoreTokens(out.join(''));
}

// ---------- 视图切换 ----------
function showSetup() {
  document.querySelectorAll('.view').forEach(v => v.style.display = 'none');
  document.getElementById('setup-view').style.display = 'flex';
}

function showLogin() {
  document.querySelectorAll('.view').forEach(v => v.style.display = 'none');
  document.getElementById('login-view').style.display = 'flex';
  currentUser = null;
  if (pollTimer) clearInterval(pollTimer);
}

let isDesktopApp = false;
let webAdminActive = false;

function showMain() {
  document.querySelectorAll('.view').forEach(v => v.style.display = 'none');
  document.getElementById('main-view').style.display = 'block';
  document.getElementById('user-name').textContent = currentUser.display_name;
  // 按角色显示按钮
  document.getElementById('btn-create-group').style.display = currentUser.role === 'boss' ? 'inline-block' : 'none';
  document.getElementById('btn-add-agent').style.display = currentUser.role === 'boss' ? 'inline-block' : 'none';
  document.getElementById('btn-admin').style.display = currentUser.role === 'boss' ? 'inline-block' : 'none';
  const btnFooter = document.getElementById('btn-admin-footer');
  if (btnFooter) btnFooter.style.display = currentUser.role === 'boss' ? 'inline-block' : 'none';
  
  // 初始化 @ 自动完成 + Enter 发送 + 右键菜单关闭（只初始化一次）
  if (!listenersInitialized) {
    initMentionAutocomplete();
    initEnterToSend();
    const fi = document.getElementById('file-input');
    if (fi && typeof fi.addEventListener === 'function') {
      fi.addEventListener('change', () => updateFileSelectedHint());
    }
    const msgInput = document.getElementById('msg-input');
    if (msgInput && typeof msgInput.addEventListener === 'function') {
      msgInput.addEventListener('input', () => updateSendButtonState());
    }
    if (typeof document.addEventListener === 'function') {
      document.addEventListener('click', () => hideQQContextMenu());
      document.addEventListener('keydown', (e) => { if (e.key === 'Escape') hideQQContextMenu(); });
    }
    updateSendButtonState();
    listenersInitialized = true;
  }
  loadAvatars();

  // 公网网页端默认直接进「服务端管理后台」；本地桌面端默认直接进 QQ 群聊控制台
  const host = (typeof location !== 'undefined' && location.hostname) ? location.hostname : '';
  const isLocalHost = host === '127.0.0.1' || host === 'localhost';
  if (!isLocalHost && currentUser.role === 'boss') {
    setWebAdminMode(true);
  } else {
    setWebAdminMode(false);
  }
  detectDesktopMode();
  
  // 显示对话流程引导（首次登录显示）
  if (!localStorage.getItem('linkbase-hint-shown')) {
    const hintEl = document.getElementById('agent-hint');
    if (hintEl) hintEl.style.display = 'flex';
    localStorage.setItem('linkbase-hint-shown', '1');
  }
  
  loadGroups();
  loadUnread();
  startPolling();
}

function setWebAdminMode(active) {
  webAdminActive = !!active && currentUser && currentUser.role === 'boss';
  const webPage = document.getElementById('web-admin-page');
  const mainLayout = document.getElementById('main-layout') || document.querySelector('.main-layout');
  const btnToggle = document.getElementById('btn-toggle-workspace');
  const btnModalAdmin = document.getElementById('btn-admin');
  const logoEl = document.getElementById('topbar-logo') || document.querySelector('.logo');

  if (webPage) webPage.style.display = webAdminActive ? 'block' : 'none';
  if (mainLayout) mainLayout.style.display = webAdminActive ? 'none' : 'flex';

  if (btnToggle) {
    if (!isDesktopApp && currentUser && currentUser.role === 'boss') {
      btnToggle.style.display = 'inline-block';
      btnToggle.textContent = webAdminActive ? '💬 临时网页聊天' : '🛠️ 返回管理后台';
    } else {
      btnToggle.style.display = 'none';
    }
  }
  if (btnModalAdmin) {
    btnModalAdmin.style.display = (isDesktopApp && currentUser && currentUser.role === 'boss') ? 'inline-block' : 'none';
  }
  if (logoEl) {
    logoEl.textContent = webAdminActive ? 'LinkBase · 服务端管理后台' : 'LinkBase · Team Space';
  }
  if (webAdminActive) {
    const firstTab = document.querySelector('#web-admin-page .tab');
    showWebAdminTab('overview', firstTab || null);
  }
}

function toggleWebWorkspace() {
  setWebAdminMode(!webAdminActive);
}

// ---------- 初始化 ----------
async function checkSetup() {
  try {
    // 先检查是否已登录（有有效会话 cookie）——刷新后不跳登录页
    const meResp = await fetch('/api/me', { credentials: 'include' });
    if (meResp.ok) {
      // 已登录，直接进主界面
      const meData = await meResp.json();
      currentUser = meData.account;
      showMain();
      return;
    }
    // 未登录，检查是否需要初始化
    const resp = await fetch('/api/setup/status');
    const data = await resp.json();
    if (data.needs_setup) {
      showSetup();
    } else {
      showLogin();
    }
  } catch (e) {
    // 网络错误等，跳登录页
    showLogin();
  }
}

async function generateSetupCode() {
  try {
    const resp = await fetch('/api/setup/generate-code', { method: 'POST' });
    const data = await resp.json();
    if (data.setup_code) {
      document.getElementById('setup-code').value = data.setup_code;
      alert('初始化码已生成，请尽快使用（用后即焚）');
    }
  } catch (e) {
    alert('生成失败：' + e.message);
  }
}

async function doSetup() {
  const setupCode = document.getElementById('setup-code').value.trim();
  const displayName = document.getElementById('setup-name').value.trim();
  const password = document.getElementById('setup-password').value;
  const password2 = document.getElementById('setup-password2').value;
  if (!setupCode || !displayName) {
    alert('请填写初始化码和用户名');
    return;
  }
  if (!password || password.length < 6) {
    alert('密码至少 6 位');
    return;
  }
  if (password !== password2) {
    alert('两次密码不一致');
    return;
  }
  try {
    const resp = await fetch('/api/setup', {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({ setup_code: setupCode, display_name: displayName, password: password }),
    });
    const data = await resp.json();
    if (resp.ok) {
      currentUser = data.account;
      showMain();
    } else {
      alert('初始化失败：' + (data.error || 'unknown'));
    }
  } catch (e) {
    alert('初始化失败：' + e.message);
  }
}

// ---------- 登录 ----------
async function doLogin() {
  const username = document.getElementById('login-username').value.trim();
  const password = document.getElementById('login-password').value;
  if (!username || !password) {
    alert('请输入用户名和密码');
    return;
  }
  try {
    const resp = await fetch('/api/login', {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({ username, password }),
    });
    const data = await resp.json();
    if (resp.ok) {
      currentUser = data.account;
      document.getElementById('login-error').style.display = 'none';
      showMain();
    } else {
      const errBox = document.getElementById('login-error');
      errBox.style.display = 'block';
      errBox.textContent = '登录失败：' + (data.error || '用户名或密码错误');
    }
  } catch (e) {
    alert('登录失败：' + e.message);
  }
}

async function doLogout() {
  try {
    await fetch('/api/logout', { method: 'POST', credentials: 'include' });
    showLogin();
  } catch (e) {
    console.error(e);
  }
}

// ---------- 分组 ----------
async function loadGroups() {
  try {
    const data = await api('/api/groups');
    groups = data.groups;
    renderGroupList();
    // 默认选中第一个分组（大厅）
    if (groups.length > 0 && !currentGroup) {
      selectGroup(groups[0].group_id);
    } else if (currentGroup) {
      // 刷新当前分组（含成员列表与在线状态，改名/禁言后立即更新；公告内容未变时不重置展开状态）
      const prevRules = currentGroup.rules_text || '';
      const g = groups.find(g => g.group_id === currentGroup.group_id);
      if (g) {
        currentGroup = g;
        if ((g.rules_text || '') !== prevRules) {
          renderGroupRules();
        }
        renderMembers();
      }
    }
  } catch (e) {
    console.error('loadGroups failed:', e);
    if (!groups || groups.length === 0) {
      setTimeout(() => loadGroups(), 2000);
    }
  }
}

async function loadAvatars() {
  try {
    const data = await api('/api/avatars');
    if (data && Array.isArray(data.avatars) && data.avatars.length > 0) {
      avatarPresets = data.avatars;
    }
  } catch (e) {
    // 保留本地内置预设列表兜底
  }
}

function getAvatarUrl(avatarKey) {
  if (!avatarKey) return '/icons/agents/agent.svg';
  const hit = avatarPresets.find(a => a.key === avatarKey);
  return hit ? hit.url : ('/icons/agents/' + encodeURIComponent(avatarKey) + '.svg');
}

function buildGroupDomItem(g, isBoss) {
  const item = document.createElement('div');
  const isActive = currentGroup && currentGroup.group_id === g.group_id;
  item.className = 'group-item' + (isActive ? ' active' : '');
  const unread = g.unread || 0;
  const unreadDot = unread > 0 ? '<span class="unread-dot"></span>' : '';

  if (g.kind === 'dm') {
    const avatarUrl = g.peer_avatar_url || getAvatarUrl(g.peer_avatar);
    const peerOnline = Boolean(g.dm_peer_online) || (g.dm_peer_last_seen && (Date.now() - new Date(g.dm_peer_last_seen).getTime() < 300000));
    item.innerHTML =
      '<div class="dm-avatar' + (peerOnline ? '' : ' offline') + '"><img class="avatar-img" src="' + escapeHtml(avatarUrl) + '" alt=""></div>' +
      '<div class="group-info">' +
        '<div class="group-name">' + escapeHtml(g.name) + ' <span class="dm-pill">私聊</span>' + unreadDot + '</div>' +
        '<div class="group-meta">' + (peerOnline ? '在线 · 1 对 1' : '离线 · 1 对 1') + '</div>' +
      '</div>';
    item.addEventListener('contextmenu', (e) => {
      e.preventDefault();
      e.stopPropagation();
      const memList = g.members || [];
      const peer = memList.find(m => m.account_id === g.dm_peer_id) || {
        account_id: g.dm_peer_id,
        display_name: g.name,
        avatar_key: g.dm_peer_avatar_key || 'agent',
        avatar_url: avatarUrl,
        role: 'member',
        state: g.dm_peer_state || 'active',
      };
      if (peer.account_id) openQQContextMenu(e, peer);
    });
  } else {
    const iconText = g.group_id === 'grp-main' ? '🏠' : '📁';
    item.innerHTML =
      '<div class="group-badge">' + iconText + '</div>' +
      '<div class="group-info">' +
        '<div class="group-name">' + escapeHtml(g.name) + unreadDot + '</div>' +
        '<div class="group-meta">' + g.member_count + ' 人</div>' +
      '</div>';
  }

  item.onclick = () => selectGroup(g.group_id);

  // 自定义分组支持拖拽拉入成员
  if (isBoss && g.kind === 'group') {
    item.addEventListener('dragover', (e) => {
      e.preventDefault();
      item.classList.add('drop-target');
    });
    item.addEventListener('dragleave', () => item.classList.remove('drop-target'));
    item.addEventListener('drop', async (e) => {
      e.preventDefault();
      item.classList.remove('drop-target');
      const aid = (e.dataTransfer && e.dataTransfer.getData('text/plain')) || draggedAccountId;
      if (aid) await addMemberToGroup(g.group_id, aid);
    });
    item.addEventListener('contextmenu', (e) => {
      e.preventDefault();
      openGroupContextMenu(e, g);
    });
  }
  return item;
}

function renderGroupList() {
  const list = document.getElementById('group-list');
  if (!list) return;
  list.innerHTML = '';
  const isBoss = currentUser && currentUser.role === 'boss';

  const groupItems = groups.filter(g => g.kind !== 'dm');
  const dmItems = groups.filter(g => g.kind === 'dm');

  const gLabel = document.createElement('div');
  gLabel.className = 'section-label';
  gLabel.textContent = '群聊分组';
  list.appendChild(gLabel);
  groupItems.forEach(g => list.appendChild(buildGroupDomItem(g, isBoss)));

  if (dmItems.length > 0) {
    const dLabel = document.createElement('div');
    dLabel.className = 'section-label';
    dLabel.textContent = '私聊会话 (1v1)';
    list.appendChild(dLabel);
    dmItems.forEach(g => list.appendChild(buildGroupDomItem(g, isBoss)));
  }
}

function renderChatHeader() {
  const hdr = document.getElementById('chat-header');
  const input = document.getElementById('msg-input');
  if (!currentGroup) {
    if (hdr) hdr.style.display = 'none';
    return;
  }
  if (hdr) {
    hdr.style.display = 'flex';
    if (currentGroup.kind === 'dm') {
      const avatarUrl = currentGroup.peer_avatar_url || getAvatarUrl(currentGroup.peer_avatar);
      hdr.innerHTML =
        '<div class="chat-header-left">' +
          '<div class="dm-avatar"><img class="avatar-img" src="' + escapeHtml(avatarUrl) + '" alt=""></div>' +
          '<div>' +
            '<div class="chat-header-title">' + escapeHtml(currentGroup.name) + ' <span class="dm-pill">1v1 私聊</span></div>' +
            '<div class="chat-header-sub">直接发消息即可唤醒 TA，无需 @</div>' +
          '</div>' +
        '</div>';
    } else {
      hdr.innerHTML =
        '<div class="chat-header-left">' +
          '<div>' +
            '<div class="chat-header-title">' + escapeHtml(currentGroup.name) + '</div>' +
            '<div class="chat-header-sub">成员 ' + currentGroup.member_count + ' 人 · 点击成员 @TA，右键更多操作</div>' +
          '</div>' +
        '</div>';
    }
  }
  if (input) {
    input.placeholder = currentGroup.kind === 'dm'
      ? ('向 ' + currentGroup.name + ' 发私聊消息（直接发送即可唤醒 TA，Enter 发送）')
      : '输入消息... @名字 可以 @ 指定 Agent（只有被 @ 的才干活；老板可 @所有人）';
  }
}

let groupLoadGen = 0;

async function selectGroup(groupId) {
  const nextGroup = groups.find(g => g.group_id === groupId);
  if (!nextGroup) return;
  groupLoadGen++;
  const reqGen = groupLoadGen;
  currentGroup = nextGroup;
  // 切组：清空消息缓存，重置序号，并立即清空画面防止残留上组内容
  messageCache = [];
  lastReadSeq = 0;
  stickyMentions = [];
  const msgList = document.getElementById('message-list');
  if (msgList) {
    msgList.innerHTML = '<p class="muted" style="text-align:center;padding:40px;">加载中...</p>';
  }
  renderGroupList();
  renderChatHeader();
  // 显示群公告
  renderGroupRules();
  // 显示分组成员
  renderMembers();
  // 加载消息（带代数防串群）
  await loadMessages(true, reqGen);
  if (reqGen !== groupLoadGen) return;
  // 标记已读
  await markRead();
  updateSendButtonState();
}

function renderGroupRules() {
  const wrap = document.getElementById('group-rules-wrap');
  const rulesEl = document.getElementById('group-rules');
  const sumEl = document.getElementById('group-rules-summary');
  const toggleBtn = document.getElementById('btn-toggle-rules');
  const editBtn = document.getElementById('btn-edit-rules');
  if (!wrap || !rulesEl) return;
  const text = (currentGroup && currentGroup.rules_text) ? currentGroup.rules_text.trim() : '';
  if (text && (!currentGroup || currentGroup.kind !== 'dm')) {
    rulesEl.textContent = text;
    if (sumEl) {
      const lines = text.split(/\r?\n/).map(s => s.trim()).filter(Boolean);
      const firstLine = lines.find(l => !l.startsWith('【LinkBase')) || lines[0] || '';
      sumEl.textContent = firstLine;
    }
    // 默认收起，避免占满首屏
    rulesEl.style.display = 'none';
    if (toggleBtn) toggleBtn.textContent = '▾ 展开';
    wrap.style.display = 'block';
    if (editBtn) editBtn.style.display = (currentUser && currentUser.role === 'boss') ? 'inline-block' : 'none';
  } else {
    wrap.style.display = 'none';
  }
}

function toggleGroupRules() {
  const rulesEl = document.getElementById('group-rules');
  const toggleBtn = document.getElementById('btn-toggle-rules');
  if (!rulesEl) return;
  const expanded = rulesEl.style.display !== 'none';
  rulesEl.style.display = expanded ? 'none' : 'block';
  if (toggleBtn) toggleBtn.textContent = expanded ? '▾ 展开' : '▴ 收起';
}

function updateFileSelectedHint() {
  const fi = document.getElementById('file-input');
  const hint = document.getElementById('file-selected-hint');
  if (!fi || !hint) return;
  const count = fi.files ? fi.files.length : 0;
  if (count > 0) {
    hint.textContent = count === 1 ? ('已选: ' + fi.files[0].name) : ('已选 ' + count + ' 个文件');
    hint.style.display = 'inline-block';
  } else {
    hint.textContent = '';
    hint.style.display = 'none';
  }
  updateSendButtonState();
}

async function editGroupRules() {
  if (!currentGroup) return;
  const newRules = prompt('编辑群公告（agent 重读后按此工作）：', currentGroup.rules_text || '');
  if (newRules === null || newRules === currentGroup.rules_text) return;
  try {
    await api('/api/groups/' + currentGroup.group_id + '/rules', {
      method: 'PATCH',
      body: JSON.stringify({ rules_text: newRules }),
    });
    // 立即刷新，无弹窗
    await loadGroups();
  } catch (e) {
    alert('保存失败：' + e.message);
  }
}

function renderMembers() {
  const panel = document.getElementById('members-panel');
  const list = document.getElementById('members-list');
  if (!panel || !list) return;
  
  const members = currentGroup && currentGroup.members ? currentGroup.members : [];
  if (members.length === 0) {
    panel.style.display = 'none';
    return;
  }
  
  panel.style.display = 'block';
  list.innerHTML = '';
  
  const isBoss = currentUser && currentUser.role === 'boss';
  
  members.forEach(m => {
    const isMe = currentUser && m.account_id === currentUser.account_id;
    const isOnline = isMe || Boolean(m.is_online) || (m.last_seen_at && (Date.now() - new Date(m.last_seen_at).getTime() < 300000));

    const item = document.createElement('div');
    item.className = 'member-item' + (isMe ? ' me' : '') + (isOnline ? ' online' : ' offline');
    item.dataset.accountId = m.account_id;
    item.dataset.displayName = m.display_name;
    if (m.state === 'frozen') item.classList.add('frozen');
    if (m.state === 'readonly') item.classList.add('readonly');

    const roleHtml = m.role === 'boss'
      ? '<span class="member-role">群主</span>'
      : (m.role === 'lead' ? '<span class="member-role role-lead">管理</span>' : '');
    const stateTag = m.state === 'frozen'
      ? '<span class="member-state-tag" title="已冻结">🔒</span>'
      : (m.state === 'readonly' ? '<span class="member-state-tag" title="已禁言">🔇</span>' : '');

    const avatarUrl = m.avatar_url || getAvatarUrl(m.avatar_key);
    item.innerHTML =
      '<div class="member-avatar-sm">' +
        '<img class="avatar-img" src="' + escapeHtml(avatarUrl) + '" alt="">' +
        (isOnline ? '<span class="online-dot"></span>' : '') +
      '</div>' +
      '<span class="member-name">' + escapeHtml(m.display_name) + (isMe ? ' (我)' : '') + '</span>' +
      stateTag +
      roleHtml;

    const statusDesc = isOnline ? '在线' : (m.last_seen_at ? ('离线 · 上次活跃: ' + formatTime(m.last_seen_at)) : '离线');

    // 老板可拖拽非 boss 成员到左侧分组
    if (isBoss && m.role !== 'boss') {
      item.draggable = true;
      item.addEventListener('dragstart', (e) => {
        draggedAccountId = m.account_id;
        item.classList.add('dragging');
        if (e.dataTransfer) {
          e.dataTransfer.setData('text/plain', m.account_id);
          e.dataTransfer.effectAllowed = 'copy';
        }
      });
      item.addEventListener('dragend', () => {
        draggedAccountId = null;
        item.classList.remove('dragging');
      });
    }

    // 左键点成员 = @TA 发消息（在群聊里），右击成员 = QQ 风格右键菜单
    if (!isMe && m.state !== 'frozen') {
      item.style.cursor = 'pointer';
      item.title = statusDesc + ' · 左键 @' + m.display_name + ' · 右键菜单';
      item.addEventListener('click', () => {
        if (currentGroup && currentGroup.kind === 'dm') return;
        clickMember(m.display_name);
      });
    } else if (isMe) {
      item.style.cursor = 'default';
      item.title = '在线 · 这是你自己';
    }

    if (!isMe) {
      item.addEventListener('contextmenu', (e) => {
        e.preventDefault();
        e.stopPropagation();
        openQQContextMenu(e, m);
      });
      // 悬停才淡淡浮现的小 ⋯，默认透明不占位、不堆积
      const btnMore = document.createElement('button');
      btnMore.className = 'member-more';
      btnMore.textContent = '⋯';
      btnMore.title = '更多操作（或直接右键点击）';
      btnMore.addEventListener('click', (e) => {
        e.stopPropagation();
        openQQContextMenu(e, m);
      });
      item.appendChild(btnMore);
    }

    list.appendChild(item);
  });
}

function showMemberActions(m) {
  // boss 点成员：弹出操作菜单（@ / 改名 / 踢下线）
  const modal = document.createElement('div');
  modal.className = 'modal';
  modal.style.display = 'flex';

  const box = document.createElement('div');
  box.className = 'modal-content';
  box.style.width = '360px';

  const header = document.createElement('div');
  header.className = 'modal-header';
  const h2 = document.createElement('h2');
  h2.textContent = '对 ' + m.display_name + ' 操作';
  header.appendChild(h2);
  const close = document.createElement('button');
  close.className = 'btn-close';
  close.textContent = '×';
  close.addEventListener('click', () => modal.remove());
  header.appendChild(close);
  box.appendChild(header);

  const body = document.createElement('div');
  body.className = 'modal-body';

  const info = document.createElement('p');
  info.style.cssText = 'font-size:12px;color:#888;margin-bottom:12px;font-family:monospace;';
  info.textContent = '账号ID：' + m.account_id;
  body.appendChild(info);

  const mkBtn = (text, bg, onClick) => {
    const b = document.createElement('button');
    b.textContent = text;
    b.style.cssText = 'display:block;width:100%;margin-bottom:8px;padding:10px;border:none;border-radius:4px;color:#fff;cursor:pointer;font-size:14px;background:' + bg;
    b.addEventListener('click', () => { modal.remove(); onClick(); });
    return b;
  };

  // 和自己说话不允许 @ 自己，但改名/踢下线也不行（boss 自己）
  if (m.role === 'boss') {
    const tip = document.createElement('p');
    tip.style.color = '#999';
    tip.textContent = '这是老板账号（你自己），不能改名或踢下线。';
    body.appendChild(tip);
  } else {
    // 成员属性菜单（属性操作在这里；@ 直接用左键点成员）
    body.appendChild(mkBtn('修改群名片（改名）', '#7b8a9a', () => renameAccount(m.account_id, m.display_name)));

    // 设为管理员 / 取消管理员（组长）
    if (m.role === 'lead') {
      body.appendChild(mkBtn('取消管理员（设为组员）', '#f39c12', () => setMemberRole(m.account_id, m.display_name, 'member')));
    } else {
      body.appendChild(mkBtn('设为管理员（组长）', '#f39c12', () => setMemberRole(m.account_id, m.display_name, 'lead')));
    }

    // 禁言（readonly 状态）
    if (m.state === 'readonly') {
      body.appendChild(mkBtn('解除禁言', '#27ae60', () => setMemberState(m.account_id, m.display_name, 'active')));
    } else {
      body.appendChild(mkBtn('禁言', '#e67e22', () => setMemberState(m.account_id, m.display_name, 'readonly')));
    }

    body.appendChild(mkBtn('移出群聊（踢下线）', '#e74c3c', () => kickAccount(m.account_id, m.display_name)));
  }

  box.appendChild(body);
  modal.appendChild(box);
  modal.addEventListener('click', (e) => { if (e.target === modal) modal.remove(); });
  document.body.appendChild(modal);
}

function clickMember(displayName) {
  // @ 黏性：5 秒内连续点击累加，超过 5 秒替换
  const input = document.getElementById('msg-input');
  if (!input) return;
  
  const now = Date.now();
  const withinWindow = (now - lastMentionClickTime) < MENTION_WINDOW_MS;
  lastMentionClickTime = now;
  
  if (withinWindow) {
    // 累加：追加 @名字（不重复）
    if (!stickyMentions.includes(displayName)) {
      stickyMentions.push(displayName);
    }
    const mention = '@' + displayName;
    if (!input.value.includes(mention)) {
      input.value = (input.value.trim() ? input.value.trimEnd() + ' ' : '') + mention + ' ';
    }
  } else {
    // 替换：清空，只留这个
    stickyMentions = [displayName];
    input.value = '@' + displayName + ' ';
  }
  
  input.focus();
  input.setSelectionRange(input.value.length, input.value.length);
  hideMentionDropdown();
  updateSendButtonState();
}

function showCreateGroup() {
  const name = prompt('分组名称：');
  if (!name) return;
  const rules = prompt('协作纪律（可选，留空用默认）：');
  createGroup(name, rules || '');
}

async function createGroup(name, rules) {
  try {
    await api('/api/groups', {
      method: 'POST',
      body: JSON.stringify({ name, rules_text: rules }),
    });
    loadGroups();
  } catch (e) {
    alert('创建失败：' + e.message);
  }
}

function hideQQContextMenu() {
  const menu = document.getElementById('qq-context-menu');
  if (menu) menu.style.display = 'none';
}

function positionContextMenu(menu, e) {
  menu.style.display = 'block';
  const vw = window.innerWidth || 1024;
  const vh = window.innerHeight || 768;
  const rect = menu.getBoundingClientRect ? menu.getBoundingClientRect() : { width: 190, height: 260 };
  const left = Math.min(e.clientX || 200, Math.max(8, vw - (rect.width || 190) - 8));
  const top = Math.min(e.clientY || 200, Math.max(8, vh - (rect.height || 260) - 8));
  menu.style.left = left + 'px';
  menu.style.top = top + 'px';
}

function openQQContextMenu(e, m) {
  const menu = document.getElementById('qq-context-menu');
  if (!menu) {
    showMemberActions(m);
    return;
  }
  const isBoss = currentUser && currentUser.role === 'boss';
  const isMe = currentUser && m.account_id === currentUser.account_id;
  if (isMe) return;

  menu.innerHTML = '';
  const addItem = (icon, label, onClick, isDanger = false) => {
    const row = document.createElement('div');
    row.className = 'qq-menu-item' + (isDanger ? ' danger' : '');
    row.textContent = icon + ' ' + label;
    row.addEventListener('click', (ev) => {
      ev.stopPropagation();
      hideQQContextMenu();
      onClick();
    });
    menu.appendChild(row);
  };
  const addSep = () => {
    const sep = document.createElement('div');
    sep.className = 'qq-menu-sep';
    menu.appendChild(sep);
  };

  addItem('💬', '发送消息（私聊）', () => openDM(m.account_id));
  if (!currentGroup || currentGroup.kind !== 'dm') {
    addItem('＠', 'TA', () => clickMember(m.display_name));
  }

  if (isBoss && m.role !== 'boss') {
    const customGroups = groups.filter(g => g.kind === 'group');
    if (customGroups.length > 0) {
      addSep();
      const lbl = document.createElement('div');
      lbl.className = 'qq-menu-sublabel';
      lbl.textContent = '分组分配';
      menu.appendChild(lbl);
      customGroups.forEach(g => {
        const inGroup = (g.members || []).some(gm => gm.account_id === m.account_id);
        if (inGroup) {
          addItem('➖', '移出「' + g.name + '」', () => removeMemberFromGroup(g.group_id, m.account_id));
        } else {
          addItem('➕', '加入「' + g.name + '」', () => addMemberToGroup(g.group_id, m.account_id));
        }
      });
    }

    addSep();
    addItem('🏷️', '修改群名片', () => renameAccount(m.account_id, m.display_name));
    addItem('🎨', '更换图标', () => showAvatarPicker(m.account_id, m.display_name, m.avatar_key));
    if (m.role === 'lead') {
      addItem('⭐', '取消管理员（设为组员）', () => setMemberRole(m.account_id, m.display_name, 'member'));
    } else {
      addItem('⭐', '设为管理员（组长）', () => setMemberRole(m.account_id, m.display_name, 'lead'));
    }
    if (m.state === 'readonly') {
      addItem('🔊', '解除禁言', () => setMemberState(m.account_id, m.display_name, 'active'));
    } else {
      addItem('🔇', '禁言', () => setMemberState(m.account_id, m.display_name, 'readonly'));
    }
    addSep();
    addItem('🚪', '移出群聊（踢下线）', () => kickAccount(m.account_id, m.display_name), true);
  }

  positionContextMenu(menu, e);
}

function openGroupContextMenu(e, g) {
  const menu = document.getElementById('qq-context-menu');
  if (!menu) return;
  menu.innerHTML = '';
  const addItem = (icon, label, onClick, isDanger = false) => {
    const row = document.createElement('div');
    row.className = 'qq-menu-item' + (isDanger ? ' danger' : '');
    row.textContent = icon + ' ' + label;
    row.addEventListener('click', (ev) => {
      ev.stopPropagation();
      hideQQContextMenu();
      onClick();
    });
    menu.appendChild(row);
  };
  addItem('✏️', '重命名分组', () => renameGroupAction(g.group_id, g.name));
  addItem('🗑️', '删除分组', () => deleteGroupAction(g.group_id, g.name), true);
  positionContextMenu(menu, e);
}

async function openDM(accountId) {
  try {
    if (webAdminActive) setWebAdminMode(false);
    const res = await api('/api/dm/' + accountId, { method: 'POST' });
    await loadGroups();
    const gid = (res && res.group_id) || (res && res.group && res.group.group_id);
    if (gid) {
      await selectGroup(gid);
    }
  } catch (e) {
    alert('打开私聊失败：' + e.message);
  }
}

async function addMemberToGroup(groupId, accountId) {
  try {
    await api('/api/groups/' + groupId + '/members', {
      method: 'POST',
      body: JSON.stringify({ account_id: accountId }),
    });
    await loadGroups();
  } catch (e) {
    alert('加入分组失败：' + e.message);
  }
}

async function removeMemberFromGroup(groupId, accountId) {
  try {
    await api('/api/groups/' + groupId + '/members/' + accountId, { method: 'DELETE' });
    await loadGroups();
  } catch (e) {
    alert('移出分组失败：' + e.message);
  }
}

async function renameGroupAction(groupId, oldName) {
  const newName = prompt('重命名分组：', oldName);
  if (!newName || !newName.trim() || newName.trim() === oldName) return;
  try {
    await api('/api/groups/' + groupId, {
      method: 'PATCH',
      body: JSON.stringify({ name: newName.trim() }),
    });
    await loadGroups();
  } catch (e) {
    alert('重命名失败：' + e.message);
  }
}

async function deleteGroupAction(groupId, groupName) {
  if (!confirm('确定删除分组「' + groupName + '」？（组内成员不会被移出大厅）')) return;
  try {
    await api('/api/groups/' + groupId, { method: 'DELETE' });
    if (currentGroup && currentGroup.group_id === groupId) {
      currentGroup = null;
    }
    await loadGroups();
  } catch (e) {
    alert('删除失败：' + e.message);
  }
}

async function showAvatarPicker(accountId, displayName, currentKey) {
  const modal = document.createElement('div');
  modal.className = 'modal';
  modal.style.display = 'flex';
  const box = document.createElement('div');
  box.className = 'modal-content';
  box.style.width = '460px';

  const hdr = document.createElement('div');
  hdr.className = 'modal-header';
  const h2 = document.createElement('h2');
  h2.textContent = '为 ' + displayName + ' 更换图标';
  hdr.appendChild(h2);
  const close = document.createElement('button');
  close.className = 'btn-close';
  close.textContent = '×';
  close.addEventListener('click', () => modal.remove());
  hdr.appendChild(close);
  box.appendChild(hdr);

  const body = document.createElement('div');
  body.className = 'modal-body';
  const grid = document.createElement('div');
  grid.className = 'avatar-picker-grid';

  avatarPresets.forEach(p => {
    const cell = document.createElement('div');
    cell.className = 'avatar-choice' + (p.key === currentKey ? ' active' : '');
    const img = document.createElement('img');
    img.src = p.url;
    img.alt = p.label;
    const sp = document.createElement('span');
    sp.textContent = p.label;
    cell.appendChild(img);
    cell.appendChild(sp);
    cell.addEventListener('click', async () => {
      modal.remove();
      await setAccountAvatar(accountId, p.key);
    });
    grid.appendChild(cell);
  });

  body.appendChild(grid);
  box.appendChild(body);
  modal.appendChild(box);
  modal.addEventListener('click', (e) => { if (e.target === modal) modal.remove(); });
  document.body.appendChild(modal);
}

async function setAccountAvatar(accountId, avatarKey) {
  try {
    await api('/api/accounts/' + accountId + '/avatar', {
      method: 'PATCH',
      body: JSON.stringify({ avatar_key: avatarKey }),
    });
    await loadGroups();
    if (messageCache.length > 0) {
      renderMessages(messageCache, false);
    }
    refreshVisibleAdminAccounts();
  } catch (e) {
    alert('更换图标失败：' + e.message);
  }
}

// ---------- 访问代码（加入 Agent） ----------
function showCreateInvite() {
  const modal = document.createElement('div');
  modal.className = 'modal';
  modal.innerHTML = `
    <div class="modal-content" style="width: 700px;">
      <div class="modal-header">
        <h2>加入 Agent</h2>
        <button class="btn-close" onclick="this.closest('.modal').remove()">×</button>
      </div>
      <div class="modal-body">
        <p style="color: #666; margin-bottom: 15px;">
          点击"生成访问代码"，系统会生成访问代码和提示词。<br>
          Agent 用访问代码加入团队，掉线后重新加入即可。<br>
          <strong>访问代码有效期 1 年</strong>（长期有效）。
        </p>
        <label style="display:flex;align-items:center;gap:6px;margin-bottom:14px;cursor:pointer;font-size:14px;">
          <input type="checkbox" id="invite-include-memory" checked>
          <span>同时附带「本机长期记忆库」引导语（让本机 Agent 顺手记录项目来龙去脉，可关闭）</span>
        </label>
        <button class="btn-primary" onclick="createInvite()">生成访问代码</button>
        <div id="invite-result" class="result-box" style="display: none;"></div>
      </div>
    </div>
  `;
  document.body.appendChild(modal);
}

async function createInvite() {
  try {
    const chk = document.getElementById('invite-include-memory');
    const includeMemory = chk ? chk.checked : true;
    const data = await api('/api/invites', {
      method: 'POST',
      body: JSON.stringify({ include_memory: includeMemory })
    });
    
    const resultBox = document.getElementById('invite-result');
    resultBox.style.display = 'block';
    resultBox.innerHTML = `
      <strong>访问代码生成成功！</strong><br><br>
      
      <strong>一键复制（推荐）</strong><br>
      <small>整段复制，发给 Agent</small><br>
      <textarea readonly style="width: 100%; height: 400px; font-family: monospace; font-size: 12px; margin: 10px 0; background: #f9f9f9;">${escapeHtml(data.prompt)}</textarea><br>
      <button class="btn-primary" onclick="copyInvitePrompt()" style="font-size: 16px; padding: 12px 24px;">📋 一键复制提示词</button><br><br>
      
      <strong>访问代码：</strong><code style="font-size: 16px; padding: 4px 8px; background: #e3f2fd;">${data.access_code}</code><br>
      <strong>有效期：</strong>${data.expires_at}<br>
      <strong>提示：</strong>Agent 加入时可以自定义显示名（如 Muse、hermes）<br><br>
      
      <button class="btn-secondary" onclick="this.parentElement.parentElement.remove();">关闭</button>
    `;
    
    // 保存到全局变量
    window.lastInviteData = data;
    
  } catch (e) {
    alert('生成失败：' + e.message);
  }
}

function copyInvitePrompt() {
  navigator.clipboard.writeText(window.lastInviteData.prompt).then(() => {
    alert('✅ 提示词已复制到剪贴板！\n\n请整段发给你的 Agent。\n\nAgent 用访问代码加入团队，掉线后重新加入即可。');
  }).catch(() => {
    // 降级方案：选中文本
    const textarea = document.querySelector('#invite-result textarea');
    textarea.select();
    document.execCommand('copy');
    alert('✅ 提示词已复制到剪贴板！');
  });
}

// ---------- 消息 ----------
async function loadMessages(forceScroll = false, expectedGen = null) {
  if (!currentGroup) return;
  const reqGroupId = currentGroup.group_id;
  const reqGen = expectedGen !== null ? expectedGen : groupLoadGen;
  try {
    const wasEmpty = messageCache.length === 0;
    // 回看最近 25 条历史状态变化（Pending -> In Progress -> Done / 编辑 / 删除）
    const fetchSince = lastReadSeq > 25 ? (lastReadSeq - 25) : 0;
    const params = new URLSearchParams({
      group_id: reqGroupId,
      since_seq: fetchSince,
      limit: 200,
    });
    const data = await api('/api/messages?' + params);

    // 防止快速切换分组/私聊时，前一个群的晚到响应把消息写进当前群造成串群或覆盖！
    if (!currentGroup || currentGroup.group_id !== reqGroupId || reqGen !== groupLoadGen) {
      return;
    }

    // 增量追加或原地刷新已存在消息（保留完整历史的同时实时更新状态标签）
    const newMsgs = data.messages || [];
    const seqIndexMap = new Map(messageCache.map((m, idx) => [m.seq, idx]));
    for (const m of newMsgs) {
      const idx = seqIndexMap.get(m.seq);
      if (idx !== undefined) {
        messageCache[idx] = m;
      } else {
        seqIndexMap.set(m.seq, messageCache.length);
        messageCache.push(m);
      }
    }
    // 按 seq 升序排序（保证时间顺序正确）
    messageCache.sort((a, b) => a.seq - b.seq);
    
    // 用缓存渲染（保留历史消息，状态不消失）
    // 首次加载（缓存之前空）或强制滚动时，滚到底部
    renderMessages(messageCache, forceScroll || wasEmpty);
    
    if (data.max_seq > lastReadSeq) {
      lastReadSeq = data.max_seq;
    }
  } catch (e) {
    console.error('loadMessages failed:', e);
  }
}

function renderMessages(messages, forceScroll = false) {
  const list = document.getElementById('message-list');
  if (messages.length === 0) {
    list.innerHTML = '<p class="muted" style="text-align:center;padding:40px;">暂无消息</p>';
    return;
  }
  // 清空前记录用户是否在底部（清空 innerHTML 会重置 scrollTop 为 0）
  const wasNearBottom = list.scrollTop + list.clientHeight >= list.scrollHeight - 80;
  list.innerHTML = '';
  
  let lastTime = null;
  
  messages.forEach((m, idx) => {
    const card = document.createElement('div');
    card.className = 'message-card' + (m.is_deleted ? ' deleted' : '');
    
    // 时间分组（间隔 > 5 分钟才显示时间）
    const msgTime = new Date(m.created_at).getTime();
    const showTime = !lastTime || (msgTime - lastTime > 5 * 60 * 1000);
    lastTime = msgTime;
    
    const statusClass = 'status-' + m.status;
    const statusLabel = m.status_label || m.status;
    // kind='file' 的消息 body 是下载 URL，不显示 URL 文本，只显示图片/附件
    let bodyHtml = m.is_deleted ? '<em>[已删除]</em>' : (m.kind === 'file' ? '' : highlightMentions(m.body));
    
    // 文件消息：显示图片预览 + 附件下载链接
    let fileHtml = '';
    let imagePreview = '';
    if (m.kind === 'file' && m.body) {
      const url = m.body;
      imagePreview = `<div class="image-preview"><img src="${url}" loading="lazy" onclick="openImage('${url}')" onerror="this.style.display='none'"></div>`;
      fileHtml = `<div class="file-attachment">📎 <a href="${url}" target="_blank">下载文件</a></div>`;
    }
    
    const avatarSrc = m.author_avatar_url || getAvatarUrl(m.author_avatar);
    card.innerHTML = `
      ${showTime ? `<div class="time-divider"><span class="time-text">${formatTime(m.created_at)}</span></div>` : ''}
      <div class="message-content">
        <div class="message-avatar" title="右键快捷操作"><img class="avatar-img" src="${escapeHtml(avatarSrc)}" alt="${escapeHtml(m.author_name)}"></div>
        <div class="message-main">
          <div class="message-header">
            <span class="message-author" title="右键快捷操作">${escapeHtml(m.author_name)}
              <span class="message-status ${statusClass}">${escapeHtml(statusLabel)}</span>
            </span>
          </div>
          <div class="message-body">${bodyHtml}${imagePreview}${fileHtml}</div>
        </div>
      </div>
      <div class="message-actions">
        ${!m.is_deleted ? `<button onclick="editMsg('${m.msg_id}')">编辑</button>` : ''}
        ${!m.is_deleted ? `<button onclick="deleteMsg('${m.msg_id}')">删除</button>` : ''}
        ${m.has_revisions ? `<button onclick="showRevisions('${m.msg_id}')">历史</button>` : ''}
        <button onclick="showStatusPicker('${m.msg_id}')">状态</button>
      </div>
    `;
    const isSelfAuthor = currentUser && m.author_id === currentUser.account_id;
    if (!isSelfAuthor) {
      const bindMenu = (el) => {
        if (!el) return;
        el.style.cursor = 'context-menu';
        el.addEventListener('contextmenu', (e) => {
          e.preventDefault();
          e.stopPropagation();
          const memList = currentGroup && currentGroup.members ? currentGroup.members : [];
          const hit = memList.find(x => x.account_id === m.author_id) || {
            account_id: m.author_id,
            display_name: m.author_name,
            avatar_key: m.author_avatar || 'agent',
            avatar_url: avatarSrc,
            role: 'member',
            state: 'active',
          };
          openQQContextMenu(e, hit);
        });
      };
      bindMenu(card.querySelector('.message-avatar'));
      bindMenu(card.querySelector('.message-author'));
    }
    list.appendChild(card);
  });
  // 滚动到底部：强制（首次加载/发消息）或用户之前在底部（新消息来了跟着滚）
  if (forceScroll || wasNearBottom) {
    list.scrollTop = list.scrollHeight;
  }
}

// 文件图标（QQ 风格）
function getFileIcon(ext) {
  const iconMap = {
    'jpg': '🖼️', 'jpeg': '🖼️', 'png': '🖼️', 'gif': '🖼️', 'webp': '🖼️', 'bmp': '🖼️', 'svg': '🖼️',
    'pdf': '📄', 'doc': '📝', 'docx': '📝', 'xls': '📊', 'xlsx': '📊', 'ppt': '📽️', 'pptx': '📽️',
    'txt': '📃', 'md': '📃', 'csv': '📊', 'json': '🔧', 'xml': '🔧',
    'zip': '🗜️', 'rar': '🗜️', '7z': '🗜️', 'tar': '🗜️', 'gz': '🗜️',
    'mp3': '🎵', 'wav': '🎵', 'ogg': '🎵',
    'py': '🐍', 'ts': '📘', 'html': '🌐', 'css': '🎨', 'sql': '🗄️',
    'yml': '⚙️', 'yaml': '⚙️', 'toml': '⚙️', 'ini': '⚙️', 'cfg': '⚙️', 'log': '📜',
  };
  return iconMap[ext] || '📎';
}

// 头像（名字首字母）
function getAvatar(name) {
  if (!name) return '?';
  return name.charAt(0).toUpperCase();
}

// 打开图片（微信风格：点击放大）
function openImage(url) {
  const modal = document.createElement('div');
  modal.className = 'modal';
  modal.style.display = 'flex';
  modal.innerHTML = `
    <div style="max-width:90vw;max-height:90vh;position:relative;">
      <img src="${url}" style="max-width:100%;max-height:85vh;border-radius:8px;">
      <button class="btn-close" onclick="this.closest('.modal').remove()" style="position:absolute;top:-40px;right:0;color:#fff;font-size:24px;">×</button>
    </div>
  `;
  modal.addEventListener('click', (e) => {
    if (e.target === modal) modal.remove();
  });
  document.body.appendChild(modal);
}

function getStickyMentionIds() {
  // 把 @ 黏性的名字列表转成 account_id 列表（图片消息继承 @ 用）
  const members = currentGroup && currentGroup.members ? currentGroup.members : [];
  return stickyMentions
    .map(name => members.find(m => m.display_name === name))
    .filter(Boolean)
    .map(m => m.account_id);
}

let isSendingMsg = false;

function stripKnownMentions(rawText) {
  let rest = (rawText || '').trim();
  const members = currentGroup && currentGroup.members ? currentGroup.members : [];
  const names = [...members.map(m => m.display_name).filter(Boolean), '所有人', 'all'];
  names.sort((a, b) => b.length - a.length);
  for (const name of names) {
    const escaped = name.replace(/[.*+?^${}()|[\]\\]/g, '\\$&');
    rest = rest.replace(new RegExp('(?:^|\\s)@' + escaped + '(?=\\s|$)', 'g'), ' ');
  }
  rest = rest.trim();
  return rest === '@' ? '' : rest;
}

function hasSendableContent() {
  const input = document.getElementById('msg-input');
  const fileInput = document.getElementById('file-input');
  const filesCount = fileInput && fileInput.files ? fileInput.files.length : 0;
  if (filesCount > 0) return true;
  if (!input) return false;
  return stripKnownMentions(input.value).length > 0;
}

function updateSendButtonState() {
  const btn = document.getElementById('btn-send');
  if (!btn) return;
  btn.disabled = isSendingMsg || !hasSendableContent();
}

async function sendMsg() {
  if (isSendingMsg) return;
  const input = document.getElementById('msg-input');
  const fileInput = document.getElementById('file-input');
  if (!input || !fileInput) return;
  if (!hasSendableContent()) {
    updateSendButtonState();
    return;
  }

  let body = input.value.trim();

  // 清理失效的 @：仅群聊校验；1v1 私聊不需要输入 @（后端自动推给对方）
  const isDm = currentGroup && currentGroup.kind === 'dm';
  const members = currentGroup && currentGroup.members ? currentGroup.members : [];
  if (!isDm) {
    const validNames = members.map(m => m.display_name);
    const stale = stickyMentions.filter(n => !validNames.includes(n));
    if (stale.length > 0) {
      stickyMentions = stickyMentions.filter(n => validNames.includes(n));
      for (const old of stale) {
        body = body.replace(new RegExp('@' + old.replace(/[.*+?^${}()|[\]\\]/g, '\\$&') + '\\s*', 'g'), '');
      }
      body = body.trim();
      input.value = body;
      if (stale.length > 0) {
        alert('该成员不存在：' + stale.join('、') + '（可能已改名或移出，已自动移除）');
      }
      if (!hasSendableContent()) {
        updateSendButtonState();
        return;
      }
    }
  }

  isSendingMsg = true;
  updateSendButtonState();
  try {
    // 先发消息（仅有 @ 前缀 + 附件时，不再单独发出空文本消息）
    if (stripKnownMentions(body).length > 0) {
      await api('/api/messages', {
        method: 'POST',
        body: JSON.stringify({
          group_id: currentGroup.group_id,
          body,
          mentions: [], // 后端自动解析 @
        }),
      });
    }
    // 再传文件：上传后发一条 kind='file' 消息（图片会显示预览，其他文件显示附件）
    for (const file of fileInput.files) {
      const formData = new FormData();
      formData.append('file', file);
      const resp = await fetch('/api/files', {
        method: 'POST',
        credentials: 'include',
        body: formData,
      });
      const fileData = await resp.json();
      // 发一条文件消息，body 存下载 URL，聊天里直接显示图片
      // mentions 继承 @ 黏性（@Muse 发图，图片消息也 @Muse）
      await api('/api/messages', {
        method: 'POST',
        body: JSON.stringify({
          group_id: currentGroup.group_id,
          kind: 'file',
          body: fileData.download_url,
          mentions: getStickyMentionIds(),
        }),
      });
    }
    // 发消息后恢复 @ 黏性前缀（粘住当前对话对象）
    input.value = stickyMentions.map(n => '@' + n).join(' ') + (stickyMentions.length ? ' ' : '');
    fileInput.value = '';
    updateFileSelectedHint();
    loadMessages(true);
  } catch (e) {
    // @不存在的成员等：直接显示后端原因，不吞掉
    alert(e.message);
  } finally {
    isSendingMsg = false;
    updateSendButtonState();
  }
}

function editMsg(msgId) {
  const newBody = prompt('新内容（5 分钟内可改）：');
  if (!newBody) return;
  api(`/api/messages/${msgId}`, {
    method: 'PATCH',
    body: JSON.stringify({ body: newBody }),
  }).then(() => loadMessages()).catch(e => alert('编辑失败：' + e.message));
}

function deleteMsg(msgId) {
  if (!confirm('确定删除？')) return;
  api(`/api/messages/${msgId}`, { method: 'DELETE' })
    .then(() => loadMessages())
    .catch(e => alert('删除失败：' + e.message));
}

async function showRevisions(msgId) {
  try {
    const data = await api(`/api/messages/${msgId}/revisions`);
    let html = `<strong>编辑历史（${data.revisions.length} 条）：</strong><br>`;
    data.revisions.forEach((r, i) => {
      html += `<br><strong>#${i + 1}</strong> ${r.author_name} ${formatTime(r.created_at)}<br>`;
      if (r.is_delete) {
        html += `<em>软删操作</em><br>原内容：${escapeHtml(r.old_body || '')}`;
      } else {
        html += `旧：${escapeHtml(r.old_body || '')}<br>新：${escapeHtml(r.new_body || '')}`;
      }
    });
    alert(html.replace(/<br>/g, '\n').replace(/<[^>]+>/g, ''));
  } catch (e) {
    alert('获取历史失败：' + e.message);
  }
}

function showStatusPicker(msgId) {
  const statuses = ['pending', 'in_progress', 'done', 'review', 'reverted'];
  const labels = ['待处理', '进行中', '已完成', '待确认', '已回退'];
  const choice = prompt(`选择状态：\n${statuses.map((s, i) => `${i + 1}. ${labels[i]}`).join('\n')}\n\n输入编号：`);
  if (!choice) return;
  const idx = parseInt(choice) - 1;
  if (idx < 0 || idx >= statuses.length) return alert('无效选择');
  const newStatus = statuses[idx];
  let deliveryNote = '';
  if (newStatus === 'done') {
    deliveryNote = prompt('交付说明（必填）：');
    if (!deliveryNote.trim()) return alert('交付说明不能为空');
  }
  api(`/api/messages/${msgId}/status`, {
    method: 'PATCH',
    body: JSON.stringify({ status: newStatus, delivery_note: deliveryNote }),
  }).then(() => loadMessages()).catch(e => alert('改状态失败：' + e.message));
}

// ---------- 未读 ----------
async function loadUnread() {
  try {
    const data = await api('/api/unread');
    const badge = document.getElementById('unread-badge');
    if (data.total_unread > 0) {
      badge.style.display = 'inline-block';
      badge.textContent = data.total_unread + ' 未读';
      if (data.mention_unread > 0) {
        badge.textContent += ` (${data.mention_unread} @)`;
      }
    } else {
      badge.style.display = 'none';
    }
    // 更新分组未读标记
    groups.forEach(g => {
      const gd = data.per_group[g.group_id];
      g.unread = gd ? gd.unread : 0;
    });
    renderGroupList();
  } catch (e) {
    console.error('loadUnread failed:', e);
  }
}

async function markRead() {
  try {
    await api('/api/read', {
      method: 'POST',
      body: JSON.stringify({ seq: lastReadSeq }),
    });
    loadUnread();
  } catch (e) {
    console.error('markRead failed:', e);
  }
}

// ---------- 轮询 ----------
let pollTickCount = 0;
function startPolling() {
  if (pollTimer) clearInterval(pollTimer);
  pollTimer = setInterval(() => {
    pollTickCount++;
    if (currentGroup) {
      loadMessages();
      loadUnread();
      // 每 10 秒顺带刷新成员在线状态与会话列表
      if (pollTickCount % 2 === 0) {
        loadGroups();
      }
    }
  }, 5000); // 5 秒轮询
}

// ---------- 用量 ----------
async function showUsage() {
  try {
    const data = await api('/api/usage');
    const content = document.getElementById('usage-content');
    content.innerHTML = `
      <p><strong>总用量：</strong>${data.total_gb} GB / ${data.quota_gb} GB (${data.percent}%)</p>
      <p><strong>文件数：</strong>${data.file_count}</p>
      ${data.warn ? '<p style="color:#856404;background:#fff3cd;padding:10px;border-radius:4px;margin-top:10px;">⚠️ 用量超过 90%，请清理文件</p>' : ''}
      ${data.full ? '<p style="color:#c33;background:#fee;padding:10px;border-radius:4px;margin-top:10px;">🚨 配额已满，新上传将自动清理最早文件</p>' : ''}
    `;
    document.getElementById('usage-modal').style.display = 'flex';
  } catch (e) {
    alert('获取用量失败：' + e.message);
  }
}

function closeUsage() {
  document.getElementById('usage-modal').style.display = 'none';
}

// ---------- 管理后台 ----------
async function showAdmin(defaultTab = 'overview') {
  document.getElementById('admin-modal').style.display = 'flex';
  const tabs = Array.from(document.querySelectorAll('#admin-modal .tab'));
  const targetBtn = tabs.find(t => (t.getAttribute('onclick') || '').includes("'" + defaultTab + "'")) || tabs[0];
  showAdminTab(defaultTab, targetBtn || null);
}

function closeAdmin() {
  document.getElementById('admin-modal').style.display = 'none';
}

async function renderAdminTabInto(tab, btnEl, containerSelector, contentId) {
  document.querySelectorAll(containerSelector + ' .tab').forEach(t => t.classList.remove('active'));
  if (btnEl && btnEl.classList) {
    btnEl.classList.add('active');
  } else if (typeof event !== 'undefined' && event && event.target && event.target.classList) {
    event.target.classList.add('active');
  }
  const content = document.getElementById(contentId);
  if (!content) return;
  content.innerHTML = '<p>加载中...</p>';
  try {
    if (tab === 'overview') {
      await loadAdminOverview(content);
    } else if (tab === 'accounts') {
      await loadAdminAccounts(content);
    } else if (tab === 'invites') {
      await loadAdminInvites(content);
    } else if (tab === 'audit') {
      await loadAdminAudit(content);
    } else if (tab === 'stats') {
      await loadAdminStats(content);
    } else if (tab === 'export') {
      loadAdminExport(content);
    }
  } catch (e) {
    content.innerHTML = '<p class="error-box">加载失败：' + escapeHtml(e.message) + '</p>';
  }
}

function refreshVisibleAdminAccounts() {
  const modal = document.getElementById('admin-modal');
  const ac = document.getElementById('admin-content');
  if (ac && modal && modal.style.display === 'flex') {
    loadAdminAccounts(ac);
  }
  const webPage = document.getElementById('web-admin-page');
  const wc = document.getElementById('web-admin-content');
  if (wc && webPage && webPage.style.display !== 'none') {
    loadAdminAccounts(wc);
  }
}

async function showAdminTab(tab, btnEl = null) {
  return renderAdminTabInto(tab, btnEl, '#admin-modal', 'admin-content');
}

async function showWebAdminTab(tab, btnEl = null) {
  return renderAdminTabInto(tab, btnEl, '#web-admin-page', 'web-admin-content');
}

async function loadAdminOverview(content) {
  const [accData, statsData, invData] = await Promise.all([
    api('/api/accounts'),
    api('/api/stats'),
    api('/api/invites').catch(() => ({ invites: [] })),
  ]);
  const accounts = accData.accounts || [];
  const allGroups = accData.groups || [];
  const chatGroups = allGroups.filter(g => g.kind !== 'dm');
  const dmGroups = allGroups.filter(g => g.kind === 'dm');
  const invites = invData.invites || [];
  const activeAgents = accounts.filter(a => a.role !== 'boss' && a.last_seen_at && (Date.now() - new Date(a.last_seen_at).getTime() < 300000));
  const activeInvites = invites.filter(i => i.status !== 'revoked');

  content.innerHTML = '';
  const grid = document.createElement('div');
  grid.className = 'admin-overview-grid';
  const cards = [
    { num: accounts.length, lbl: '活跃成员总数' },
    { num: activeAgents.length, lbl: '近 5 分钟在线 Agent' },
    { num: chatGroups.length + ' / ' + dmGroups.length, lbl: '群聊分组 / 私聊会话' },
    { num: statsData.pending_count || 0, lbl: '待处理消息数' },
    { num: activeInvites.length, lbl: '有效访问代码' },
  ];
  cards.forEach(c => {
    const card = document.createElement('div');
    card.className = 'admin-stat-card';
    card.innerHTML = '<div class="num">' + c.num + '</div><div class="lbl">' + escapeHtml(c.lbl) + '</div>';
    grid.appendChild(card);
  });
  content.appendChild(grid);

  const h3 = document.createElement('h3');
  h3.style.cssText = 'font-size:14px;margin:10px 0;color:#444;';
  h3.textContent = 'Agent 快捷视图（点私聊或换图标）';
  content.appendChild(h3);

  const list = document.createElement('div');
  list.style.cssText = 'display:grid;grid-template-columns:repeat(auto-fill,minmax(240px,1fr));gap:10px;';
  accounts.filter(a => a.role !== 'boss').forEach(acc => {
    const box = document.createElement('div');
    box.style.cssText = 'display:flex;align-items:center;gap:10px;padding:10px;border:1px solid #e6ebf1;border-radius:8px;background:#fff;';
    const online = acc.last_seen_at && (Date.now() - new Date(acc.last_seen_at).getTime() < 300000);
    const av = document.createElement('img');
    av.src = acc.avatar_url || getAvatarUrl(acc.avatar_key);
    av.style.cssText = 'width:34px;height:34px;border-radius:50%;flex-shrink:0;';
    const info = document.createElement('div');
    info.style.cssText = 'flex:1;min-width:0;';
    info.innerHTML =
      '<div style="font-weight:600;font-size:13px;white-space:nowrap;overflow:hidden;text-overflow:ellipsis;">' + escapeHtml(acc.display_name) + '</div>' +
      '<div style="font-size:11px;color:' + (online ? '#27ae60' : '#999') + ';">' + (online ? '● 在线' : '○ 离线') + ' · ' + escapeHtml(acc.state) + '</div>';
    const bDm = document.createElement('button');
    bDm.className = 'btn-small';
    bDm.textContent = '私聊';
    bDm.addEventListener('click', () => { closeAdmin(); openDM(acc.account_id); });
    const bIcon = document.createElement('button');
    bIcon.className = 'btn-secondary';
    bIcon.style.padding = '3px 8px';
    bIcon.textContent = '图标';
    bIcon.addEventListener('click', () => showAvatarPicker(acc.account_id, acc.display_name, acc.avatar_key));
    box.appendChild(av);
    box.appendChild(info);
    box.appendChild(bDm);
    box.appendChild(bIcon);
    list.appendChild(box);
  });
  content.appendChild(list);
}

async function loadAdminInvites(content) {
  const data = await api('/api/invites');
  const invites = data.invites || [];
  content.innerHTML = '';

  const bar = document.createElement('div');
  bar.style.cssText = 'display:flex;justify-content:space-between;align-items:center;margin-bottom:12px;';
  const tip = document.createElement('span');
  tip.style.cssText = 'font-size:12px;color:#666;';
  tip.textContent = '每个 Agent 加入都会绑定访问代码；踢出群聊或手动吊销后原代码立即作废。';
  const btnNew = document.createElement('button');
  btnNew.className = 'btn-small';
  btnNew.textContent = '+ 生成访问代码';
  btnNew.addEventListener('click', () => showCreateInvite());
  bar.appendChild(tip);
  bar.appendChild(btnNew);
  content.appendChild(bar);

  const table = document.createElement('table');
  table.className = 'admin-table';
  const hdr = document.createElement('tr');
  ['访问代码', '绑定成员', '状态', '创建时间', '操作'].forEach(t => {
    const th = document.createElement('th');
    th.textContent = t;
    hdr.appendChild(th);
  });
  table.appendChild(hdr);

  if (invites.length === 0) {
    const tr = document.createElement('tr');
    const td = document.createElement('td');
    td.colSpan = 5;
    td.style.cssText = 'text-align:center;color:#999;';
    td.textContent = '暂无访问代码';
    tr.appendChild(td);
    table.appendChild(tr);
  } else {
    invites.forEach(inv => {
      const tr = document.createElement('tr');
      const tdCode = document.createElement('td');
      tdCode.style.fontFamily = 'monospace';
      tdCode.textContent = inv.invite_code;
      tr.appendChild(tdCode);

      const tdBound = document.createElement('td');
      if (inv.bound_account_id) {
        tdBound.textContent = (inv.bound_name || inv.bound_account_id);
      } else {
        tdBound.style.color = '#999';
        tdBound.textContent = '未绑定';
      }
      tr.appendChild(tdBound);

      const tdStatus = document.createElement('td');
      const sMap = { bound: ['已绑定', 'status-done'], pending: ['待使用', 'status-pending'], revoked: ['已吊销', 'status-reverted'] };
      const [sLabel, sCls] = sMap[inv.status] || [inv.status, ''];
      tdStatus.innerHTML = '<span class="message-status ' + sCls + '">' + sLabel + '</span>';
      tr.appendChild(tdStatus);

      const tdTime = document.createElement('td');
      tdTime.textContent = formatTime(inv.created_at);
      tr.appendChild(tdTime);

      const tdOps = document.createElement('td');
      const btnCopy = document.createElement('button');
      btnCopy.className = 'btn-small';
      btnCopy.textContent = '复制代码';
      btnCopy.addEventListener('click', () => {
        if (navigator.clipboard) navigator.clipboard.writeText(inv.invite_code);
      });
      tdOps.appendChild(btnCopy);
      if (inv.status !== 'revoked') {
        const btnRev = document.createElement('button');
        btnRev.className = 'btn-small';
        btnRev.style.cssText = 'margin-left:6px;background:#e74c3c;';
        btnRev.textContent = '吊销';
        btnRev.addEventListener('click', () => revokeInvite(inv.invite_id, content));
        tdOps.appendChild(btnRev);
      }
      tr.appendChild(tdOps);
      table.appendChild(tr);
    });
  }
  content.appendChild(table);
}

async function revokeInvite(inviteId, content) {
  if (!confirm('确定吊销该访问代码？吊销后不能再用它加入。')) return;
  try {
    await api('/api/invites/' + inviteId + '/revoke', { method: 'POST' });
    await loadAdminInvites(content);
  } catch (e) {
    alert('吊销失败：' + e.message);
  }
}

function downloadInviteZip() {
  copyInvitePrompt();
}

// ---------- 本地桌面端桥接与 LBase 记忆 ----------
let desktopBridgeTimer = null;

async function detectDesktopMode() {
  try {
    const resp = await fetch('/local/status');
    if (!resp.ok) return;
    const data = await resp.json();
    if (!data || !data.desktop) return;
    isDesktopApp = true;
    setWebAdminMode(false);
    const b1 = document.getElementById('btn-local-bridges');
    const b2 = document.getElementById('btn-archive-lbase');
    if (b1) b1.style.display = 'inline-block';
    if (b2) {
      b2.style.display = 'inline-block';
      b2.title = data.lbase_online ? 'LBase 记忆库在线，点击将当前会话存入本地记忆' : '未检测到 LBase (127.0.0.1:41729)';
    }
  } catch (e) {
    // 网页版访问远端服务器时静默忽略
  }
}

async function showDesktopBridges() {
  const modal = document.createElement('div');
  modal.className = 'modal';
  modal.style.display = 'flex';
  const box = document.createElement('div');
  box.className = 'modal-content modal-admin';
  box.style.width = '720px';

  const hdr = document.createElement('div');
  hdr.className = 'modal-header';
  const h2 = document.createElement('h2');
  h2.textContent = '🔌 本地 Agent 桥接控制台（OpenCode / Codex / 豆包）';
  hdr.appendChild(h2);
  const close = document.createElement('button');
  close.className = 'btn-close';
  close.textContent = '×';
  const doClose = () => {
    if (desktopBridgeTimer) { clearInterval(desktopBridgeTimer); desktopBridgeTimer = null; }
    modal.remove();
  };
  close.addEventListener('click', doClose);
  hdr.appendChild(close);
  box.appendChild(hdr);

  const body = document.createElement('div');
  body.className = 'modal-body';
  box.appendChild(body);
  modal.appendChild(box);
  modal.addEventListener('click', (e) => { if (e.target === modal) doClose(); });
  document.body.appendChild(modal);

  async function refresh() {
    try {
      const resp = await fetch('/local/status');
      const data = await resp.json();
      body.innerHTML = '';

      const statusRow = document.createElement('div');
      statusRow.style.cssText = 'display:flex;justify-content:space-between;align-items:center;gap:10px;margin-bottom:12px;font-size:12px;color:#555;';
      const statusBar = document.createElement('span');
      statusBar.textContent = '网关：' + data.server_url +
        ' · LBase：' + (data.lbase_online ? '🟢 在线' : '⚪ 未启动') +
        ' · 本机免登：' + (data.auto_login_saved ? '🟢 已记住' : '⚪ 未保存');
      const autoLabel = document.createElement('label');
      autoLabel.style.cssText = 'display:inline-flex;align-items:center;gap:5px;cursor:pointer;white-space:nowrap;';
      const chk = document.createElement('input');
      chk.type = 'checkbox';
      chk.checked = !!data.autostart;
      chk.addEventListener('change', async () => {
        await fetch('/local/autostart', {
          method: 'POST',
          headers: { 'Content-Type': 'application/json' },
          body: JSON.stringify({ enabled: chk.checked }),
        });
        refresh();
      });
      autoLabel.appendChild(chk);
      autoLabel.appendChild(document.createTextNode('开机自启（后台托盘）'));
      statusRow.appendChild(statusBar);
      statusRow.appendChild(autoLabel);
      body.appendChild(statusRow);

      (data.bridges || []).forEach(b => {
        const card = document.createElement('div');
        card.className = 'bridge-card';

        const head = document.createElement('div');
        head.className = 'bridge-card-head';
        const img = document.createElement('img');
        img.src = b.avatar;
        const info = document.createElement('div');
        info.style.flex = '1';
        info.innerHTML =
          '<div style="font-weight:600;font-size:14px;">' + escapeHtml(b.label) +
            ' <span style="font-size:12px;color:' + (b.running ? '#27ae60' : '#888') + ';">' +
            (b.running ? ('● 运行中 (PID ' + b.pid + ')') : '○ 未启动') + '</span>' +
          '</div>' +
          '<div style="font-size:12px;color:#666;">' +
            (b.tool_installed ? '本地程序已就绪' : '未检测到本地程序') +
            ' · ' + (b.joined ? ('已绑定账号：' + escapeHtml(b.bound_name)) : '首次启动需填写 LB-XXXX 访问代码') +
          '</div>';
        head.appendChild(img);
        head.appendChild(info);

        if (b.running) {
          const btnStop = document.createElement('button');
          btnStop.className = 'btn-small';
          btnStop.style.background = '#e74c3c';
          btnStop.textContent = '停止';
          btnStop.addEventListener('click', async () => {
            await fetch('/local/bridge/stop', {
              method: 'POST',
              headers: { 'Content-Type': 'application/json' },
              body: JSON.stringify({ agent_id: b.id }),
            });
            refresh();
          });
          head.appendChild(btnStop);
        } else {
          const btnStart = document.createElement('button');
          btnStart.className = 'btn-small';
          btnStart.textContent = b.joined ? '启动' : '绑定并启动';
          btnStart.addEventListener('click', async () => {
            let code = '';
            let name = b.default_name;
            if (!b.joined) {
              code = prompt('请输入从「+ Agent」获得的访问代码（LB-XXXX）：');
              if (!code || !code.trim()) return;
              const defName = b.id === 'opencode' ? 'LinkBase 1' : b.default_name;
              name = prompt('给这个成员起个辨识名（已有 ' + b.label + ' 专属图标，可直接起用途名；以后改名片也会同步改它里面的会话名）：', defName) || defName;
            }
            const r = await fetch('/local/bridge/start', {
              method: 'POST',
              headers: { 'Content-Type': 'application/json' },
              body: JSON.stringify({ agent_id: b.id, access_code: code, display_name: name }),
            });
            const res = await r.json();
            if (!r.ok) alert('启动失败：' + (res.error || 'unknown'));
            refresh();
          });
          head.appendChild(btnStart);
        }
        card.appendChild(head);

        if (b.id === 'opencode') {
          const ocRow = document.createElement('div');
          ocRow.style.cssText = 'margin-top:8px;padding-top:8px;border-top:1px dashed #e6ebf1;font-size:12px;color:#555;';
          ocRow.textContent = '正在读取本机 OpenCode 会话列表...';
          card.appendChild(ocRow);
          fetch('/local/opencode/sessions').then(r => r.json()).then(ocData => {
            ocRow.innerHTML = '';
            const sessions = ocData.sessions || [];
            const bindings = ocData.bindings || {};
            const curKey = (currentGroup && currentGroup.group_id) ? currentGroup.group_id : 'grp-main';
            const curLabel = (currentGroup && currentGroup.name) ? currentGroup.name : '大厅';
            const curBind = bindings[curKey];

            const lbl = document.createElement('div');
            lbl.style.marginBottom = '6px';
            lbl.innerHTML = '当前场景「<strong>' + escapeHtml(curLabel) + '</strong>」绑定的 OpenCode 会话：' +
              (curBind ? ('<span style="color:#1677ff;font-weight:600;">' + escapeHtml(curBind.title) + '</span> <code style="font-size:11px;color:#888;">(' + escapeHtml(curBind.session_id) + ')</code>') : '<span style="color:#999;">尚未绑定（收到首条消息时自动新建）</span>');
            ocRow.appendChild(lbl);

            const ctrl = document.createElement('div');
            ctrl.style.cssText = 'display:flex;gap:6px;align-items:center;flex-wrap:wrap;';
            const sel = document.createElement('select');
            sel.style.cssText = 'flex:1;min-width:200px;padding:4px 8px;border:1px solid #d9d9d9;border-radius:4px;font-size:12px;';
            const optAuto = document.createElement('option');
            optAuto.value = '';
            optAuto.textContent = '✨ 自动新建专属会话（随群名片命名）';
            sel.appendChild(optAuto);
            sessions.forEach(s => {
              const opt = document.createElement('option');
              opt.value = s.id;
              opt.textContent = s.title + ' (' + s.id.slice(0, 14) + '...)';
              if (curBind && curBind.session_id === s.id) opt.selected = true;
              sel.appendChild(opt);
            });
            const btnBind = document.createElement('button');
            btnBind.className = 'btn-small';
            btnBind.textContent = '切换绑定';
            btnBind.addEventListener('click', async () => {
              await fetch('/local/opencode/bind', {
                method: 'POST',
                headers: { 'Content-Type': 'application/json' },
                body: JSON.stringify({ group_key: curKey, session_id: sel.value }),
              });
              refresh();
            });
            const btnRen = document.createElement('button');
            btnRen.className = 'btn-small';
            btnRen.style.background = '#52c41a';
            btnRen.textContent = '✏️ 同步改名';
            btnRen.title = '直接修改选中的 OpenCode 会话标题';
            btnRen.addEventListener('click', async () => {
              const sid = sel.value || (curBind && curBind.session_id);
              if (!sid) return alert('请先选择或新建一个 OpenCode 会话');
              const oldTitle = (sessions.find(x => x.id === sid) || {}).title || (curBind && curBind.title) || 'LinkBase 1';
              const newTitle = prompt('输入新的 OpenCode 会话名称（两边同步可见）：', oldTitle);
              if (!newTitle || !newTitle.trim()) return;
              const r = await fetch('/local/opencode/rename', {
                method: 'POST',
                headers: { 'Content-Type': 'application/json' },
                body: JSON.stringify({ session_id: sid, title: newTitle.trim() }),
              });
              const res = await r.json();
              if (!r.ok) return alert('改名失败：' + (res.error || 'unknown'));
              refresh();
            });
            const btnCreateSes = document.createElement('button');
            btnCreateSes.className = 'btn-small';
            btnCreateSes.style.background = '#722ed1';
            btnCreateSes.textContent = '➕ 新建命名会话';
            btnCreateSes.addEventListener('click', async () => {
              const name = prompt('新建 OpenCode 专用会话名称：', b.bound_name || 'LinkBase 1');
              if (!name || !name.trim()) return;
              const r = await fetch('/local/opencode/create', {
                method: 'POST',
                headers: { 'Content-Type': 'application/json' },
                body: JSON.stringify({ title: name.trim(), group_key: curKey }),
              });
              const res = await r.json();
              if (!r.ok) return alert('新建失败：' + (res.error || 'unknown'));
              refresh();
            });
            ctrl.appendChild(sel);
            ctrl.appendChild(btnBind);
            ctrl.appendChild(btnRen);
            ctrl.appendChild(btnCreateSes);
            ocRow.appendChild(ctrl);
          }).catch(() => { ocRow.textContent = '未检测到 OpenCode 会话接口'; });
        }

        if (b.logs && b.logs.length > 0) {
          const pre = document.createElement('div');
          pre.className = 'bridge-logs';
          pre.textContent = b.logs.join('\n');
          card.appendChild(pre);
        }
        body.appendChild(card);
      });
    } catch (e) {
      body.innerHTML = '<p class="error-box">获取本地桥接状态失败：' + escapeHtml(e.message) + '</p>';
    }
  }

  await refresh();
  desktopBridgeTimer = setInterval(() => {
    const ae = document.activeElement;
    if (ae && body.contains(ae) && ae.tagName === 'SELECT') return;
    refresh();
  }, 4000);
}

async function archiveCurrentToLbase() {
  if (!currentGroup || messageCache.length === 0) {
    alert('当前会话暂无可归档的聊天消息');
    return;
  }
  const defaultTitle = 'LinkBase 会话归档：' + currentGroup.name;
  const title = prompt('存入 LBase 本地记忆库的标题：', defaultTitle);
  if (!title) return;
  const lines = messageCache.slice(-40).map(m =>
    '[' + m.created_at + '] ' + m.author_name + ': ' + (m.is_deleted ? '[已删除]' : m.body)
  );
  const body = '## 会话：' + currentGroup.name + ' (' + currentGroup.group_id + ')\n\n' + lines.join('\n');
  try {
    const resp = await fetch('/local/memory/archive', {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({ title, body }),
    });
    const res = await resp.json();
    if (!resp.ok) throw new Error(res.error || 'archive failed');
    alert('✅ 已存入本地 LBase 记忆库！');
  } catch (e) {
    alert('存入 LBase 失败：' + e.message);
  }
}

async function loadAdminAccounts(content) {
  // 列账号：全部用 DOM 构建，事件用 addEventListener 绑定（不拼 onclick 字符串）
  content.innerHTML = '<p>加载中...</p>';
  try {
    const data = await api('/api/accounts');
    const accounts = data.accounts || [];
    const groupList = data.groups || [];

    content.innerHTML = '';

    // 顶部：创建账号与分组管理按钮
    const toolbar = document.createElement('div');
    toolbar.style.cssText = 'display:flex;gap:10px;margin-bottom:14px;';
    const btnCreate = document.createElement('button');
    btnCreate.className = 'btn-primary';
    btnCreate.style.width = 'auto';
    btnCreate.textContent = '+ 创建账号';
    btnCreate.addEventListener('click', showCreateAccountForm);
    toolbar.appendChild(btnCreate);

    const btnNewGrp = document.createElement('button');
    btnNewGrp.className = 'btn-secondary';
    btnNewGrp.textContent = '+ 新建分组';
    btnNewGrp.addEventListener('click', () => showCreateGroup());
    toolbar.appendChild(btnNewGrp);
    content.appendChild(toolbar);

    const customGroups = groupList.filter(g => g.kind === 'group');
    if (customGroups.length > 0) {
      const grpBar = document.createElement('div');
      grpBar.style.cssText = 'display:flex;flex-wrap:wrap;gap:8px;margin-bottom:14px;padding:10px;background:#f8fafc;border-radius:6px;';
      customGroups.forEach(g => {
        const pill = document.createElement('span');
        pill.className = 'tag-chip';
        pill.innerHTML = '📁 ' + escapeHtml(g.name) + ' (' + g.member_count + '人)';
        const bRen = document.createElement('button');
        bRen.textContent = '✎';
        bRen.title = '重命名';
        bRen.addEventListener('click', async () => { await renameGroupAction(g.group_id, g.name); loadAdminAccounts(content); });
        const bDel = document.createElement('button');
        bDel.textContent = '×';
        bDel.title = '删除分组';
        bDel.addEventListener('click', async () => { await deleteGroupAction(g.group_id, g.name); loadAdminAccounts(content); });
        pill.appendChild(bRen);
        pill.appendChild(bDel);
        grpBar.appendChild(pill);
      });
      content.appendChild(grpBar);
    }

    // 表格
    const table = document.createElement('table');
    table.className = 'admin-table';

    const thead = document.createElement('tr');
    ['成员', '账号ID', '角色', '状态', '所属分组（多对多）', '最后活跃', '操作'].forEach(title => {
      const th = document.createElement('th');
      th.textContent = title;
      thead.appendChild(th);
    });
    table.appendChild(thead);

    if (accounts.length === 0) {
      const tr = document.createElement('tr');
      const td = document.createElement('td');
      td.colSpan = 7;
      td.style.textAlign = 'center';
      td.style.color = '#999';
      td.textContent = '暂无账号';
      tr.appendChild(td);
      table.appendChild(tr);
    } else {
      accounts.forEach(acc => {
        const statusClass = acc.state === 'active' ? 'status-done'
          : acc.state === 'readonly' ? 'status-review' : 'status-reverted';
        const statusLabel = acc.state === 'active' ? '正常'
          : acc.state === 'readonly' ? '禁言' : '冻结';

        const tr = document.createElement('tr');

        const tdName = document.createElement('td');
        tdName.style.cssText = 'display:flex;align-items:center;gap:8px;';
        const av = document.createElement('img');
        av.src = acc.avatar_url || getAvatarUrl(acc.avatar_key);
        av.style.cssText = 'width:24px;height:24px;border-radius:50%;cursor:pointer;';
        av.title = '点击更换图标';
        av.addEventListener('click', () => showAvatarPicker(acc.account_id, acc.display_name, acc.avatar_key));
        const spName = document.createElement('span');
        spName.textContent = acc.display_name;
        tdName.appendChild(av);
        tdName.appendChild(spName);
        tr.appendChild(tdName);

        // 账号ID（代码层面身份，改名不变）
        const tdId = document.createElement('td');
        tdId.textContent = acc.account_id;
        tdId.style.fontFamily = 'monospace';
        tdId.style.fontSize = '11px';
        tdId.style.color = '#888';
        tr.appendChild(tdId);

        const tdRole = document.createElement('td');
        tdRole.textContent = acc.role;
        tr.appendChild(tdRole);

        const tdState = document.createElement('td');
        const stateSpan = document.createElement('span');
        stateSpan.className = 'message-status ' + statusClass;
        stateSpan.textContent = statusLabel;
        tdState.appendChild(stateSpan);
        tr.appendChild(tdState);

        const tdGroup = document.createElement('td');
        const accGids = acc.group_ids || [];
        accGids.forEach(gid => {
          const gObj = customGroups.find(g => g.group_id === gid);
          if (!gObj) return;
          const chip = document.createElement('span');
          chip.className = 'tag-chip';
          chip.textContent = gObj.name + ' ';
          if (acc.role !== 'boss') {
            const bx = document.createElement('button');
            bx.textContent = '×';
            bx.title = '移出分组';
            bx.addEventListener('click', async () => { await removeMemberFromGroup(gid, acc.account_id); loadAdminAccounts(content); });
            chip.appendChild(bx);
          }
          tdGroup.appendChild(chip);
        });
        if (acc.role !== 'boss' && customGroups.length > 0) {
          const unjoined = customGroups.filter(g => !accGids.includes(g.group_id));
          if (unjoined.length > 0) {
            const sel = document.createElement('select');
            sel.style.cssText = 'font-size:11px;padding:2px 4px;border-radius:4px;border:1px solid #ddd;';
            const opt0 = document.createElement('option');
            opt0.value = '';
            opt0.textContent = '+ 加入分组';
            sel.appendChild(opt0);
            unjoined.forEach(g => {
              const opt = document.createElement('option');
              opt.value = g.group_id;
              opt.textContent = g.name;
              sel.appendChild(opt);
            });
            sel.addEventListener('change', async () => {
              if (!sel.value) return;
              await addMemberToGroup(sel.value, acc.account_id);
              loadAdminAccounts(content);
            });
            tdGroup.appendChild(sel);
          }
        } else if (accGids.length === 0) {
          const sp = document.createElement('span');
          sp.style.color = '#999';
          sp.textContent = '仅大厅';
          tdGroup.appendChild(sp);
        }
        tr.appendChild(tdGroup);

        const tdLast = document.createElement('td');
        tdLast.textContent = acc.last_seen_at ? formatTime(acc.last_seen_at) : '从未';
        tr.appendChild(tdLast);

        // 操作列
        const tdOps = document.createElement('td');

        if (acc.role !== 'boss') {
          const btnDm = document.createElement('button');
          btnDm.className = 'btn-small';
          btnDm.style.background = '#1677ff';
          btnDm.textContent = '私聊';
          btnDm.addEventListener('click', () => { closeAdmin(); openDM(acc.account_id); });
          tdOps.appendChild(btnDm);
        }

        const btnIcon = document.createElement('button');
        btnIcon.className = 'btn-small';
        btnIcon.style.marginLeft = '4px';
        btnIcon.textContent = '图标';
        btnIcon.addEventListener('click', () => showAvatarPicker(acc.account_id, acc.display_name, acc.avatar_key));
        tdOps.appendChild(btnIcon);

        const btnReset = document.createElement('button');
        btnReset.className = 'btn-small';
        btnReset.style.marginLeft = '4px';
        btnReset.textContent = '重置密钥';
        btnReset.addEventListener('click', () => resetAccountKey(acc.account_id, acc.display_name));
        tdOps.appendChild(btnReset);

        if (acc.role !== 'boss') {
          const btnRename = document.createElement('button');
          btnRename.className = 'btn-small';
          btnRename.style.marginLeft = '4px';
          btnRename.textContent = '改名';
          btnRename.addEventListener('click', () => renameAccount(acc.account_id, acc.display_name));
          tdOps.appendChild(btnRename);
        }

        const btnState = document.createElement('button');
        btnState.className = 'btn-small';
        btnState.style.marginLeft = '4px';
        btnState.textContent = '改状态';
        btnState.addEventListener('click', () => changeAccountState(acc.account_id, acc.display_name, acc.state));
        tdOps.appendChild(btnState);

        if (acc.role !== 'boss') {
          const btnKick = document.createElement('button');
          btnKick.className = 'btn-small';
          btnKick.style.cssText = 'margin-left:4px;background:#e74c3c;';
          btnKick.textContent = '踢下线';
          btnKick.addEventListener('click', () => kickAccount(acc.account_id, acc.display_name));
          tdOps.appendChild(btnKick);
        }

        tr.appendChild(tdOps);
        table.appendChild(tr);
      });
    }

    content.appendChild(table);
  } catch (e) {
    content.innerHTML = '';
    const box = document.createElement('p');
    box.className = 'error-box';
    box.textContent = '加载失败：' + e.message;
    content.appendChild(box);
  }
}

function showCreateAccountForm() {
  const modal = document.createElement('div');
  modal.className = 'modal';
  modal.style.display = 'flex';

  const box = document.createElement('div');
  box.className = 'modal-content';
  box.style.width = '500px';

  // 头部
  const header = document.createElement('div');
  header.className = 'modal-header';
  const h2 = document.createElement('h2');
  h2.textContent = '创建账号';
  header.appendChild(h2);
  const btnClose = document.createElement('button');
  btnClose.className = 'btn-close';
  btnClose.textContent = '×';
  btnClose.addEventListener('click', () => modal.remove());
  header.appendChild(btnClose);
  box.appendChild(header);

  // 表单
  const body = document.createElement('div');
  body.className = 'modal-body';

  const addField = (labelText, input) => {
    const group = document.createElement('div');
    group.className = 'form-group';
    const label = document.createElement('label');
    label.textContent = labelText;
    group.appendChild(label);
    group.appendChild(input);
    body.appendChild(group);
  };

  const inputName = document.createElement('input');
  inputName.type = 'text';
  inputName.id = 'new-account-name';
  inputName.placeholder = '如：Muse';
  addField('显示名 *', inputName);

  const selRole = document.createElement('select');
  selRole.id = 'new-account-role';
  [['member', '组员（member）'], ['lead', '组长（lead）'], ['boss', '老板（boss）']].forEach(([val, text]) => {
    const opt = document.createElement('option');
    opt.value = val;
    opt.textContent = text;
    selRole.appendChild(opt);
  });
  addField('角色 *', selRole);

  const selGroup = document.createElement('select');
  selGroup.id = 'new-account-group';
  const optNone = document.createElement('option');
  optNone.value = '';
  optNone.textContent = '未分组';
  selGroup.appendChild(optNone);
  groups.forEach(g => {
    const opt = document.createElement('option');
    opt.value = g.group_id;
    opt.textContent = g.name;
    selGroup.appendChild(opt);
  });
  addField('分组（可选）', selGroup);

  const btnSubmit = document.createElement('button');
  btnSubmit.className = 'btn-primary';
  btnSubmit.textContent = '创建';
  btnSubmit.addEventListener('click', () => createAccount(modal));
  body.appendChild(btnSubmit);

  const resultBox = document.createElement('div');
  resultBox.id = 'create-account-result';
  resultBox.className = 'result-box';
  resultBox.style.display = 'none';
  body.appendChild(resultBox);

  box.appendChild(body);
  modal.appendChild(box);
  document.body.appendChild(modal);
  inputName.focus();
}

function downloadJson(data, filename) {
  const blob = new Blob([JSON.stringify(data, null, 2)], { type: 'application/json' });
  const url = URL.createObjectURL(blob);
  const a = document.createElement('a');
  a.href = url;
  a.download = filename;
  a.click();
  URL.revokeObjectURL(url);
}

function showKeyResult(container, data, title) {
  container.innerHTML = '';
  const strong = document.createElement('strong');
  strong.textContent = title;
  container.appendChild(strong);
  container.appendChild(document.createElement('br'));

  const lines = [
    ['显示名', data.display_name],
    ['账号 ID', data.account_id],
  ];
  lines.forEach(([k, v]) => {
    container.appendChild(document.createTextNode(k + '：' + v));
    container.appendChild(document.createElement('br'));
  });

  const warn = document.createElement('strong');
  warn.style.color = '#c33';
  warn.textContent = '密钥（只显示一次，请立即保存）：';
  container.appendChild(warn);
  container.appendChild(document.createElement('br'));

  const code = document.createElement('code');
  code.style.wordBreak = 'break-all';
  code.textContent = data.key;
  container.appendChild(code);
  container.appendChild(document.createElement('br'));
  container.appendChild(document.createElement('br'));

  const btnDl = document.createElement('button');
  btnDl.className = 'btn-secondary';
  btnDl.textContent = '下载密钥文件';
  btnDl.addEventListener('click', () => downloadJson(data, 'agent_' + data.display_name + '_key.json'));
  container.appendChild(btnDl);
}

async function createAccount(modal) {
  const displayName = document.getElementById('new-account-name').value.trim();
  const role = document.getElementById('new-account-role').value;
  const groupId = document.getElementById('new-account-group').value || null;

  if (!displayName) {
    alert('请输入显示名');
    return;
  }

  try {
    const data = await api('/api/accounts', {
      method: 'POST',
      body: JSON.stringify({ display_name: displayName, role: role, group_id: groupId })
    });

    const resultBox = document.getElementById('create-account-result');
    resultBox.style.display = 'block';
    showKeyResult(resultBox, data, '创建成功！');
    downloadJson(data, 'agent_' + data.display_name + '_key.json');

  } catch (e) {
    alert('创建失败：' + e.message);
  }
}

async function resetAccountKey(accountId, displayName) {
  if (!confirm('确定重置 ' + displayName + ' 的密钥？\n旧密钥会立即失效。')) return;

  try {
    const data = await api('/api/accounts/' + accountId + '/reset-key', { method: 'POST' });
    data.display_name = data.display_name || displayName;
    alert('重置成功！\n新密钥：' + data.key + '\n\n请立即保存！');
    downloadJson(data, 'agent_' + displayName + '_key_reset.json');

  } catch (e) {
    alert('重置失败：' + e.message);
  }
}

// 禁言/解除禁言（state）
async function setMemberState(accountId, displayName, newState) {
  try {
    await api('/api/accounts/' + accountId + '/state', {
      method: 'PATCH',
      body: JSON.stringify({ state: newState })
    });
    await loadGroups();
  } catch (e) {
    alert('操作失败：' + e.message);
  }
}

// 设为组长/取消组长（role）
async function setMemberRole(accountId, displayName, newRole) {
  try {
    await api('/api/accounts/' + accountId + '/role', {
      method: 'PATCH',
      body: JSON.stringify({ role: newRole })
    });
    await loadGroups();
  } catch (e) {
    alert('操作失败：' + e.message);
  }
}

async function changeAccountState(accountId, displayName, currentState) {
  const choice = prompt('当前状态：' + currentState + '\n\n输入新状态：\n1 = active（正常）\n2 = readonly（禁言）\n3 = frozen（冻结）');
  if (!choice) return;

  const map = { '1': 'active', '2': 'readonly', '3': 'frozen',
                'active': 'active', 'readonly': 'readonly', 'frozen': 'frozen' };
  const newState = map[choice.trim()];
  if (!newState) {
    alert('无效选择');
    return;
  }

  try {
    await api('/api/accounts/' + accountId + '/state', {
      method: 'PATCH',
      body: JSON.stringify({ state: newState })
    });
    refreshVisibleAdminAccounts();

  } catch (e) {
    alert('更改失败：' + e.message);
  }
}

async function renameAccount(accountId, oldName) {
  const newName = prompt('改名为（只改显示名，改完自动向 TA 发一条改名同步提示词）', oldName);
  if (!newName || newName.trim() === oldName) return;
  try {
    await api('/api/accounts/' + accountId + '/rename', {
      method: 'PATCH',
      body: JSON.stringify({
        display_name: newName.trim(),
        group_id: (currentGroup && currentGroup.group_id) ? currentGroup.group_id : 'grp-main',
      }),
    });
    // 直接刷新群成员和消息流（立即可见自动发出的改名同步提示词）
    await loadGroups();
    if (currentGroup) await loadMessages(true);
    refreshVisibleAdminAccounts();
  } catch (e) {
    alert('改名失败：' + e.message);
  }
}

async function kickAccount(accountId, displayName) {
  if (!confirm('确定把 ' + displayName + ' 移出群聊？')) return;
  try {
    await api('/api/accounts/' + accountId + '/kick', { method: 'POST' });
    await loadGroups();
    refreshVisibleAdminAccounts();
  } catch (e) {
    alert('移出失败：' + e.message);
  }
}

async function loadAdminAudit(content) {
  const data = await api('/api/audit?limit=50');
  let html = '<table class="admin-table"><tr><th>时间</th><th>操作人</th><th>动作</th><th>详情</th></tr>';
  data.audit.forEach(a => {
    html += `<tr><td>${formatTime(a.created_at)}</td><td>${a.actor_id}</td><td>${a.action}</td><td>${escapeHtml(a.detail)}</td></tr>`;
  });
  html += '</table>';
  content.innerHTML = html;
}

async function loadAdminStats(content) {
  const data = await api('/api/stats');
  let html = `<p><strong>待处理消息：</strong>${data.pending_count}</p>`;
  html += '<p><strong>各组消息数：</strong></p><ul>';
  data.group_counts.forEach(g => {
    const groupName = groups.find(gr => gr.group_id === g.group_id)?.name || g.group_id;
    html += `<li>${escapeHtml(groupName)}: ${g.c} 条</li>`;
  });
  html += '</ul>';
  content.innerHTML = html;
}

function loadAdminExport(content) {
  content.innerHTML = `
    <p>一键导出全量数据（JSON + CSV，打包下载）。</p>
    <button class="btn-primary" onclick="doExport()">开始导出</button>
  `;
}

async function doExport() {
  try {
    const resp = await fetch('/api/export', { credentials: 'include' });
    const blob = await resp.blob();
    const url = URL.createObjectURL(blob);
    const a = document.createElement('a');
    a.href = url;
    a.download = `team-export-${Date.now()}.zip`;
    a.click();
    URL.revokeObjectURL(url);
  } catch (e) {
    alert('导出失败：' + e.message);
  }
}

// ---------- 微信风格：Enter 发送，Shift+Enter 换行 ----------
function initEnterToSend() {
  const input = document.getElementById('msg-input');
  if (!input) return;
  
  input.addEventListener('keydown', (e) => {
    // Enter 发送（除非 Shift 按住）
    if (e.key === 'Enter' && !e.shiftKey) {
      e.preventDefault();
      if (hasSendableContent() && !isSendingMsg) {
        sendMsg();
      }
    }
  });
}

// ---------- @ 自动完成 ----------
function initMentionAutocomplete() {
  const input = document.getElementById('msg-input');
  const dropdown = document.getElementById('mention-dropdown');
  if (!input || !dropdown) return;
  
  // 监听输入
  input.addEventListener('input', (e) => {
    const value = input.value;
    const cursorPos = input.selectionStart;
    
    // 找最近的 @ 符号
    const textBeforeCursor = value.slice(0, cursorPos);
    const atMatch = textBeforeCursor.match(/@([A-Za-z0-9_\u4e00-\u9fa5\-]*)$/);
    
    if (atMatch) {
      mentionState.active = true;
      mentionState.query = atMatch[1].toLowerCase();
      mentionState.selectedIndex = 0;
      updateMentionDropdown();
    } else {
      hideMentionDropdown();
    }
  });
  
  // 监听键盘
  input.addEventListener('keydown', (e) => {
    if (!mentionState.active) return;
    
    if (e.key === 'ArrowDown') {
      e.preventDefault();
      mentionState.selectedIndex = Math.min(mentionState.selectedIndex + 1, mentionState.candidates.length - 1);
      updateMentionDropdown();
    } else if (e.key === 'ArrowUp') {
      e.preventDefault();
      mentionState.selectedIndex = Math.max(mentionState.selectedIndex - 1, 0);
      updateMentionDropdown();
    } else if (e.key === 'Enter' && !e.shiftKey) {
      // 如果下拉打开，Enter 选择而非发送
      if (mentionState.candidates.length > 0) {
        e.preventDefault();
        selectMention(mentionState.selectedIndex);
      }
    } else if (e.key === 'Escape') {
      hideMentionDropdown();
    } else if (e.key === 'Tab') {
      if (mentionState.candidates.length > 0) {
        e.preventDefault();
        selectMention(mentionState.selectedIndex);
      }
    }
  });
  
  // 点击其他地方关闭
  document.addEventListener('click', (e) => {
    if (!dropdown.contains(e.target) && e.target !== input) {
      hideMentionDropdown();
    }
  });
}

function updateMentionDropdown() {
  const dropdown = document.getElementById('mention-dropdown');
  const input = document.getElementById('msg-input');
  if (!dropdown || !input) return;
  
  // 获取当前分组成员
  const members = currentGroup && currentGroup.members ? currentGroup.members : [];
  
  // 过滤候选（按 query 匹配）
  mentionState.candidates = members.filter(m => 
    m.display_name.toLowerCase().includes(mentionState.query)
  );
  
  if (mentionState.candidates.length === 0) {
    hideMentionDropdown();
    return;
  }
  
  // 渲染下拉
  dropdown.innerHTML = '';
  mentionState.candidates.forEach((m, idx) => {
    const item = document.createElement('div');
    item.className = 'mention-item' + (idx === mentionState.selectedIndex ? ' selected' : '');
    
    const roleLabel = m.role === 'boss' ? '老板' : m.role === 'lead' ? '组长' : '组员';
    const stateIcon = m.state === 'frozen' ? '🔒' : m.state === 'readonly' ? '🔇' : '🟢';
    
    item.innerHTML = `
      <span class="mention-status">${stateIcon}</span>
      <span class="mention-name">${escapeHtml(m.display_name)}</span>
      <span class="mention-role">${roleLabel}</span>
    `;
    
    item.addEventListener('click', () => selectMention(idx));
    dropdown.appendChild(item);
  });
  
  // 定位下拉（在输入框上方）
  const rect = input.getBoundingClientRect();
  dropdown.style.left = rect.left + 'px';
  dropdown.style.bottom = (window.innerHeight - rect.top + 5) + 'px';
  dropdown.style.display = 'block';
}

function hideMentionDropdown() {
  const dropdown = document.getElementById('mention-dropdown');
  if (dropdown) dropdown.style.display = 'none';
  mentionState.active = false;
  mentionState.query = '';
  mentionState.selectedIndex = 0;
}

function selectMention(idx) {
  const input = document.getElementById('msg-input');
  if (!input || idx < 0 || idx >= mentionState.candidates.length) return;
  
  const member = mentionState.candidates[idx];
  const value = input.value;
  const cursorPos = input.selectionStart;
  
  // 找到 @ 符号位置
  const textBeforeCursor = value.slice(0, cursorPos);
  const atPos = textBeforeCursor.lastIndexOf('@');
  if (atPos === -1) return;
  
  // 替换 @query 为 @名字
  const newValue = value.slice(0, atPos) + '@' + member.display_name + ' ' + value.slice(cursorPos);
  input.value = newValue;
  
  // 设置光标位置
  const newCursorPos = atPos + member.display_name.length + 2;
  input.setSelectionRange(newCursorPos, newCursorPos);
  input.focus();
  
  hideMentionDropdown();
  updateSendButtonState();
}

// ---------- 启动 ----------
checkSetup();