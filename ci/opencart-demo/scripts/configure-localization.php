<?php
/** Add es-cl and GTQ, with Spanish/GTQ display defaults while keeping USD base.
 * CLI: php configure-localization.php check|apply; installer JSON on stdin.
 * Exit 0 ready/applied, 3 missing but repairable, 1 conflict/error.
 */
if (PHP_SAPI !== 'cli' || $argc !== 2 || !in_array($argv[1], ['check', 'apply'], true)) exit(1);

// Tables and natural keys correspond to the native 4.1.0.4 addLanguage model.
$tables = [
    'attribute_description' => ['attribute_id'], 'attribute_group_description' => ['attribute_group_id'],
    // Preserve an existing translated banner as a whole, even if its images were edited.
    'banner_image' => ['banner_id'],
    'category_description' => ['category_id'], 'country_description' => ['country_id'],
    'customer_group_description' => ['customer_group_id'], 'custom_field_description' => ['custom_field_id'],
    'custom_field_value_description' => ['custom_field_value_id'], 'download_description' => ['download_id'],
    'filter_description' => ['filter_id'], 'filter_group_description' => ['filter_group_id'],
    'information_description' => ['information_id'], 'length_class_description' => ['length_class_id'],
    'option_description' => ['option_id'], 'option_value_description' => ['option_value_id'],
    'order_status' => ['order_status_id'], 'product_description' => ['product_id'],
    'product_attribute' => ['product_id', 'attribute_id'], 'return_action' => ['return_action_id'],
    'return_reason' => ['return_reason_id'], 'return_status' => ['return_status_id'],
    'stock_status' => ['stock_status_id'], 'weight_class_description' => ['weight_class_id'],
    'subscription_plan_description' => ['subscription_plan_id'], 'subscription_status' => ['subscription_status_id'],
    'seo_url' => ['store_id', 'key', 'value'], 'topic_description' => ['topic_id'], 'zone_description' => ['zone_id'],
];

function qi(string $identifier): string {
    if (!preg_match('/^[A-Za-z0-9_]+$/D', $identifier)) throw new DomainException('Invalid database identifier');
    return '`' . $identifier . '`';
}
function rows(mysqli $db, string $query): array { return $db->query($query)->fetch_all(MYSQLI_ASSOC); }
function one(mysqli $db, string $query): array {
    $result = rows($db, $query);
    if (count($result) !== 1) throw new DomainException('Required configuration is missing or duplicated');
    return $result[0];
}
function columns(mysqli $db, string $table): array {
    $info = rows($db, 'SHOW FULL COLUMNS FROM ' . qi($table));
    $names = [];
    foreach ($info as $column) {
        $name = $column['Field'];
        qi($name);
        if (!str_contains(strtolower($column['Extra']), 'generated')) $names[] = $name;
    }
    if (!in_array('language_id', $names, true)) throw new DomainException('Unexpected language table schema');
    return $names;
}
function missing(mysqli $db, string $table, array $keys, int $source, int $target): int {
    $match = [];
    foreach ($keys as $key) $match[] = 't.' . qi($key) . ' <=> s.' . qi($key);
    $query = 'SELECT COUNT(*) AS n FROM ' . qi($table) . ' s WHERE s.`language_id`=' . $source .
             ' AND NOT EXISTS (SELECT 1 FROM ' . qi($table) . ' t WHERE t.`language_id`=' . $target .
             ' AND ' . implode(' AND ', $match) . ')';
    return (int)one($db, $query)['n'];
}
function cloneMissing(mysqli $db, string $table, array $keys, array $fields, int $source, int $target): void {
    if (str_ends_with($table, 'banner_image')) $fields = array_values(array_diff($fields, ['banner_image_id']));
    if (str_ends_with($table, 'seo_url')) $fields = array_values(array_diff($fields, ['seo_url_id']));
    $select = [];
    foreach ($fields as $field) $select[] = $field === 'language_id' ? (string)$target : 's.' . qi($field);
    $match = [];
    foreach ($keys as $key) $match[] = 't.' . qi($key) . ' <=> s.' . qi($key);
    $db->query('INSERT INTO ' . qi($table) . ' (' . implode(',', array_map('qi', $fields)) . ') SELECT ' .
        implode(',', $select) . ' FROM ' . qi($table) . ' s WHERE s.`language_id`=' . $source .
        ' AND NOT EXISTS (SELECT 1 FROM ' . qi($table) . ' t WHERE t.`language_id`=' . $target .
        ' AND ' . implode(' AND ', $match) . ')');
}
function assertSeoCompatible(mysqli $db, string $table, int $source, int $target): void {
    $q = qi($table);
    $sourceConflicts = (int)one($db, 'SELECT COUNT(*) AS n FROM ' . $q . ' a JOIN ' . $q .
        ' b ON a.`seo_url_id` < b.`seo_url_id` AND a.`store_id` <=> b.`store_id`' .
        ' AND a.`keyword` <=> b.`keyword` WHERE a.`language_id`=' . $source .
        ' AND b.`language_id`=' . $source . " AND a.`keyword`<>''" .
        ' AND NOT (a.`key` <=> b.`key` AND a.`value` <=> b.`value`)')['n'];
    if ($sourceConflicts) throw new DomainException('Source SEO keywords conflict');
    $targetConflicts = (int)one($db, 'SELECT COUNT(*) AS n FROM ' . $q . ' s JOIN ' . $q .
        ' t ON s.`store_id` <=> t.`store_id` AND s.`keyword` <=> t.`keyword`' .
        ' WHERE s.`language_id`=' . $source . ' AND t.`language_id`=' . $target .
        " AND s.`keyword`<>''" . ' AND NOT (s.`key` <=> t.`key` AND s.`value` <=> t.`value`)' .
        ' AND NOT EXISTS (SELECT 1 FROM ' . $q . ' existing WHERE existing.`language_id`=' . $target .
        ' AND existing.`store_id` <=> s.`store_id` AND existing.`key` <=> s.`key` AND existing.`value` <=> s.`value`)')['n'];
    if ($targetConflicts) throw new DomainException('Existing Spanish SEO keyword conflicts');
}

