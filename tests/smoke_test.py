"""End-to-end smoke test for the zoo ticket app.

It walks the three roles (customer, finance, reception) through the app over
HTTP, the way a browser would, and checks the redirects, the pages and the
database rows that result. Every page it fetches is also scanned for PHP
warnings and errors.

Run it against the Docker setup:

    docker compose up -d --build
    python tests/smoke_test.py --reset-db

WARNING: the test starts by importing database/schema.sql and
database/seed.sql again, which deletes everything in the database. That is why
the --reset-db flag is required. When every check passes, the test removes the
files it uploaded and imports the demo data once more. When something fails,
it leaves the data in place so you can look at it.

The test finds the app's address by asking Docker which port the web
container is published on, so it always talks to the same setup whose database
it resets.

Needs Python 3.8 or later. It uses only the standard library.
"""
import argparse
import datetime
import html.parser
import http.cookiejar
import os
import posixpath
import re
import ssl
import subprocess
import sys
import threading
import urllib.error
import urllib.parse
import urllib.request
import uuid

REPO = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
SRC = os.path.join(REPO, "src")
UPLOAD_FOLDERS = ("images", "user_images", "qrcodes")
# PHP prints "<b>Warning</b>: message in file on line N", or the same without
# the tags when html_errors is off.
PHP_MESSAGE = re.compile(r"(?:<b>)?(Warning|Notice|Fatal error|Deprecated|Parse error)(?:</b>)?:\s+(.{1,300}?) in \S+ on line", re.S)
PHP_SOURCE = re.compile(r"<\?php|\$_(SESSION|GET|POST|FILES)\[|function \w+\(\$\w+")
PHP_SCRIPT = b'<?php echo "EXECUTED ON SERVER: " . (6*7); ?>'
BACKSLASH = chr(92)
BANGKOK = datetime.timezone(datetime.timedelta(hours=7))   # the app uses Bangkok time

# Module-level state, filled in while the test runs.
base_url = ""       # set in main() from the port Docker publishes
results = []        # (passed, name, detail)
php_messages = []   # (page, message)


# --------------------------------------------------------------------------
# Helpers
# --------------------------------------------------------------------------

def check(name, passed, detail=""):
    """Record one check and print its result."""
    results.append((bool(passed), name, str(detail)))
    print(("  ok   " if passed else "  FAIL ") + name + (f"  [{detail}]" if detail and not passed else ""))


def compose(*args):
    """Run a `docker compose` command for this project."""
    try:
        return subprocess.run(["docker", "compose", *args], cwd=REPO, capture_output=True,
                              text=True, encoding="utf-8")
    except FileNotFoundError:
        sys.exit("The docker command was not found. Install Docker and start it first.")


def find_base_url():
    """Ask Docker where the web container is published, e.g. http://127.0.0.1:8080."""
    done = compose("port", "web", "80")
    if done.returncode != 0 or ":" not in done.stdout:
        sys.exit("The app is not running. Start it first with: docker compose up -d --build\n" + done.stderr.strip())
    # 127.0.0.1 rather than "localhost": on some systems "localhost" is tried
    # over IPv6 first, which adds a pause of a second or two to every request.
    return "http://127.0.0.1:" + done.stdout.strip().rsplit(":", 1)[1]


def wait_until_ready(seconds=60):
    """The web server starts after the database, so give it a moment."""
    deadline = datetime.datetime.now() + datetime.timedelta(seconds=seconds)
    while True:
        try:
            urllib.request.urlopen(base_url + "/logIn_front.php", timeout=5).close()
            return
        except OSError as error:
            if datetime.datetime.now() > deadline:
                sys.exit(f"The app at {base_url} did not answer within {seconds} seconds ({error}).")


def sql(query):
    """Run a query in the database container and return the rows as lists of strings."""
    done = compose("exec", "-T", "db", "mariadb", "-uroot", "-proot", "-N", "-B",
                   "--default-character-set=utf8mb4", "bisad_zoo", "-e", query)
    if done.returncode != 0:
        raise RuntimeError(done.stderr)
    return [line.split("\t") for line in done.stdout.strip().splitlines() if line]


def reset_database():
    """Import schema.sql and seed.sql again, as on the first start."""
    for script in ("schema.sql", "seed.sql"):
        done = compose("exec", "-T", "db", "sh", "-c",
                       f"mariadb -uroot -proot < /docker-entrypoint-initdb.d/{script}")
        if done.returncode != 0:
            raise RuntimeError(f"could not import {script}: {done.stderr}")


def uploaded_files():
    """Names of the files currently in the folders the app writes to."""
    return {(folder, name) for folder in UPLOAD_FOLDERS for name in os.listdir(os.path.join(SRC, folder))}


def page_text(html):
    """The visible text of a page, for error messages."""
    return re.sub(r"\s+", " ", re.sub(r"<[^>]+>", " ", html)).strip()


def csrf_token_in(page):
    """The secret token a page printed into its forms, or "" when it has none."""
    found = re.search(r"name='csrf_token' value='([0-9a-f]+)'", page)
    return found.group(1) if found else ""


def at_the_same_time(*actions):
    """Run the given functions together, each in its own thread, and return their results in order.

    An error inside a thread does not stop the program by itself: the thread
    just ends and its result stays empty. So errors are collected here and
    raised again afterwards. A check on "what the two requests did" must not
    pass when one of them never reached the server.
    """
    results_by_position = [None] * len(actions)
    errors = []

    def run(position, action):
        try:
            results_by_position[position] = action()
        except Exception as error:      # collected, then raised again below
            errors.append(error)

    threads = [threading.Thread(target=run, args=(position, action)) for position, action in enumerate(actions)]
    for thread in threads:
        thread.start()
    for thread in threads:
        thread.join()
    if errors:
        raise errors[0]
    return results_by_position


def goes_to(location, page):
    """True when a redirect points at the given page (ignoring the query string)."""
    return location.split("?")[0].strip().lstrip("/") == page


class NoRedirect(urllib.request.HTTPRedirectHandler):
    def redirect_request(self, *args, **kwargs):
        return None


