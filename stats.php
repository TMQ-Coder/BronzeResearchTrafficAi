<?php
header('Content-Type: application/json; charset=utf-8');
header('Access-Control-Allow-Origin: *');

$DB_PATH = __DIR__ . '/traffic_data.db';

try {
    $db = new SQLite3($DB_PATH);
    $db->exec("CREATE TABLE IF NOT EXISTS user_history (
        id INTEGER PRIMARY KEY AUTOINCREMENT, user_id TEXT, user_message TEXT,
        start_point TEXT, end_point TEXT, suggested_path TEXT, timestamp DATETIME)");

    $total = $db->querySingle("SELECT COUNT(*) FROM user_history");

    $top = [];
    $res = $db->query("SELECT start_point, end_point, COUNT(*) AS cnt FROM user_history
        WHERE start_point != 'Unknown' AND start_point != 'ERROR'
        GROUP BY start_point, end_point ORDER BY cnt DESC LIMIT 5");
    while ($r = $res->fetchArray(SQLITE3_ASSOC)) {
        $top[] = ['from' => $r['start_point'], 'to' => $r['end_point'], 'count' => (int)$r['cnt']];
    }

    $byDay = [];
    $res = $db->query("SELECT DATE(timestamp) d, COUNT(*) c FROM user_history GROUP BY d ORDER BY d DESC LIMIT 7");
    while ($r = $res->fetchArray(SQLITE3_ASSOC)) {
        $byDay[] = ['date' => $r['d'], 'count' => (int)$r['c']];
    }
    $db->close();

    echo json_encode(['total' => $total, 'top_routes' => $top, 'by_day' => $byDay]);
} catch (Exception $e) {
    http_response_code(500);
    echo json_encode(['error' => $e->getMessage()]);
}
