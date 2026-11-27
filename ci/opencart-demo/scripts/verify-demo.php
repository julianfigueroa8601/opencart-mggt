<?php
// Input: protected JSON credentials plus manifest. Used on a fresh candidate only.
if (PHP_SAPI !== 'cli' || $argc !== 2) exit(2);
try {
 $c=json_decode(stream_get_contents(STDIN),true,32,JSON_THROW_ON_ERROR);
 if (!preg_match('/^[A-Za-z0-9_]+$/D',$c['db_prefix'])) throw new RuntimeException('invalid prefix');
 mysqli_report(MYSQLI_REPORT_ERROR | MYSQLI_REPORT_STRICT);
 $db=new mysqli($c['db_hostname'],$c['db_username'],$c['db_password'],$c['db_database'],(int)$c['db_port']);
 foreach ($c['manifest'] as $table=>$expected) {
  if (!in_array($table,['product','product_to_store','category','category_to_store','manufacturer','manufacturer_to_store','product_option','product_option_value','product_image'],true)) throw new RuntimeException('invalid table');
  $res=$db->query('SELECT * FROM `'.$c['db_prefix'].$table.'`'); $ids=[]; $pairs=[];
  while($row=$res->fetch_row()) { $ids[]=(int)$row[0]; if($table==='product_to_store') $pairs[]=[(int)$row[0],(int)$row[1]]; }
  sort($ids); $expectedIds=$expected['first_column_ids']; sort($expectedIds);
  if(count($ids)!==$expected['count'] || $ids!==$expectedIds) throw new RuntimeException('row mismatch: '.$table);
  if($table==='product_to_store') { $expectedPairs=$expected['pairs']; sort($pairs); sort($expectedPairs); if($pairs!==$expectedPairs) throw new RuntimeException('product-store mismatch'); }
 }
 $imageRoot=realpath($argv[1].'/image'); if($imageRoot===false) throw new RuntimeException('image directory missing');
 foreach(['product','product_image','category','manufacturer'] as $table) {
  $q=$db->query('SELECT image FROM `'.$c['db_prefix'].$table.'` WHERE image IS NOT NULL AND image <> \'\'');
  while($row=$q->fetch_row()) {
   $file=realpath($imageRoot.DIRECTORY_SEPARATOR.$row[0]);
   if($file===false || !is_file($file) || !str_starts_with($file,$imageRoot.DIRECTORY_SEPARATOR)) throw new RuntimeException('catalog image missing');
  }
 }
 echo "Fresh catalog matched official identifiers, associations, counts and image files\n";
} catch(Throwable $e) { fwrite(STDERR,"Catalog verification failed: ".$e->getMessage()."\n"); exit(1); }
