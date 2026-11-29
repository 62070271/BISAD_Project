<?php
    require_once('auth.php');
    require_once('dbserver.php');

    // REGISTER
    
    function emtyInput($f_name, $l_name, $Tel, $email, $password, $Repassword, $yob) {
      if (empty($f_name) || empty($l_name) || empty($Tel) || empty($email) || empty($password) || empty($Repassword) || empty($yob)) {
        $result = true;
      }
      else {
        $result = false;
      }
      return $result;
    }

    function validateEmail($email) {
      if (!filter_var($email, FILTER_VALIDATE_EMAIL)) {
        $result = true;
      }
      else {
        $result = false;
      }
      return $result;
    }

    function passwordCheck($password, $Repassword) {
      if($password !== $Repassword) {
        $result = true;
      }
      else {
        $result = false;
      }
      return $result;
    }

    function emailExit($db_con, $email) {
      $sql = "SELECT * FROM USER WHERE email = ?;";

      $resultData = db_query($db_con, $sql, 's', $email);
      if($row = mysqli_fetch_assoc($resultData)) {
        return $row;
      }
      else {
        $result = false;
        return $result;
      }
    }


    // Save an uploaded picture into $folder (for example "images/") and return
    // the new file name. Returns false when no file was sent, the file is
    // bigger than 10 MB, or it is not a JPEG, PNG, GIF or WebP picture.
    //
    // The type is read from the file's own contents with getimagesize(). The
    // name and type that arrive with the upload are chosen by the sender, so a
    // script can be sent as "slip.png" or as "slip.php" with type image/png.
    // The saved file gets an extension that matches its real type, which means
    // the web server will never run an upload as PHP.
    function save_uploaded_image($file, $folder) {
      $max_bytes = 10 * 1024 * 1024;
      $extensions = [
        IMAGETYPE_JPEG => '.jpg',
        IMAGETYPE_PNG  => '.png',
        IMAGETYPE_GIF  => '.gif',
        IMAGETYPE_WEBP => '.webp',
      ];

      if (!is_array($file) || !isset($file['error']) || $file['error'] !== UPLOAD_ERR_OK) {
        return false;
      }
      if (!is_uploaded_file($file['tmp_name']) || $file['size'] > $max_bytes) {
        return false;
      }

      // getimagesize() returns false for anything that is not a picture.
      $image_info = @getimagesize($file['tmp_name']);
      if ($image_info === false || !isset($extensions[$image_info[2]])) {
        return false;
      }

      date_default_timezone_set('Asia/Bangkok');
      $new_name = date("Ymd") . mt_rand() . $extensions[$image_info[2]];
      if (!move_uploaded_file($file['tmp_name'], $folder . $new_name)) {
        return false;
      }
      return $new_name;
    }


    // True when the order belongs to the logged-in customer.
    // Call this before acting on an order id that came from the browser,
    // because anyone can change the id in a request.
    // Pass $status to also require the order to be in that state, for example
    // customer_owns_order($db_con, $order_id, 'Unpaid').
    function customer_owns_order($db_con, $order_id, $status = null) {
      if (!is_plain_id($order_id)) {
        return false;
      }
      $sql = "SELECT status FROM ORDERS
              WHERE order_id = ?
              AND user_id IN (SELECT user_id FROM USER WHERE email = ?)";
      $order = mysqli_fetch_assoc(db_query($db_con, $sql, 'is', $order_id, $_SESSION['email']));
      return $order && ($status === null || $order['status'] === $status);
    }


    // True for an id written as a plain whole number, such as 12 or "12".
    // "12abc", "", null and arrays are refused. Without this check the
    // database would quietly read "12abc" as 12.
    function is_plain_id($value) {
      return (is_int($value) && $value >= 0) || (is_string($value) && ctype_digit($value));
    }


    // The most tickets of one type in one order. The booking form in
    // index.php allows the same (max="35").
    const MAX_TICKETS_PER_TYPE = 35;

    // A ticket quantity from the booking form as a whole number from 0 to
    // MAX_TICKETS_PER_TYPE, or false for anything else, such as "-5", "1e3",
    // "2.5" or "abc". An empty box counts as 0, as it always has.
    function ticket_quantity($value) {
      if ($value === '') {
        return 0;
      }
      if (!is_plain_id($value) || (int) $value > MAX_TICKETS_PER_TYPE) {
        return false;
      }
      return (int) $value;
    }

    // True for a visit date written as YYYY-MM-DD that is a real calendar
    // date from tomorrow onward, Bangkok time. The date picker on the home
    // page offers the same range.
    function is_bookable_date($value) {
      // Check the shape first: exactly four digits, a dash, two digits, a
      // dash, two digits, and nothing else. Anything else is refused before
      // it reaches the date parser, which on PHP 8 stops the whole page with
      // an error when the text contains a NUL byte. "\z" means the very end
      // of the text; "$" would also accept a newline after the last digit.
      if (!is_string($value) || !preg_match('/^\d{4}-\d{2}-\d{2}\z/', $value)) {
        return false;
      }
      $zone = new DateTimeZone('Asia/Bangkok');
      // "!" starts the time at midnight. Formatting the result again and
      // comparing catches dates PHP would otherwise roll over, such as
      // 2026-02-30 becoming 2026-03-02.
      $date = DateTime::createFromFormat('!Y-m-d', $value, $zone);
      if ($date === false || $date->format('Y-m-d') !== $value) {
        return false;
      }
      return $date >= new DateTime('tomorrow', $zone);
    }


    // Move the logged-in customer's own order from "Unpaid" to $new_status
    // ("In_progress" when a slip is uploaded, "Fail" when it is cancelled).
    // Returns false, and changes nothing, when the order is not theirs or is
    // no longer unpaid.
    //
    // The conditions are in the UPDATE itself, so the check and the change
    // happen as one step: of two requests arriving together, only one can
    // find the order still unpaid.
    function claim_unpaid_order($db_con, $order_id, $new_status) {
      if (!is_plain_id($order_id)) {
        return false;
      }
      $sql = "UPDATE ORDERS SET status = ?
              WHERE order_id = ? AND status = 'Unpaid'
              AND user_id IN (SELECT user_id FROM USER WHERE email = ?)";
      db_query($db_con, $sql, 'sis', $new_status, $order_id, $_SESSION['email']);
      return db_affected_rows() === 1;
    }


    function createUser($db_con, $f_name, $l_name, $Tel, $email, $password, $gender, $yob, $type, $user_imgdf) {

      $sql = "INSERT INTO USER (first_name, last_name, Tel, email, user_password, gender, year_of_birth, user_type, user_image) 
              VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?);";

      // Store a one-way hash of the password, never the password itself.
      // password_hash() mixes in a random salt, so two users with the same
      // password still get different hashes.
      $password_hash = password_hash($password, PASSWORD_DEFAULT);

      $result = db_query($db_con, $sql, 'sssssssss', $f_name, $l_name, $Tel, $email, $password_hash, $gender, $yob, $type, $user_imgdf);

      if($result) {

        // The new user is logged in straight away, so start from a new
        // session id (see logIn_back.php).
        session_regenerate_id(true);
        $_SESSION['email'] = $email;
        $_SESSION['user_name'] = $f_name . ' ' . $l_name;
        $_SESSION['user_image'] = $user_imgdf;
        $_SESSION['user_type'] = $type;
        redirect_to("index.php?status=loggedIn");
      }
      else{
        header("Location: reg_front.php?error=stmt_prepare_failed");
        exit();
      }

    }



    // Mark a slip as reviewed, but only if it is still waiting for review:
    // not reviewed before, and its order still "In_progress".
    // Returns the slip's order (order_id and user_id), or false.
    // Call it inside a transaction.
    function claim_pending_slip($db_con, $slip_id) {
      // The order and the customer come from the database, never from the
      // request, so a request cannot pair a slip with someone else's order.
      $sql = "SELECT O.order_id, O.user_id, O.booking_date, S.time_stamp
              FROM SLIP_OF_PAYMENT AS S
              INNER JOIN ORDERS AS O USING (order_id)
              WHERE S.slip_id = ?";
      $order = mysqli_fetch_assoc(db_query($db_con, $sql, 'i', $slip_id));
      if (!$order) {
        return false;
      }

      // A slip has to be sent before the visit date. auto_update_order_stutus()
      // fails the order of a late slip the next time a page is loaded, but a
      // request can arrive before that, so the same rule is applied here.
      // Otherwise a late slip could get a ticket and a sale just before its
      // order is failed. Both values are dates written as YYYY-MM-DD, which
      // compare correctly as text.
      if ($order['time_stamp'] >= $order['booking_date']) {
        return false;
      }

      // FOR UPDATE locks the order's row until the transaction ends. A second
      // request for the same order waits here, and when it continues it reads
      // the status the first one left behind, so it stops.
      // The order is locked before the slip because the automatic status
      // update (auto_update_order_stutus) also takes them in that order. Two
      // requests that lock the same rows in opposite orders can end up
      // waiting for each other for ever, which is called a deadlock.
      $sql = "SELECT status FROM ORDERS WHERE order_id = ? FOR UPDATE";
      $locked = mysqli_fetch_assoc(db_query($db_con, $sql, 'i', $order['order_id']));
      if (!$locked || $locked['status'] !== 'In_progress') {
        return false;
      }

      // "is_check = '0'" in the WHERE makes the UPDATE its own check: a slip
      // that was already reviewed changes 0 rows.
      $sql = "UPDATE SLIP_OF_PAYMENT SET is_check = '1' WHERE slip_id = ? AND is_check = '0'";
      db_query($db_con, $sql, 'i', $slip_id);
      if (db_affected_rows() !== 1) {
        return false;
      }
      return $order;
    }


    // Approve a payment slip: record the approval, create the ticket's QR
    // code, complete the order and add it to the daily summary.
    // Returns false when the slip was not waiting for review.
    //
    // The steps run inside a transaction, so they are saved together or not
    // at all. If one of them stops the page, the database undoes the others.
    function approve_slip($db_con, $slip_id) {
      mysqli_begin_transaction($db_con);

      $order = claim_pending_slip($db_con, $slip_id);
      if ($order === false) {
        mysqli_rollback($db_con);
        return false;
      }

      db_query($db_con, "INSERT INTO CONFIRM_SLIP (slip_id) VALUES (?)", 'i', $slip_id);
      $confirm_id = mysqli_insert_id($db_con);

      $done = createQRcode($slip_id, $order['order_id'], $order['user_id'], $db_con)
           && updateOrderStatus($order['order_id'], $db_con)
           && addToSummary($db_con, $confirm_id);

      if ($done) {
        mysqli_commit($db_con);
      } else {
        mysqli_rollback($db_con);
      }
      return $done;
    }


    // Reject a payment slip: mark it reviewed and fail its order.
    // Returns false when the slip was not waiting for review.
    function reject_slip($db_con, $slip_id) {
      mysqli_begin_transaction($db_con);

      $order = claim_pending_slip($db_con, $slip_id);
      if ($order === false) {
        mysqli_rollback($db_con);
        return false;
      }

      db_query($db_con, "UPDATE ORDERS SET status = 'Fail' WHERE order_id = ?", 'i', $order['order_id']);
      mysqli_commit($db_con);
      return true;
    }


    // CREATE QR CODES
    function createQRcode($slip_id, $order_id, $user_id, $db_con)
    {
      require_once('phpqrcode/qrlib.php');
        
      $sql = "SELECT *
              FROM USER AS U
              INNER JOIN ORDERS AS O
              USING (user_id)
              INNER JOIN SLIP_OF_PAYMENT AS S
              USING (order_id)
              INNER JOIN CONFIRM_SLIP AS C
              USING (slip_id)
              WHERE S.slip_id = ?
              AND O.order_id = ?;
              ";

        $result = db_query($db_con, $sql, 'ii', $slip_id, $order_id);
        $check_row = mysqli_num_rows($result);

        if($check_row > 0)
        {
            while($row = mysqli_fetch_assoc($result))
            {
                $confirm_id_use = $row['confirm_id'];
                $confirm_id = $row['confirm_id'] . ',';
                $order_id = $row['order_id'] . ',';
                $user_fname = $row['first_name'] . ',';
                $user_lname = $row['last_name'] . ',';
                $booking =  $row['booking_date'] . ',';
                $quntity = $row['total_quantity'];
            }
        }
        else
        {     
          return false;
        }


        $path = 'qrcodes/';
        $file = $path.uniqid().".png";
        $file_name = substr($file, 8);

        $txt = $confirm_id . $user_fname . $user_lname . $booking . $quntity;
        QRcode::png($txt, $file);

        $sql2 = "INSERT INTO QR_CODE (confirm_id, qrcode_status, qr_code, user_id) VALUES (?, '1', ?, ?);";

        $result2 = db_query($db_con, $sql2, 'isi', $confirm_id_use, $file_name, $user_id);

        if($result2){return true;}
    }



    function updateOrderStatus($order_id, $db_con)
    {
      $sql = "UPDATE ORDERS 
              SET status='Complete' 
              WHERE order_id=?;
              ";
      $result = db_query($db_con, $sql, 'i', $order_id);
      if($result){return true;}
      else{return false;}
    }





    // Add one approved order to the daily summary. $confirm_id is the
    // CONFIRM_SLIP row that approve_slip() has just created.
    function addToSummary($db_con, $confirm_id)
    {
      // GET ORDER DETAILS DATA WHEN APPROVE 
      $sql = "SELECT CS.confirm_id, O.booking_date, OT.ticket_id, SUM(OT.quantity) AS tk_type, O.total_price_and_vat, O.total_quantity
      FROM CONFIRM_SLIP AS CS
      INNER JOIN SLIP_OF_PAYMENT AS SP
      USING (slip_id)
      INNER JOIN ORDERS AS O
      USING (order_id)
      INNER JOIN ORDER_TICKET AS OT
      USING (order_id)
      GROUP BY CS.confirm_id, OT.ticket_id
      HAVING CS.confirm_id = ?
      ";

      $result2 = db_query($db_con, $sql, 'i', $confirm_id);
      $check_row = mysqli_num_rows($result2);

      $quantity_th_kid = 0;
      $quantity_th_ad = 0;
      $quantity_fk_kid = 0;
      $quantity_fk_ad = 0;

      if ($check_row > 0) 
      {
        while($row = mysqli_fetch_assoc($result2))
        {
        $booking_date = $row['booking_date'];
        $income = $row['total_price_and_vat'];
        $t_quantity = $row['total_quantity'];
      
        if ($row['ticket_id'] == 1) { $quantity_th_kid = $row['tk_type']; }
        else if ($row['ticket_id'] == 2) { $quantity_th_ad = $row['tk_type']; }
        else if ($row['ticket_id'] == 5) { $quantity_fk_kid = $row['tk_type']; }
        else if ($row['ticket_id'] == 6) { $quantity_fk_ad = $row['tk_type']; }

        }
      }
      else {echo '0 rows';}


      $insert = "INSERT INTO SUMMARY_ACCOUNT (confirm_id, income, date_booking, count_of_sale_ticket, count_thai_kid_ticket, count_thai_adult_ticket, count_foreigner_kid_ticket, count_foreigner_adult_ticket)
                  VALUES (?, ?, ?, ?, ?, ?, ?, ?);";
      $result3 = db_query($db_con, $insert, 'idsiiiii', $confirm_id, $income, $booking_date, $t_quantity, $quantity_th_kid, $quantity_th_ad, $quantity_fk_kid, $quantity_fk_ad);

      if($result2 && $result3)
      {
        return true;
      }
      else
      {
        return false;
      }
    }


    // UPDATE ORDER STATUS BY DATE
    function auto_update_order_stutus($db_con)
    {
      // FIND CURRENT DATE
      date_default_timezone_set('Asia/Bangkok');
      $current_date = date("Y-m-d");

      // UPDATE ORDER STATUS WHEN UPLOAD SLIP IN SAME DATE BOOKING DATE OR UPLOAD SLIP AFTER BOOKING DATE.
      // UPDATE ORDER STATUS WHEN DIDN'T UPLOAD SLIP UNTIL BOOKING DATE ARRIVED.
      // YOU SHOULD UPLOAD YOUR SLIP OF PAYMENT AS LATE 1 DAY BEFORE THE RESERVATION DATE.
      $sql = "UPDATE ORDERS AS O
              LEFT JOIN SLIP_OF_PAYMENT AS SP
              USING (order_id)
              SET O.status = 'Fail'
              WHERE SP.time_stamp >= O.booking_date OR (SP.slip_id IS NULL AND O.booking_date <= ?);
              ";
      db_query($db_con, $sql, 's', $current_date);
    }



    // AUTO UPDATE QR CODE STATUS ---> Profile and QR Code
    function auto_update_qr_status($db_con)
    {
      // FIND CURRENT DATE
      date_default_timezone_set('Asia/Bangkok');
      $current_date = date("Y-m-d");

      $sql = "UPDATE  QR_CODE AS Q
              INNER JOIN CONFIRM_SLIP AS CS
              USING (confirm_id)
              INNER JOIN SLIP_OF_PAYMENT AS SP
              USING (slip_id)
              INNER JOIN ORDERS AS O
              USING (order_id)
              SET Q.qrcode_status = '2'
              WHERE O.booking_date < ?
              AND Q.qrcode_status = '1'
      ;";
      db_query($db_con, $sql, 's', $current_date);
    }
?>