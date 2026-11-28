<?php
// Derived from OpenCart 4.1.0.4 upload/system/library/session/db.php (GPL-3.0).
// Adds a per-session MariaDB advisory lock around the read/write lifecycle.
namespace Opencart\System\Library\Session;
/**
 * Class DB
 *
 * @package Opencart\System\Library\Session
 */
class DB {
	/**
	 * @var object
	 */
	private object $db;
	/**
	 * @var object
	 */
	private object $config;

	/** Advisory lock held from session read until write. */
	private ?string $lockName = null;

	/**
	 * Constructor
	 *
	 * @param \Opencart\System\Engine\Registry $registry
	 */
	public function __construct(\Opencart\System\Engine\Registry $registry) {
		$this->db = $registry->get('db');
		$this->config = $registry->get('config');
	}

	/**
	 * Read
	 *
	 * @param string $session_id
	 *
	 * @return array<mixed>
	 */
	public function read(string $session_id): array {
		$this->acquire($session_id);
		try {
			$query = $this->db->query("SELECT `data` FROM `" . DB_PREFIX . "session` WHERE `session_id` = '" . $this->db->escape($session_id) . "' AND `expire` > '" . $this->db->escape(gmdate('Y-m-d H:i:s')) . "'");
			if ($query->num_rows) {
				$data = json_decode($query->row['data'], true);
				return is_array($data) ? $data : [];
			}
			return [];
		} catch (\Throwable $error) {
			$this->release();
			throw $error;
		}
	}

	/**
	 * Write
	 *
	 * @param string       $session_id
	 * @param array<mixed> $data
	 *
	 * @return bool
	 */
	public function write(string $session_id, array $data): bool {
		if ($this->lockName !== $this->lockKey($session_id)) {
			return false;
		}
		try {
			if ($session_id) {
				$this->db->query("REPLACE INTO `" . DB_PREFIX . "session` SET `session_id` = '" . $this->db->escape($session_id) . "', `data` = '" . $this->db->escape($data ? json_encode($data) : '') . "', `expire` = '" . $this->db->escape(gmdate('Y-m-d H:i:s', time() + $this->config->get('session_expire'))) . "'");
			}
		} finally {
			$this->release();
		}

		return true;
	}

	/**
	 * Destroy
	 *
	 * @param string $session_id
	 *
	 * @return bool
	 */
	public function destroy(string $session_id): bool {
		if ($this->lockName !== $this->lockKey($session_id)) {
			throw new \RuntimeException('Session lock not held');
		}
		$this->db->query("DELETE FROM `" . DB_PREFIX . "session` WHERE `session_id` = '" . $this->db->escape($session_id) . "'");

		return true;
	}

	/** Lock names never expose the session ID and fit MariaDB's 64-byte limit. */
	private function lockKey(string $session_id): string {
		return 'oc:' . substr(hash('sha256', DB_DATABASE . "\0" . DB_PREFIX . "\0" . $session_id), 0, 61);
	}

	private function acquire(string $session_id): void {
		$key = $this->lockKey($session_id);
		if ($this->lockName === $key) return;
		if ($this->lockName !== null) $this->release();
		$result = $this->db->query("SELECT GET_LOCK('" . $this->db->escape($key) . "', 10) AS `acquired`");
		if ((int)($result->row['acquired'] ?? 0) !== 1) throw new \RuntimeException('Session lock timeout');
		$this->lockName = $key;
	}

	private function release(): void {
		if ($this->lockName !== null) {
			$key = $this->lockName;
			$this->lockName = null;
			$this->db->query("SELECT RELEASE_LOCK('" . $this->db->escape($key) . "')");
		}
	}

	/**
	 * GC
	 *
	 * @return bool
	 */
	public function gc(): bool {
		if (round(mt_rand(1, $this->config->get('session_divisor') / $this->config->get('session_probability'))) == 1) {
			$this->db->query("DELETE FROM `" . DB_PREFIX . "session` WHERE `expire` < '" . $this->db->escape(gmdate('Y-m-d H:i:s', time())) . "'");
			$this->db->query("OPTIMIZE TABLE `" . DB_PREFIX . "session`");
		}

		return true;
	}
}
