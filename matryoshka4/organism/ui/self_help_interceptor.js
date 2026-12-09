/**
 * self_help_interceptor.js — Глобальный перехватчик сбоев и интеграция с Отделом Самопомощи (:8003).
 * Вживляется во все веб-интерфейсы комплекса (4D ДРАКОН, COL-A, IOTA-SDK, Хаб, tb-core).
 * При возникновении ошибки регистрирует инцидент и предлагает прямую ссылку на исцеление.
 */

(function () {
  const SELF_HELP_URL = 'http://127.0.0.1:8003/self-help/';

  function showSelfHelpToast(moduleName, errorText, incUrl, autoHealed, durationSec) {
    let container = document.getElementById('self-help-toast-container');
    if (!container) {
      container = document.createElement('div');
      container.id = 'self-help-toast-container';
      container.style.cssText = 'position:fixed; bottom:20px; right:20px; z-index:999999; display:flex; flex-direction:column; gap:8px; font-family:-apple-system,BlinkMacSystemFont,Segoe UI,Roboto,sans-serif;';
      document.body.appendChild(container);
    }

    const toast = document.createElement('div');
    const borderColor = autoHealed ? '#10b981' : '#f43f5e';
    const tagBg = autoHealed ? '#059669' : '#f43f5e';
    const titleText = autoHealed ? `⚡ [${moduleName.toUpperCase()}] АВТОНОМНО ИСЦЕЛЁН (${durationSec}с)` : `🚨 Сбой в [${moduleName.toUpperCase()}]`;
    const subText = autoHealed 
      ? `Организм не ожидал пользователя и выполнил иммунное самовосстановление! Ошибка: ${errorText}`
      : (errorText || 'Сбой выполнения операции');

    toast.style.cssText = `background:#131d35; border:1px solid ${borderColor}; color:#fff; border-radius:8px; padding:12px 16px; box-shadow:0 10px 25px rgba(0,0,0,0.5); font-size:12px; max-width:400px; animation:slideIn 0.3s ease; display:flex; flex-direction:column; gap:8px;`;

    toast.innerHTML = `
      <div style="display:flex; justify-content:space-between; align-items:center;">
        <span style="font-weight:700; color:${autoHealed ? '#34d399' : '#f43f5e'}; display:flex; align-items:center; gap:6px;">
          <span>${titleText}</span>
        </span>
        <button style="background:transparent; border:none; color:#94a3b8; cursor:pointer; font-size:14px;" onclick="this.parentElement.parentElement.remove()">✕</button>
      </div>
      <div style="color:#cbd5e1; font-size:11px;">${subText}</div>
      <div style="display:flex; gap:6px; justify-content:flex-end;">
        <a href="${incUrl}" target="_blank" style="background:${tagBg}; color:#fff; padding:4px 10px; border-radius:4px; text-decoration:none; font-weight:700; font-size:11px; display:inline-flex; align-items:center; gap:4px;">
          ${autoHealed ? '📜 Детали исцеления в Отделе →' : '🚑 Помощь в Отделе Самоисцеления →'}
        </a>
      </div>
    `;

    container.appendChild(toast);
    setTimeout(() => {
      if (toast && toast.parentElement) toast.remove();
    }, 15000);
  }

  window.reportOrganismError = function (moduleName, errorText, details) {
    const payload = {
      module: moduleName || 'general',
      error_message: String(errorText || 'Неизвестный сбой'),
      url: window.location.href,
      stack_trace: details ? String(details) : '',
      user_action: document.title,
      immediate_heal: true
    };

    const targetUrl = `${SELF_HELP_URL}?module=${encodeURIComponent(payload.module)}&error=${encodeURIComponent(payload.error_message)}`;

    // Немедленная передача на бэкенд самоисцеления
    fetch('http://127.0.0.1:8003/api/self-help/report-error', {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify(payload)
    })
    .then(r => r.json())
    .then(data => {
      const url = data.self_help_url ? `http://127.0.0.1:8003${data.self_help_url}` : targetUrl;
      const autoHealed = data.autonomous_healed || false;
      const dur = data.incident ? data.incident.autonomous_heal_duration_sec : 1.0;
      showSelfHelpToast(moduleName, errorText, url, autoHealed, dur);
    })
    .catch(() => {
      showSelfHelpToast(moduleName, errorText, targetUrl, false, 0);
    });
  };

  // Перехват unhandled errors
  window.addEventListener('error', function (evt) {
    if (evt.message && !evt.message.includes('ResizeObserver')) {
      window.reportOrganismError('browser_ui', evt.message, `${evt.filename}:${evt.lineno}`);
    }
  });

  window.addEventListener('unhandledrejection', function (evt) {
    const reason = evt.reason ? (evt.reason.message || String(evt.reason)) : 'Promise rejected';
    window.reportOrganismError('async_task', reason, '');
  });
})();
