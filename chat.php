<?php
header('Content-Type: application/json; charset=utf-8');
header('Access-Control-Allow-Origin: *');
header('Access-Control-Allow-Methods: POST, OPTIONS');
header('Access-Control-Allow-Headers: Content-Type');
if ($_SERVER['REQUEST_METHOD'] === 'OPTIONS') { http_response_code(204); exit; }

$DB_PATH      = __DIR__ . '/traffic_data.db';
$ANSWER_FILE  = __DIR__ . '/Answer.txt';
$ROUTES_FILE  = __DIR__ . '/routes.json';
$GROQ_API_KEY = getenv('GROQ_API_KEY') ?: '';
if ($GROQ_API_KEY === '') {
    http_response_code(500);
    echo json_encode(['error' => 'GROQ_API_KEY environment variable is required'], JSON_UNESCAPED_UNICODE);
    exit;
}
$GROQ_MODEL   = 'llama-3.1-8b-instant';
$KNOWN = ['Trần Duy Hưng','Nguyễn Chí Thanh','Đường Láng','Lê Văn Lương',
           'Khuất Duy Tiến','Phạm Hùng','Cầu Giấy','Xuân Thủy','Hoàng Quốc Việt'];

function removeVnAccents($s) {
    $s = mb_strtolower($s, 'UTF-8');
    $from = ['à','á','ả','ã','ạ','ă','ằ','ắ','ẳ','ẵ','ặ','â','ầ','ấ','ẩ','ẫ','ậ','đ',
             'è','é','ẻ','ẽ','ẹ','ê','ề','ế','ể','ễ','ệ','ì','í','ỉ','ĩ','ị',
             'ò','ó','ỏ','õ','ọ','ô','ồ','ố','ổ','ỗ','ộ','ơ','ờ','ớ','ở','ỡ','ợ',
             'ù','ú','ủ','ũ','ụ','ư','ừ','ứ','ử','ữ','ự','ỳ','ý','ỷ','ỹ','ỵ'];
    $to   = ['a','a','a','a','a','a','a','a','a','a','a','a','a','a','a','a','a','d',
             'e','e','e','e','e','e','e','e','e','e','e','i','i','i','i','i',
             'o','o','o','o','o','o','o','o','o','o','o','o','o','o','o','o','o',
             'u','u','u','u','u','u','u','u','u','u','u','y','y','y','y','y'];
    return str_replace($from, $to, $s);
}

function extractLocs($text, $known) {
    if (!$text) return [null, null];
    $norm = removeVnAccents($text);
    $found = [];
    foreach ($known as $loc) {
        foreach ([$loc, str_replace('Đường ', '', $loc)] as $c) {
            $idx = mb_strpos($norm, removeVnAccents($c));
            if ($idx !== false) { $found[] = [$idx, $loc]; break; }
        }
    }
    usort($found, fn($a,$b) => $a[0] - $b[0]);
    $seen = []; $ord = [];
    foreach ($found as $f) { if (!in_array($f[1],$seen)) { $seen[]=$f[1]; $ord[]=$f[1]; } }
    if (count($ord)>=2) return [$ord[0],$ord[1]];
    if (count($ord)==1) return [$ord[0],null];
    return [null, null];
}

function parseResp($resp, $msg, $known) {
    $s=$e=null; $reply='';
    if (preg_match('/\**\s*START\s*\**\s*[:\-]\s*(.+)/iu', $resp, $m))
        $s = trim(explode("\n",$m[1])[0], " *");
    if (preg_match('/\**\s*END\s*\**\s*[:\-]\s*(.+)/iu', $resp, $m))
        $e = trim(explode("\n",$m[1])[0], " *");
    if (preg_match('/\**\s*REPLY\s*\**\s*[:\-]\s*([\s\S]+)/iu', $resp, $m))
        $reply = trim($m[1], " *");
    if (!$s || mb_strtolower($s)==='unknown' || !$e || mb_strtolower($e)==='unknown') {
        $fb = extractLocs($msg, $known);
        if (!$s || mb_strtolower($s)==='unknown') $s = $fb[0] ?? 'Unknown';
        if (!$e || mb_strtolower($e)==='unknown') $e = $fb[1] ?? 'Unknown';
    }
    if (!$reply) {
        $lines = [];
        foreach (explode("\n", $resp) as $l) {
            if (preg_match('/\**\s*(START|END)\s*\**\s*[:\-]/iu', $l)) continue;
            $lines[] = $l;
        }
        $reply = trim(implode("\n", $lines));
    }
    return [$s?:'Unknown', $e?:'Unknown', $reply];
}

