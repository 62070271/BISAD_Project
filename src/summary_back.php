<?php
require_once('auth.php');
require_role('Financial');
?>
<!DOCTYPE html>
<html lang="en">
<head>
    <meta charset="UTF-8">
    <meta http-equiv="X-UA-Compatible" content="IE=edge">
    <meta name="viewport" content="width=device-width, initial-scale=1.0">
    <title>Document</title>
</head>
<body>
    <?php
        if (isset($_GET['changeBtn']))
        {
            header("Location: summary_front.php?year=" . $_GET['year'] . "&month=" . $_GET['month'] . "&date=" . $_GET['date']);
        }
    ?>
</body>
</html>