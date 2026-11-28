<?php
    // Database settings.
    // Copy this file to config.php (same folder) and change the values for your machine.
    // config.php is listed in .gitignore, so real passwords never get committed.
    // The values below are the XAMPP defaults.
    // You do not need this file with Docker: docker-compose.yml passes the
    // settings to the app as environment variables.
    return [
        'host'     => 'localhost',
        'user'     => 'root',
        'password' => '',
        'database' => 'bisad_zoo',
    ];