try {
    $input = json_decode(file_get_contents('php://input'), true) ?: [];
    $userMsg = $input['message'] ?? '';
    $userId  = $input['user_id'] ?? 'guest_user';
    if (!$userMsg) { echo json_encode(['reply'=>'Vui lòng nhập câu hỏi.']); exit; }

    // Traffic context
    $ctx = 'Không có dữ liệu giao thông.';
    if (file_exists($ANSWER_FILE)) {
        $ctx = file_get_contents($ANSWER_FILE);
    } elseif (file_exists($ROUTES_FILE)) {
        $data = json_decode(file_get_contents($ROUTES_FILE), true);
        $lines = ["=== BẢN ĐỒ ĐIỀU PHỐI ==="];
        foreach ($data['routes'] ?? [] as $r) {
            $p = implode(' → ', $r['path_names']);
            $lines[] = "{$r['from_name']} → {$r['to_name']} | {$p} | cost={$r['cost']} ({$r['status']})";
        }
        $ctx = implode("\n", $lines);
    }

    $prompt = "Bạn là Trợ lý Giao thông AI cho khu vực Cầu Giấy, Hà Nội.\n"
        . "Dưới đây là bảng lộ trình tối ưu:\n\n{$ctx}\n\n"
        . "Yêu cầu người dùng: \"{$userMsg}\"\n\n"
        . "NHIỆM VỤ:\n1. Xác định ĐIỂM ĐẦU và ĐIỂM CUỐI (chọn trong: ".implode(', ',$KNOWN).").\n"
        . "2. Tra bảng tìm lộ trình + cost.\n3. Tư vấn ngắn gọn, thân thiện bằng tiếng Việt.\n\n"
        . "ĐỊNH DẠNG BẮT BUỘC:\nSTART: <điểm đi>\nEND: <điểm đến>\nREPLY: <nội dung tư vấn>";

    // Call Groq API
    $ch = curl_init('https://api.groq.com/openai/v1/chat/completions');
    curl_setopt_array($ch, [
        CURLOPT_RETURNTRANSFER => true, CURLOPT_POST => true, CURLOPT_TIMEOUT => 30,
        CURLOPT_POSTFIELDS => json_encode([
            'messages' => [['role'=>'user','content'=>$prompt]],
            'model' => $GROQ_MODEL, 'temperature' => 0.5,
        ]),
        CURLOPT_HTTPHEADER => [
            'Content-Type: application/json',
            'Authorization: Bearer ' . $GROQ_API_KEY,
        ],
    ]);
    $raw = curl_exec($ch);
    $err = curl_error($ch);
    curl_close($ch);
    if ($err) throw new Exception("API error: {$err}");

    $apiData = json_decode($raw, true);
    if (isset($apiData['error'])) throw new Exception($apiData['error']['message'] ?? 'API error');
    $fullResp = $apiData['choices'][0]['message']['content'] ?? '';
    [$startPt, $endPt, $finalReply] = parseResp($fullResp, $userMsg, $KNOWN);

    // Save to DB
    $db = new SQLite3($DB_PATH);
    $db->exec("CREATE TABLE IF NOT EXISTS user_history (
        id INTEGER PRIMARY KEY AUTOINCREMENT, user_id TEXT, user_message TEXT,
        start_point TEXT, end_point TEXT, suggested_path TEXT, timestamp DATETIME)");
    $st = $db->prepare("INSERT INTO user_history (user_id,user_message,start_point,end_point,suggested_path,timestamp) VALUES (?,?,?,?,?,?)");
    $st->bindValue(1, $userId); $st->bindValue(2, $userMsg);
    $st->bindValue(3, $startPt); $st->bindValue(4, $endPt);
    $st->bindValue(5, mb_substr($finalReply,0,300)); $st->bindValue(6, date('Y-m-d H:i:s'));
    $st->execute(); $db->close();

    if (!$finalReply) $finalReply = $fullResp ?: 'Mình chưa hiểu rõ, bạn nói rõ hơn nhé!';
    echo json_encode(['reply'=>$finalReply, 'start'=>$startPt, 'end'=>$endPt]);

} catch (Exception $e) {
    // Save error to DB
    try {
        $db = new SQLite3($DB_PATH);
        $db->exec("CREATE TABLE IF NOT EXISTS user_history (
            id INTEGER PRIMARY KEY AUTOINCREMENT, user_id TEXT, user_message TEXT,
            start_point TEXT, end_point TEXT, suggested_path TEXT, timestamp DATETIME)");
        $st = $db->prepare("INSERT INTO user_history (user_id,user_message,start_point,end_point,suggested_path,timestamp) VALUES (?,?,?,?,?,?)");
        $st->bindValue(1,$userId??'guest'); $st->bindValue(2,$userMsg??'');
        $st->bindValue(3,'ERROR'); $st->bindValue(4,'ERROR');
        $st->bindValue(5,mb_substr($e->getMessage(),0,200)); $st->bindValue(6,date('Y-m-d H:i:s'));
        $st->execute(); $db->close();
    } catch(Exception $x) {}
    http_response_code(500);
    echo json_encode(['reply'=>'⚠️ Hệ thống đang bận, vui lòng thử lại sau!']);
}