$db = null; $locked = false; $exitCode = 1;
try {
    $input = json_decode(stream_get_contents(STDIN), true, 32, JSON_THROW_ON_ERROR);
    foreach (['db_hostname','db_port','db_database','db_username','db_password','db_prefix'] as $key) {
        if (!isset($input[$key]) || !is_string($input[$key]) || $input[$key] === '') throw new DomainException('Missing database configuration');
    }
    qi($input['db_database']); qi($input['db_prefix']);
    if (!ctype_digit($input['db_port']) || (int)$input['db_port'] < 1 || (int)$input['db_port'] > 65535) throw new DomainException('Invalid database port');
    mysqli_report(MYSQLI_REPORT_ERROR | MYSQLI_REPORT_STRICT);
    $db = new mysqli($input['db_hostname'], $input['db_username'], $input['db_password'], $input['db_database'], (int)$input['db_port']);
    $db->set_charset('utf8mb4');
    $prefix = $input['db_prefix']; $apply = $argv[1] === 'apply';
    $name = 'oc-locale:' . substr(hash('sha256', $input['db_database'] . "\0" . $prefix), 0, 50);
    if ($apply) {
        $res = one($db, "SELECT GET_LOCK('" . $db->real_escape_string($name) . "', 10) AS acquired");
        if ((int)$res['acquired'] !== 1) throw new DomainException('Localization lock unavailable');
        $locked = true; $db->begin_transaction();
    } else {
        $db->query('START TRANSACTION READ ONLY');
    }
    foreach (array_merge(['language','currency','setting','store'], array_keys($tables)) as $table) {
        $full = $prefix . $table;
        $engine = one($db, "SELECT `ENGINE` FROM information_schema.tables WHERE table_schema=DATABASE() AND table_name='" . $db->real_escape_string($full) . "'");
        if (strtoupper((string)$engine['ENGINE']) !== 'INNODB') throw new DomainException('Localization requires transactional InnoDB tables');
    }
    $suffix = $apply ? ' FOR UPDATE' : '';
    $setting = one($db, 'SELECT `value` FROM ' . qi($prefix . 'setting') . " WHERE `store_id`=0 AND `key`='config_currency'" . $suffix);
    $usd = one($db, 'SELECT `value`,`status` FROM ' . qi($prefix . 'currency') . " WHERE `code`='USD'" . $suffix);
    if ($setting['value'] !== 'USD' || (int)$usd['status'] !== 1 || abs((float)$usd['value'] - 1.0) > 0.00000001)
        throw new DomainException('Unsupported currency base: USD must be active and equal to 1');
    $source = (int)one($db, 'SELECT `language_id` FROM ' . qi($prefix . 'language') . " WHERE `code`='en-gb'" . $suffix)['language_id'];
    $languages = rows($db, 'SELECT `language_id`,`extension`,`status` FROM ' . qi($prefix . 'language') . " WHERE `code`='es-cl'" . $suffix);
    $currencies = rows($db, 'SELECT `currency_id`,`value`,`status`,`symbol_left`,`decimal_place` FROM ' . qi($prefix . 'currency') . " WHERE `code`='GTQ'" . $suffix);
    if (count($languages) > 1 || count($currencies) > 1) throw new DomainException('Duplicate language or currency code');
    if ($languages && $languages[0]['extension'] !== '') throw new DomainException('Existing es-cl uses a different extension');
    if ($currencies && ((float)$currencies[0]['value'] <= 0 || !is_finite((float)$currencies[0]['value']) || $currencies[0]['symbol_left'] !== 'Q' || (int)$currencies[0]['decimal_place'] !== 2))
        throw new DomainException('Existing GTQ has an invalid rate or incompatible format');
    $missing = [];
    if (!$languages || !(int)$languages[0]['status']) $missing[] = 'es-cl language';
    if (!$currencies || !(int)$currencies[0]['status']) $missing[] = 'GTQ currency';
    if ($apply && !$languages) {
        $db->query('INSERT INTO ' . qi($prefix . 'language') . " (`name`,`code`,`locale`,`extension`,`sort_order`,`status`) VALUES ('Español','es-cl','es,es-cl,es-CL,es_CL','',0,1)");
        $languages = [['language_id' => $db->insert_id, 'extension' => '', 'status' => 1]];
    } elseif ($apply && !(int)$languages[0]['status']) {
        $db->query('UPDATE ' . qi($prefix . 'language') . ' SET `status`=1 WHERE `language_id`=' . (int)$languages[0]['language_id']);
    }
    if ($apply && !$currencies) {
        // Banguat reference effective 2026-11-29: GTQ per USD, not an automatic rate feed.
        $db->query('INSERT INTO ' . qi($prefix . 'currency') . " (`title`,`code`,`symbol_left`,`symbol_right`,`decimal_place`,`value`,`status`,`date_modified`) VALUES ('Quetzal','GTQ','Q','',2,7.65281000,1,NOW())");
    } elseif ($apply && !(int)$currencies[0]['status']) {
        $db->query('UPDATE ' . qi($prefix . 'currency') . ' SET `status`=1 WHERE `currency_id`=' . (int)$currencies[0]['currency_id']);
    }
    $target = $languages ? (int)$languages[0]['language_id'] : 0;
    foreach ($tables as $table => $keys) {
        $full = $prefix . $table; $fields = columns($db, $full);
        foreach ($keys as $key) if (!in_array($key, $fields, true)) throw new DomainException('Unexpected language table schema');
        if (!$target || missing($db, $full, $keys, $source, $target) > 0) {
            $missing[] = $table;
            if ($target && $table === 'seo_url') assertSeoCompatible($db, $full, $source, $target);
            if ($apply) cloneMissing($db, $full, $keys, $fields, $source, $target);
        }
    }
    // Match the native language model: provide an es-cl SEO language keyword
    // for each existing store and language, without replacing custom aliases.
    if ($target) {
        $stores = rows($db, 'SELECT `store_id` FROM ' . qi($prefix . 'store'));
        $storeIds = [0];
        foreach ($stores as $store) $storeIds[] = (int)$store['store_id'];
        $allLanguages = rows($db, 'SELECT `language_id` FROM ' . qi($prefix . 'language'));
        foreach (array_unique($storeIds) as $storeId) foreach ($allLanguages as $language) {
            $languageId = (int)$language['language_id'];
            $where = '`store_id`=' . $storeId . ' AND `language_id`=' . $languageId;
            $exists = (int)one($db, 'SELECT COUNT(*) AS n FROM ' . qi($prefix . 'seo_url') .
                ' WHERE ' . $where . " AND `key`='language' AND `value`='es-cl'")['n'];
            if (!$exists) {
                $collision = (int)one($db, 'SELECT COUNT(*) AS n FROM ' . qi($prefix . 'seo_url') .
                    ' WHERE ' . $where . " AND `keyword`='es-cl'")['n'];
                if ($collision) throw new DomainException('SEO keyword es-cl already belongs to another route');
                $missing[] = 'seo language keyword';
                if ($apply) $db->query('INSERT INTO ' . qi($prefix . 'seo_url') .
                    " (`store_id`,`language_id`,`key`,`value`,`keyword`,`sort_order`) VALUES ($storeId,$languageId,'language','es-cl','es-cl',-2)");
            }
        }
    }
    // Preserve the USD base. Catalog display currency has its own code so the
    // native settings form does not delete this extension-owned preference.
    $preferences = [
        'config_language_catalog' => ['config', 'es-cl'],
        'config_language_admin' => ['config', 'es-cl'],
        'config_currency_catalog' => ['opencart_demo_localization', 'GTQ'],
    ];
    foreach ($preferences as $key => [$owner, $value]) {
        $matches = rows($db, 'SELECT `setting_id`,`code`,`value`,`serialized` FROM ' . qi($prefix . 'setting') .
            " WHERE `store_id`=0 AND `key`='" . $db->real_escape_string($key) . "'" . $suffix);
        if (count($matches) > 1) throw new DomainException('Duplicate localization preference');
        if ($matches) {
            $row = $matches[0];
            $legacyOwner = $key === 'config_currency_catalog' && $row['code'] === 'config';
            if ((int)$row['serialized'] !== 0 || ($row['code'] !== $owner && !$legacyOwner))
                throw new DomainException('Conflicting localization preference');
            if ($row['value'] !== $value || $row['code'] !== $owner) {
                $missing[] = $key;
                if ($apply) $db->query('UPDATE ' . qi($prefix . 'setting') . " SET `code`='" .
                    $db->real_escape_string($owner) . "', `value`='" . $db->real_escape_string($value) .
                    "' WHERE `setting_id`=" . (int)$row['setting_id']);
            }
        } else {
            $missing[] = $key;
            if ($apply) $db->query('INSERT INTO ' . qi($prefix . 'setting') .
                " (`store_id`,`code`,`key`,`value`,`serialized`) VALUES (0,'" . $db->real_escape_string($owner) .
                "','" . $db->real_escape_string($key) . "','" . $db->real_escape_string($value) . "',0)");
        }
    }
    $db->commit();
    if (!$apply && $missing) {
        echo json_encode(['status'=>'incomplete','missing'=>array_values(array_unique($missing))], JSON_UNESCAPED_UNICODE) . "\n";
        $exitCode = 3;
    } else {
        echo json_encode(['status'=>$apply ? 'applied' : 'ready'], JSON_UNESCAPED_UNICODE) . "\n";
        $exitCode = 0;
    }
} catch (Throwable $error) {
    if ($db) { try { $db->rollback(); } catch (Throwable $ignored) {} }
    $message = $error instanceof DomainException ? $error->getMessage() : 'Localization operation failed; inspect isolated environment';
    fwrite(STDERR, json_encode(['status'=>'error','message'=>$message], JSON_UNESCAPED_UNICODE) . "\n");
    $exitCode = 1;
} finally {
    if ($db && $locked) { try { $db->query("SELECT RELEASE_LOCK('" . $db->real_escape_string($name) . "')"); } catch (Throwable $ignored) {} }
    if ($db) $db->close();
}
exit($exitCode);