class Browser:
    """One visitor with their own cookies. Redirects are returned, not followed."""

    def __init__(self, label):
        self.label = label
        self.jar = http.cookiejar.CookieJar()
        self.opener = urllib.request.build_opener(urllib.request.HTTPCookieProcessor(self.jar), NoRedirect)

    def edit_session(self, old, new):
        """Replace text in this visitor's session file on the server.

        For situations a browser cannot create on demand, such as a visit
        date that was picked yesterday and is today now. PHP keeps sessions as
        files in /tmp of the web container. The file is rewritten in place,
        so it keeps its owner and PHP can still read it.
        """
        session_id = next(cookie.value for cookie in self.jar if cookie.name == "PHPSESSID")
        path = f"/tmp/sess_{session_id}"
        content = compose("exec", "-T", "web", "cat", path).stdout
        if old not in content:
            raise RuntimeError(f"{old!r} is not in the session of {self.label}")
        done = subprocess.run(["docker", "compose", "exec", "-T", "web", "sh", "-c", f"cat > {path}"],
                              cwd=REPO, input=content.replace(old, new), text=True, encoding="utf-8", capture_output=True)
        if done.returncode != 0:
            raise RuntimeError(done.stderr)

    def request(self, path, data=None, files=None):
        """Send a request and return (status, redirect location, page body).

        `path` may carry a query string that is already in key=value&key=value
        form. Spaces and quotes in it are encoded here; "&", "=" and "%" are
        sent as they are.
        """
        url = base_url + "/" + urllib.parse.quote(path, safe="/?=&%.")
        headers, body = {}, None
        if files is not None:
            boundary = uuid.uuid4().hex
            parts = []
            for key, value in (data or {}).items():
                parts.append(f'--{boundary}\r\nContent-Disposition: form-data; name="{key}"\r\n\r\n{value}\r\n'.encode())
            for key, (filename, content, content_type) in files.items():
                parts.append(f'--{boundary}\r\nContent-Disposition: form-data; name="{key}"; filename="{filename}"\r\n'
                             f'Content-Type: {content_type}\r\n\r\n'.encode() + content + b"\r\n")
            parts.append(f"--{boundary}--\r\n".encode())
            body = b"".join(parts)
            headers["Content-Type"] = f"multipart/form-data; boundary={boundary}"
        elif data is not None:
            body = urllib.parse.urlencode(data).encode()
        try:
            response = self.opener.open(urllib.request.Request(url, data=body, headers=headers), timeout=30)
            status, response_headers, raw = response.status, response.headers, response.read()
        except urllib.error.HTTPError as error:
            status, response_headers, raw = error.code, error.headers, error.read()
        text = raw.decode("utf-8", errors="replace")
        page = f"{self.label} {path.split('?')[0]}"
        for kind, message in PHP_MESSAGE.findall(text):
            php_messages.append((page, f"{kind}: {page_text(message)[:200]}"))
        if status >= 500 or "Uncaught" in text or "Sorry, something went wrong" in text:
            php_messages.append((page, f"page failed with status {status}: " + page_text(text)[-300:]))
        # PHP code must run on the server, never be sent as text. This happens
        # when a "?>" ends a PHP block early, for example inside a // comment.
        if PHP_SOURCE.search(text):
            php_messages.append((page, "PHP source code was sent to the browser"))
        return status, response_headers.get("Location", ""), text

    def get(self, path):
        return self.request(path)

    def post(self, path, data, files=None):
        return self.request(path, data=data, files=files)

    def login(self, email, password):
        return self.post("logIn_back.php", {"email": email, "password": password, "submit": ""})

    def review_slip(self, slip_id, action, token=None):
        """Press Confirm ("approve") or Cancel ("reject") for a slip on the finance page.

        The form on that page carries a secret token. By default this reads
        the token from the page first, as a browser would have it. Pass a
        token to send a different one, or "" to send none.
        """
        if token is None:
            token = csrf_token_in(self.get("prove.php")[2])
            if not token:
                # The token is printed inside the forms of the slip list, so an
                # empty list (or a visitor who is not finance) has none.
                raise RuntimeError("prove.php printed no token to read. Pass token=... to review_slip().")
        return self.post("prove.php", {"csrf_token": token, "slip_id": slip_id, "action": action})

    def book(self, date, kids=0, adults=0, foreign_kids=0, foreign_adults=0):
        """Pick a visit date and submit the ticket form. Returns the redirect of the last step."""
        self.post("index_back.php", {"date": date, "pick_date": ""})
        self.get("index.php")   # the home page stores the ticket details in the session
        return self.post("index_back.php", {"type-card-1": kids, "type-card-2": adults,
                                            "type-card-3": foreign_kids, "type-card-4": foreign_adults, "payment": ""})


class LinkCollector(html.parser.HTMLParser):
    """Collects what a page points to, the way a browser reads it.

    Using a real HTML parser means text inside <script> blocks and HTML
    comments is ignored, attributes work with or without quotes, and
    &amp; in an address is decoded.
    """

    def __init__(self):
        super().__init__()
        self.local = set()      # files of this app: "prove.php", "Web_Image/logo.png"
        self.needed = set()     # outside scripts and style sheets the page cannot work without

    def handle_starttag(self, tag, attributes):
        attributes = dict(attributes)
        for name in ("href", "src", "action"):
            target = (attributes.get(name) or "").strip()
            if target.startswith(("http://", "https://")):
                is_style_sheet = tag == "link" and "stylesheet" in (attributes.get("rel") or "").lower()
                if tag == "script" or is_style_sheet:
                    self.needed.add(target)
            elif target and not target.startswith(("#", "?", "//", "mailto:", "javascript:", "data:")):
                # Drop the query string, decode %20 and the like, and read a
                # backslash as a slash, as browsers do.
                file_part = urllib.parse.unquote(target.split("?")[0].split("#")[0]).replace(BACKSLASH, "/")
                self.local.add(file_part)


def references(page):
    """Return (files of this app the page links to, outside scripts and style sheets it loads)."""
    collector = LinkCollector()
    collector.feed(page)
    return collector.local, collector.needed


def can_download(url):
    """Return (True, 200) when the address serves a file, else (False, reason)."""
    request = urllib.request.Request(url, headers={"User-Agent": "Mozilla/5.0 (smoke test)"})
    # Try with normal certificate checking first. Some Python installs cannot
    # verify every site's certificate even though browsers can. This check is
    # only about whether the file is still there, so it then tries once more
    # without verifying the certificate.
    unverified = ssl.create_default_context()
    unverified.check_hostname = False
    unverified.verify_mode = ssl.CERT_NONE
    for context in (None, unverified):
        try:
            with urllib.request.urlopen(request, timeout=30, context=context) as response:
                kind = response.headers.get("Content-Type", "")
                if response.status != 200:
                    return False, response.status
                if "text/html" in kind:
                    return False, "the address answered with a web page, not the file"
                return True, 200
        except urllib.error.URLError as error:
            if not isinstance(error.reason, ssl.SSLCertVerificationError):
                return False, error
        except OSError as error:
            return False, error
    return False, "certificate could not be verified"


def exists_with_same_case(relative_path):
    """True when the file exists under src/ with exactly this spelling.

    Windows and macOS find "summary_front.php" even when the file is called
    "Summary_front.php"; Linux does not. Comparing each part of the path with
    the real directory listing gives the Linux answer on every system.
    """
    normal = posixpath.normpath("/" + relative_path).lstrip("/")     # resolves "a/../b" and stays inside src/
    folder = SRC
    for part in [p for p in normal.split("/") if p]:
        if not os.path.isdir(folder) or part not in os.listdir(folder):
            return False
        folder = os.path.join(folder, part)
    # "index.php/" asks for a folder, which a file is not.
    return os.path.isdir(folder) if relative_path.endswith("/") else True


def upload(filename, content, content_type="image/png"):
    return {"pic": (filename, content, content_type)}


# --------------------------------------------------------------------------
# The test, one section per part of the app
# --------------------------------------------------------------------------

def test_guests(tomorrow):
    print("-- visitors who are not logged in")
    guest = Browser("guest")
    status, _, body = guest.get("index.php")
    check("guest sees the home page", status == 200 and "Log In" in body)
    for page in ["prove.php", "Summary_front.php", "summary_back.php?changeBtn=1&year=2000&month=01&date=01",
                 "scanner.php", "Profile&QR_Code.php", "Editprofile.php", "up_payment.php",
                 "uploadslip_front.php", "up_payment_back.php", "uploadslip_back.php"]:
        status, location, _ = guest.get(page)
        check(f"guest is sent to log in from {page.split('?')[0]}",
              status == 302 and goes_to(location, "logIn_front.php"), f"{status} {location}")
    status, location, _ = guest.post("index_back.php", {"date": tomorrow, "pick_date": ""})
    check("guest booking is sent to log in", status == 302 and goes_to(location, "logIn_front.php"), f"{status} {location}")
    for page in ["logIn_front.php", "reg_front.php"]:
        status, _, _ = guest.get(page)
        check(f"guest can open {page}", status == 200)


def test_login():
    print("-- log in")
    guest = Browser("guest")
    for name, email, password in [("wrong password", "customer@example.com", "wrong-password"),
                                  ("unknown email", "nobody@example.com", "demo1234"),
                                  ("SQL injection in log in", "customer@example.com' OR '1'='1", "x' OR '1'='1"),
                                  ("empty log in", "", "")]:
        status, location, _ = guest.login(email, password)
        check(f"{name} is rejected", status == 302 and goes_to(location, "logIn_front.php"), f"{status} {location}")

    customer = Browser("customer")
    status, location, _ = customer.login("customer@example.com", "demo1234")
    check("customer logs in with the demo password", status == 302 and goes_to(location, "index.php"), f"{status} {location}")
    status, _, body = customer.get("index.php")
    check("customer home page shows the profile menu", status == 200 and "Log out" in body)
    for page in ["prove.php", "Summary_front.php", "scanner.php"]:
        status, location, _ = customer.get(page)
        check(f"customer is sent home from {page}", status == 302 and goes_to(location, "index.php"), f"{status} {location}")
    return customer


