<?php
// built_tractors.php — Галерея собранной техники и вклада участников.
// Показывает машины, их паспорта и артельные доли (tb-core :3300).

if (!defined('BOOTSTRAP')) { die('Access denied'); }

if ($mode == 'view') {
    $machines = fn_tractor_symbiosis_get_built_machines();

    Tygh::$app['view']->assign('built_machines', $machines);
    Tygh::$app['view']->assign('page_title', 'Собранная техника артели');
    Tygh::$app['view']->display('addons/tractor_symbiosis/views/built_tractors/view.tpl');
    exit;
}
