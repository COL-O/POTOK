<?php
// init.php — Регистрация хуков модуля tractor_symbiosis для CS-Cart Multi-Vendor
// Ядро CS-Cart не правим: только хуки и собственные контроллеры/шаблоны.

if (!defined('BOOTSTRAP')) { die('Access denied'); }

fn_register_hooks(
    'place_order',
    'get_product_data_post',
    'update_company_post',
    'get_products_post',
    'shipping_methods_get',
    'payment_methods_get'
);