def test_sign_up():
    print("-- sign-up")
    newcomer = Browser("newcomer")
    form = {"f_name": "Pat", "l_name": "O'Brien", "Tel": "0811111111", "email": "pat@example.com",
            "password": "s3cret!pw", "pwdRepeat": "s3cret!pw", "yfb": "1999", "gender": "Female", "submit": ""}
    status, location, _ = newcomer.post("reg_back.php", form)
    check("sign-up with an apostrophe in the name succeeds", status == 302 and goes_to(location, "index.php"), f"{status} {location}")
    row = sql("SELECT last_name, user_type, user_password FROM USER WHERE email='pat@example.com'")
    check("new account is stored with a hashed password",
          bool(row) and row[0][0] == "O'Brien" and row[0][1] == "Customer" and row[0][2].startswith("$2y$") and len(row[0][2]) == 60, row)
    status, _, body = newcomer.get("index.php")
    check("new account is logged in straight away", status == 200 and "Log out" in body)
    status, location, _ = Browser("duplicate").post("reg_back.php", form)
    check("duplicate email is rejected", status == 302 and "error" in location, f"{status} {location}")
    status, location, _ = Browser("newcomer again").login("pat@example.com", "s3cret!pw")
    check("new account can log in again", status == 302 and goes_to(location, "index.php"), f"{status} {location}")
    return newcomer


def test_booking(customer, tomorrow):
    print("-- booking")
    status, location, _ = customer.post("index_back.php", {"date": tomorrow, "pick_date": ""})
    check("picking a date returns to the home page", status == 302 and goes_to(location, "index.php"), f"{status} {location}")
    status, _, body = customer.get("index.php?status_date=Selected days ago")
    check("ticket form is shown", status == 200 and "type-card-1" in body)
    status, location, _ = customer.post("index_back.php", {"type-card-1": "2", "type-card-2": "1", "type-card-3": "0", "type-card-4": "1", "payment": ""})
    check("booking goes to the payment page", status == 302 and goes_to(location, "up_payment.php"), f"{status} {location}")
    order = sql("SELECT order_id, booking_date, total_price, total_price_and_vat, total_quantity, status, user_id FROM ORDERS ORDER BY order_id DESC LIMIT 1")
    check("order row is correct (2 kids + 1 adult + 1 foreign adult = 460, 492.20 with VAT)",
          bool(order) and order[0][1:] == [tomorrow, "460.00", "492.20", "4", "Unpaid", "1"], order)
    order_id = order[0][0] if order else "0"
    lines = sql(f"SELECT ticket_id, quantity FROM ORDER_TICKET WHERE order_id={order_id} ORDER BY ticket_id")
    check("order lines are correct", lines == [["1", "2"], ["2", "1"], ["6", "1"]], lines)
    status, _, body = customer.get(location.lstrip("/"))
    check("payment page shows the total", status == 200 and "492.2" in body, page_text(body)[-300:])
    status, location, _ = customer.post("up_payment_back.php", {"upload_payment": ""})
    check("confirm purchase goes to the upload page", status == 302 and goes_to(location, "uploadslip_front.php"), f"{status} {location}")
    status, _, body = customer.get("uploadslip_front.php")
    check("upload page opens", status == 200 and 'name="pic"' in body)
    return order_id


def test_ownership(newcomer, order_id, picture):
    print("-- one customer acting on another customer's order")

    def order_status():
        return sql(f"SELECT status FROM ORDERS WHERE order_id={order_id}")

    # First make sure the second customer's session works, so the checks
    # below cannot pass just because the requests were turned away at log in.
    status, _, body = newcomer.get("Profile&QR_Code.php")
    check("the other customer can open their own history page", status == 200 and "History" in body, status)
    status, location, _ = newcomer.post("Profile&QR_Code.php", {"order_id": order_id, "cp": ""})
    check("another customer cannot cancel the order", status == 200 and order_status() == [["Unpaid"]], f"{status} {location}")
    status, location, _ = newcomer.post("uploadslip_back.php", {"order_id": order_id, "cf": ""})
    check("another customer cannot pick the order for a slip", status == 302 and goes_to(location, "Profile&QR_Code.php"), f"{status} {location}")
    status, location, _ = newcomer.post("uploadslip_back.php", {"submit": "Upload"}, files=upload("slip.png", picture))
    check("a customer with no order of their own cannot upload a slip",
          status == 302 and goes_to(location, "Profile&QR_Code.php") and sql("SELECT COUNT(*) FROM SLIP_OF_PAYMENT") == [["0"]], f"{status} {location}")
    status, location, _ = newcomer.post("Profile&QR_Code.php", {"order_id": f"{order_id} OR 1=1", "cp": ""})
    check("SQL injection in the cancel form changes nothing", status == 200 and order_status() == [["Unpaid"]], f"{status} {location}")


def test_upload_checks(customer, order_id):
    print("-- files that are not pictures")
    files_before = uploaded_files()
    for label, filename, content in [("a PHP script", "slip.php", PHP_SCRIPT), ("a PHP script named .png", "slip.png", PHP_SCRIPT),
                                     ("a text file", "notes.txt", b"hello"), ("an empty file", "empty.png", b"")]:
        status, location, _ = customer.post("uploadslip_back.php", {"submit": "Upload"}, files=upload(filename, content))
        check(f"slip upload rejects {label}",
              status == 302 and goes_to(location, "uploadslip_front.php") and "invalidFile" in location
              and sql("SELECT COUNT(*) FROM SLIP_OF_PAYMENT") == [["0"]], f"{status} {location}")
    status, location, _ = customer.post("uploadslip_back.php", {"submit": "Upload"})
    check("slip upload rejects a request with no file",
          status == 302 and "invalidFile" in location and sql("SELECT COUNT(*) FROM SLIP_OF_PAYMENT") == [["0"]], f"{status} {location}")
    check("order is still unpaid after rejected uploads", sql(f"SELECT status FROM ORDERS WHERE order_id={order_id}") == [["Unpaid"]])
    check("rejected uploads left no file on the server", uploaded_files() == files_before, uploaded_files() - files_before)
    status, _, body = customer.get("uploadslip_front.php?error=invalidFile")
    check("upload page explains the rejection", status == 200 and "Please upload a JPEG" in body)
    # Put a script straight into each upload folder, as if one had got past
    # the checks, and make sure the web server refuses to run it.
    for folder in ("images", "user_images"):
        name = f"probe_{uuid.uuid4().hex}.php"
        probe = os.path.join(SRC, folder, name)
        try:
            with open(probe, "xb") as handle:      # "x": never overwrite an existing file
                handle.write(PHP_SCRIPT)
            status, _, body = Browser("anyone").get(f"{folder}/{name}")
        finally:
            if os.path.exists(probe):
                os.remove(probe)
        check(f"a PHP file placed in {folder}/ is not served or run", status == 403 and "EXECUTED" not in body, f"{status} {body[:60]!r}")


def test_slip_upload(customer, order_id, picture):
    print("-- slip upload")
    status, location, _ = customer.post("uploadslip_back.php", {"submit": "Upload"}, files=upload("holiday.php", picture, "application/x-php"))
    check("slip upload goes back to the history page", status == 302 and goes_to(location, "Profile&QR_Code.php"), f"{status} {location}")
    slip = sql("SELECT slip_id, picture, is_check, order_id FROM SLIP_OF_PAYMENT ORDER BY slip_id DESC LIMIT 1")
    check("slip row is saved for the order", bool(slip) and slip[0][2] == "0" and slip[0][3] == order_id, slip)
    check("a real picture sent with a .php name is saved as .png", bool(slip) and slip[0][1].endswith(".png"), slip)
    if slip:
        status, _, _ = customer.get("images/" + slip[0][1])
        check("the saved slip image can be opened", status == 200, status)
    check("order is under review", sql(f"SELECT status FROM ORDERS WHERE order_id={order_id}") == [["In_progress"]])
    status, _, body = customer.get("Profile&QR_Code.php")
    check("history page lists the order as under review", status == 200 and f"Order ID: {order_id}" in body and "In_progress" in body)
    return slip[0] if slip else ["0", "?", "0", "0"]


