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
        $soderid = isset($_SESSION['order_id']) ? $_SESSION['order_id'] : null;
        // Check again here: the slip is attached to the order id kept in the
        // session, and it must still be this customer's order.
        if (!customer_owns_order($db_con, $soderid)) {
            redirect_to("Profile&QR_Code.php");
        }
        // save_uploaded_image() checks that the file really is a picture and
        // chooses the file name. It returns false for anything else.
        $newName = save_uploaded_image(isset($_FILES['pic']) ? $_FILES['pic'] : null, "images/");
        if($newName !== false)
        {
            date_default_timezone_set('Asia/Bangkok');
            $date = date("Ymd");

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
        else
        {
            redirect_to("uploadslip_front.php?error=invalidFile");
        }
    }

    
    // header('Location: uploadslip_front.php');
