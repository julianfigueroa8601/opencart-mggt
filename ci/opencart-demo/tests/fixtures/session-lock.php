<?php
$c=json_decode(stream_get_contents(STDIN),true,32,JSON_THROW_ON_ERROR);
require $c['webroot'].'/config.php';
require $c['webroot'].'/system/engine/registry.php';
require $c['webroot'].'/system/engine/config.php';
require $c['webroot'].'/system/library/db/mysqli.php';
require $c['webroot'].'/system/library/session/db.php';
$r=new \Opencart\System\Engine\Registry();
$r->set('db',new \Opencart\System\Library\DB\MySQLi(DB_HOSTNAME,DB_USERNAME,DB_PASSWORD,DB_DATABASE,(int)DB_PORT));
$config=new \Opencart\System\Engine\Config();$config->set('session_expire',3600);$r->set('config',$config);
$a=new \Opencart\System\Library\Session\DB($r);$id=$c['id'];
if ($c['mode']==='unheld') {echo $a->write($id,['bad'=>1])?'BAD':'REJECTED';exit;}
if ($c['mode']==='timeout') {
 try {$a->read($id);echo 'UNEXPECTED';} catch (\RuntimeException $e) {echo $a->write($id,['bad'=>1])?'BAD':'TIMEOUT_REJECTED';} exit;
}
$data=$a->read($id);echo "ACQUIRED\n";flush();
if ($c['mode']==='read') {echo json_encode($data)."\n";$a->write($id,$data);exit;}
if ($c['mode']==='cycle') {$a->destroy($id);$a->write($id,[]);$next=$c['next_id'];$a->read($next);$a->write($next,['cycle'=>true]);echo "CYCLE_OK\n";exit;}
usleep((int)$c['delay']*1000);$data[$c['key']]=true;echo $a->write($id,$data)?"WRITTEN\n":"BAD\n";
