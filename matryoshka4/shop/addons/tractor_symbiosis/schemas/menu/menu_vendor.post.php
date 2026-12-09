<?php
// menu_vendor.post.php — Упрощённый кабинет вендора (двор/гараж/мастерская).
// Скрываем лишние разделы маркетплейса, оставляем то, что нужно артели.

if (!defined('BOOTSTRAP')) { die('Access denied'); }

$schema['central']['vendor'] = [
    'items' => [
        'products' => [
            'href'  => 'products.manage',
            'position' => 10,
        ],
        'symbiosis_parts' => [
            'href'     => 'products.manage?reman_condition=NEEDS_MACHINING',
            'position' => 20,
            'title'    => 'Мои детали в работе',
        ],
        'symbiosis_intake' => [
            'href'     => 'addons.update?addon=tractor_symbiosis',
            'position' => 30,
            'title'    => 'Сдать узел (ODK)',
        ],
    ],
];

// Разделы, не нужные двору/мастерской
unset($schema['central']['vendor']['items']['analytics']);
unset($schema['central']['vendor']['items']['taxes']);
unset($schema['central']['vendor']['items']['marketing']);

return $schema;
