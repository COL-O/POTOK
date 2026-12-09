{* deficit_list.tpl — Блок «Горячий дефицит сборки (GVCS)»
   Две вкладки: крупные узлы и критическая мелочёвка.
   Данные приходят из tb-core (OFacT-планировщик), блок кэшируется 60 с. *}

<div class="ty-tractor-deficit" style="border:1px solid #fde68a; background:#fffbeb; border-radius:8px; padding:14px; margin:16px 0;">
    <h3 style="margin:0 0 10px; color:#b45309;">🔥 Горячий дефицит сборки (GVCS)</h3>
    <p style="margin:0 0 12px; color:#78350f; font-size:13px;">
        Этих узлов не хватает, чтобы завершить сборку техники в артели.
        Есть во дворе или гараже? Передайте в дар, бартер или в пай — получите карму и трудочасы.
    </p>

    <div class="ty-tabs" data-ca-tabs="true">
        <div class="ty-tabs__header">
            <span class="ty-tabs__item ty-tabs__item--active" data-ca-target="deficit-major">Крупные узлы</span>
            <span class="ty-tabs__item" data-ca-target="deficit-small">Критическая мелочёвка</span>
        </div>

        <div class="ty-tabs__content" id="deficit-major">
            {if $deficit_report}
                <table class="ty-table" style="width:100%;">
                    <thead>
                        <tr>
                            <th>Узел</th>
                            <th>Требуемые характеристики</th>
                            <th>Нужно</th>
                        </tr>
                    </thead>
                    <tbody>
                    {foreach $deficit_report as $slot}
                        {if !$slot.is_consumable}
                        <tr>
                            <td>{$slot.slot_title|default:$slot.title}</td>
                            <td>{$slot.required_specs|default:'—'}</td>
                            <td>{$slot.missing_qty|default:1} шт.</td>
                        </tr>
                        {/if}
                    {/foreach}
                    </tbody>
                </table>
            {else}
                <p style="color:#166534;">Все крупные узлы найдены — сборка обеспечена.</p>
            {/if}
        </div>

        <div class="ty-tabs__content" id="deficit-small" style="display:none;">
            {if $deficit_report}
                <ul style="margin:0; padding-left:18px;">
                {foreach $deficit_report as $slot}
                    {if $slot.is_consumable}
                        <li>{$slot.slot_title|default:$slot.title} — {$slot.missing_qty|default:1} шт.
                            <small style="color:#92400e;">(повышенная карма за мелочёвку)</small></li>
                    {/if}
                {/foreach}
                </ul>
            {else}
                <p style="color:#166534;">Расходники в норме.</p>
            {/if}
        </div>
    </div>

    {if $addons.tractor_symbiosis.odk_webform_url}
    <p style="margin-top:12px;">
        <a class="ty-btn ty-btn__primary" href="{$addons.tractor_symbiosis.odk_webform_url}">
            Сдать узел (анкета ODK)
        </a>
    </p>
    {/if}
</div>

<script>
(function () {
    var tabs = document.querySelectorAll('.ty-tractor-deficit [data-ca-target]');
    tabs.forEach(function (tab) {
        tab.addEventListener('click', function () {
            document.querySelectorAll('.ty-tractor-deficit [data-ca-target]').forEach(function (t) {
                t.classList.remove('ty-tabs__item--active');
            });
            tab.classList.add('ty-tabs__item--active');
            var target = tab.getAttribute('data-ca-target');
            document.querySelectorAll('.ty-tractor-deficit .ty-tabs__content').forEach(function (c) {
                c.style.display = (c.id === target) ? '' : 'none';
            });
        });
    });
})();
</script>