def test_booking_limits(customer, today, tomorrow):
    print("-- booking limits are checked on the server")
    # The form limits these in the browser. Requests sent without the form
    # must be refused just the same, and must not create an order.
    def order_count():
        return sql("SELECT COUNT(*) FROM ORDERS")[0][0]

    customer.post("index_back.php", {"date": tomorrow, "pick_date": ""})
    customer.get("index.php")
    before = order_count()
    for label, value in [("a negative number", "-5"), ("a number written with an exponent", "1e3"),
                         ("a fraction", "2.5"), ("more than 35", "36"), ("text", "abc")]:
        status, location, _ = customer.post("index_back.php", {"type-card-1": value, "type-card-2": "1",
                                                                "type-card-3": "0", "type-card-4": "0", "payment": ""})
        check(f"a ticket quantity that is {label} is refused",
              status == 302 and "whole number of tickets" in location and order_count() == before, f"{status} {location}")
    status, location, _ = customer.post("index_back.php", {"type-card-1[]": "1", "type-card-2": "1", "payment": ""})
    check("a ticket quantity sent as a list is refused", status == 302 and "whole number" in location and order_count() == before, f"{status} {location}")
    status, _, body = customer.get("index.php?error=Please enter a whole number of tickets from 0 to 35.&status_date=x")
    check("the home page explains the quantity limit", status == 200 and "alert('Please enter a whole number of tickets from 0 to 35.')" in body)

    for label, value in [("today", today), ("in the past", "2020-01-01"), ("not a real date", "2026-02-30"),
                         ("in another format", "30/12/2030"), ("with a NUL byte at the end", f"{tomorrow}\0"),
                         ("with a newline at the end", f"{tomorrow}\n")]:
        status, location, _ = customer.post("index_back.php", {"date": value, "pick_date": ""})
        check(f"a visit date {label} is refused", status == 302 and "from tomorrow onward" in location, f"{status} {location}")
    status, _, body = customer.get("index.php?error=Please pick a date from tomorrow onward.")
    check("the home page explains the date limit", status == 200 and "alert('Please pick a date from tomorrow onward.')" in body)

    newcomer = Browser("customer with an old date")
    newcomer.login("pat@example.com", "s3cret!pw")
    status, location, _ = newcomer.post("index_back.php", {"type-card-1": "1", "payment": ""})
    check("booking without picking a date is refused", status == 302 and "pick date" in location and order_count() == before, f"{status} {location}")

    # A visit date that was valid when picked but is not any more: picked
    # yesterday for "tomorrow", which is today now. A browser cannot wait a
    # day, so the date kept in the session is changed on the server.
    newcomer.post("index_back.php", {"date": tomorrow, "pick_date": ""})
    newcomer.get("index.php")
    newcomer.edit_session(f'"{tomorrow}"', f'"{today}"')     # same length, so PHP still reads the session
    status, location, _ = newcomer.post("index_back.php", {"type-card-1": "1", "type-card-2": "0",
                                                            "type-card-3": "0", "type-card-4": "0", "payment": ""})
    check("a picked date that has become today is refused at payment",
          status == 302 and "pick date" in location and order_count() == before, f"{status} {location}")

    status, location, _ = customer.post("index_back.php", {"type-card-1": "35", "type-card-2": "0", "type-card-3": "0", "type-card-4": "0", "payment": ""})
    check("the largest allowed quantity, 35, is accepted", status == 302 and goes_to(location, "up_payment.php")
          and sql("SELECT total_quantity FROM ORDERS ORDER BY order_id DESC LIMIT 1") == [["35"]], f"{status} {location}")
    customer.post("up_payment_back.php", {"back_payment": ""})


def test_pay_later_and_cancel(customer, first_order_id, tomorrow):
    print("-- second order: pay later, then cancel")
    customer.book(tomorrow, kids=1)
    second = sql("SELECT order_id FROM ORDERS ORDER BY order_id DESC LIMIT 1")[0][0]
    check("a second order was created", second != first_order_id, second)
    status, location, _ = customer.post("up_payment_back.php", {"back_payment": ""})
    check("'Later' goes to the history page", status == 302 and goes_to(location, "Profile&QR_Code.php"), f"{status} {location}")
    status, _, body = customer.get("Profile&QR_Code.php")
    check("unpaid order shows its total with two decimals (32.10)", "32.10" in body)
    status, location, _ = customer.post("Profile&QR_Code.php", {"order_id": second, "cp": ""})
    check("customer can cancel their own unpaid order", sql(f"SELECT status FROM ORDERS WHERE order_id={second}") == [["Fail"]], f"{status} {location}")


