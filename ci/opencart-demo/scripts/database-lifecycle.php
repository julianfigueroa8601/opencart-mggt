<?php
// This helper receives credentials on stdin. Only a rehearsal namespace may be changed.
if (PHP_SAPI !== 'cli' || $argc !== 2) {
    exit(2);
}

try {
    $credentials = json_decode(stream_get_contents(STDIN), true, 32, JSON_THROW_ON_ERROR);
    require_once __DIR__ . '/target-profile.php';
    $profile = validate_target_profile($credentials);
    $operation = $argv[1];
    $name = $credentials['db_database'];
    mysqli_report(MYSQLI_REPORT_ERROR | MYSQLI_REPORT_STRICT);
    $db = new mysqli('127.0.0.1', $credentials['db_username'], $credentials['db_password'], '', 33306);

    if ($operation === 'check-live-empty' && $name === $profile['live']) {
        $db->select_db($name);
        if ($db->query('SHOW FULL TABLES')->num_rows !== 0) {
            throw new RuntimeException('Live database is not empty');
        }
    } elseif (preg_match('/^' . preg_quote($profile['prefix'], '/') . '[a-f0-9]{32}$/D', $name)) {
        if ($operation === 'create-rehearsal') {
            $db->query('CREATE DATABASE `' . $name . '` CHARACTER SET utf8mb4 COLLATE utf8mb4_unicode_ci');
        } elseif ($operation === 'drop-rehearsal') {
            $db->query('DROP DATABASE `' . $name . '`');
        } elseif ($operation === 'count-rehearsal-orders') {
            $db->select_db($name);
            $result = $db->query('SELECT COUNT(*) FROM `oc_order` WHERE order_status_id > 0');
            echo $result->fetch_row()[0] . "\n";
        } else {
            throw new RuntimeException('Unexpected rehearsal operation');
        }
    } else {
        throw new RuntimeException('Unrecognized database namespace');
    }
} catch (Throwable $e) {
    fwrite(STDERR, "Dedicated database operation failed. Check namespace, grants and current state.\n");
    exit(1);
}
