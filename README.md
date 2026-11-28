# Zoo Ticket Booking System

A web app for booking and checking entrance tickets for a fictional zoo. Customers pick a visit date, order tickets and upload a bank-transfer slip. A finance user reviews the slip, the system then issues a QR code ticket, and a reception user scans it at the gate.

Group project for the course 06026112 Business System Analysis and Design (BISAD) at King Mongkut's Institute of Technology Ladkrabang (KMITL), built in April–May 2021. Instructor: Asst. Prof. Manop Phankokkruad, Ph.D.

The app's user interface is partly in Thai. Most of the code in `src/` is as it was written in 2021. Its known weaknesses are being fixed one at a time (see [Changes made after the course](#changes-made-after-the-course)); read [Known limitations](#known-limitations) before reusing any of it.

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
├── database/
│   ├── schema.sql          Structure of all 8 tables
│   └── seed.sql            Demo data (4 ticket types and 3 demo accounts)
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

These steps are written for [XAMPP](https://www.apachefriends.org/). The original project ran on PHP 7.2 and MySQL 5.7. It has not been tested on PHP 8, which current XAMPP releases ship with. If pages show errors, try an XAMPP release that includes PHP 7.4.

1. Put the project folder inside XAMPP's `htdocs`, for example `C:\xampp\htdocs\BISAD_Project`.
2. Open the XAMPP Control Panel and start Apache and MySQL.
3. Open <http://localhost/phpmyadmin>, go to the Import tab, and import `database/schema.sql` first, then `database/seed.sql`. The first file creates a database named `bisad_zoo`. Importing it again drops and recreates the tables, so any data in them is lost.
4. If your MySQL does not use the XAMPP defaults (user `root`, no password), copy `src/config.example.php` to `src/config.php` and edit the values in that file.
5. Open <http://localhost/BISAD_Project/src/index.php>.

Things to know:

- PHP needs the `mysqli` and `gd` extensions. XAMPP enables both by default.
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

## Known limitations

Most of the code in `src/` is as it was written in 2021, as a record of what we learned. The weaknesses below have not been fixed yet, and they make it unsuitable for a real system.

- **Slips are approved and rejected through GET links**, with no protection against forged requests (CSRF). The order and customer numbers in those links are also trusted as sent.
- **Data shown on the pages is not escaped**, which makes the pages open to XSS.
- **The scanner page may no longer work.** It loads the Instascan library from rawgit.com, which has shut down, and the code always picks the device's second camera.
- **Some links use a different letter case from the real file name** (`summary_front.php` and `Summary_front.php`). They work on Windows but not on Linux.
- **Ticket quantity and booking date limits are only checked in the browser**, and there is no limit on visitors per day.
- **The newest order number is found by sorting** instead of using the value the database returns, so it can be wrong when several customers order at the same time.

## Changes made after the course

The project as submitted for the course is at the tag `v1.0-coursework-2021`.

### Fixes

- **Access control.** Every page now includes `src/auth.php` first and states which role may use it. Visitors who are not logged in can no longer open the slip review, summary and scanner pages or call the form handlers, and a user with the wrong role is sent to their own page. Redirects now stop the page from running any further, and the session id is renewed at log in and sign-up.
- **SQL injection.** Every query now runs as a prepared statement through one helper, `db_query()` in `src/dbserver.php`, so values from the browser are never joined into SQL text. A failed query is written to the server log and no longer prints its SQL on the page.
- **Order ownership.** A customer can only cancel, or upload a slip for, their own orders. The order number sent by the browser is checked against the logged-in customer first.
- **Password hashing.** Passwords are stored as one-way hashes made with PHP's `password_hash()` and checked with `password_verify()`, so the database no longer holds anyone's password. If you set the database up before this change, import `database/schema.sql` and `database/seed.sql` again: the password column is wider now, and accounts saved with a plain-text password can no longer log in.
- **Upload checks.** Payment slips and profile pictures must be real JPEG, PNG, GIF or WebP pictures of up to 10 MB. The type is read from the file's contents, and the saved file gets a matching extension, so a script can no longer be uploaded and run. The two upload folders also refuse to serve PHP files.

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
| [Instascan](https://github.com/schmich/instascan) | Not pinned | MIT | Loaded from a CDN |

Pictures in `src/Web_Image/` whose names start with `pexels-` are from [Pexels](https://www.pexels.com/), by Diego Madrigal, Luis Ruiz and Magda Ehlers. The other pictures in `src/Web_Image/`, the pictures the pages load from external sites, and the bank logo on the payment page belong to their respective copyright and trademark owners and are used for educational purposes only.

## Team

| Name | Student ID | GitHub |
| --- | --- | --- |
| Punlawat Leecharoen | 62070256 | [@PlaiPunlawat](https://github.com/PlaiPunlawat) |
| Weeravat Buachoom | 62070271 | [@62070271](https://github.com/62070271) |
| Smith Cheablam | 62070276 | [@meior2543](https://github.com/meior2543) |
| Siripakorn Warawunsunthara | 62070280 | [@FongSW](https://github.com/FongSW) |