def test_finance(customer, order_id, slip, tomorrow, picture):
    print("-- finance")
    slip_id, slip_picture = slip[0], slip[1]

    def still_waiting():
        return (sql(f"SELECT status FROM ORDERS WHERE order_id={order_id}") == [["In_progress"]]
                and sql(f"SELECT is_check FROM SLIP_OF_PAYMENT WHERE slip_id={slip_id}") == [["0"]]
                and sql("SELECT COUNT(*) FROM CONFIRM_SLIP") == [["0"]])

    # These two are turned away because of who they are, before the token is
    # even looked at, so no token is sent.
    status, location, _ = Browser("guest").review_slip(slip_id, "approve", token="")
    check("a visitor who is not logged in cannot approve the slip",
          status == 302 and goes_to(location, "logIn_front.php") and still_waiting(), f"{status} {location}")
    status, location, _ = customer.review_slip(slip_id, "approve", token="")
    check("a customer cannot approve their own slip",
          status == 302 and goes_to(location, "index.php") and still_waiting(), f"{status} {location}")

    finance = Browser("finance")
    status, location, _ = finance.login("financial@example.com", "demo1234")
    check("finance user logs in", status == 302 and goes_to(location, "index.php"), f"{status} {location}")
    status, location, _ = finance.get("index.php")
    check("finance user is sent to the slip page", status == 302 and goes_to(location, "prove.php"), f"{status} {location}")
    status, _, body = finance.get("prove.php")
    check("slip page lists the slip with a two-decimal total", status == 200 and "492.20" in body and slip_picture in body)
    status, location, _ = finance.get("scanner.php")
    check("finance user is sent away from the scanner", status == 302 and goes_to(location, "prove.php"), f"{status} {location}")

    # Approving changes data, so it must be a POST that carries the secret
    # token the page printed into its form. Everything else is refused.
    status, _, body = finance.get(f"prove.php?status=Confirm&slipID={slip_id}&orderID={order_id}&userID=1")
    check("the old approval link no longer approves anything", status == 200 and still_waiting(), status)
    token = csrf_token_in(body)
    check("the slip page prints a secret token into its forms", len(token) == 64, token)
    status, _, _ = finance.review_slip(slip_id, "approve", token="")
    check("approving without the token is refused", status == 403 and still_waiting(), status)
    status, _, _ = finance.review_slip(slip_id, "approve", token="0" * 64)
    check("approving with a made-up token is refused", status == 403 and still_waiting(), status)
    other_session = Browser("finance in another browser")
    other_session.login("financial@example.com", "demo1234")
    other_token = csrf_token_in(other_session.get("prove.php")[2])
    status, _, _ = finance.review_slip(slip_id, "approve", token=other_token)
    check("approving with another session's token is refused", status == 403 and other_token != token and still_waiting(), status)
    for label, wrong_slip, wrong_action in [("an unknown slip", "999999", "approve"), ("an unknown action", slip_id, "delete"),
                                            ("a slip id that is not a whole number", f"{slip_id}abc", "approve")]:
        status, location, _ = finance.review_slip(wrong_slip, wrong_action, token=token)
        check(f"a request for {label} changes nothing", status == 302 and "notPending" in location and still_waiting(), f"{status} {location}")

    status, location, _ = finance.review_slip(slip_id, "approve", token=token)
    check("approving the slip redirects back", status == 302 and location == "prove.php", f"{status} {location}")
    check("order is complete", sql(f"SELECT status FROM ORDERS WHERE order_id={order_id}") == [["Complete"]])
    confirm = sql(f"SELECT confirm_id FROM CONFIRM_SLIP WHERE slip_id={slip_id}")
    check("one confirmation row exists", len(confirm) == 1, confirm)

    def approved_once():
        return (sql(f"SELECT COUNT(*) FROM CONFIRM_SLIP WHERE slip_id={slip_id}") == [["1"]]
                and sql("SELECT COUNT(*) FROM QR_CODE") == [["1"]] and sql("SELECT COUNT(*) FROM SUMMARY_ACCOUNT") == [["1"]]
                and sql(f"SELECT status FROM ORDERS WHERE order_id={order_id}") == [["Complete"]])

    status, location, _ = finance.review_slip(slip_id, "approve", token=token)
    check("approving the same slip again does nothing", status == 302 and "notPending" in location and approved_once(), f"{status} {location}")
    status, location, _ = finance.review_slip(slip_id, "reject", token=token)
    check("an approved slip cannot be rejected afterwards", status == 302 and "notPending" in location and approved_once(), f"{status} {location}")
    status, _, body = finance.get("prove.php?msg=notPending")
    check("the slip page explains that a slip was already handled", status == 200 and "no longer waiting for review" in body)

    print("-- an order is paid for and approved once")
    # The history page only offers "Cancel" and "Confirm Purchase" for unpaid
    # orders, but a request can be sent without the page. The order below is
    # already paid and approved.
    files_before = uploaded_files()
    status, _, _ = customer.post("Profile&QR_Code.php", {"order_id": order_id, "cp": ""})
    check("a paid order cannot be cancelled by the customer", status == 200 and approved_once(), status)
    customer.post("uploadslip_back.php", {"order_id": order_id, "cf": ""})
    status, location, _ = customer.post("uploadslip_back.php", {"submit": "Upload"}, files=upload("again.png", picture))
    check("a second slip for a paid order is refused",
          status == 302 and "orderNotUnpaid" in location and approved_once()
          and sql(f"SELECT COUNT(*) FROM SLIP_OF_PAYMENT WHERE order_id={order_id}") == [["1"]], f"{status} {location}")
    check("the refused slip's picture was not kept", uploaded_files() == files_before, uploaded_files() - files_before)
    status, _, body = customer.get("Profile&QR_Code.php?msg=orderNotUnpaid")
    check("the history page explains why the slip was not saved", status == 200 and "not waiting for payment" in body)

    # A slip that cannot be reviewed any more (here: a stray one for the paid
    # order, put straight into the database) is not listed and cannot be
    # approved.
    sql(f"INSERT INTO SLIP_OF_PAYMENT (picture, time_stamp, order_id) VALUES ('stray.png', '2026-01-01', {order_id})")
    stray = sql("SELECT slip_id FROM SLIP_OF_PAYMENT WHERE picture='stray.png'")[0][0]
    status, _, body = finance.get("prove.php")
    check("the slip page does not list a slip whose order is already complete", status == 200 and "stray.png" not in body)
    status, location, _ = finance.review_slip(stray, "approve", token=token)
    check("a second slip cannot approve an order twice", status == 302 and "notPending" in location and approved_once(), f"{status} {location}")
    sql(f"DELETE FROM SLIP_OF_PAYMENT WHERE slip_id={stray}")

    # The app's rule is that a slip must be sent before the visit date. A slip
    # dated on the visit date fails its order the next time a page is loaded.
    # Approving it first, with no page load in between, must not issue a
    # ticket. (The date is changed in the database to make the slip late.)
    customer.book(tomorrow, kids=1)
    customer.post("up_payment_back.php", {"upload_payment": ""})
    customer.post("uploadslip_back.php", {"submit": "Upload"}, files=upload("late.png", picture))
    late = sql("SELECT slip_id, order_id FROM SLIP_OF_PAYMENT ORDER BY slip_id DESC LIMIT 1")[0]
    sql(f"UPDATE SLIP_OF_PAYMENT SET time_stamp = (SELECT booking_date FROM ORDERS WHERE order_id={late[1]}) WHERE slip_id={late[0]}")
    status, location, _ = finance.review_slip(late[0], "approve", token=token)
    check("a slip sent on the visit date cannot be approved",
          status == 302 and "notPending" in location
          and sql(f"SELECT COUNT(*) FROM CONFIRM_SLIP WHERE slip_id={late[0]}") == [["0"]]
          and sql(f"SELECT status FROM ORDERS WHERE order_id={late[1]}") != [["Complete"]], f"{status} {location}")
    finance.get("prove.php")
    check("the late slip's order is failed when the slip page is next loaded",
          sql(f"SELECT status FROM ORDERS WHERE order_id={late[1]}") == [["Fail"]] and approved_once())
    confirm_id = confirm[0][0] if confirm else "0"
    qr = sql(f"SELECT qr_code, qrcode_status, user_id FROM QR_CODE WHERE confirm_id={confirm_id}")
    check("QR code row is created as valid", len(qr) == 1 and qr[0][1] == "1" and qr[0][2] == "1", qr)
    summary = sql("SELECT date_booking, income, count_of_sale_ticket, count_thai_kid_ticket, count_thai_adult_ticket, "
                  f"count_foreigner_kid_ticket, count_foreigner_adult_ticket FROM SUMMARY_ACCOUNT WHERE confirm_id={confirm_id}")
    check("summary row is correct", summary == [[tomorrow, "492.20", "4", "2", "1", "0", "1"]], summary)
    qr_file = qr[0][0] if qr else "missing.png"
    status, _, _ = finance.get("qrcodes/" + qr_file)
    check("QR image file was written", status == 200, f"{status} qrcodes/{qr_file}")

    year, month, day = tomorrow.split("-")
    status, location, _ = finance.get(f"summary_back.php?year={year}&month={month}&date={day}&changeBtn=")
    check("summary date filter redirects to the summary page", status == 302 and location.lower().startswith("summary_front.php"), f"{status} {location}")
    status, _, body = finance.get(f"Summary_front.php?year={year}&month={month}&date={day}")
    check("summary page shows the income with two decimals", status == 200 and "492.20" in body)
    # The same page as the check above, which did show 492.20, but for a date
    # with no sales and with an injection attempt added to it.
    status, _, body = finance.get("Summary_front.php?year=2000&month=01&date=01' OR '1'='1")
    check("SQL injection in the summary filter shows nothing", status == 200 and "492.20" not in body)

    print("-- third order: slip rejected")
    customer.book(tomorrow, adults=2)
    customer.post("up_payment_back.php", {"upload_payment": ""})
    customer.post("uploadslip_back.php", {"submit": "Upload"}, files=upload("slip2.png", picture))
    third = sql("SELECT slip_id, order_id FROM SLIP_OF_PAYMENT ORDER BY slip_id DESC LIMIT 1")[0]
    check("a third order and slip were created", third[0] != slip_id and third[1] != order_id, third)
    status, _, _ = finance.get(f"prove.php?status=ConfirmDeny&slipID={third[0]}&orderID={third[1]}")
    check("the old rejection link no longer rejects anything", sql(f"SELECT status FROM ORDERS WHERE order_id={third[1]}") == [["In_progress"]], status)
    status, location, _ = finance.review_slip(third[0], "reject")
    check("rejecting a slip fails the order",
          status == 302 and location == "prove.php" and sql(f"SELECT status FROM ORDERS WHERE order_id={third[1]}") == [["Fail"]], f"{status} {location}")
    # The list is empty now, so the page prints no form to read the token
    # from. The token belongs to the session, so the earlier one still works.
    status, location, _ = finance.review_slip(third[0], "approve", token=token)
    check("a rejected slip cannot be approved afterwards",
          status == 302 and "notPending" in location and sql(f"SELECT status FROM ORDERS WHERE order_id={third[1]}") == [["Fail"]]
          and sql(f"SELECT COUNT(*) FROM CONFIRM_SLIP WHERE slip_id={third[0]}") == [["0"]], f"{status} {location}")

    print("-- two requests arriving at the same moment")
    # Two finance users press Confirm on the same slip together, several
    # times over. Each uses their own session, so the server can handle the
    # two requests side by side. Whether they truly overlap is up to timing,
    # so this cannot prove the locking is right. It does show that the result
    # is correct every time: one approval, one QR code, one summary row.
    second_finance = Browser("second finance user")
    second_finance.login("financial@example.com", "demo1234")
    wrong_rounds = []
    for round_number in range(4):
        customer.book(tomorrow, kids=1)
        customer.post("up_payment_back.php", {"upload_payment": ""})
        customer.post("uploadslip_back.php", {"submit": "Upload"}, files=upload("slip3.png", picture))
        fourth = sql("SELECT slip_id, order_id FROM SLIP_OF_PAYMENT ORDER BY slip_id DESC LIMIT 1")[0]
        tokens = [csrf_token_in(browser.get("prove.php")[2]) for browser in (finance, second_finance)]
        answers = at_the_same_time(lambda: finance.review_slip(fourth[0], "approve", token=tokens[0]),
                                   lambda: second_finance.review_slip(fourth[0], "approve", token=tokens[1]))
        rows = sql(f"SELECT (SELECT COUNT(*) FROM CONFIRM_SLIP WHERE slip_id={fourth[0]}), "
                   f"(SELECT COUNT(*) FROM QR_CODE Q JOIN CONFIRM_SLIP C USING (confirm_id) WHERE C.slip_id={fourth[0]}), "
                   f"(SELECT COUNT(*) FROM SUMMARY_ACCOUNT S JOIN CONFIRM_SLIP C USING (confirm_id) WHERE C.slip_id={fourth[0]}), "
                   f"(SELECT status FROM ORDERS WHERE order_id={fourth[1]})")
        if rows != [["1", "1", "1", "Complete"]] or sorted("notPending" in answer[1] for answer in answers) != [False, True]:
            wrong_rounds.append((round_number, rows, [answer[:2] for answer in answers]))
    check("a slip approved by two people at the same moment is approved once", not wrong_rounds, wrong_rounds)

    # One finance user approves a slip while another rejects it. Either may
    # win, but the result has to be all of one or all of the other.
    wrong_rounds = []
    for round_number in range(4):
        customer.book(tomorrow, kids=1)
        customer.post("up_payment_back.php", {"upload_payment": ""})
        customer.post("uploadslip_back.php", {"submit": "Upload"}, files=upload("slip4.png", picture))
        slip_now = sql("SELECT slip_id, order_id FROM SLIP_OF_PAYMENT ORDER BY slip_id DESC LIMIT 1")[0]
        tokens = [csrf_token_in(browser.get("prove.php")[2]) for browser in (finance, second_finance)]
        answers = at_the_same_time(lambda: finance.review_slip(slip_now[0], "approve", token=tokens[0]),
                                   lambda: second_finance.review_slip(slip_now[0], "reject", token=tokens[1]))
        outcome = sql(f"SELECT (SELECT status FROM ORDERS WHERE order_id={slip_now[1]}), "
                      f"(SELECT COUNT(*) FROM CONFIRM_SLIP WHERE slip_id={slip_now[0]}), "
                      f"(SELECT COUNT(*) FROM SUMMARY_ACCOUNT S JOIN CONFIRM_SLIP C USING (confirm_id) WHERE C.slip_id={slip_now[0]})")
        # Both requests must have been answered, one as the winner and one
        # as "already handled", and the data must match whoever won.
        one_winner = sorted("notPending" in answer[1] for answer in answers) == [False, True]
        if not one_winner or outcome not in ([["Complete", "1", "1"]], [["Fail", "0", "0"]]):
            wrong_rounds.append((round_number, outcome, [answer[:2] for answer in answers]))
    check("approving and rejecting one slip at the same moment leaves one clear result", not wrong_rounds, wrong_rounds)

    # The same customer sends two slips for one unpaid order together, as a
    # double click on "Upload" would. They use two sessions, because the
    # server handles one session's requests one after the other.
    twin = Browser("the customer in a second window")
    twin.login("customer@example.com", "demo1234")
    wrong_rounds = []
    for round_number in range(4):
        customer.book(tomorrow, kids=1)
        unpaid = sql("SELECT order_id FROM ORDERS WHERE user_id=1 ORDER BY order_id DESC LIMIT 1")[0][0]
        for browser in (customer, twin):
            browser.post("uploadslip_back.php", {"order_id": unpaid, "cf": ""})
        files_before = uploaded_files()
        answers = at_the_same_time(lambda: customer.post("uploadslip_back.php", {"submit": "Upload"}, files=upload("a.png", picture)),
                                   lambda: twin.post("uploadslip_back.php", {"submit": "Upload"}, files=upload("b.png", picture)))
        outcome = sql(f"SELECT (SELECT COUNT(*) FROM SLIP_OF_PAYMENT WHERE order_id={unpaid}), (SELECT status FROM ORDERS WHERE order_id={unpaid})")
        kept = len(uploaded_files() - files_before)
        refused = sorted("orderNotUnpaid" in answer[1] for answer in answers)
        if outcome != [["1", "In_progress"]] or kept != 1 or refused != [False, True]:
            wrong_rounds.append((round_number, outcome, kept, [answer[:2] for answer in answers]))
    check("two slips sent for one order at the same moment leave one slip and one picture", not wrong_rounds, wrong_rounds)

    # Two customers book at the same moment, several times over. Each must be
    # sent on to the order that is really theirs. As above, this shows the
    # result is right; it cannot force the two requests to collide.
    second_customer = Browser("second customer")
    second_customer.login("pat@example.com", "s3cret!pw")
    second_customer_id = sql("SELECT user_id FROM USER WHERE email='pat@example.com'")[0][0]
    mixed_up = []
    for _ in range(6):
        answers = at_the_same_time(lambda: customer.book(tomorrow, kids=1), lambda: second_customer.book(tomorrow, adults=1))
        for answer, owner in zip(answers, ("1", second_customer_id)):
            booked = answer[1].rsplit("&", 1)[-1]         # the redirect ends in "&<order number>"
            if not booked.isdigit() or sql(f"SELECT user_id FROM ORDERS WHERE order_id={booked}") != [[owner]]:
                mixed_up.append((owner, answer[1]))
    check("customers who book at the same moment each get their own order number", not mixed_up, mixed_up)

    status, _, body = customer.get("Profile&QR_Code.php")
    check("customer's history page shows the QR code image", qr_file in body)
    return finance, confirm_id


