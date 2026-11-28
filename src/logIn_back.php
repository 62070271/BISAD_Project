<?php
    require_once('auth.php');
    require_once('dbserver.php');
    if(isset($_POST['submit'])) {
        $email = $_POST['email'] ;
        $pass = $_POST['password'];

        require_once('function.php');

        if (emptyLogin($email, $pass) !== false) {
            header("Location: logIn_front.php?error=emty_input_login");
            exit();
        }

        // userLogin($db_con, $email, $pass);

        // Find the account by email only. The stored password is a one-way
        // hash, so it cannot be matched inside the SQL: password_verify()
        // hashes what was typed the same way and compares the two.
        $sql = "SELECT * FROM USER WHERE email = ?";
        $result = db_query($db_con, $sql, "s", $email);
        $row = mysqli_fetch_assoc($result);

        if (mysqli_num_rows($result) == 1 && password_verify($pass, $row['user_password'])) {

            // Give the session a new id at login, so an id that was known
            // before logging in cannot be used to take over the account.
            session_regenerate_id(true);

            $_SESSION['email'] = $row['email'];
            $_SESSION['user_name'] = $row['first_name'] . ' ' . $row['last_name'];
            $_SESSION['user_image'] = $row['user_image'];
            $_SESSION['user_type'] = $row['user_type'];


            $_SESSION['success'] = "You are now logged in.";
            redirect_to("index.php?status=loggedIn");
            // if (isset($_SESSION['type_user']) == 'Customer') {
            //     header("Location: index.php?status=loggedIn");
            // }
            // if (isset($_SESSION['type_user']) == 'Financual') {
            //     header("Location: prove.php?status=loggedIn");
            // }
            
        }
        else {
            // $_SESSION['error'] = "";
            redirect_to("logIn_front.php?error=Wrongemailorpassword!");
        }
    }
    else {
        header("Location: logIn_front.php");
        exit();
    }

    $result;
    function emptyLogin($email, $pass) {
    if (empty($email) || empty($pass) ) {
        $result = true;
    }
    else {
        $result = false;
    }
    return $result;
    }


?>