{* payment_methods.override.tpl — Единственный «способ оплаты»:
   реестр кооперации. Деньги не участвуют. *}

<div class="ty-payment-methods ty-tractor-coop">
    <h3 style="margin:0 0 8px;">Реестр кооперации</h3>
    <p style="margin:0 0 10px; font-size:13px; color:#4b5563;">
        Дар, бартер или взаимозачёт. Список условий и остаток трудочасов
        видны в личном кабинете участника.
    </p>

    <label style="display:block; padding:8px; border:1px solid #d1d5db; border-radius:6px;">
        <input type="radio" name="payment_id" value="coop_registry" checked="checked" />
        <strong>Записать в реестр кооперации</strong>
        <div style="font-size:12px; color:#6b7280; margin-top:4px;">
            Сумма = 0 ₽. Вклад учитывается в трудочасах, паях и карме дарителя.
        </div>
    </label>

    <div style="margin-top:10px; font-size:12px; color:#065f46; background:#ecfdf5; padding:8px; border-radius:6px;">
        Инвариант сети: сумма всех балансов LETS = 0.
    </div>
</div>
