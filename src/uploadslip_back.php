<?php
require_once('auth.php');
require_role('Customer');
require_once('dbserver.php');
require_once('function.php');

// "Confirm Purchase" on the order history page: remember which order the
// customer wants to pay for, then show the upload page.
if (isset($_POST['cf'])) {
    // The order id comes from the browser, so check it is this customer's
    // own order before remembering it.
    $requested_order_id = isset($_POST['order_id']) ? $_POST['order_id'] : null;
    if (!customer_owns_order($db_con, $requested_order_id)) {
        redirect_to("Profile&QR_Code.php");
    }
    $_SESSION['order_id'] = $requested_order_id;
    redirect_to("uploadslip_front.php");
}

// The upload form: save the slip for the order kept in the session.
if (isset($_POST['submit'])) {
    $order_id = isset($_SESSION['order_id']) ? $_SESSION['order_id'] : null;
    // Check again here: the slip is attached to the order id kept in the
    // session, and it must still be this customer's order.
    if (!customer_owns_order($db_con, $order_id)) {
        redirect_to("Profile&QR_Code.php");
    }
    // An order takes a slip only while it is unpaid. Checking here saves
    // storing a picture that would be thrown away a moment later.
    if (!customer_owns_order($db_con, $order_id, 'Unpaid')) {
        redirect_to("Profile&QR_Code.php?msg=orderNotUnpaid");
    }

    // save_uploaded_image() checks that the file really is a picture and
    // chooses the file name. It returns false for anything else.
    $new_name = save_uploaded_image(isset($_FILES['pic']) ? $_FILES['pic'] : null, "images/");
    if ($new_name === false) {
        redirect_to("uploadslip_front.php?error=invalidFile");
    }

    date_default_timezone_set('Asia/Bangkok');
    $date = date("Ymd");

    // An order takes one slip, and only while it is still unpaid. Without
    // this, a slip sent for an order that was already paid would put the
    // order back under review, and approving it would count the sale twice.
    // The check above is repeated here as part of the change itself, because
    // a second upload may have arrived in between. The status change and the
    // new slip row are saved together.
    mysqli_begin_transaction($db_con);
    if (!claim_unpaid_order($db_con, $order_id, 'In_progress')) {
        mysqli_rollback($db_con);
        unlink("images/" . $new_name);      // the picture just saved is not needed
        redirect_to("Profile&QR_Code.php?msg=orderNotUnpaid");
    }
    $sql = "INSERT INTO SLIP_OF_PAYMENT (picture, time_stamp, order_id)
            VALUES (?, ?, ?)";
    db_query($db_con, $sql, 'ssi', $new_name, $date, $order_id);
    mysqli_commit($db_con);

    redirect_to("Profile&QR_Code.php?msg=yourSlipHasBeenUpLoad");
}

// Opened on its own: there is nothing to do here.
redirect_to("Profile&QR_Code.php");
