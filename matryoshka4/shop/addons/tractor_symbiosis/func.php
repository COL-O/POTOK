<?php
// func.php — Взаимодействие витрины CS-Cart с микросервисом tb-core (:3300)
// и с полевыми анкетами ODK. Никаких денег: дар / бартер / взаимозачёт.

use Tygh\Http;
use Tygh\Registry;

if (!defined('BOOTSTRAP')) { die('Access denied'); }

// --- Настройки и HTTP -------------------------------------------------------

function fn_tractor_symbiosis_get_tb_core_url() {
    $url = Registry::get('addons.tractor_symbiosis.tb_core_url');
    return !empty($url) ? rtrim($url, '/') : 'http://127.0.0.1:3300';
}

function fn_tractor_symbiosis_get_token() {
    $token = Registry::get('addons.tractor_symbiosis.iota_api_token');
    return !empty($token) ? $token : 'local_appimage_secret_token';
}

function fn_tractor_symbiosis_api_get($path) {
    $url = fn_tractor_symbiosis_get_tb_core_url() . $path;
    $response = Http::get($url, ['headers' => ['X-Cluster-Token: ' . fn_tractor_symbiosis_get_token()]]);
    if (!empty($response)) {
        return json_decode($response, true);
    }
    return [];
}

function fn_tractor_symbiosis_api_post($path, array $payload) {
    $url = fn_tractor_symbiosis_get_tb_core_url() . $path;
    return Http::post($url, json_encode($payload), [
        'headers' => [
            'Content-Type: application/json',
            'X-Cluster-Token: ' . fn_tractor_symbiosis_get_token(),
        ],
    ]);
}

// --- Данные для витрины -----------------------------------------------------

function fn_tractor_symbiosis_get_deficit_list() {
    $data = fn_tractor_symbiosis_api_get('/api/v1/ofact/deficit');
    return isset($data['deficit_report']) ? $data['deficit_report'] : [];
}

function fn_tractor_symbiosis_get_member_balances() {
    return fn_tractor_symbiosis_api_get('/api/v1/coop/balances');
}

function fn_tractor_symbiosis_get_fleet() {
    return fn_tractor_symbiosis_api_get('/api/v1/commons/fleet');
}

function fn_tractor_symbiosis_get_built_machines() {
    return fn_tractor_symbiosis_api_get('/api/v1/machines');
}

// --- Хуки продуктов ---------------------------------------------------------

// Бейджи состояния Cat Reman и условий передачи вместо рублей
function fn_tractor_symbiosis_get_product_data_post($product_data, $auth, $preview, $lang_code) {
    if (empty($product_data)) {
        return $product_data;
    }
    $product_data['tractor_symbiosis'] = [
        'twin_serial'     => isset($product_data['catena_twin_serial']) ? $product_data['catena_twin_serial'] : '',
        'reman_condition' => isset($product_data['reman_condition']) ? $product_data['reman_condition'] : 'READY',
        'transfer_terms'  => isset($product_data['transfer_terms']) ? $product_data['transfer_terms'] : 'FREE',
        'hide_price'      => Registry::get('addons.tractor_symbiosis.hide_prices') === 'Y',
        'webform_url'     => Registry::get('addons.tractor_symbiosis.odk_webform_url'),
    ];
    return $product_data;
}

// Расстояние до цеха (OFacT): подмешиваем в карточку товара
function fn_tractor_symbiosis_get_products_post(&$products, $params, $lang_code) {
    if (empty($products)) {
        return;
    }
    $match = fn_tractor_symbiosis_api_get('/api/v1/logistics/manipulator-route');
    $km = isset($match['total_km']) ? (float)$match['total_km'] : null;
    foreach ($products as &$p) {
        $p['ofact_distance_km'] = $km;
    }
    unset($p);
}

// --- Хуки компаний (двор → вендор) ------------------------------------------

function fn_tractor_symbiosis_update_company_post($company_id, $company_data, $lang_code, $action) {
    if ($action !== 'add' && $action !== 'update') {
        return;
    }
    if (empty($company_data['symbiosis_node_code'])) {
        return;
    }
    fn_tractor_symbiosis_api_post('/api/v1/symbiosis/flows', [
        'node_code'      => $company_data['symbiosis_node_code'],
        'title'          => isset($company_data['company']) ? $company_data['company'] : '',
        'lat'            => isset($company_data['geo_lat']) ? (float)$company_data['geo_lat'] : null,
        'lon'            => isset($company_data['geo_lon']) ? (float)$company_data['geo_lon'] : null,
        'capabilities'   => isset($company_data['workshop_capabilities']) ? $company_data['workshop_capabilities'] : '',
    ]);
}

// --- Чекаут: вместо доставки — сборочные цеха -------------------------------

function fn_tractor_symbiosis_shipping_methods_get(&$shipping_methods, $cart, $auth) {
    $shipping_methods = [
        'symbiosis_hub' => [
            'name'         => 'Сборочный цех (хаб артели)',
            'description'  => 'Привезти узлы в ближайший цех сборки; доставка не нужна',
            'rate'         => 0,
        ],
    ];
}

function fn_tractor_symbiosis_payment_methods_get(&$payment_methods, $cart, $auth) {
    $payment_methods = [
        'coop_registry' => [
            'name'        => 'Реестр кооперации (Дар / Бартер / Взаимозачёт)',
            'description' => 'Оплата трудочасами, паями или встречной деталью',
        ],
    ];
}

// --- Оформление заказа: включение в сборочный план --------------------------

function fn_tractor_symbiosis_place_order($order_id, $action, $order_status, $cart, $auth) {
    $payload = [
        'order_id'    => $order_id,
        'model'       => 'GVCS-LIFETRAC-V1',
        'buyer'       => isset($auth['user_id']) ? $auth['user_id'] : 'guest',
        'parts'       => [],
        'timestamp'   => date('c'),
    ];
    if (!empty($cart['products'])) {
        foreach ($cart['products'] as $item) {
            $payload['parts'][] = [
                'product_id'  => $item['product_id'],
                'twin_serial' => isset($item['catena_twin_serial']) ? $item['catena_twin_serial'] : null,
                'amount'      => $item['amount'],
            ];
        }
    }
    fn_tractor_symbiosis_api_post('/api/v1/cscart-assembly', $payload);
}

// --- Бронирование трактора за трудочасы ------------------------------------

function fn_tractor_symbiosis_book_tractor($user_id, $equipment_id, $start, $end, $with_operator) {
    return fn_tractor_symbiosis_api_post('/api/v1/coop/book-tractor', [
        'user_id'       => $user_id,
        'equipment_id'  => $equipment_id,
        'start_date'    => $start,
        'end_date'      => $end,
        'with_operator' => $with_operator ? 1 : 0,
    ]);
}
