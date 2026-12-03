<?php
// Consume credentials from stdin, never from process arguments or shell tracing.
if (PHP_SAPI !== 'cli' || $argc !== 2) { fwrite(STDERR, "Usage: php install-wrapper.php /absolute/path/upload/install/cli_install.php\n"); exit(2); }
try {
    $data = json_decode(stream_get_contents(STDIN), true, 32, JSON_THROW_ON_ERROR);
    require_once __DIR__ . '/target-profile.php';
    $profile = validate_target_profile($data);
    $expectedUrl = $data['db_database'] === $profile['live']
        ? ($data['target'] === 'mggt' ? 'https://modaguzzygt.com/' : null)
        : 'http://127.0.0.1:18083/';
    if ($expectedUrl !== null && ($data['http_server'] ?? '') !== $expectedUrl) throw new RuntimeException('Invalid origin');
    if ($expectedUrl === null && !preg_match('~^https://node02\\.[a-z0-9-]+\\.ts\\.net/$~D', $data['http_server'] ?? '')) throw new RuntimeException('Invalid origin');
    $keys = ['username','email','password','http_server','language','db_hostname','db_username','db_password','db_database','db_port','db_prefix'];
    foreach ($keys as $key) {
        if (!isset($data[$key]) || !is_string($data[$key]) || $data[$key] === '' || str_starts_with($data[$key], '--')) {
            throw new RuntimeException('Invalid or missing installer field: ' . $key);
        }
    }
    if (!preg_match('/^[A-Za-z0-9_]+$/D', $data['db_database']) || !preg_match('/^[A-Za-z0-9_]+$/D', $data['db_prefix']) || !ctype_digit($data['db_port'])) {
        throw new RuntimeException('Invalid database identifier or port');
    }
    $installer = realpath($argv[1]);
    if ($installer === false || basename($installer) !== 'cli_install.php' || basename(dirname($installer)) !== 'install') throw new RuntimeException('Invalid installer path');
    mysqli_report(MYSQLI_REPORT_ERROR | MYSQLI_REPORT_STRICT);
    $db = new mysqli($data['db_hostname'], $data['db_username'], $data['db_password'], $data['db_database'], (int)$data['db_port']);
    $result = $db->query('SHOW FULL TABLES');
    if ($result->num_rows !== 0) throw new RuntimeException('Database is not empty; refusing installation');
    $db->close();
    $_SERVER['argv'] = [$installer, 'install'];
    foreach ($keys as $key) { $_SERVER['argv'][] = '--' . $key; $_SERVER['argv'][] = $data[$key]; }
    $_SERVER['argv'][] = '--db_driver'; $_SERVER['argv'][] = 'mysqli';
    unset($data, $result, $db);
    require $installer;
} catch (Throwable $e) {
    // Avoid exposing server errors that might contain connection details or secrets.
    fwrite(STDERR, "Installer preflight failed; verify input and exclusive empty database.\n");
    exit(1);
}
