<?php
// func.php — Взаимодействие витрины CS-Cart с микросервисом tb-core (:3300)

if (!defined('BOOTSTRAP')) { die('Access denied'); }

function fn_tractor_symbiosis_get_tb_core_url() {
    $url = Registry::get('addons.tractor_symbiosis.tb_core_url');
    return !empty($url) ? rtrim($url, '/') : 'http://127.0.0.1:3300';
}

function fn_tractor_symbiosis_get_deficit_list() {
    $url = fn_tractor_symbiosis_get_tb_core_url() . '/api/v1/ofact/deficit';
    $response = Http::get($url);
    if (!empty($response)) {
        $data = json_decode($response, true);
        return isset($data['deficit_report']) ? $data['deficit_report'] : [];
    }
    return [];
}

function fn_tractor_symbiosis_get_member_balances() {
    $url = fn_tractor_symbiosis_get_tb_core_url() . '/api/v1/coop/balances';
    $response = Http::get($url);
    if (!empty($response)) {
        return json_decode($response, true);
    }
    return [];
}

// Хук оформления заказа: при заказе трактора отправляет запрос в tb-core на аллокацию узлов
function fn_tractor_symbiosis_place_order($order_id, $action, $order_status, $cart, $auth) {
    $url = fn_tractor_symbiosis_get_tb_core_url() . '/api/v1/cscart-assembly';
    $payload = [
        'order_id' => $order_id,
        'model'    => 'GVCS-LIFETRAC-V1',
        'buyer'    => isset($auth['user_id']) ? $auth['user_id'] : 'guest'
    ];
    Http::post($url, json_encode($payload), [
        'headers' => ['Content-Type: application/json']
    ]);
}
