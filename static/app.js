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
  // 把 @名字 高亮
  return escapeHtml(body).replace(/@([A-Za-z0-9_\u4e00-\u9fa5\-]+)/g, '<span class="message-mentions">@$1</span>');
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

function showMain() {
  document.querySelectorAll('.view').forEach(v => v.style.display = 'none');
  document.getElementById('main-view').style.display = 'block';
  document.getElementById('user-name').textContent = currentUser.display_name;
  // 按角色显示按钮
  document.getElementById('btn-create-group').style.display = currentUser.role === 'boss' ? 'inline-block' : 'none';
  document.getElementById('btn-add-agent').style.display = currentUser.role === 'boss' ? 'inline-block' : 'none';
  document.getElementById('btn-admin').style.display = currentUser.role === 'boss' ? 'inline-block' : 'none';
  
  // 初始化 @ 自动完成 + Enter 发送（只初始化一次，防止重复绑定导致重复发送）
  if (!listenersInitialized) {
    initMentionAutocomplete();
    initEnterToSend();
    listenersInitialized = true;
  }
  
  // 显示对话流程引导（首次登录显示）
  if (!localStorage.getItem('linkbase-hint-shown')) {
    document.getElementById('agent-hint').style.display = 'flex';
    localStorage.setItem('linkbase-hint-shown', '1');
  }
  
  loadGroups();
  loadUnread();
  startPolling();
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
      // 刷新当前分组（含成员列表，改名/禁言后立即更新，不用手动刷新）
      const g = groups.find(g => g.group_id === currentGroup.group_id);
      if (g) {
        currentGroup = g;
        renderGroupRules();
        renderMembers();
      }
    }
  } catch (e) {
    console.error('loadGroups failed:', e);
  }
}

function renderGroupList() {
  const list = document.getElementById('group-list');
  list.innerHTML = '';
  groups.forEach(g => {
    const item = document.createElement('div');
    item.className = 'group-item' + (currentGroup && currentGroup.group_id === g.group_id ? ' active' : '');
    const unread = g.unread || 0;
    item.innerHTML = `
      <div class="group-name">${escapeHtml(g.name)} ${unread > 0 ? '<span class="unread-dot"></span>' : ''}</div>
      <div class="group-meta">${g.member_count} 人</div>
    `;
    item.onclick = () => selectGroup(g.group_id);
    list.appendChild(item);
  });
}

async function selectGroup(groupId) {
  currentGroup = groups.find(g => g.group_id === groupId);
  // 切组：清空消息缓存，重置序号
  messageCache = [];
  lastReadSeq = 0;
  renderGroupList();
  // 显示群公告
  renderGroupRules();
  // 显示分组成员
  renderMembers();
  // 加载消息
  await loadMessages();
  // 标记已读
  await markRead();
}

