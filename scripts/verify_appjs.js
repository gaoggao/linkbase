// 浏览器级校验：加载 app.js 到模拟环境，确认无语法错误且关键函数齐全
const fs = require('fs');
const vm = require('vm');

const code = fs.readFileSync('static/app.js', 'utf8');

// 模拟浏览器全局对象
const sandbox = {
  console,
  document: {
    getElementById: () => null,
    querySelectorAll: () => [],
    querySelector: () => null,
    createElement: () => ({
      style: {}, classList: { add(){}, remove(){} },
      appendChild(){}, addEventListener(){}, setAttribute(){},
      focus(){}, click(){}, remove(){}
    }),
    body: { appendChild(){} },
    execCommand: () => true,
  },
  window: {},
  navigator: { clipboard: { writeText: () => Promise.resolve() } },
  fetch: () => Promise.resolve({ json: () => Promise.resolve({}), ok: true }),
  alert: () => {},
  confirm: () => true,
  prompt: () => null,
  setInterval: () => 0,
  clearInterval: () => {},
  setTimeout: () => 0,
  URL: { createObjectURL: () => '', revokeObjectURL: () => {} },
  Blob: function(){},
  FormData: function(){},
  location: { reload(){} },
};
sandbox.globalThis = sandbox;
sandbox.self = sandbox;

try {
  vm.createContext(sandbox);
  vm.runInContext(code, sandbox, { filename: 'app.js' });
  console.log('SYNTAX + EXECUTION: OK');

  // 确认关键函数都定义了
  const required = [
    'checkSetup', 'showSetup', 'showLogin', 'doLogin', 'doLogout',
    'loadGroups', 'selectGroup', 'loadMessages', 'sendMsg',
    'showCreateInvite', 'createInvite', 'copyInvitePrompt', 'downloadInviteZip',
    'loadAdminAccounts', 'showCreateAccountForm', 'createAccount',
    'resetAccountKey', 'changeAccountState', 'downloadJson', 'showKeyResult',
    'loadAdminAudit', 'loadAdminStats', 'loadAdminExport', 'doExport',
    'editMsg', 'deleteMsg', 'showRevisions', 'showStatusPicker',
    'showUsage', 'closeUsage', 'showAdmin', 'closeAdmin', 'showAdminTab',
  ];
  const missing = required.filter(fn => typeof sandbox[fn] !== 'function');
  if (missing.length === 0) {
    console.log('ALL REQUIRED FUNCTIONS: PRESENT (' + required.length + ')');
  } else {
    console.log('MISSING FUNCTIONS: ' + missing.join(', '));
    process.exit(1);
  }
} catch (e) {
  console.log('ERROR: ' + e.message);
  process.exit(1);
}