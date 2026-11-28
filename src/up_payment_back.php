<?php
require_once('auth.php');
require_role('Customer');

// The two buttons on the payment page come here.
// "Confirm Purchase" goes on to the slip upload page. The order it is for is
// already kept in the session, so nothing needs to be added to the address.
if (isset($_POST['upload_payment'])) {
    redirect_to("uploadslip_front.php");
}

// "Later", or this file opened on its own: back to the order history.
redirect_to("Profile&QR_Code.php");
