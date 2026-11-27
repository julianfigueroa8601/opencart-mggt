<?php
if (PHP_SAPI !== 'cli' || $argc !== 2) exit(2);
try {
    $c=json_decode(stream_get_contents(STDIN),true,32,JSON_THROW_ON_ERROR);
    $root=realpath($argv[1]);
    if ($root===false || !is_file($root.'/upload/config.php') || !is_file($root.'/upload/admin/config.php')) throw new RuntimeException('missing config');
    require $root.'/upload/config.php';
    if (DB_HOSTNAME!==$c['db_hostname'] || DB_USERNAME!==$c['db_username'] || DB_PASSWORD!==$c['db_password'] || DB_DATABASE!==$c['db_database'] || (string)DB_PORT!==$c['db_port'] || DB_PREFIX!==$c['db_prefix'] || HTTP_SERVER!==$c['http_server']) throw new RuntimeException('config mismatch');
    if (realpath(DIR_STORAGE)!==realpath($root.'/storage')) throw new RuntimeException('storage mismatch');
    mysqli_report(MYSQLI_REPORT_ERROR | MYSQLI_REPORT_STRICT);
    $db=new mysqli($c['db_hostname'],$c['db_username'],$c['db_password'],$c['db_database'],(int)$c['db_port']);
    if (!preg_match('/^[A-Za-z0-9_]+$/D',$c['db_prefix'])) throw new RuntimeException('prefix invalid');
    $q=$db->query('SELECT product_id,store_id FROM `'.$c['db_prefix'].'product_to_store`');
    $pairs=[]; while ($row=$q->fetch_row()) $pairs[(int)$row[0].':'.(int)$row[1]]=true;
    if (!isset($c['expected_product_store_pairs']) || count($c['expected_product_store_pairs']) !== 19) throw new RuntimeException('expected manifest missing');
    foreach ($c['expected_product_store_pairs'] as $pair) {
        if (!isset($pairs[(int)$pair[0].':'.(int)$pair[1]])) throw new RuntimeException('catalog incomplete');
    }
    echo "Existing candidate verified without installation\n";
} catch(Throwable $e) { fwrite(STDERR,"Existing candidate verification failed\n"); exit(1); }


