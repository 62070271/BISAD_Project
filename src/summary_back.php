<?php
require_once('auth.php');
require_role('Financial');

// The date filter on the summary page sends its choice here, and this file
// sends the browser back to the summary page with that choice in the address.
// It prints nothing itself.
//
// Only the month and the day are passed on. The year box on the form is
// disabled, so browsers never send it, and the summary page always uses the
// current year.
$month = (isset($_GET['month']) && is_string($_GET['month'])) ? $_GET['month'] : null;
$day = (isset($_GET['date']) && is_string($_GET['date'])) ? $_GET['date'] : null;

if (isset($_GET['changeBtn']) && $month !== null && $day !== null) {
    // urlencode() keeps characters such as & and spaces from breaking the address.
    redirect_to("Summary_front.php?month=" . urlencode($month) . "&date=" . urlencode($day));
}

redirect_to("Summary_front.php");
