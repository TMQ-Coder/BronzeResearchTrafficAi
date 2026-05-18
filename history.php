<?php
header('Content-Type: application/json; charset=utf-8');
header('Access-Control-Allow-Origin: *');

$DB_PATH = __DIR__ . '/traffic_data.db';

try {
    $db = new SQLite3($DB_PATH);
    $db->exec("CREATE TABLE IF NOT EXISTS user_history (
        id INTEGER PRIMARY KEY AUTOINCREMENT, user_id TEXT, user_message TEXT,
        start_point TEXT, end_point TEXT, suggested_path TEXT, timestamp DATETIME)");

    $res = $db->query("SELECT id,user_id,user_message,start_point,end_point,suggested_path,timestamp
        FROM user_history ORDER BY id DESC LIMIT 20");
    $rows = [];
    while ($r = $res->fetchArray(SQLITE3_ASSOC)) {
        $rows[] = [
            'id' => $r['id'], 'user_id' => $r['user_id'], 'user_message' => $r['user_message'],
            'start' => $r['start_point'], 'end' => $r['end_point'],
            'suggested_path' => $r['suggested_path'], 'timestamp' => $r['timestamp'],
        ];
    }
    $db->close();
    echo json_encode($rows);
} catch (Exception $e) {
    http_response_code(500);
    echo json_encode(['error' => $e->getMessage()]);
}
