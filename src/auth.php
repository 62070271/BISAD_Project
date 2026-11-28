<?php
    // Session and access-control helpers shared by every page.
    //
    // Include this file first, before anything is sent to the browser:
    // starting a session and redirecting both work by sending HTTP headers,
    // and headers can no longer be sent once the page body has started.

    if (session_status() === PHP_SESSION_NONE) {
        session_start();
    }

    // Make a value safe to print into a page: as text between tags, or inside
    // a quoted attribute such as value="...".
    //
    // It replaces the five characters HTML treats specially (< > & " ') with
    // harmless codes. Text that a user typed is then shown as text and can
    // never become a tag or a script (this attack is called XSS).
    // Wrap every value a page prints in it, for example:  echo h($name);
    //
    // ENT_QUOTES escapes both kinds of quote. ENT_SUBSTITUTE matters when the
    // text contains a byte that is not valid UTF-8: without it PHP returns an
    // empty string for the whole value; with it only the bad byte is replaced
    // by the "unknown character" mark and the rest is kept.
    function h($value) {
        return htmlspecialchars((string) $value, ENT_QUOTES | ENT_SUBSTITUTE, 'UTF-8');
    }

    // True when someone has logged in during this session.
    function is_logged_in() {
        return isset($_SESSION['email']);
    }

    // Role of the logged-in user: 'Customer', 'Financial' or 'Reception'.
    // Returns null when nobody is logged in.
    function current_role() {
        return isset($_SESSION['user_type']) ? $_SESSION['user_type'] : null;
    }

    // The page each role works from. An unknown role goes to the login page,
    // which is open to everyone, so a redirect can never loop.
    function home_page_for($role) {
        if ($role === 'Customer') {
            return 'index.php';
        }
        if ($role === 'Financial') {
            return 'prove.php';
        }
        if ($role === 'Reception') {
            return 'scanner.php';
        }
        return 'logIn_front.php';
    }

    // Send the browser to another page and stop running this one.
    // header() only asks the browser to go elsewhere; without exit() the rest
    // of the page would still run and still be sent.
    function redirect_to($url) {
        header("Location: $url");
        exit();
    }

    // End the session and go to the login page.
    function log_out() {
        $_SESSION = [];
        session_destroy();
        redirect_to('logIn_front.php');
    }

    // Every page's "Log out" link points back to the page itself with ?logout.
    function handle_logout_request() {
        if (isset($_GET['logout'])) {
            log_out();
        }
    }

    // Allow only the given roles to continue, for example:
    //     require_role('Financial');
    // A visitor who is not logged in goes to the login page. A logged-in user
    // with a different role goes to their own home page.
    function require_role(...$allowed_roles) {
        handle_logout_request();
        if (!is_logged_in()) {
            redirect_to('logIn_front.php');
        }
        if (!in_array(current_role(), $allowed_roles, true)) {
            redirect_to(home_page_for(current_role()));
        }
    }

    // For pages that visitors may see without logging in, such as the home
    // page. Logged-in users still need one of the given roles; others go to
    // their own home page.
    function allow_guests_and_role(...$allowed_roles) {
        handle_logout_request();
        if (is_logged_in() && !in_array(current_role(), $allowed_roles, true)) {
            redirect_to(home_page_for(current_role()));
        }
    }

    // ----------------------------------------------------------------------
    // Protection against forged requests (CSRF)
    //
    // A browser sends this site's session cookie with every request to the
    // site, including requests that a different site started. Without a
    // check, a page on another site could make a logged-in finance user's
    // browser approve a slip.
    //
    // The defence is a secret kept in the session. Every form prints it as a
    // hidden field, and a POST that does not bring it back is refused.
    // Another site cannot read the secret, so it cannot build the form.
    // ----------------------------------------------------------------------

    // This session's secret, created the first time it is needed.
    function csrf_token() {
        if (empty($_SESSION['csrf_token'])) {
            $_SESSION['csrf_token'] = bin2hex(random_bytes(32));
        }
        return $_SESSION['csrf_token'];
    }

    // The hidden form field that carries the secret. Print it inside a form.
    function csrf_field() {
        return "<input type='hidden' name='csrf_token' value='" . h(csrf_token()) . "'>";
    }

    // Stop the request unless it carries this session's secret.
    function require_csrf_token() {
        $sent = (isset($_POST['csrf_token']) && is_string($_POST['csrf_token'])) ? $_POST['csrf_token'] : '';
        // hash_equals() takes the same time whether the first or the last
        // character is wrong, so timing the answer reveals nothing.
        if (!hash_equals(csrf_token(), $sent)) {
            http_response_code(403);
            exit('This form has expired or was not sent from this site. Go back, reload the page and try again.');
        }
    }
