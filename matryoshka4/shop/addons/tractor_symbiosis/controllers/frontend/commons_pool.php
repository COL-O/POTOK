<?php
// commons_pool.php — Контроллер витрины: страница кооперации, парка техники и листа дефицита

if (!defined('BOOTSTRAP')) { die('Access denied'); }

if ($mode == 'view') {
    $deficit = fn_tractor_symbiosis_get_deficit_list();
    $coop = fn_tractor_symbiosis_get_member_balances();

    Tygh::$app['view']->assign('deficit_report', $deficit);
    Tygh::$app['view']->assign('coop_data', $coop);
    Tygh::$app['view']->display('addons/tractor_symbiosis/views/commons_pool/view.tpl');
}
