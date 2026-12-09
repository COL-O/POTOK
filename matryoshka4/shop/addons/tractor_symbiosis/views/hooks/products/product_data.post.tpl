{* product_data.post.tpl — Расстояние от двора до цеха сборки (OFacT)
   и кнопка полевой анкеты. Показывается, если у узла есть twin_serial. *}

{if $product.tractor_symbiosis.twin_serial}
<div class="ty-tractor-ofact" style="margin-top:10px; padding:8px 10px; background:#f0fdf4; border-left:3px solid #16a34a; border-radius:4px;">
    <div style="font-size:12px; color:#166534;">
        <strong>Паспорт Catena-X:</strong> {$product.tractor_symbiosis.twin_serial}
    </div>
    {if $product.ofact_distance_km}
    <div style="font-size:12px; color:#166534; margin-top:4px;">
        <strong>До ближайшего цеха:</strong> {$product.ofact_distance_km|round:1} км
        <span style="color:#4b5563;">(рейс манипулятора по плану OFacT)</span>
    </div>
    {/if}
    {if $addons.tractor_symbiosis.odk_webform_url}
    <div style="margin-top:6px;">
        <a href="{$addons.tractor_symbiosis.odk_webform_url}" style="font-size:12px;">Сдать похожий узел →</a>
    </div>
    {/if}
</div>
{/if}
