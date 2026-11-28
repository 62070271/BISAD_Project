<?php
    // Database connection used by every page.
    // Settings are looked up in three places, and a later one wins:
    //   1. the XAMPP defaults below
    //   2. config.php, when it exists (see config.example.php)
    //   3. the environment variables DB_HOST, DB_USER, DB_PASSWORD and DB_NAME,
    //      which docker-compose.yml sets for the Docker setup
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

    $environment_names = [
        'host'     => 'DB_HOST',
        'user'     => 'DB_USER',
        'password' => 'DB_PASSWORD',
        'database' => 'DB_NAME',
    ];
    foreach ($environment_names as $setting => $name) {
        $value = getenv($name);
        if ($value !== false) {
            $db_config[$setting] = $value;
        }
    }

    $db_con = mysqli_connect($db_config['host'], $db_config['user'], $db_config['password'], $db_config['database']) or die ("Unable Connect");
    mysqli_set_charset($db_con, "utf8");

    // Run one SQL statement as a prepared statement.
    //
    // Write the statement with a ? wherever a value goes and pass the values
    // separately. $types has one letter per value: s = string, i = integer,
    // d = decimal number.
    //
    //     $result = db_query($db_con, "SELECT * FROM USER WHERE email = ?", "s", $email);
    //
    // The database receives the statement and the values apart from each
    // other, so a value can never be read as part of the SQL. That is what
    // stops SQL injection.
    //
    // Returns a mysqli_result for SELECT, or true for INSERT, UPDATE and
    // DELETE. If the statement fails, the details go to the server's error log
    // and the page stops with a short message, so visitors never see SQL text.
    function db_query($db_con, $sql, $types = '', ...$params) {
        try {
            $statement = mysqli_prepare($db_con, $sql);
            if ($statement && $types !== '') {
                mysqli_stmt_bind_param($statement, $types, ...$params);
            }
            if ($statement && mysqli_stmt_execute($statement)) {
                $result = mysqli_stmt_get_result($statement);
                if ($result !== false) {
                    return $result;
                }
                // get_result() also gives false for statements that return no
                // rows (INSERT, UPDATE, DELETE). That is success, not an error.
                if (mysqli_stmt_errno($statement) === 0) {
                    return true;
                }
            }
            $error = ($statement && mysqli_stmt_error($statement) !== '')
                ? mysqli_stmt_error($statement)
                : mysqli_error($db_con);
        } catch (mysqli_sql_exception $exception) {
            // PHP 8.1 and later report database errors as exceptions.
            $error = $exception->getMessage();
        }
        error_log("Database query failed: $error | SQL: $sql");
        die("Sorry, something went wrong. Please try again.");
    }
?>