def test_reception(confirm_id, today, tomorrow):
    print("-- reception")
    reception = Browser("reception")
    reception.login("reception@example.com", "demo1234")
    status, location, _ = reception.get("index.php")
    check("reception user is sent to the scanner", status == 302 and goes_to(location, "scanner.php"), f"{status} {location}")
    status, _, body = reception.get("scanner.php")
    check("scanner page opens", status == 200 and "btaccept" in body)

    def scan(ticket, date):
        return reception.post("scanner.php", {"saccount": ticket, "booking_date": date, "btaccept": ""})[2]

    def qr_status():
        return sql(f"SELECT qrcode_status FROM QR_CODE WHERE confirm_id={confirm_id}")

    # The form sends the visit date read from the QR code, but the server must
    # use the date stored with the order. This ticket is for tomorrow.
    check("a ticket for tomorrow is refused today", "before the reserved date" in scan(confirm_id, tomorrow) and qr_status() == [["1"]])
    check("a ticket for tomorrow is refused even when the form claims it is for today",
          "before the reserved date" in scan(confirm_id, today) and qr_status() == [["1"]])

    # Move the visit to today in the database (and the slip to yesterday, so
    # the order still counts as paid in time).
    order_of_ticket = (f"(SELECT S.order_id FROM CONFIRM_SLIP C JOIN SLIP_OF_PAYMENT S USING (slip_id) "
                       f"WHERE C.confirm_id={confirm_id})")
    yesterday = (datetime.date.fromisoformat(today) - datetime.timedelta(days=1)).isoformat()
    sql(f"UPDATE SLIP_OF_PAYMENT SET time_stamp='{yesterday}' WHERE order_id={order_of_ticket}")
    sql(f"UPDATE ORDERS SET booking_date='{today}' WHERE order_id={order_of_ticket}")
    check("a ticket for today is marked as used", "Use QR-code success" in scan(confirm_id, today) and qr_status() == [["0"]])
    check("scanning a used ticket is refused", "has been used" in scan(confirm_id, today) and qr_status() == [["0"]])

    # Two gates scan the same ticket at the same moment, several times over.
    # Each gate has its own session, because PHP handles one session's
    # requests one after the other. Exactly one scan may succeed each time.
    # Timing decides whether the two requests really overlap, so this shows
    # the result is right; it cannot force a collision.
    second_gate = Browser("second gate")
    second_gate.login("reception@example.com", "demo1234")
    wrong_rounds = []
    for round_number in range(4):
        sql(f"UPDATE QR_CODE SET qrcode_status='1' WHERE confirm_id={confirm_id}")
        bodies = at_the_same_time(
            lambda: scan(confirm_id, today),
            lambda: second_gate.post("scanner.php", {"saccount": confirm_id, "booking_date": today, "btaccept": ""})[2])
        outcomes = sorted(("Use QR-code success" in body, "has been used" in body) for body in bodies)
        if outcomes != [(False, True), (True, False)] or qr_status() != [["0"]]:
            wrong_rounds.append((round_number, outcomes, qr_status()))
    check("a ticket scanned at two gates at the same moment is accepted once", not wrong_rounds, wrong_rounds)

    # A ticket whose day has passed is expired, even while its stored status
    # still says "valid" (statuses are only updated when certain pages load).
    sql(f"UPDATE QR_CODE SET qrcode_status='1' WHERE confirm_id={confirm_id}")
    sql(f"UPDATE ORDERS SET booking_date='{yesterday}' WHERE order_id={order_of_ticket}")
    check("a ticket whose day has passed is refused as expired",
          "expired" in scan(confirm_id, yesterday) and qr_status() == [["1"]])

    check("scanning an unknown ticket is refused", "not found" in scan("999999", today))
    check("a ticket number that is not a whole number is refused", "not found" in scan(f"{confirm_id}abc", today))


