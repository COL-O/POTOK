{* shipping_methods.override.tpl — Вместо доставки курьером:
   сборочные хабы артели (куда привезти узлы). *}

<div class="ty-shipping-methods ty-tractor-hubs">
    <h3 style="margin:0 0 8px;">Сборочный цех (хаб артели)</h3>
    <p style="margin:0 0 10px; font-size:13px; color:#4b5563;">
        Комплектация собирается в ближайшем цехе. Доставка не нужна — узлы
        привозят участники или манипулятор артели.
    </p>

    <label class="ty-control-group" style="display:block; padding:8px; border:1px solid #d1d5db; border-radius:6px;">
        <input type="radio" name="shipping_ids[]" value="symbiosis_hub" checked="checked" />
        <strong>Ближайший цех сборки</strong>
        <div style="font-size:12px; color:#6b7280; margin-top:4px;">
            Адрес и время согласуются в реестре кооперации после оформления.
        </div>
    </label>
</div>
