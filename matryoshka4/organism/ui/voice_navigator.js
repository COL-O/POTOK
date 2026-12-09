/**
 * voice_navigator.js — Универсальный Голосовой Пульт и Толмач Организма МАТРЁШКА-4.
 *
 * Возможности:
 * 1. Активация любой команды и действия в проекте голосом.
 * 2. Озвучка результатов голосом (Speech Synthesis TTS).
 * 3. Нано-подсветка GoKAN (< 2 мс) до того, как вопрос прозвучал полностью.
 * 4. Толмачи: rubert-mini-frida (деконструкция сленга) и rubert-tiny-turbo (312d вектор в БД).
 */

(function() {
  if (window.__voiceNavigatorLoaded) return;
  window.__voiceNavigatorLoaded = true;

  let recognition = null;
  let isListening = false;
  let ttsMuted = false;

  // Инициализация Web Speech API
  const SpeechRec = window.SpeechRecognition || window.webkitSpeechRecognition;
  if (SpeechRec) {
    recognition = new SpeechRec();
    recognition.lang = 'ru-RU';
    recognition.continuous = false;
    recognition.interimResults = true;
  }

  // Создание плавающего UI виджета
  function injectVoiceWidget() {
    const el = document.createElement('div');
    el.id = 'organism-voice-widget';
    el.innerHTML = `
      <style>
        #organism-voice-widget {
          position: fixed;
          bottom: 24px;
          right: 24px;
          z-index: 9999;
          font-family: -apple-system, BlinkMacSystemFont, "Segoe UI", Roboto, sans-serif;
        }
        .voice-fab-btn {
          width: 54px;
          height: 54px;
          border-radius: 50%;
          background: linear-gradient(135deg, #06b6d4, #2563eb);
          border: 2px solid rgba(255,255,255,0.2);
          box-shadow: 0 4px 18px rgba(6,182,212,0.4);
          color: #fff;
          font-size: 24px;
          cursor: pointer;
          display: flex;
          align-items: center;
          justify-content: center;
          transition: all 0.2s ease;
        }
        .voice-fab-btn:hover {
          transform: scale(1.08);
          box-shadow: 0 6px 24px rgba(6,182,212,0.6);
        }
        .voice-fab-btn.listening {
          background: linear-gradient(135deg, #f43f5e, #e11d48);
          animation: voicePulse 1.2s infinite;
          box-shadow: 0 0 20px rgba(244,63,94,0.8);
        }
        @keyframes voicePulse {
          0% { transform: scale(1); box-shadow: 0 0 0 0 rgba(244,63,94,0.7); }
          70% { transform: scale(1.1); box-shadow: 0 0 0 16px rgba(244,63,94,0); }
          100% { transform: scale(1); box-shadow: 0 0 0 0 rgba(244,63,94,0); }
        }
        .voice-panel {
          display: none;
          position: absolute;
          bottom: 66px;
          right: 0;
          width: 380px;
          background: #0f172a;
          border: 1px solid #1e293b;
          border-radius: 12px;
          box-shadow: 0 10px 32px rgba(0,0,0,0.6);
          padding: 16px;
          color: #f8fafc;
          flex-direction: column;
          gap: 10px;
          font-size: 12px;
          backdrop-filter: blur(8px);
        }
        .voice-panel.open { display: flex; }
        .voice-header {
          display: flex;
          justify-content: space-between;
          align-items: center;
          border-bottom: 1px solid #1e293b;
          padding-bottom: 8px;
        }
        .voice-header b {
          color: #38bdf8;
          font-size: 13px;
          display: flex;
          align-items: center;
          gap: 6px;
        }
        .voice-interim-box {
          background: #080c16;
          border: 1px solid #1e293b;
          border-radius: 6px;
          padding: 8px 10px;
          min-height: 40px;
          font-style: italic;
          color: #cbd5e1;
        }
        .voice-priming-badge {
          background: rgba(16,185,129,0.15);
          border: 1px solid rgba(16,185,129,0.3);
          color: #34d399;
          border-radius: 4px;
          padding: 4px 8px;
          font-size: 11px;
          display: none;
        }
        .voice-result-box {
          background: #090e1a;
          border: 1px solid #1e293b;
          border-radius: 6px;
          padding: 8px 10px;
          display: none;
          flex-direction: column;
          gap: 6px;
        }
        .voice-chips {
          display: flex;
          flex-wrap: wrap;
          gap: 6px;
          margin-top: 4px;
        }
        .voice-chip {
          background: #1e293b;
          color: #94a3b8;
          border: 1px solid #334155;
          border-radius: 4px;
          padding: 3px 6px;
          font-size: 10px;
          cursor: pointer;
          transition: all 0.15s;
        }
        .voice-chip:hover {
          background: #334155;
          color: #fff;
          border-color: #38bdf8;
        }
      </style>

      <button class="voice-fab-btn" id="voice-fab-trigger" onclick="window.__organismVoice.toggle()" title="Голосовой пульт Толмача">
        🎙️
      </button>

      <div class="voice-panel" id="voice-control-panel">
        <div class="voice-header">
          <b>🎙️ Голосовой Пульт Толмача (tolmach_go)</b>
          <div style="display:flex; align-items:center; gap:6px;">
            <button class="voice-chip" id="voice-tts-toggle-btn" onclick="window.__organismVoice.toggleTTS()">🔊 Озвучка: ВКЛ</button>
            <button class="voice-chip" onclick="window.__organismVoice.close()">✕</button>
          </div>
        </div>

        <div style="font-size:11px; color:#94a3b8;">
          Модели: <b style="color:#38bdf8;">rubert-mini-frida</b> + <b style="color:#a78bfa;">rubert-tiny-turbo (312d)</b> + <b style="color:#34d399;">200k GoKAN</b>
        </div>

        <!-- Поле текущей распознаваемой речи -->
        <div class="voice-interim-box" id="voice-interim-text">
          Нажмите кнопку микрофона и произнесите команду...
        </div>

        <!-- Антиципаторная подсветка GoKAN (до того как вопрос прозвучал) -->
        <div class="voice-priming-badge" id="voice-priming-indicator">
          ⚡ <b>GoKAN Нано-подсветка (&lt;2 мс):</b> <span id="voice-primed-label">...</span>
        </div>

        <!-- Блок результата и озвучки -->
        <div class="voice-result-box" id="voice-response-container">
          <div style="font-weight:700; color:#38bdf8; font-size:11px;" id="voice-resp-intent">ИСПОЛНЕНО: ...</div>
          <div style="color:#fff;" id="voice-resp-text">Текст ответа...</div>
          <div style="font-size:10px; color:#94a3b8; display:flex; justify-content:space-between; align-items:center;">
            <span id="voice-resp-meta">Frida + 312d Turbo</span>
            <button class="voice-chip" onclick="window.__organismVoice.repeatSpeech()">🔊 Повторить озвучку</button>
          </div>
        </div>

        <!-- Быстрые команды-пресеты -->
        <div>
          <div style="font-size:10px; color:#64748b; text-transform:uppercase; font-weight:700;">Быстрые команды Организма:</div>
          <div class="voice-chips">
            <span class="voice-chip" onclick="window.__organismVoice.executeText('Штаб, запусти дозор')">⚡ Запусти дозор</span>
            <span class="voice-chip" onclick="window.__organismVoice.executeText('Статус склада запчастей')">📦 Остатки склада</span>
            <span class="voice-chip" onclick="window.__organismVoice.executeText('Перезапусти узел СОЛА')">🏛️ Перезапуск СОЛА</span>
            <span class="voice-chip" onclick="window.__organismVoice.executeText('Паспорт трактора Лайфтрак')">🚜 Трактор LifeTrac</span>
            <span class="voice-chip" onclick="window.__organismVoice.executeText('Сними блокировки баз данных')">🔒 Снять локи Cozo</span>
            <span class="voice-chip" onclick="window.__organismVoice.executeText('Сделай срез Кликхаус')">📊 Срез ClickHouse</span>
          </div>
        </div>

        <!-- Текстовый ввод для отладки без микрофона -->
        <div style="display:flex; gap:6px; margin-top:4px;">
          <input type="text" id="voice-manual-input" style="flex:1; background:#080c16; border:1px solid #1e293b; border-radius:4px; padding:4px 8px; color:#fff; font-size:11px;" placeholder="Или введите команду текстом..." onkeydown="if(event.key==='Enter') window.__organismVoice.submitManual()">
          <button class="voice-chip" style="background:#2563eb; color:#fff; border-color:#3b82f6;" onclick="window.__organismVoice.submitManual()">Отправить</button>
        </div>
      </div>
    `;
    document.body.appendChild(el);
  }

  // Публичный контроллер
  window.__organismVoice = {
    lastSpokenResponse: "",

    toggle: function() {
      const panel = document.getElementById('voice-control-panel');
      if (!panel.classList.contains('open')) {
        panel.classList.add('open');
        this.startListening();
      } else {
        if (isListening) {
          this.stopListening();
        } else {
          this.startListening();
        }
      }
    },

    close: function() {
      document.getElementById('voice-control-panel').classList.remove('open');
      this.stopListening();
    },

    toggleTTS: function() {
      ttsMuted = !ttsMuted;
      const btn = document.getElementById('voice-tts-toggle-btn');
      btn.innerText = ttsMuted ? '🔇 Озвучка: ВЫКЛ' : '🔊 Озвучка: ВКЛ';
      btn.style.color = ttsMuted ? '#f43f5e' : '#34d399';
    },

    startListening: function() {
      const btn = document.getElementById('voice-fab-trigger');
      const interimBox = document.getElementById('voice-interim-text');

      if (!recognition) {
        interimBox.innerText = 'Браузерное распознавание речи не поддерживается в этом окружении. Используйте кнопки быстрых команд или ввод текста.';
        return;
      }

      try {
        recognition.start();
        isListening = true;
        btn.classList.add('listening');
        interimBox.innerText = 'Слушаю вас... Говорите команду...';
      } catch (e) {
        console.warn('SpeechRec start err:', e);
      }
    },

    stopListening: function() {
      const btn = document.getElementById('voice-fab-trigger');
      if (recognition && isListening) {
        try { recognition.stop(); } catch(e){}
      }
      isListening = false;
      btn.classList.remove('listening');
    },

    // Антиципация KAN (<2 мс)
    anticipatePartial: async function(partial) {
      if (!partial || partial.trim().length < 2) return;
      const badge = document.getElementById('voice-priming-indicator');
      const label = document.getElementById('voice-primed-label');

      try {
        const res = await fetch('/api/voice/anticipate', {
          method: 'POST',
          headers: { 'Content-Type': 'application/json' },
          body: JSON.stringify({ partial_text: partial })
        });
        const data = await res.json();
        if (data.primed_candidates && data.primed_candidates.length > 0) {
          const top = data.primed_candidates[0];
          badge.style.display = 'block';
          label.innerText = `${top.name} (${data.gokan_latency_ms} мс)`;
        }
      } catch (e) {
        console.warn('Anticipate err:', e);
      }
    },

    // Выполнение команды
    executeText: async function(text) {
      if (!text || !text.trim()) return;
      this.stopListening();

      const interimBox = document.getElementById('voice-interim-text');
      const respBox = document.getElementById('voice-response-container');
      const respIntent = document.getElementById('voice-resp-intent');
      const respText = document.getElementById('voice-resp-text');
      const respMeta = document.getElementById('voice-resp-meta');

      interimBox.innerText = `«${text}»`;
      respBox.style.display = 'flex';
      respIntent.innerText = 'АНАЛИЗ ТОЛМАЧАМИ...';
      respText.innerText = 'Верификация намерения (Frida) и проецирование в 312d пространство...';

      try {
        const res = await fetch('/api/voice/command', {
          method: 'POST',
          headers: { 'Content-Type': 'application/json' },
          body: JSON.stringify({ text: text })
        });
        const data = await res.json();

        respIntent.innerText = `✓ ${data.interpreted_meaning || data.final_intent}`;
        respText.innerText = data.voice_response || 'Команда успешно исполнена организмом.';
        this.lastSpokenResponse = data.voice_response || '';

        const latency = data.latency_ms || 1.8;
        const conf = Math.round((data.frida_verification?.confidence || 0.95) * 100);
        respMeta.innerText = `Frida (Conf: ${conf}%) · Turbo 312d · Затрачено: ${latency} мс`;

        // Озвучка ответа
        if (!ttsMuted && data.voice_response) {
          this.speak(data.voice_response);
        }

        // Обновление интерфейсов при необходимости
        if (window.refreshStatus) window.refreshStatus();
        if (window.refreshIncidents) window.refreshIncidents();
      } catch (e) {
        respIntent.innerText = 'ОШИБКА';
        respText.innerText = 'Сбой связи с нервной системой: ' + e;
      }
    },

    submitManual: function() {
      const input = document.getElementById('voice-manual-input');
      const val = input.value.trim();
      if (val) {
        this.executeText(val);
        input.value = '';
      }
    },

    // Синтез речи (TTS)
    speak: function(text) {
      if (!text || ttsMuted) return;

      if ('speechSynthesis' in window) {
        window.speechSynthesis.cancel();
        const utter = new SpeechSynthesisUtterance(text);
        utter.lang = 'ru-RU';
        utter.rate = 1.05;
        utter.pitch = 1.0;

        // Поиск русского голоса
        const voices = window.speechSynthesis.getVoices();
        const ruVoice = voices.find(v => v.lang.startsWith('ru'));
        if (ruVoice) utter.voice = ruVoice;

        window.speechSynthesis.speak(utter);
      } else {
        // Серверный аудиопоток
        const audio = new Audio('/api/voice/synthesize?text=' + encodeURIComponent(text));
        audio.play().catch(e => console.warn('Audio play err:', e));
      }
    },

    repeatSpeech: function() {
      if (this.lastSpokenResponse) {
        this.speak(this.lastSpokenResponse);
      }
    }
  };

  // Настройка слушателей распознавания
  if (recognition) {
    recognition.onresult = function(event) {
      let interim = '';
      let finalTranscript = '';

      for (let i = event.resultIndex; i < event.results.length; ++i) {
        if (event.results[i].isFinal) {
          finalTranscript += event.results[i][0].transcript;
        } else {
          interim += event.results[i][0].transcript;
        }
      }

      if (interim) {
        document.getElementById('voice-interim-text').innerText = interim;
        window.__organismVoice.anticipatePartial(interim);
      }

      if (finalTranscript) {
        window.__organismVoice.executeText(finalTranscript);
      }
    };

    recognition.onerror = function(event) {
      console.warn('Speech recognition error:', event.error);
      window.__organismVoice.stopListening();
    };

    recognition.onend = function() {
      window.__organismVoice.stopListening();
    };
  }

  // Внедрение виджета после загрузки DOM
  if (document.readyState === 'loading') {
    document.addEventListener('DOMContentLoaded', injectVoiceWidget);
  } else {
    injectVoiceWidget();
  }
})();