def test_edit_profile(customer, picture):
    print("-- edit profile")
    status, _, body = customer.get("Editprofile.php")
    check("edit profile page opens", status == 200 and "fname" in body)
    form = {"fname": "Demo", "lname": "Customer", "tel": "0800000009", "mail": "customer@example.com",
            "pass1": "", "pass2": "", "user_currentimg": "user_default.png", "submit": ""}
    no_picture = {"user_img": ("", b"", "application/octet-stream")}

    status, location, _ = customer.post("Editprofile.php", form, files=no_picture)
    check("profile is saved without a new password", sql("SELECT Tel, LEFT(user_password,4) FROM USER WHERE user_id=1") == [["0800000009", "$2y$"]], f"{status} {location}")
    status, location, _ = Browser("check 1").login("customer@example.com", "demo1234")
    check("old password still works after an edit without a password", status == 302 and goes_to(location, "index.php"), f"{status} {location}")

    form.update({"pass1": "newPass#1", "pass2": "newPass#1"})
    customer.post("Editprofile.php", form, files={"user_img": ("me.png", picture, "image/png")})
    status, location, _ = Browser("check 2").login("customer@example.com", "newPass#1")
    check("new password works after changing it", status == 302 and goes_to(location, "index.php"), f"{status} {location}")
    status, location, _ = Browser("check 3").login("customer@example.com", "demo1234")
    check("old password stops working after changing it", status == 302 and goes_to(location, "logIn_front.php"), f"{status} {location}")
    image = sql("SELECT user_image FROM USER WHERE user_id=1")
    check("new profile picture is stored as .png", image != [["user_default.png"]] and image[0][0].endswith(".png"), image)

    form.update({"pass1": "", "pass2": ""})
    status, location, _ = customer.post("Editprofile.php", form, files={"user_img": ("me.php", PHP_SCRIPT, "image/png")})
    check("profile picture upload rejects a PHP script",
          status == 302 and "invalidImage" in location and sql("SELECT user_image FROM USER WHERE user_id=1") == image, f"{status} {location}")
    status, location, _ = customer.post("Editprofile.php", form, files=no_picture)
    check("saving the profile with no new picture keeps the old one", sql("SELECT user_image FROM USER WHERE user_id=1") == image, f"{status} {location}")


def test_escaping(finance, picture, tomorrow):
    print("-- text typed by a user is shown as text, never as HTML")
    # A first name that is an HTML tag, and a last name that tries to close an
    # attribute and start a script. Printed without escaping, both would run.
    tag = "<img src=x onerror=alert(1)>"
    breakout = '"><script>alert(2)</script>'
    tag_as_text = "&lt;img src=x onerror=alert(1)&gt;"
    breakout_as_text = "&quot;&gt;&lt;script&gt;alert(2)&lt;/script&gt;"

    visitor = Browser("visitor with HTML in their name")
    status, location, _ = visitor.post("reg_back.php", {
        "f_name": tag, "l_name": breakout, "Tel": "0822222222", "email": "html@example.com",
        "password": "pw123456", "pwdRepeat": "pw123456", "yfb": "1999", "gender": "Male", "submit": ""})
    check("a name containing HTML can still sign up", status == 302 and goes_to(location, "index.php"), f"{status} {location}")
    check("the name is stored exactly as typed", sql("SELECT first_name, last_name FROM USER WHERE email='html@example.com'") == [[tag, breakout]])
    for page in ["index.php", "Profile&QR_Code.php", "Editprofile.php", "up_payment.php", "uploadslip_front.php"]:
        status, _, body = visitor.get(page)
        check(f"{page} shows the name as text",
              status == 200 and tag not in body and breakout not in body and tag_as_text in body and breakout_as_text in body,
              f"status {status}, raw tag: {tag in body}, raw script: {breakout in body}, escaped: {tag_as_text in body}")

    # A value taken from the address bar and printed back into the page.
    script = "<script>alert(3)</script>"
    script_as_text = "&lt;script&gt;alert(3)&lt;/script&gt;"
    quoted = urllib.parse.quote(script)
    status, _, body = finance.get(f"Summary_front.php?year=2000&month={quoted}&date={quoted}")
    check("the summary page shows a script in its date filter as text", status == 200 and script not in body and script_as_text in body)

    # A value with a byte that is not valid UTF-8 (%E9 on its own). The valid
    # part must still be shown, not an empty string.
    status, _, body = finance.get("Summary_front.php?year=2000&month=Jan%E9&date=01")
    check("the summary page keeps the readable part of a value with a broken character",
          status == 200 and re.search(r"<option selected[^>]*>\s*Jan�\s*</option>", body) is not None)

    # A script posted as the visit date. The date is printed on the home page
    # once it is picked, but a value that is not a date is now refused before
    # it is stored, so it never reaches the page at all.
    status, location, _ = visitor.post("index_back.php", {"date": script, "pick_date": ""})
    status_page, _, body = visitor.get("index.php?status_date=1")
    check("a script posted as the visit date is refused and never printed",
          status == 302 and "from tomorrow onward" in location and status_page == 200 and script not in body, f"{status} {location}")

    # Staff pages print the staff member's own name, and the slip list prints
    # each slip's file name. Put hostile text straight into the database to
    # check that those pages escape what they read from it.
    visitor.book(tomorrow, kids=1)
    visitor.post("up_payment_back.php", {"upload_payment": ""})
    visitor.post("uploadslip_back.php", {"submit": "Upload"}, files=upload("slip.png", picture))
    sql("UPDATE SLIP_OF_PAYMENT SET picture='s''><i id=x>.png' ORDER BY slip_id DESC LIMIT 1")
    sql(f"UPDATE USER SET first_name='{tag}' WHERE user_type IN ('Financial', 'Reception')")

    staff = Browser("finance with HTML in their name")
    staff.login("financial@example.com", "demo1234")
    status, _, body = staff.get("prove.php")
    check("the slip page shows the staff name and a hostile file name as text",
          status == 200 and tag not in body and tag_as_text in body
          and "s'><i id=x>" not in body and "s&#039;&gt;&lt;i id=x&gt;.png" in body)
    status, _, body = staff.get("Summary_front.php")
    check("the summary page shows the staff name as text", status == 200 and tag not in body and tag_as_text in body)

    staff = Browser("reception with HTML in their name")
    staff.login("reception@example.com", "demo1234")
    status, _, body = staff.get("scanner.php")
    check("the scanner page shows the staff name as text", status == 200 and tag not in body and tag_as_text in body)
    # The scanner's JavaScript runs in the browser, so this can only look at
    # its source: text read from a QR code must not be written with innerHTML.
    scanned_lines = [line for line in body.splitlines() if "spldata[" in line]
    check("the scanner page's script never writes scanned text with innerHTML",
          len(scanned_lines) >= 5 and not any("innerHTML" in line for line in scanned_lines), scanned_lines)


