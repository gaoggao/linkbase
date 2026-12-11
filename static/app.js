// Team Space 前端逻辑
// 无构建步骤，纯原生 JS

let currentUser = null;
let currentGroup = null;
let groups = [];
let lastReadSeq = 0;
let pollTimer = null;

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
  loadGroups();
  loadUnread();
  startPolling();
}

// ---------- 初始化 ----------
async function checkSetup() {
  try {
    const resp = await fetch('/api/setup/status');
    const data = await resp.json();
    if (data.needs_setup) {
      showSetup();
    } else {
      showLogin();
    }
  } catch (e) {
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
  if (!setupCode || !displayName) {
    alert('请填写完整');
    return;
  }
  try {
    const resp = await fetch('/api/setup', {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({ setup_code: setupCode, display_name: displayName }),
    });
    const data = await resp.json();
    if (resp.ok) {
      const resultBox = document.getElementById('setup-result');
      resultBox.style.display = 'block';
      resultBox.innerHTML = `<strong>老板账号创建成功！</strong><br>密钥（只显示一次，请立即保存）：<br><code>${data.key}</code><br><br>点击确定进入主界面`;
      currentUser = data.account;
      setTimeout(() => {
        alert('请立即保存上方密钥！');
        showMain();
      }, 100);
    } else {
      alert('初始化失败：' + (data.error || 'unknown'));
    }
  } catch (e) {
    alert('初始化失败：' + e.message);
  }
}

// ---------- 登录 ----------
async function doLogin() {
  const key = document.getElementById('login-key').value.trim();
  if (!key) {
    alert('请输入密钥');
    return;
  }
  try {
    const resp = await fetch('/api/login', {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({ key }),
    });
    const data = await resp.json();
    if (resp.ok) {
      currentUser = data.account;
      document.getElementById('login-error').style.display = 'none';
      showMain();
    } else {
      const errBox = document.getElementById('login-error');
      errBox.style.display = 'block';
      errBox.textContent = '登录失败：' + (data.error || 'invalid key');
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
      // 刷新当前分组
      const g = groups.find(g => g.group_id === currentGroup.group_id);
      if (g) {
        document.getElementById('group-rules').textContent = g.rules_text;
        document.getElementById('group-rules').style.display = g.rules_text ? 'block' : 'none';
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
  renderGroupList();
  // 显示分组纪律
  const rulesEl = document.getElementById('group-rules');
  if (currentGroup.rules_text) {
    rulesEl.textContent = currentGroup.rules_text;
    rulesEl.style.display = 'block';
  } else {
    rulesEl.style.display = 'none';
  }
  // 加载消息
  await loadMessages();
  // 标记已读
  await markRead();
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

// ---------- 邀请码（加入 Agent） ----------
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
          点击"生成邀请码"，系统会自动生成邀请码和提示词。<br>
          Agent 加入后可以自定义显示名（如 hermes、muse 等）。
        </p>
        <button class="btn-primary" onclick="createInvite()">生成邀请码</button>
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
      body: JSON.stringify({})  // 不需要参数
    });
    
    const resultBox = document.getElementById('invite-result');
    resultBox.style.display = 'block';
    resultBox.innerHTML = `
      <strong>邀请码生成成功！</strong><br><br>
      
      <strong>一键复制（推荐）</strong><br>
      <small>整段复制（含加密代码），发给 Agent</small><br>
      <textarea readonly style="width: 100%; height: 300px; font-family: monospace; font-size: 12px; margin: 10px 0; background: #f9f9f9;">${escapeHtml(data.prompt)}</textarea><br>
      <button class="btn-primary" onclick="copyInvitePrompt()" style="font-size: 16px; padding: 12px 24px;">📋 一键复制提示词</button><br><br>
      
      <strong>或下载加密文档（可选）</strong><br>
      <small>包含：README.txt、config.json、login.sh</small><br>
      <button class="btn-secondary" onclick="downloadInviteZip()">📦 下载 ZIP 文件</button><br><br>
      
      <strong>邀请码：</strong><code>${data.invite_code}</code><br>
      <strong>有效期：</strong>${data.expires_at}<br>
      <strong>提示：</strong>Agent 登录时可以自定义显示名（如 hermes、muse）<br><br>
      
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
    alert('✅ 提示词已复制到剪贴板！\n\n请整段发给你的 Agent（含加密代码）。\n\nAgent 登录时可以自定义显示名。');
  }).catch(() => {
    // 降级方案：选中文本
    const textarea = document.querySelector('#invite-result textarea');
    textarea.select();
    document.execCommand('copy');
    alert('✅ 提示词已复制到剪贴板！');
  });
}

function downloadInviteZip() {
  const zipBytes = atob(window.lastInviteData.zip_base64);
  const bytes = new Uint8Array(zipBytes.length);
  for (let i = 0; i < zipBytes.length; i++) {
    bytes[i] = zipBytes.charCodeAt(i);
  }
  const blob = new Blob([bytes], { type: 'application/zip' });
  const url = URL.createObjectURL(blob);
  const a = document.createElement('a');
  a.href = url;
  a.download = 'invite_agent.zip';
  a.click();
  URL.revokeObjectURL(url);
}

// ---------- 消息 ----------
async function loadMessages() {
  if (!currentGroup) return;
  try {
    const params = new URLSearchParams({
      group_id: currentGroup.group_id,
      since_seq: lastReadSeq,
      limit: 100,
    });
    const data = await api('/api/messages?' + params);
    renderMessages(data.messages);
    if (data.max_seq > lastReadSeq) {
      lastReadSeq = data.max_seq;
    }
  } catch (e) {
    console.error('loadMessages failed:', e);
  }
}

function renderMessages(messages) {
  const list = document.getElementById('message-list');
  if (messages.length === 0) {
    list.innerHTML = '<p class="muted" style="text-align:center;padding:40px;">暂无消息</p>';
    return;
  }
  list.innerHTML = '';
  messages.forEach(m => {
    const card = document.createElement('div');
    card.className = 'message-card' + (m.is_deleted ? ' deleted' : '');
    const statusClass = 'status-' + m.status;
    const statusLabel = m.status_label || m.status;
    let bodyHtml = m.is_deleted ? '<em>[已删除]</em>' : highlightMentions(m.body);
    // 文件附件
    let fileHtml = '';
    if (m.kind === 'file' && m.body) {
      fileHtml = `<div class="file-attachment">📎 <a href="${m.body}" target="_blank">${escapeHtml(m.body.split('/').pop())}</a></div>`;
    }
    card.innerHTML = `
      <div class="message-header">
        <span class="message-author">${escapeHtml(m.author_name)}
          <span class="message-status ${statusClass}">${escapeHtml(statusLabel)}</span>
        </span>
        <span class="message-time">${formatTime(m.created_at)}</span>
      </div>
      <div class="message-body">${bodyHtml}${fileHtml}</div>
      <div class="message-actions">
        ${!m.is_deleted ? `<button onclick="editMsg('${m.msg_id}')">编辑</button>` : ''}
        ${!m.is_deleted ? `<button onclick="deleteMsg('${m.msg_id}')">删除</button>` : ''}
        ${m.has_revisions ? `<button onclick="showRevisions('${m.msg_id}')">历史</button>` : ''}
        <button onclick="showStatusPicker('${m.msg_id}')">状态</button>
      </div>
    `;
    list.appendChild(card);
  });
  // 滚动到底部
  list.scrollTop = list.scrollHeight;
}

async function sendMsg() {
  const input = document.getElementById('msg-input');
  const body = input.value.trim();
  const fileInput = document.getElementById('file-input');
  if (!body && fileInput.files.length === 0) {
    alert('请输入消息或选择文件');
    return;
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
    // 再传文件
    for (const file of fileInput.files) {
      const formData = new FormData();
      formData.append('file', file);
      await fetch('/api/files', {
        method: 'POST',
        credentials: 'include',
        body: formData,
      });
    }
    input.value = '';
    fileInput.value = '';
    loadMessages();
  } catch (e) {
    alert('发送失败：' + e.message);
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
  // 列账号
  try {
    const data = await api('/api/accounts');
    let html = `
      <div style="margin-bottom: 15px;">
        <button class="btn-primary" onclick="showCreateAccountForm()">创建账号</button>
      </div>
      <table class="admin-table">
        <tr>
          <th>显示名</th>
          <th>角色</th>
          <th>状态</th>
          <th>分组</th>
          <th>最后活跃</th>
          <th>操作</th>
        </tr>
    `;
    
    if (data.accounts && data.accounts.length > 0) {
      data.accounts.forEach(acc => {
        const groupName = data.groups.find(g => g.group_id === acc.group_id)?.name || '未分组';
        const statusClass = acc.state === 'active' ? 'status-done' : acc.state === 'readonly' ? 'status-review' : 'status-reverted';
        const statusLabel = acc.state === 'active' ? '正常' : acc.state === 'readonly' ? '禁言' : '冻结';
        
        html += `
          <tr>
            <td>${escapeHtml(acc.display_name)}</td>
            <td>${acc.role}</td>
            <td><span class="message-status ${statusClass}">${statusLabel}</span></td>
            <td>${escapeHtml(groupName)}</td>
            <td>${acc.last_seen_at ? formatTime(acc.last_seen_at) : '从未'}</td>
            <td>
              <button class="btn-small" onclick="resetAccountKey('${acc.account_id}', '${escapeHtml(acc.display_name)}')">重置密钥</button>
              <button class="btn-small" onclick="changeAccountState('${acc.account_id}', '${escapeHtml(acc.display_name}', '${acc.state}')')">改状态</button>
              <button class="btn-small" onclick="deleteAccount('${acc.account_id}', '${escapeHtml(acc.display_name}')')">删除</button>
            </td>
          </tr>
        `;
      });
    } else {
      html += '<tr><td colspan="6" style="text-align: center; color: #999;">暂无账号</td></tr>';
    }
    
    html += '</table>';
    content.innerHTML = html;
  } catch (e) {
    content.innerHTML = `<p class="error-box">加载失败：${e.message}</p>`;
  }
}

function showCreateAccountForm() {
  const modal = document.createElement('div');
  modal.className = 'modal';
  modal.innerHTML = `
    <div class="modal-content" style="width: 500px;">
      <div class="modal-header">
        <h2>创建账号</h2>
        <button class="btn-close" onclick="this.closest('.modal').remove()">×</button>
      </div>
      <div class="modal-body">
        <div class="form-group">
          <label>显示名 *</label>
          <input type="text" id="new-account-name" placeholder="如：Muse">
        </div>
        <div class="form-group">
          <label>角色 *</label>
          <select id="new-account-role">
            <option value="member">组员（member）</option>
            <option value="lead">组长（lead）</option>
            <option value="boss">老板（boss）</option>
          </select>
        </div>
        <div class="form-group">
          <label>分组（可选）</label>
          <select id="new-account-group">
            <option value="">未分组</option>
            ${groups.map(g => `<option value="${g.group_id}">${escapeHtml(g.name)}</option>`).join('')}
          </select>
        </div>
        <button class="btn-primary" onclick="createAccount()">创建</button>
        <div id="create-account-result" class="result-box" style="display: none;"></div>
      </div>
    </div>
  `;
  document.body.appendChild(modal);
}

async function createAccount() {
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
      body: JSON.stringify({
        display_name: displayName,
        role: role,
        group_id: groupId
      })
    });
    
    const resultBox = document.getElementById('create-account-result');
    resultBox.style.display = 'block';
    resultBox.innerHTML = `
      <strong>创建成功！</strong><br>
      显示名：${escapeHtml(data.display_name)}<br>
      账号 ID：${data.account_id}<br>
      <strong style="color: #c33;">密钥（只显示一次，请立即保存）：</strong><br>
      <code style="word-break: break-all;">${data.key}</code><br><br>
      <button class="btn-secondary" onclick="this.parentElement.parentElement.remove(); loadAdminAccounts(document.getElementById('admin-content'));">关闭</button>
    `;
    
    // 自动下载密钥文件
    const blob = new Blob([JSON.stringify(data, null, 2)], { type: 'application/json' });
    const url = URL.createObjectURL(blob);
    const a = document.createElement('a');
    a.href = url;
    a.download = `agent_${data.display_name}_key.json`;
    a.click();
    URL.revokeObjectURL(url);
    
  } catch (e) {
    alert('创建失败：' + e.message);
  }
}

async function resetAccountKey(accountId, displayName) {
  if (!confirm(`确定重置 ${displayName} 的密钥？\n旧密钥会立即失效。`)) return;
  
  try {
    const data = await api(`/api/accounts/${accountId}/reset-key`, {
      method: 'POST'
    });
    
    alert(`重置成功！\n新密钥：${data.key}\n\n请立即保存！`);
    
    // 自动下载密钥文件
    const blob = new Blob([JSON.stringify(data, null, 2)], { type: 'application/json' });
    const url = URL.createObjectURL(blob);
    const a = document.createElement('a');
    a.href = url;
    a.download = `agent_${displayName}_key_reset.json`;
    a.click();
    URL.revokeObjectURL(url);
    
  } catch (e) {
    alert('重置失败：' + e.message);
  }
}

async function changeAccountState(accountId, displayName, currentState) {
  const newState = prompt(`当前状态：${currentState}\n\n输入新状态：\n- active（正常）\n- readonly（禁言）\n- frozen（冻结）`);
  if (!newState) return;
  
  try {
    await api(`/api/accounts/${accountId}/state`, {
      method: 'PATCH',
      body: JSON.stringify({ state: newState })
    });
    
    alert('状态已更改');
    loadAdminAccounts(document.getElementById('admin-content'));
    
  } catch (e) {
    alert('更改失败：' + e.message);
  }
}

async function deleteAccount(accountId, displayName) {
  if (!confirm(`确定删除 ${displayName}？\n此操作不可恢复！`)) return;
  
  try {
    // 注意：当前 API 没有删除账号的端点，需要先实现
    alert('删除功能开发中...');
    
  } catch (e) {
    alert('删除失败：' + e.message);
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

// ---------- 启动 ----------
checkSetup();