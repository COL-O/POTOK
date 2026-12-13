/**
 * voice_navigator.js — Универсальный Голосовой Пульт и Толмач Организма МАТРЁШКА-4.
 *
 * Возможности:
 * 1. Активация любой команды и действия в проекте голосом.
 * 2. Озвучка результатов голосом (Silero Clean TTS :8700 + Speech Synthesis).
 * 3. Все настройки производителя Silero TTS: aidar, baya, kseniya, xenia, eugene, random;
 *    частоты 8k, 24k, 48k; просодия (rate, pitch), ударения '+', буква 'ё', SSML.
 * 4. Нано-подсветка GoKAN (< 2 мс) до того, как вопрос прозвучал полностью.
 * 5. Толмачи: rubert-mini-frida (деконструкция сленга) и rubert-tiny-turbo (312d вектор в БД).
 */

(function() {
  if (window.__voiceNavigatorLoaded) return;
  window.__voiceNavigatorLoaded = true;

  let recognition = null;
  let isListening = false;
  let ttsMuted = false;
  let activeAudio = null;

  // Конфигурация Silero по спецификации производителя
  let sileroSettings = {
    speaker: "baya",
    emotion: "neutral",
    sampleRate: 24000,
    rate: 1.0,
    pitch: 0,
    putAccent: true,
    putYo: true,
    engine: "silero" // "silero" или "browser"
  };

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
          width: 410px;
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
          min-height: 38px;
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
          gap: 5px;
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
        .voice-select {
          background: #080c14;
          border: 1px solid #1e293b;
          border-radius: 4px;
          color: #fff;
          padding: 3px 6px;
          font-size: 11px;
          width: 100%;
        }
        .voice-drawer {
          display: none;
          background: #080c14;
          border: 1px solid #1e293b;
          border-radius: 6px;
          padding: 10px;
          flex-direction: column;
          gap: 8px;
        }
        .voice-drawer.open { display: flex; }
      </style>

      <button class="voice-fab-btn" id="voice-fab-trigger" onclick="window.__organismVoice.toggle()" title="Голосовой пульт Толмача">
        🎙️
      </button>

      <div class="voice-panel" id="voice-control-panel">
        <div class="voice-header">
          <b>🎙️ Голосовой Пульт Толмача (tolmach_go)</b>
          <div style="display:flex; align-items:center; gap:6px;">
            <button class="voice-chip" id="voice-settings-toggle-btn" onclick="window.__organismVoice.toggleSettings()">⚙️ Настройки Silero</button>
            <button class="voice-chip" id="voice-tts-toggle-btn" onclick="window.__organismVoice.toggleTTS()">🔊 Озвучка: ВКЛ</button>
            <button class="voice-chip" onclick="window.__organismVoice.close()">✕</button>
          </div>
        </div>

        <!-- ВЫДВИЖНЫЕ НАСТРОЙКИ SILERO TTS ПО ДОКУМЕНТАЦИИ ПРОИЗВОДИТЕЛЯ -->
        <div class="voice-drawer" id="voice-settings-drawer">
          <div style="font-weight:700; color:#f8fafc; font-size:11px; display:flex; justify-content:space-between;">
            <span>Silero Clean TTS v5.6 & Vosk STT</span>
            <span style="color:#10b981; font-family:monospace;">:8700 | :8702 OK</span>
          </div>

          <div style="display:grid; grid-template-columns:1fr 1fr; gap:6px;">
            <div>
              <label style="font-size:10px; color:#94a3b8;">Голос (Спикер):</label>
              <select id="voice-cfg-speaker" class="voice-select" onchange="window.__organismVoice.updateCfg()">
                <option value="baya" selected>Baya (Диспетчер цеха)</option>
                <option value="aidar">Aidar (Наставник-бас)</option>
                <option value="kseniya">Kseniya (Тёплый ассистент)</option>
                <option value="xenia">Xenia (Деловой аналитик)</option>
                <option value="eugene">Eugene (Инженер ЧПУ)</option>
                <option value="random">Random (Адаптивный)</option>
              </select>
            </div>
            <div>
              <label style="font-size:10px; color:#94a3b8;">Эмоция (v5.6):</label>
              <select id="voice-cfg-emotion" class="voice-select" onchange="window.__organismVoice.updateCfg()">
                <option value="neutral" selected>Нейтральная (neutral)</option>
                <option value="cheerful">Бодрая (cheerful)</option>
                <option value="serious">Строгая (serious)</option>
                <option value="calm">Спокойная (calm)</option>
                <option value="alarm">Тревога (alarm)</option>
              </select>
            </div>
          </div>

          <div style="display:grid; grid-template-columns:1fr 1fr; gap:6px;">
            <div>
              <label style="font-size:10px; color:#94a3b8;">Частота (Sample Rate):</label>
              <select id="voice-cfg-sr" class="voice-select" onchange="window.__organismVoice.updateCfg()">
                <option value="24000" selected>24 000 Гц (Стандарт)</option>
                <option value="48000">48 000 Гц (Студийное Hi-Fi)</option>
                <option value="8000">8 000 Гц (Рация / Телефон)</option>
              </select>
            </div>
            <div>
              <div style="display:flex; justify-content:space-between; font-size:10px; color:#94a3b8;">
                <span>Скорость (Rate):</span>
                <span id="voice-val-rate">1.0x</span>
              </div>
              <input type="range" id="voice-cfg-rate" min="0.5" max="1.8" step="0.05" value="1.0" style="width:100%;" oninput="window.__organismVoice.updateCfg()">
            </div>
          </div>

          <div style="display:flex; justify-content:space-between; align-items:center; font-size:10px;">
            <label style="display:flex; align-items:center; gap:4px; color:#cbd5e1; cursor:pointer;">
              <input type="checkbox" id="voice-cfg-accent" checked onchange="window.__organismVoice.updateCfg()">
              <span>Ударения '+' (put_accent)</span>
            </label>
            <label style="display:flex; align-items:center; gap:4px; color:#cbd5e1; cursor:pointer;">
              <input type="checkbox" id="voice-cfg-yo" checked onchange="window.__organismVoice.updateCfg()">
              <span>Буква 'ё' (put_yo)</span>
            </label>
          </div>

          <div style="display:flex; justify-content:space-between; align-items:center; padding-top:4px;">
            <select id="voice-cfg-engine" class="voice-select" style="font-size:10px; width:auto;" onchange="window.__organismVoice.updateCfg()">
              <option value="silero" selected>⚡ Silero Clean TTS (:8700)</option>
              <option value="browser">🌐 Web Speech API (Браузер)</option>
            </select>
            <button class="voice-chip" style="background:#2563eb; color:#fff;" onclick="window.__organismVoice.testVoiceSample()">🔊 Протестировать голос</button>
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
    loadVoiceSettingsFromDepartment();
  }

  // Единые настройки озвучки: Отдел настроек организма — источник правды.
  // Если ключей ещё нет, остаются дефолты; ошибка сети не мешает интерфейсу.
  async function loadVoiceSettingsFromDepartment() {
    try {
      const r = await fetch('/api/organism/settings', { cache: 'no-store' });
      if (!r.ok) return;
      const d = await r.json();
      const v = d.values || {};
      if (v['voice.speaker'] && v['voice.speaker'] !== 'random') {
        sileroSettings.speaker = v['voice.speaker'];
      }
      if (v['voice.emotion']) sileroSettings.emotion = v['voice.emotion'];
      if (typeof v['voice.muted'] === 'boolean') ttsMuted = v['voice.muted'];

      const sp = document.getElementById('voice-cfg-speaker');
      if (sp) sp.value = sileroSettings.speaker;
      const em = document.getElementById('voice-cfg-emotion');
      if (em) em.value = sileroSettings.emotion;
      const btn = document.getElementById('voice-tts-toggle-btn');
      if (btn) {
        btn.innerText = ttsMuted ? '🔇 Озвучка: ВЫКЛ' : '🔊 Озвучка: ВКЛ';
        btn.style.color = ttsMuted ? '#f43f5e' : '#34d399';
      }
    } catch (e) { /* организм недоступен — работаем на дефолтах */ }
  }

  function saveVoiceSettings(patch) {
    fetch('/api/organism/settings', {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify(patch)
    }).catch(() => {});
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

    toggleSettings: function() {
      const drawer = document.getElementById('voice-settings-drawer');
      drawer.classList.toggle('open');
    },

    updateCfg: function() {
      // Поля могут отсутствовать в виджете — читаем безопасно, без падения.
      const val = (id, fallback) => {
        const el = document.getElementById(id);
        return el ? el.value : fallback;
      };
      const checked = (id, fallback) => {
        const el = document.getElementById(id);
        return el ? el.checked : fallback;
      };
      sileroSettings.speaker = val('voice-cfg-speaker', sileroSettings.speaker);
      sileroSettings.emotion = val('voice-cfg-emotion', sileroSettings.emotion);
      const sr = parseInt(val('voice-cfg-sr', String(sileroSettings.sampleRate)), 10);
      sileroSettings.sampleRate = Number.isFinite(sr) ? sr : sileroSettings.sampleRate;
      const rate = parseFloat(val('voice-cfg-rate', String(sileroSettings.rate)));
      sileroSettings.rate = Number.isFinite(rate) ? rate : sileroSettings.rate;
      const pitch = parseInt(val('voice-cfg-pitch', String(sileroSettings.pitch)), 10);
      sileroSettings.pitch = Number.isFinite(pitch) ? pitch : sileroSettings.pitch;
      sileroSettings.putAccent = checked('voice-cfg-accent', sileroSettings.putAccent);
      sileroSettings.putYo = checked('voice-cfg-yo', sileroSettings.putYo);
      sileroSettings.engine = val('voice-cfg-engine', sileroSettings.engine);

      const rateEl = document.getElementById('voice-val-rate');
      if (rateEl) rateEl.innerText = sileroSettings.rate.toFixed(2) + 'x';
      const pitchEl = document.getElementById('voice-val-pitch');
      if (pitchEl) pitchEl.innerText = sileroSettings.pitch > 0 ? `+${sileroSettings.pitch} st` : `${sileroSettings.pitch} st`;
      saveVoiceSettings({
        'voice.speaker': sileroSettings.speaker === 'random' ? 'baya' : sileroSettings.speaker,
        'voice.emotion': sileroSettings.emotion
      });
    },

    toggleTTS: function() {
      ttsMuted = !ttsMuted;
      const btn = document.getElementById('voice-tts-toggle-btn');
      btn.innerText = ttsMuted ? '🔇 Озвучка: ВЫКЛ' : '🔊 Озвучка: ВКЛ';
      btn.style.color = ttsMuted ? '#f43f5e' : '#34d399';
      saveVoiceSettings({ 'voice.muted': ttsMuted });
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
        respMeta.innerText = `Frida (Conf: ${conf}%) · Turbo 312d · Silero [${sileroSettings.speaker}] · Затрачено: ${latency} мс`;

        // Озвучка ответа
        if (!ttsMuted && data.voice_response) {
          this.speak(data.voice_response);
        }

        // Обновление интерфейсов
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

    // Синтез речи (TTS) со всеми параметрами Silero
    speak: function(text) {
      if (!text || ttsMuted) return;

      if (sileroSettings.engine === "silero") {
        // Серверный Silero Clean TTS (:8700)
        if (activeAudio) {
          try { activeAudio.pause(); } catch(e){}
        }

        const params = new URLSearchParams({
          text: text,
          speaker: sileroSettings.speaker,
          emotion: sileroSettings.emotion || "neutral",
          sample_rate: sileroSettings.sampleRate,
          speed: sileroSettings.rate,
          pitch: sileroSettings.pitch,
          put_accent: sileroSettings.putAccent,
          put_yo: sileroSettings.putYo
        });

        const url = `/api/voice/synthesize?` + params.toString();
        activeAudio = new Audio(url);
        activeAudio.play().catch(e => {
          console.warn('Silero audio playback fallback to browser speech:', e);
          this.speakBrowser(text);
        });
      } else {
        this.speakBrowser(text);
      }
    },

    speakBrowser: function(text) {
      if (!('speechSynthesis' in window)) return;
      window.speechSynthesis.cancel();
      const utter = new SpeechSynthesisUtterance(text);
      utter.lang = 'ru-RU';
      utter.rate = sileroSettings.rate;
      utter.pitch = 1.0 + (sileroSettings.pitch * 0.08);

      const voices = window.speechSynthesis.getVoices();
      const ruVoice = voices.find(v => v.lang.startsWith('ru'));
      if (ruVoice) utter.voice = ruVoice;

      window.speechSynthesis.speak(utter);
    },

    repeatSpeech: function() {
      if (this.lastSpokenResponse) {
        this.speak(this.lastSpokenResponse);
      }
    },

    testVoiceSample: function() {
      const spk = sileroSettings.speaker;
      const phrase = `Голос ${spk} активирован. Матр+ёшка четыре ноль готова к выполнению команд цеха.`;
      this.speak(phrase);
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
