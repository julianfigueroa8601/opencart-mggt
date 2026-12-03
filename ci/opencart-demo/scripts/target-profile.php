<?php
// The caller may only select one of these local host and database scopes.
function validate_target_profile(array $input): array {
    $profiles = [
        'node02' => ['host' => 'node02', 'live' => 'opencart_demo', 'prefix' => 'opencart_rehearsal_'],
        'mggt' => ['host' => 'vmi3807014', 'live' => 'opencart_demo_mggt', 'prefix' => 'opencart_mggt_rehearsal_'],
    ];
    $target = $input['target'] ?? '';
    if (!isset($profiles[$target]) || explode('.', gethostname())[0] !== $profiles[$target]['host'] ||
        ($input['db_hostname'] ?? '') !== '127.0.0.1' || ($input['db_port'] ?? '') !== '33306' ||
        ($input['db_prefix'] ?? '') !== 'oc_') throw new RuntimeException('Invalid target profile');
    $profile = $profiles[$target];
    $name = $input['db_database'] ?? '';
    if ($name !== $profile['live'] && !preg_match('/^' . preg_quote($profile['prefix'], '/') . '[a-f0-9]{32}$/D', $name))
        throw new RuntimeException('Invalid database namespace');
    return $profile;
}
