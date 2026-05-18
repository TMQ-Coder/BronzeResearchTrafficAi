<?php
header('Content-Type: application/json; charset=utf-8');
header('Access-Control-Allow-Origin: *');
echo json_encode(['status' => 'ok', 'model' => 'llama-3.1-8b-instant', 'backend' => 'PHP']);
