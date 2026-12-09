<?php
// blocks.post.php — Регистрация блока «Горячий дефицит сборки (GVCS)»
// в менеджере макетов CS-Cart. Блок живёт 60 секунд и обновляется
// при изменении товаров и компаний-участников.

if (!defined('BOOTSTRAP')) { die('Access denied'); }

$schema['tractor_deficit_list'] = [
    'templates' => 'blocks/deficit_list.tpl',
    'wrapper'   => 'blocks/wrapper',
    'settings'  => [
        'limit' => [
            'type'    => 'input',
            'default' => 10,
        ],
        'show_energy' => [
            'type'    => 'checkbox',
            'default' => 'Y',
        ],
    ],
    'cache'     => [
        'ttl'      => 60,
        'handlers' => ['products', 'companies'],
    ],
];

return $schema;