def test_links_and_small_pages(customer, finance, offline):
    print("-- links, redirects and small page behaviours")
    reception = Browser("reception")
    reception.login("reception@example.com", "demo1234")
    guest = Browser("guest")
    pages = [(guest, "index.php"), (guest, "logIn_front.php"), (guest, "reg_front.php"),
             (customer, "index.php"), (customer, "Profile&QR_Code.php"), (customer, "Editprofile.php"),
             (customer, "up_payment.php"), (customer, "uploadslip_front.php"),
             (finance, "prove.php"), (finance, "Summary_front.php"), (reception, "scanner.php")]
    scripts_and_styles = set()
    for browser, page in pages:
        status, _, body = browser.get(page)
        local, needed = references(body)
        missing = sorted(target for target in local if not exists_with_same_case(target))
        check(f"every file {page} links to exists with the same spelling ({browser.label})",
              status == 200 and len(local) > 3 and not missing, missing or f"status {status}, {len(local)} links found")
        scripts_and_styles.update(needed)

    if offline:
        print("  skip  outside scripts and style sheets (--offline)")
    else:
        # These depend on other people's servers. A failure here means an
        # outside site is down or has moved, not that the app's code is wrong.
        for url in sorted(scripts_and_styles):
            reachable, detail = can_download(url)
            check(f"outside site, not the app: {url[:80]} can be downloaded", reachable,
                  f"{detail} (rerun with --offline to skip the outside checks)")

    # The summary date filter, sent the way a browser sends it: the year box
    # is disabled, so only the month and the day arrive.
    status, location, body = finance.get("summary_back.php?month=05&date=09&changeBtn=")
    check("the summary date filter redirects to the summary page", status == 302 and location == "Summary_front.php?month=05&date=09", f"{status} {location}")
    status, location, _ = finance.get("summary_back.php")
    check("the summary filter handler opened on its own goes back to the summary page", status == 302 and location == "Summary_front.php", f"{status} {location}")
    status, _, body = finance.get("Summary_front.php?month[]=05&date[]=09")
    check("the summary page ignores a date filter that is not plain text", status == 200 and "Array" not in page_text(body))

    # index.php?status_date=... without a picked date used to print warnings
    # (the scan of every page for PHP warnings reports them) and no calendar.
    fresh = Browser("customer without a picked date")
    status, location, _ = fresh.login("pat@example.com", "s3cret!pw")     # the account made in the sign-up section
    status, _, body = fresh.get("index.php?status_date=x")
    check("the home page shows the calendar when a logged-in customer has not picked a date",
          goes_to(location, "index.php") and status == 200 and "Log out" in body and ".show_calendar {display: inline;}" in body)

    status, _, body = guest.get("reg_front.php?error=passworddontMatch")
    # The message has an apostrophe in it, so the JavaScript string around
    # it has to use double quotes.
    check("the sign-up page's 'passwords do not match' message is valid JavaScript",
          status == 200 and """<script>alert("Password doesn't Match!")</script>""" in body)

    # The booking section checks which page this goes to. This checks the
    # exact address, which used to end in a stray "?" and the order number.
    status, location, _ = customer.post("up_payment_back.php", {"upload_payment": ""})
    check("confirm purchase redirects to a clean address", status == 302 and location == "uploadslip_front.php", f"{status} {location}")

    status, _, body = reception.get("scanner.php")
    check("the scanner page does not load its library from the closed rawgit.com", status == 200 and "rawgit.com" not in body)
    check("the scanner page starts the only camera when a device has just one",
          "scanner.start(cameras.length > 1 ? cameras[1] : cameras[0]);" in body)


def test_logout(customer, finance):
    print("-- log out")
    status, location, _ = customer.get("index.php?logout=1")
    check("log out goes to the log in page", status == 302 and goes_to(location, "logIn_front.php"), f"{status} {location}")
    status, location, _ = customer.get("Profile&QR_Code.php")
    check("history page is closed after log out", status == 302 and goes_to(location, "logIn_front.php"), f"{status} {location}")
    status, location, _ = finance.get("prove.php?logout=1")
    check("finance log out works from the slip page", status == 302 and goes_to(location, "logIn_front.php"), f"{status} {location}")


# --------------------------------------------------------------------------

def main():
    global base_url
    parser = argparse.ArgumentParser(description="End-to-end smoke test for the zoo ticket app.")
    parser.add_argument("--reset-db", action="store_true",
                        help="required: confirms that the test may wipe and re-import the database")
    parser.add_argument("--offline", action="store_true",
                        help="skip the checks that download the outside scripts and style sheets the pages use")
    args = parser.parse_args()
    if not args.reset_db:
        parser.error("this test deletes everything in the database and imports the demo data again. "
                     "Add --reset-db to confirm.")
    # Failure details can contain Thai text, which some Windows consoles cannot print.
    for stream in (sys.stdout, sys.stderr):
        if hasattr(stream, "reconfigure"):
            stream.reconfigure(errors="backslashreplace")

    now = datetime.datetime.now(BANGKOK)
    if (now.hour, now.minute) >= (23, 55):
        sys.exit("It is just before midnight in Bangkok. The app's rules depend on the date, so a run "
                 "that crosses midnight gives confusing failures. Try again in a few minutes.")
    today = now.date().isoformat()
    tomorrow = (now.date() + datetime.timedelta(days=1)).isoformat()

    base_url = find_base_url()
    print(f"== testing {base_url}")
    wait_until_ready()
    reset_database()
    files_before = uploaded_files()
    with open(os.path.join(SRC, "user_images", "user_default.png"), "rb") as handle:
        picture = handle.read()

    test_guests(tomorrow)
    customer = test_login()
    newcomer = test_sign_up()
    order_id = test_booking(customer, tomorrow)
    test_ownership(newcomer, order_id, picture)
    test_upload_checks(customer, order_id)
    slip = test_slip_upload(customer, order_id, picture)
    test_booking_limits(customer, today, tomorrow)
    test_pay_later_and_cancel(customer, order_id, tomorrow)
    finance, confirm_id = test_finance(customer, order_id, slip, tomorrow, picture)
    test_reception(confirm_id, today, tomorrow)
    test_edit_profile(customer, picture)
    test_links_and_small_pages(customer, finance, args.offline)
    test_escaping(finance, picture, tomorrow)
    test_logout(customer, finance)

    failed = [result for result in results if not result[0]]
    messages = sorted(set(php_messages))
    print(f"\n== {len(results) - len(failed)} passed, {len(failed)} failed")
    for _, name, detail in failed:
        print(f"   FAIL {name}\n        {detail[:500]}")
    print(f"== PHP warnings and errors seen on pages: {len(messages)}")
    for page, message in messages:
        print(f"   {page}: {message}")

    if failed or messages:
        print("\nThe test data and uploaded files were left in place so you can look at them.\n"
              "Run the test again, or run docker compose down -v, to start from clean data.")
        return 1

    # Everything passed: remove the files the app saved during this run
    # (anything new in the upload folders) and put the demo data back.
    for folder, name in uploaded_files() - files_before:
        os.remove(os.path.join(SRC, folder, name))
    reset_database()
    return 0


if __name__ == "__main__":
    sys.exit(main())