function renderGroupRules() {
  const wrap = document.getElementById('group-rules-wrap');
  const rulesEl = document.getElementById('group-rules');
  const editBtn = document.getElementById('btn-edit-rules');
  if (!wrap || !rulesEl) return;
  if (currentGroup && currentGroup.rules_text) {
    rulesEl.textContent = currentGroup.rules_text;
    wrap.style.display = 'block';
    // 老板可编辑群公告
    if (editBtn) editBtn.style.display = (currentUser && currentUser.role === 'boss') ? 'inline-block' : 'none';
  } else {
    wrap.style.display = 'none';
  }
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
    // 不@自己
    const isMe = currentUser && m.account_id === currentUser.account_id;
    
    const item = document.createElement('div');
    item.className = 'member-item' + (isMe ? ' me' : '');
    item.dataset.accountId = m.account_id;
    item.dataset.displayName = m.display_name;
    if (m.state === 'frozen') item.classList.add('frozen');
    if (m.state === 'readonly') item.classList.add('readonly');
    
    const stateIcon = m.state === 'frozen' ? '🔒' : m.state === 'readonly' ? '🔇' : '🟢';
    const roleLabel = m.role === 'boss' ? '老板' : m.role === 'lead' ? '组长' : '组员';
    
    // 计算最后活跃时间
    let lastActiveHtml = '';
    if (m.last_seen_at) {
      const isActive = Date.now() - new Date(m.last_seen_at).getTime() < 300000;
      lastActiveHtml = `<span class="member-last-active ${isActive ? 'online' : ''}">${isActive ? '在线' : formatTime(m.last_seen_at)}</span>`;
    }
    
    item.innerHTML = `
      <span class="member-state">${stateIcon}</span>
      <span class="member-name">${escapeHtml(m.display_name)}${isMe ? ' (我)' : ''}</span>
      <span class="member-role">${roleLabel}</span>
      ${lastActiveHtml}
    `;
    
    // 左键点成员 = @TA 发消息（基本功能，永远保留，照 QQ 群）
    if (!isMe && m.state !== 'frozen') {
      item.style.cursor = 'pointer';
      item.title = '点击 @' + m.display_name;
      item.addEventListener('click', () => clickMember(m.display_name));
    } else if (isMe) {
      item.style.cursor = 'default';
      item.title = '这是你自己';
    }

    // 右侧"⋯"按钮 = 成员属性菜单（改名/禁言/设管理员/移出群聊，仅老板可见）
    if (isBoss && !isMe) {
      const btnMore = document.createElement('button');
      btnMore.className = 'member-more';
      btnMore.textContent = '⋯';
      btnMore.title = '成员管理';
      btnMore.addEventListener('click', (e) => {
        e.stopPropagation();
        showMemberActions(m);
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
        <button class="btn-primary" onclick="createInvite()">生成访问代码</button>
        <div id="invite-result" class="result-box" style="display: none;"></div>
      </div>
    </div>
  `;
  document.body.appendChild(modal);
}

async function createInvite() {
  try {
    const data = await api('/api/invites', {
      method: 'POST',
      body: JSON.stringify({})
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
async function loadMessages(forceScroll = false) {
  if (!currentGroup) return;
  try {
    const wasEmpty = messageCache.length === 0;
    const params = new URLSearchParams({
      group_id: currentGroup.group_id,
      since_seq: lastReadSeq,
      limit: 200,
    });
    const data = await api('/api/messages?' + params);
    
    // 增量追加到缓存（不替换），按 seq 去重
    const newMsgs = data.messages || [];
    const existingSeq = new Set(messageCache.map(m => m.seq));
    for (const m of newMsgs) {
      if (!existingSeq.has(m.seq)) {
        messageCache.push(m);
        existingSeq.add(m.seq);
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
    
    card.innerHTML = `
      ${showTime ? `<div class="time-divider"><span class="time-text">${formatTime(m.created_at)}</span></div>` : ''}
      <div class="message-content">
        <div class="message-avatar">${getAvatar(m.author_name)}</div>
        <div class="message-main">
          <div class="message-header">
            <span class="message-author">${escapeHtml(m.author_name)}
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

async function sendMsg() {
  const input = document.getElementById('msg-input');
  let body = input.value.trim();
  const fileInput = document.getElementById('file-input');
  if (!body && fileInput.files.length === 0) {
    alert('请输入消息或选择文件');
    return;
  }

  // 清理失效的 @：成员改名/移出后，stickyMentions 里的旧名要删掉，正文里的 @旧名也去掉
  const members = currentGroup && currentGroup.members ? currentGroup.members : [];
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
    if (!body && fileInput.files.length === 0) return;
  }

  try {
    // 先发消息（如果有文件，分开传）
    if (body) {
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
    loadMessages(true);
  } catch (e) {
    // @不存在的成员等：直接显示后端原因，不吞掉
    alert(e.message);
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
function startPolling() {
  if (pollTimer) clearInterval(pollTimer);
  pollTimer = setInterval(() => {
    if (currentGroup) {
      loadMessages();
      loadUnread();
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
async function showAdmin() {
  document.getElementById('admin-modal').style.display = 'flex';
  showAdminTab('accounts');
}

function closeAdmin() {
  document.getElementById('admin-modal').style.display = 'none';
}

async function showAdminTab(tab) {
  document.querySelectorAll('.tab').forEach(t => t.classList.remove('active'));
  event.target.classList.add('active');
  const content = document.getElementById('admin-content');
  content.innerHTML = '<p>加载中...</p>';
  try {
    if (tab === 'accounts') {
      await loadAdminAccounts(content);
    } else if (tab === 'audit') {
      await loadAdminAudit(content);
    } else if (tab === 'stats') {
      await loadAdminStats(content);
    } else if (tab === 'export') {
      loadAdminExport(content);
    }
  } catch (e) {
    content.innerHTML = `<p class="error-box">加载失败：${e.message}</p>`;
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

    // 顶部：创建账号按钮
    const toolbar = document.createElement('div');
    toolbar.style.marginBottom = '15px';
    const btnCreate = document.createElement('button');
    btnCreate.className = 'btn-primary';
    btnCreate.textContent = '创建账号';
    btnCreate.addEventListener('click', showCreateAccountForm);
    toolbar.appendChild(btnCreate);
    content.appendChild(toolbar);

    // 表格
    const table = document.createElement('table');
    table.className = 'admin-table';

    const thead = document.createElement('tr');
    ['显示名', '账号ID', '角色', '状态', '分组', '最后活跃', '操作'].forEach(title => {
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
        const groupName = (groupList.find(g => g.group_id === acc.group_id) || {}).name || '未分组';
        const statusClass = acc.state === 'active' ? 'status-done'
          : acc.state === 'readonly' ? 'status-review' : 'status-reverted';
        const statusLabel = acc.state === 'active' ? '正常'
          : acc.state === 'readonly' ? '禁言' : '冻结';

        const tr = document.createElement('tr');

        const tdName = document.createElement('td');
        tdName.textContent = acc.display_name;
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
        tdGroup.textContent = groupName;
        tr.appendChild(tdGroup);

        const tdLast = document.createElement('td');
        tdLast.textContent = acc.last_seen_at ? formatTime(acc.last_seen_at) : '从未';
        tr.appendChild(tdLast);

        // 操作列：三个按钮，用 data-* 传参，事件在这里绑定
        const tdOps = document.createElement('td');

        const btnReset = document.createElement('button');
        btnReset.className = 'btn-small';
        btnReset.textContent = '重置密钥';
        btnReset.addEventListener('click', () => resetAccountKey(acc.account_id, acc.display_name));
        tdOps.appendChild(btnReset);

        // 改名：非 boss 账号可改
        if (acc.role !== 'boss') {
          const btnRename = document.createElement('button');
          btnRename.className = 'btn-small';
          btnRename.style.marginLeft = '6px';
          btnRename.textContent = '改名';
          btnRename.addEventListener('click', () => renameAccount(acc.account_id, acc.display_name));
          tdOps.appendChild(btnRename);
        }

        const btnState = document.createElement('button');
        btnState.className = 'btn-small';
        btnState.style.marginLeft = '6px';
        btnState.textContent = '改状态';
        btnState.addEventListener('click', () => changeAccountState(acc.account_id, acc.display_name, acc.state));
        tdOps.appendChild(btnState);

        // 踢下线：非 boss 账号才有
        if (acc.role !== 'boss') {
          const btnKick = document.createElement('button');
          btnKick.className = 'btn-small';
          btnKick.style.marginLeft = '6px';
          btnKick.style.background = '#e74c3c';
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
    alert('状态已更改');
    loadAdminAccounts(document.getElementById('admin-content'));

  } catch (e) {
    alert('更改失败：' + e.message);
  }
}

async function renameAccount(accountId, oldName) {
  const newName = prompt('改名为（只改显示名，@ 它时用新名字）', oldName);
  if (!newName || newName.trim() === oldName) return;
  try {
    await api('/api/accounts/' + accountId + '/rename', {
      method: 'PATCH',
      body: JSON.stringify({ display_name: newName.trim() }),
    });
    // 直接刷新，不弹提示
    await loadGroups();
  } catch (e) {
    alert('改名失败：' + e.message);
  }
}

async function kickAccount(accountId, displayName) {
  if (!confirm('确定把 ' + displayName + ' 移出群聊？')) return;
  try {
    await api('/api/accounts/' + accountId + '/kick', { method: 'POST' });
    await loadGroups();
    const ac = document.getElementById('admin-content');
    if (ac && document.getElementById('admin-modal').style.display === 'flex') loadAdminAccounts(ac);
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
      sendMsg();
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
}

// ---------- 启动 ----------
checkSetup();