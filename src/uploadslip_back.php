<?php
require_once('auth.php');
require_role('Customer');
require_once('dbserver.php');
require_once('function.php');
    if (isset($_POST['cf'])){
        // The order id comes from the browser, so check it is this
        // customer's own order before remembering it.
        $requested_order_id = isset($_POST['order_id']) ? $_POST['order_id'] : null;
        if (!customer_owns_order($db_con, $requested_order_id)) {
            redirect_to("Profile&QR_Code.php");
        }
        $_SESSION['order_id']=$requested_order_id;
        header("Location:uploadslip_front.php");
    }
    if (isset($_POST['submit'])){
        $upload = isset($_FILES['pic']['name']) ? $_FILES['pic']['name'] : '';
        $soderid = isset($_SESSION['order_id']) ? $_SESSION['order_id'] : null;
        // Check again here: the slip is attached to the order id kept in the
        // session, and it must still be this customer's order.
        if (!customer_owns_order($db_con, $soderid)) {
            redirect_to("Profile&QR_Code.php");
        }
        if($upload != "")
        {
            $path = "images/";

            $type = strrchr($_FILES['pic']['name'], '.');

            date_default_timezone_set('Asia/Bangkok');
            $date = date("Ymd");

            $numrand = (mt_rand());
            $newName =  $date . $numrand . $type;
            $pathCopy = $path . $newName;
            $pathLink = 'images/' . $newName;

            move_uploaded_file($_FILES['pic']['tmp_name'], $pathCopy);

            $sql = "INSERT INTO SLIP_OF_PAYMENT (picture, time_stamp, order_id)
                    VALUES (?, ?, ?)";
            $result = db_query($db_con, $sql, 'ssi', $newName, $date, $soderid);

            $up_tk_st = "UPDATE ORDERS SET status='In_progress' WHERE order_id= ?";
            $result2 = db_query($db_con, $up_tk_st, 'i', $soderid);

            mysqli_close($db_con);

            if($result && $result2)
            {
                header("Location: Profile&QR_Code.php?msg=yourSlipHasBeenUpLoad");
            }
        }
    }

    
    // header('Location: uploadslip_front.php');
