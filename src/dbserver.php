<?php
    // Database connection used by every page.
    // Settings come from config.php when it exists (see config.example.php),
    // otherwise the XAMPP defaults below are used.
    $db_config = [
        'host'     => 'localhost',
        'user'     => 'root',
        'password' => '',
        'database' => 'bisad_zoo',
    ];

    if (file_exists(__DIR__ . '/config.php')) {
        $local_config = require __DIR__ . '/config.php';
        if (is_array($local_config)) {
            $db_config = array_merge($db_config, $local_config);
        }
    }

    $db_con = mysqli_connect($db_config['host'], $db_config['user'], $db_config['password'], $db_config['database']) or die ("Unable Connect");
    mysqli_set_charset($db_con, "utf8");
?>
