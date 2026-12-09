{* view.tpl — Галерея собранной техники: паспорт машины, доли артели,
   условия передачи, ссылка на публичный паспорт /machine/<serial>. *}

<div class="ty-built-tractors">
    <h1>Собранная техника артели</h1>
    <p style="color:#4b5563;">
        Каждая машина собрана из узлов, переданных участниками.
        Вклад учитывается в паях и трудочасах — без денег.
    </p>

    {if $built_machines}
        <div class="ty-grid-list">
            {foreach $built_machines as $m}
                <div class="ty-column3" style="margin-bottom:20px;">
                    <div style="border:1px solid #e5e7eb; border-radius:8px; padding:12px; background:#fff;">
                        <h3 style="margin:0 0 6px;">{$m.title|default:'GVCS LifeTrac'}</h3>
                        <div style="font-size:12px; color:#6b7280;">
                            Серийный номер: <strong>{$m.machine_serial}</strong>
                        </div>
                        {if $m.engine_hours_total}
                        <div style="font-size:12px; color:#6b7280;">
                            Моточасы: {$m.engine_hours_total}
                        </div>
                        {/if}
                        {if $m.status}
                        <div style="margin-top:6px; font-size:12px;">
                            Состояние: <strong>{$m.status}</strong>
                        </div>
                        {/if}
                        <a class="ty-btn ty-btn__secondary" style="margin-top:10px;"
                           href="/machine/{$m.machine_serial}">Паспорт машины</a>
                    </div>
                </div>
            {/foreach}
        </div>
    {else}
        <p>Пока нет записей. Первая машина появится после завершения сборки.</p>
    {/if}

    <p style="margin-top:16px;">
        <a class="ty-btn ty-btn__primary" href="/?dispatch=commons_pool.view">
            Общественный парк техники
        </a>
        <a class="ty-btn" href="/?dispatch=built_tractors.view">Обновить</a>
    </p>
</div>
