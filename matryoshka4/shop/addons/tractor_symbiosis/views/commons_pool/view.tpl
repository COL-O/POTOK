{* view.tpl — Страница витрины: Общественный парк техники и лист дефицита узлов *}

<div class="ty-commons-pool">
    <div class="ty-mainbox-title">
        <h1>Общественный парк техники и кооперация</h1>
    </div>

    <div class="ty-grid-list">
        <div class="ty-column4">
            <div class="ty-metric-card" style="background:#f4f6f8; padding:15px; border-radius:6px; margin-bottom:20px;">
                <h3>Фонд ремонта техники</h3>
                <p style="font-size:24px; font-weight:bold; color:#22c55e;">{$coop_data.repair_fund_h|default:0} ч</p>
                <small>Отчисления: 0.2 ч за каждый час работы в поле</small>
            </div>
        </div>
        <div class="ty-column4">
            <div class="ty-metric-card" style="background:#f4f6f8; padding:15px; border-radius:6px; margin-bottom:20px;">
                <h3>Инвариант LETS</h3>
                <p style="font-size:24px; font-weight:bold; color:#0284c7;">СУММА = 0</p>
                <small>Замкнутый взаимозачет сети без рублей</small>
            </div>
        </div>
    </div>

    <h2>Лист дефицита узлов (что нужно для завершения сборки)</h2>
    <p>Если у вас есть указанный узел в гараже или дворе — вы можете передать его в дар (+карма) или внести как пай в технику.</p>

    <table class="ty-table" style="width:100%; margin-top:15px;">
        <thead>
            <tr>
                <th>Сборочный слот</th>
                <th>Категория агрегата</th>
                <th>Наличие на складе</th>
                <th>Требуется</th>
                <th>Статус</th>
                <th>Действие</th>
            </tr>
        </thead>
        <tbody>
            {foreach from=$deficit_report item="item"}
            <tr>
                <td><strong>{$item.slot_id}</strong></td>
                <td>{$item.category}</td>
                <td>{$item.available} шт.</td>
                <td>{$item.needed} шт.</td>
                <td>
                    {if $item.is_deficit}
                        <span class="ty-badge ty-badge-danger" style="background:#ef4444; color:#fff; padding:3px 8px; border-radius:4px;">ДЕФИЦИТ</span>
                    {else}
                        <span class="ty-badge ty-badge-success" style="background:#22c55e; color:#fff; padding:3px 8px; border-radius:4px;">ЗАКРЫТО</span>
                    {/if}
                </td>
                <td>
                    {if $item.is_deficit}
                        <a href="{"commons_pool.offer_part?slot_id=`$item.slot_id`"|fn_url}" class="ty-btn ty-btn__secondary">Предложить узел</a>
                    {else}
                        —
                    {/if}
                </td>
            </tr>
            {/foreach}
        </tbody>
    </table>
</div>
