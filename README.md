# Zoo Ticket Booking System

A web app for booking and checking entrance tickets for a fictional zoo. Customers pick a visit date, order tickets and upload a bank-transfer slip. A finance user reviews the slip, the system then issues a QR code ticket, and a reception user scans it at the gate.

Group project for the course Business System Analysis and Design (BISAD) at KMITL. See [Course and team](#course-and-team) for details.

The app's user interface is partly in Thai. Most of the code in `src/` is as it was written in 2021. A review in 2026 fixed its most serious weaknesses and recorded every mistake it found, with the better approach, in [Lessons learned](#lessons-learned). Read [Known limitations](#known-limitations) before reusing any of the code.

## Features

The system has three user roles, and each role sees a different set of pages.

| Role | What they can do | Main pages |
| --- | --- | --- |
| Customer | Sign up, log in, edit their profile, pick a visit date, order tickets, upload a payment slip, view order history and QR codes | `index.php`, `Profile&QR_Code.php` |
| Financial | Review payment slips, approve or reject them, view the daily sales summary | `prove.php`, `Summary_front.php` |
| Reception (gate staff) | Scan a customer's QR code with a camera and confirm the ticket as used | `scanner.php` |

The role names match the values of `USER.user_type` in the database.

There are four ticket types. Prices are read from the `TICKET` table.

| Ticket type | Price (THB) |
| --- | --- |
| Thai child | 30 |
| Thai adult | 150 |
| Foreign child | 150 |
| Foreign adult | 250 |

7% VAT is added on top of the order total.

## How it works

1. The customer signs up or logs in.
2. They pick a visit date from the calendar (at least one day ahead) and choose a quantity for each ticket type.
3. The system creates the order and shows the payment page with a bank account number and a payment QR image.
4. The customer transfers the money outside the system, then uploads a picture of the slip.
5. A finance user opens the slip and approves or rejects it.
6. On approval, the system generates the ticket's QR code and adds the sale to the daily summary table.
7. The customer opens the QR code from their order history page.
8. On the visit date, a reception user scans the QR code and the system marks the ticket as used.

Order status (`ORDERS.status`):

```mermaid
stateDiagram-v2
    [*] --> Unpaid: order created
    Unpaid --> In_progress: slip uploaded
    In_progress --> Complete: approved by finance
    In_progress --> Fail: rejected by finance, or slip uploaded on or after the visit date
    Unpaid --> Fail: cancelled by customer, or visit date arrives with no slip uploaded
    Complete --> [*]
    Fail --> [*]
```

QR code status (`QR_CODE.qrcode_status`): `1` valid, `0` used, `2` expired (visit date has passed). A code is only marked as expired when a customer opens the order history page.

## Screenshots

Taken from the Docker setup with the demo accounts. The slips are made-up pictures, not real transfers.

| | |
| --- | --- |
| ![Ticket form with a quantity for each ticket type](docs/screenshots/booking.png) | ![Payment page with the order summary and a sample bank account](docs/screenshots/payment.png) |
| **Booking** (step 2): the customer has picked a visit date and chooses how many tickets of each type. | **Payment** (step 3): the order total with 7% VAT, and the made-up account to transfer to. |
| ![Slip upload form with a preview of the chosen picture](docs/screenshots/upload-slip.png) | ![Finance page listing a slip waiting for review](docs/screenshots/finance-review.png) |
| **Slip upload** (step 4): the customer uploads a picture of the transfer slip. | **Slip review** (step 5): a finance user compares the slip with the order and confirms or rejects it. |
| ![Daily summary with ticket counts and income for one day](docs/screenshots/finance-summary.png) | ![Customer profile with one order in review and one with a QR code](docs/screenshots/customer-orders.png) |
| **Daily summary** (step 6): tickets sold and income for the chosen visit date. | **Order history** (step 7): an order still in review, and an approved one with its QR code. |

The gate scanner page is not shown, because it needs a camera.

## Tech stack

| Part | Technology |
| --- | --- |
| Server | PHP (procedural mysqli), sessions |
| Database | MySQL / MariaDB, 8 tables linked by foreign keys |
| Front end | HTML, CSS, JavaScript, Bootstrap 5.0.0-beta3, jQuery |
| Date picker | pickadate.js 3.6.4 |
| QR code generation | phpqrcode 1.1.4 |
| QR code scanning | Instascan (uses the camera through the browser) |

Bootstrap, Popper, Instascan and some jQuery versions are loaded from CDNs. pickadate.js, phpqrcode and jQuery 3.5.1 are stored in the project.

## Project structure

```text
.
├── docker-compose.yml      Runs the app and its database with Docker
├── docker/                 Web server image (PHP 8.2 with Apache) and its PHP settings
├── database/
│   ├── schema.sql          Structure of all 8 tables
│   └── seed.sql            Demo data (4 ticket types and 3 demo accounts)
├── tests/
│   └── smoke_test.py       End-to-end test that walks all three roles through the app
├── docs/
│   ├── lessons-learned.md  Mistakes found in the project, and what to do instead
│   └── screenshots/        Pictures used in this README
├── LICENSE                 MIT License for the group's code
└── src/                    The web app
    ├── index.php           Home page and ticket booking
    ├── *_front.php         Pages with forms (log in, sign up, upload slip, summary)
    ├── *_back.php          Form handlers with no page of their own
    ├── auth.php            Session start and access checks, included first by every page
    ├── function.php        Shared functions, such as QR code creation and status updates
    ├── dbserver.php        Database connection
    ├── config.example.php  Template for the database settings file
    ├── images/             Payment slips uploaded by customers (created at runtime)
    ├── user_images/        Profile pictures (created at runtime) and the default avatar
    ├── qrcodes/            Ticket QR codes (created at runtime) and the sample payment QR image
    ├── Web_Image/          Logo and pictures used by the pages
    ├── phpqrcode/          Third-party library
    └── Datepicka_Fong.S.W/ Third-party libraries (pickadate.js and jQuery)
```

## Running it locally

There are two ways to run the app. Docker is quicker, because it sets up PHP and the database for you.

The Docker setup runs PHP 8.2 with MariaDB 10.6, and the [test script](#tests) passes against it. The test was also run against PHP 7.4 on a separate local setup that is not part of this repository. The original 2021 project ran on PHP 7.2 and MySQL 5.7.

### With Docker

1. Install [Docker Desktop](https://www.docker.com/products/docker-desktop/) (Windows, macOS) or Docker Engine with the Compose plugin (Linux), and start it. `docker compose version` should print version 2 or later.
2. In the project folder, run:

   ```sh
   docker compose up -d --build
   ```

   The first run downloads and builds the web server and database, which takes a few minutes. The database is created and filled with the demo data automatically.

3. Open <http://localhost:8080>. If the page does not load straight away, wait a minute: the web server starts once the database is ready.

The `src/` folder is shared with the web server, so a change to a file shows up when you reload the page.

This setup is for your own computer only. It uses demo passwords and shows PHP errors on the page, and the app can only be reached from the computer it runs on. Do not put it on a public server.

| Command | What it does |
| --- | --- |
| `docker compose ps` | Shows whether the web server and database are running. |
| `docker compose logs web` | Shows the web server's log, including PHP errors. |
| `docker compose down` | Stops the app. The database is kept for next time. |
| `docker compose down -v` | Stops the app and deletes the database. The next start begins again from the demo data. |

If port 8080 is already in use, change the first number in `"127.0.0.1:8080:80"` in `docker-compose.yml`, for example to `8081`, and open that port instead.

On Linux, the web server may not be allowed to save uploads into your copy of `src/`. If uploading a slip fails, run `chmod -R a+w src/images src/user_images src/qrcodes`. Files the web server saves there belong to its own user (`www-data`), so you need `sudo` to delete them.

### With XAMPP

These steps are written for [XAMPP](https://www.apachefriends.org/). They have not been re-run on XAMPP itself; the testing above was done with Docker.

1. Put the project folder inside XAMPP's `htdocs`, for example `C:\xampp\htdocs\BISAD_Project`.
2. Open the XAMPP Control Panel and start Apache and MySQL.
3. Open <http://localhost/phpmyadmin>, go to the Import tab, and import `database/schema.sql` first, then `database/seed.sql`. The first file creates a database named `bisad_zoo`. Importing it again drops and recreates the tables, so any data in them is lost.
4. If your MySQL does not use the XAMPP defaults (user `root`, no password), copy `src/config.example.php` to `src/config.php` and edit the values in that file. (With Docker this file is not needed, and the settings in `docker-compose.yml` take priority over it.)
5. Open <http://localhost/BISAD_Project/src/index.php>.

### Things to know

- PHP needs the `mysqli` and `gd` extensions. XAMPP enables both by default, and the Docker setup installs them.
- An internet connection is required, because Bootstrap, fonts and some pictures are loaded from external sites.
- The QR scanner page needs permission to use the camera, which browsers only grant on `localhost` or over HTTPS.

### Demo accounts

| Role | Email | Password |
| --- | --- | --- |
| Customer | `customer@example.com` | `demo1234` |
| Financial | `financial@example.com` | `demo1234` |
| Reception | `reception@example.com` | `demo1234` |

To try the whole flow, log in as the customer, place an order and upload any picture as the slip. Then log in as the finance user and approve it, and go back to the customer account to see the QR code.

The demo accounts, the bank account number and the QR image on the payment page are all made up. They cannot be used to transfer real money.

## Tests

`tests/smoke_test.py` drives the running app over HTTP the way a browser would. It logs in as each role, books tickets, uploads a slip, approves and rejects slips, scans a ticket and edits a profile. Along the way it checks the redirects, the pages and the rows in the database, and it tries the attacks the fixes below are meant to stop, such as opening staff pages without logging in, SQL injection, acting on another customer's order and uploading a script as a picture.

With the Docker setup running, and Python 3.8 or later installed:

```sh
python tests/smoke_test.py --reset-db
```

It also checks that every file a page links to exists with exactly the same spelling, and that the outside scripts and style sheets the pages load can still be downloaded. Add `--offline` to skip that last part.

The test wipes the database and imports the demo data again before it starts, which is why the `--reset-db` flag is required. When every check passes it cleans up after itself; when one fails it leaves the data in place so you can look at it. It does not cover what needs a real browser: the date picker, the camera scanner and how the pages look.

## Lessons learned

Reviewing the project in 2026 turned up mistakes in its security, its code structure and the way the work was organised. [docs/lessons-learned.md](docs/lessons-learned.md) records each one with what happened, why it matters and what to do instead. Some are fixed and link to the pull request that explains the fix. Others are kept as they were written in 2021, with the better approach described, because changing them would mean rewriting the project. The main ones:

- **Security:** SQL built by joining strings, passwords stored as plain text, pages that did not check who was asking, uploads that could run code on the server, and a payment approval that another website could trigger. All fixed.
- **Trusting the browser:** limits on ticket quantities and dates that only the browser checked (now fixed), and a QR ticket that holds readable, guessable data.
- **Code structure:** a page layout copied into every page, files that mix HTML, SQL and logic, and prices written into the code.
- **Working practice:** a password and personal data committed to a public repository, no tests, and commit messages that say nothing.
- **Found while fixing:** mistakes made during the 2026 work and what caught them, including two that a code review by a different tool found after several other reviews had missed them.

## Known limitations

Most of the code in `src/` is as it was written in 2021, as a record of what we learned. The weaknesses below have not been fixed yet, and they make it unsuitable for a real system. [Lessons learned](docs/lessons-learned.md) explains each one and the better approach.

- **Most forms are not protected against forged requests (CSRF).** Approving and rejecting a slip is protected. Logging in, signing up, logging out, cancelling an order, uploading a slip, editing a profile, booking and the scanner form are not yet.
- **The camera scanner has not been tried with a real camera since 2021.** Its library, Instascan, can be downloaded again and the page no longer needs a second camera, but Instascan is no longer maintained and the test script cannot use a camera.
- **There is no limit on visitors per day.**
- **The QR ticket holds readable text with a guessable number**, and the scanner trusts the number.
- **Stored order and ticket statuses change only when someone opens a page.** The scanner and the slip approval check the dates themselves, but the statuses shown on other pages can lag behind.
- **Prices are written into the summary page's code**, so changing a price in the database makes the daily summary wrong.

## Changes made after the course

| Tag | Contents |
| --- | --- |
| [`v1.0-coursework-2021`](https://github.com/62070271/BISAD_Project/tree/v1.0-coursework-2021) | The project as submitted for the course in 2021 |
| [`v2.0`](https://github.com/62070271/BISAD_Project/tree/v2.0) | The end of the 2026 review: the fixes below, the Docker setup, the end-to-end test and the lessons learned |

To see everything that changed: [v1.0-coursework-2021...v2.0](https://github.com/62070271/BISAD_Project/compare/v1.0-coursework-2021...v2.0). Each fix below was made in its own pull request, whose description explains the problem and the change.

### Fixes

- **Access control.** Every page now includes `src/auth.php` first and states which role may use it. Visitors who are not logged in can no longer open the slip review, summary and scanner pages or call the form handlers, and a user with the wrong role is sent to their own page. Redirects now stop the page from running any further, and the session id is renewed at log in and sign-up.
- **SQL injection.** Every query now runs as a prepared statement through one helper, `db_query()` in `src/dbserver.php`, so values from the browser are never joined into SQL text. A failed query is written to the server log and no longer prints its SQL on the page.
- **Order ownership.** A customer can only cancel, or upload a slip for, their own orders. The order number sent by the browser is checked against the logged-in customer first.
- **Password hashing.** Passwords are stored as one-way hashes made with PHP's `password_hash()` and checked with `password_verify()`, so the database no longer holds anyone's password. If you set the database up before this change, import `database/schema.sql` and `database/seed.sql` again: the password column is wider now, and accounts saved with a plain-text password can no longer log in.
- **Upload checks.** Payment slips and profile pictures must be real JPEG, PNG, GIF or WebP pictures of up to 10 MB. The type is read from the file's contents, and the saved file gets a matching extension, so a script can no longer be uploaded and run. The two upload folders also refuse to serve PHP files.
- **Output escaping (XSS).** Every value a page prints now goes through `h()` in `src/auth.php`, which turns the characters HTML treats specially into plain text. A name such as `<script>...` is shown as that text and no longer runs in the browser. The scanner page also puts scanned QR text into the page as text.
- **Broken links and PHP warnings.** Links now use the same letter case as the files they point to, so the finance summary page also opens on Linux. The scanner's library is loaded from an address that still exists (the old one, rawgit.com, has closed), at a fixed version, and the page works on a device with one camera. A script tag for a file that was never in the repository is gone. The summary date filter, the payment page's buttons and the home page no longer print PHP warnings for incomplete requests, and the sign-up page's "passwords do not match" message appears again.
- **Dead code removed.** About 270 lines of commented-out and unreachable code were deleted. The old versions remain in the git history and at the `v1.0-coursework-2021` tag.
- **Booking and ticket checks on the server.** Ticket quantities must be whole numbers from 0 to 35 and the visit date a real date from tomorrow onward, checked by the server and not only by the form. The scanner reads a ticket's visit date from the database instead of trusting the date the form sends, and refuses a ticket whose day has passed.
- **Slip approval.** Approving or rejecting a slip is now a form sent with POST that carries a secret token kept in the session, so a link on another site can no longer trigger it. The request only names the slip; the order and the customer are read from the database. A slip can be handled once: a second request, even one arriving at the same moment, does nothing. The database changes of an approval are saved together in one transaction. An order takes one slip, and only while it is unpaid, and only an unpaid order can be cancelled, so an order cannot be paid for or approved twice. A new order's number is now taken from the database's answer to the insert, so two customers booking at the same moment cannot be given each other's order.

### Tooling

- **Docker setup.** `docker-compose.yml` starts the app on PHP 8.2 with a MariaDB database that is filled from `database/` on first start, so the project runs with one command and without installing PHP or MySQL. `src/dbserver.php` can now take its settings from environment variables as well as from `config.php`.
- **End-to-end test.** `tests/smoke_test.py` checks the main flows of all three roles and the fixes listed above against the running app.

### Repository tidy-up

These changes tidy the repository and replace sensitive data. They do not change the app's features or logic.

- Moved the app from the `TEST/` folder to `src/`.
- Moved the database connection settings out of the code into `config.php`, which is not committed, and changed the default to a local database.
- Combined the 8 per-table SQL files into `database/schema.sql`, changed every table's character set to utf8mb4 so Thai text can be stored, and gave the `SLIP_OF_PAYMENT.is_check` column a default value.
- Replaced the original test data with made-up data in `database/seed.sql`.
- Replaced the QR image and bank account number on the payment page with sample data.
- Removed files the system created during testing (slips, profile pictures, QR codes and logs) and added a `.gitignore`.
- Removed unused files (`show.php`, `uploadslip_css.css` and pictures that no page refers to).
- Translated code comments into English.
- Added this README.

## Libraries and credits

| Name | Version | License | Location |
| --- | --- | --- | --- |
| [PHP QR Code](http://phpqrcode.sourceforge.net/) | 1.1.4 | LGPL 3 | `src/phpqrcode/` |
| [pickadate.js](https://amsul.ca/pickadate.js/) | 3.6.4 | MIT | `src/Datepicka_Fong.S.W/lib/` |
| [jQuery](https://jquery.com/) | 3.5.1 | MIT | `src/Datepicka_Fong.S.W/jquery.min.js` |
| [Bootstrap](https://getbootstrap.com/) | 5.0.0-beta3 | MIT | Loaded from a CDN |
| [Instascan](https://github.com/schmich/instascan) | Fixed commit of [instascan-builds](https://github.com/schmich/instascan-builds) | MIT | Loaded from a CDN |

Pictures in `src/Web_Image/` whose names start with `pexels-` are from [Pexels](https://www.pexels.com/), by Diego Madrigal, Luis Ruiz and Magda Ehlers. The other pictures in `src/Web_Image/`, the pictures the pages load from external sites, and the bank logo on the payment page belong to their respective copyright and trademark owners and are used for educational purposes only.

## Course and team

- **Course:** 06026112 Business System Analysis and Design (BISAD)
- **Institution:** School of Information Technology, King Mongkut's Institute of Technology Ladkrabang (KMITL)
- **Instructor:** Asst. Prof. Manop Phankokkruad, Ph.D.
- **Term:** second semester of academic year 2020 (April–May 2021)

| Name | Student ID |
| --- | --- |
| Punlawat Leecharoen | 62070256 |
| Weeravat Buachoom | 62070271 |
| Smith Cheablam | 62070276 |
| Siripakorn Warawunsunthara | 62070280 |

## License

The code written for this project is released under the [MIT License](LICENSE).

The license covers that code only. The libraries listed under [Libraries and credits](#libraries-and-credits) keep their own licenses, and the license does not cover any pictures, including those in `src/Web_Image/` and `docs/screenshots/`.
