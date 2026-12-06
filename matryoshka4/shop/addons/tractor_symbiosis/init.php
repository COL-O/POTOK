<?php
// init.php — Регистрация хуков модуля tractor_symbiosis для CS-Cart Multi-Vendor

if (!defined('BOOTSTRAP')) { die('Access denied'); }

fn_register_hooks(
    'place_order',
    'get_product_data_post'
);
