# Lessons learned

This project was submitted as coursework in 2021 and reviewed again in 2026. The review found a number of mistakes. They are recorded here so the reasoning is not lost: what happened, why it matters, and what to do instead.

Each lesson has a status:

- **Fixed:** the current code no longer has the problem. The pull request that fixed it explains the change in detail.
- **Kept, documented:** the original design is still in the code, because changing it would mean rewriting the project rather than improving it. The better approach is described here.

The submitted version is tagged [`v1.0-coursework-2021`](https://github.com/62070271/BISAD_Project/tree/v1.0-coursework-2021). To see everything that changed since, compare it with the current code: [v1.0-coursework-2021...main](https://github.com/62070271/BISAD_Project/compare/v1.0-coursework-2021...main).

| # | Lesson | Status |
| :---: | --- | --- |
| 1 | A real password and real personal data were committed | Fixed ([#3](https://github.com/62070271/BISAD_Project/pull/3)), kept in history |
| 2 | Pages did not reliably check who was asking | Fixed ([#4](https://github.com/62070271/BISAD_Project/pull/4)) |
| 3 | SQL was built by joining strings | Fixed ([#5](https://github.com/62070271/BISAD_Project/pull/5)) |
| 4 | Passwords were stored as plain text | Fixed ([#6](https://github.com/62070271/BISAD_Project/pull/6)) |
| 5 | Uploads trusted the file name | Fixed ([#7](https://github.com/62070271/BISAD_Project/pull/7)) |
| 6 | Text from users was printed as HTML | Fixed ([#9](https://github.com/62070271/BISAD_Project/pull/9)) |
| 7 | Approving a payment was a link, and could happen twice | Fixed ([#11](https://github.com/62070271/BISAD_Project/pull/11)) |
| 8 | A new order's number was found by asking for "the newest order" | Fixed ([#11](https://github.com/62070271/BISAD_Project/pull/11)) |
| 9 | The server trusted the browser's limits | Fixed ([#13](https://github.com/62070271/BISAD_Project/pull/13)) |
| 10 | Only one form is protected against forged requests | Kept, documented |
| 11 | The QR ticket is readable and guessable | Kept, documented |
| 12 | Statuses change only when someone opens a page | Partly fixed ([#11](https://github.com/62070271/BISAD_Project/pull/11), [#13](https://github.com/62070271/BISAD_Project/pull/13)) |
| 13 | The page layout is copied into every page | Kept, documented |
| 14 | Pages mix HTML, SQL and logic, and names follow no convention | Kept, documented |
| 15 | Prices and ticket ids are written into the code | Kept, documented |
| 16 | Old code was commented out instead of deleted | Fixed ([#14](https://github.com/62070271/BISAD_Project/pull/14)) |
| 17 | The repository held uploads, caches and secrets | Fixed ([#3](https://github.com/62070271/BISAD_Project/pull/3)) |
| 18 | Nobody else could run the project | Fixed ([#3](https://github.com/62070271/BISAD_Project/pull/3), [#8](https://github.com/62070271/BISAD_Project/pull/8)) |
| 19 | There were no tests | Fixed ([#8](https://github.com/62070271/BISAD_Project/pull/8)) |
| 20 | Outside files broke, and some were not credited | Partly fixed ([#10](https://github.com/62070271/BISAD_Project/pull/10)) |
| 21 | Commit messages said nothing, and everyone pushed to `main` | Kept in history |

The last section, [Found while fixing](#found-while-fixing), records mistakes made during the 2026 work itself and how they were caught.

## Security

### 1. A real password and real personal data were committed

**What happened.** `TEST/dbserver.php` held the host name, user name and password of a hosted MySQL database. A database export in `TEST/SQL/` contained 15 user accounts, several with the real names, phone numbers and e-mail addresses of group members, and their passwords in plain text. About 140 uploaded pictures were committed too: payment slips, profile photos of real people, and memes.

**Why it matters.** The repository is public. Anyone can read a password that is in it, and personal data cannot be taken back once it has been published.

**Better practice.** Keep settings that differ per machine, and every secret, in a file that git ignores (here `src/config.php`, with `src/config.example.php` as the template), or in environment variables. Use made-up data for demos. Never commit what users upload. If a secret is pushed by mistake, change it at its source: deleting the file does not remove it from the history.

**Status.** Fixed in the current files by [#3](https://github.com/62070271/BISAD_Project/pull/3). The old files are still in the git history and in the `v1.0-coursework-2021` tag. The group decided to keep the history as a record instead of rewriting it.

### 2. Pages did not reliably check who was asking

**What happened.** Each page had its own copy of a role check. The copies had three different bugs: a redirect with `header()` but no `exit`, so the rest of the page still ran; checks that only looked at logged-in users, so the slip approval page was open to anyone; and a page that read the session before starting it, so its check never ran.

**Why it matters.** Anyone who knew the address could approve payment slips.

**Better practice.** Put access control in one file that every page includes first, and make every redirect stop the page (`header()` followed by `exit`). Here that file is `src/auth.php`, and each page starts by naming the role it serves: `require_role('Financial')` on the slip review and summary pages, `require_role('Reception')` on the scanner, and `require_role('Customer')` on the customer's pages.

**Status.** Fixed by [#4](https://github.com/62070271/BISAD_Project/pull/4).

### 3. SQL was built by joining strings

**What happened.** About 40 queries put request values straight into the SQL text, for example `"... WHERE order_id=$order_id"`. Failed queries printed the SQL and the database error on the page.

**Why it matters.** A value such as `1 OR 1=1` becomes part of the statement (SQL injection). The error messages showed table and column names to anyone.

**Better practice.** Use prepared statements for every query, with the values passed separately from the SQL. Log errors on the server and show visitors a short message. Here every query goes through one helper, `db_query()` in `src/dbserver.php`.

**Status.** Fixed by [#5](https://github.com/62070271/BISAD_Project/pull/5).

### 4. Passwords were stored as plain text

**What happened.** Sign-up saved the password as typed, and log in compared it inside the SQL.

**Why it matters.** Anyone who can read the database can read every password, and people reuse passwords on other sites.

**Better practice.** Store `password_hash()` and check with `password_verify()`. Make the column wide enough for the hash (255 characters).

**Status.** Fixed by [#6](https://github.com/62070271/BISAD_Project/pull/6).

### 5. Uploads trusted the file name

**What happened.** The upload handlers kept the extension of the file name the browser sent and saved the file in a folder the web server serves. A PHP script uploaded as a "payment slip" was run by the server when its address was opened.

**Why it matters.** Code that runs on the server can read the database and every file the server can reach.

**Better practice.** Check what a file is from its contents (`getimagesize()` for pictures), let the server choose the file name and extension, and make sure the upload folder never runs scripts.

**Status.** Fixed by [#7](https://github.com/62070271/BISAD_Project/pull/7).

### 6. Text from users was printed as HTML

**What happened.** Names, dates and file names were printed into pages as they were stored. The scanner page also inserted text read from a QR code with `innerHTML`.

**Why it matters.** A user named `<img src=x onerror=alert(1)>` made the browser run that script on every page that showed the name (cross-site scripting).

**Better practice.** Escape every value at the moment it is printed, in the way that fits where it goes: `htmlspecialchars()` for HTML, `json_encode()` for JavaScript. In the browser, use `textContent` instead of `innerHTML` for plain text. Here every printed value goes through `h()` in `src/auth.php`.

**Status.** Fixed by [#9](https://github.com/62070271/BISAD_Project/pull/9).

### 7. Approving a payment was a link, and could happen twice

**What happened.** A finance user approved a slip with a link such as `prove.php?status=Confirm&slipID=5&orderID=9&userID=3`. The order and the customer were taken from the link. Nothing stopped the same slip being approved twice, and the five steps of an approval were not saved together.

**Why it matters.** Another website could make a logged-in finance user's browser open the link (cross-site request forgery). A changed link could pair a slip with someone else's order. Approving twice issued two tickets and counted the sale twice.

**Better practice.**

- Change data only with POST, and require a secret token in the form.
- Take only the id of the thing being acted on from the request, and read everything else from the database.
- Make the check and the change one step, with a conditional `UPDATE` or a row lock (`SELECT ... FOR UPDATE`), because "read, then decide, then write" lets two requests both pass the check.
- Run steps that belong together in a transaction.

**Status.** Fixed by [#11](https://github.com/62070271/BISAD_Project/pull/11).

### 8. A new order's number was found by asking for "the newest order"

**What happened.** After saving an order, the booking code ran `SELECT order_id FROM ORDERS ORDER BY order_id DESC LIMIT 1`. The daily summary used the same pattern to find the newest approval.

**Why it matters.** When two customers book at the same moment, "the newest order" can be the other customer's.

**Better practice.** Use the id the database returns for the row this request inserted: `mysqli_insert_id()`.

**Status.** Fixed by [#11](https://github.com/62070271/BISAD_Project/pull/11).

### 9. The server trusted the browser's limits

**What happened.** The ticket form limits each quantity to 0–35 and the calendar starts at tomorrow, but only in the browser (`min="0" max="35"` in `src/index.php`, and the date picker's `min: 1`). `src/index_back.php` only checks that the four quantities are not all zero. The scanner page compares today with a visit date that the browser sends, not with the date stored for the ticket.

**Why it matters.** A request sent without the form can book -5 tickets, which created an order worth -150.00 baht (-160.50 with VAT), or a visit date in the past. The browser's checks help honest users; they protect nothing.

**Better practice.** Repeat every rule on the server: check that each quantity is a whole number in range and that the date is a real date from tomorrow onward. Read values that are already stored, such as a ticket's visit date, from the database instead of the request.

```php
// src/function.php
function ticket_quantity($value) {
  if ($value === '') {
    return 0;                                   // an empty box means none
  }
  if (!is_plain_id($value) || (int) $value > MAX_TICKETS_PER_TYPE) {
    return false;                               // "-5", "1e3", "2.5", "36", "abc"
  }
  return (int) $value;
}
```

A check like `(int) $value` alone is not enough: PHP reads `"1e3"` as 1000 and `"2.5"` as 2, so the value has to be checked as text first.

**Status.** Fixed by [#13](https://github.com/62070271/BISAD_Project/pull/13). `src/index_back.php` refuses a quantity that is not a whole number from 0 to 35, and a visit date that is not a real date from tomorrow onward, both when the date is picked and again at payment. The scanner reads the visit date from the database.

### 10. Only one form is protected against forged requests

**What happened.** [#11](https://github.com/62070271/BISAD_Project/pull/11) added a token check to the slip approval form. The other forms that change data have none: cancelling an order, uploading a slip, editing the profile (which can change the password without asking for the current one), booking, the scanner, log in and sign-up. Log out is a plain link (`?logout`). The session cookie is sent without the `HttpOnly` and `SameSite` settings.

**Why it matters.** A page on another site can submit these forms with the visitor's session. Current browsers treat a cookie without `SameSite` as `Lax`, which blocks most cross-site form posts, but that is the browser's default, not the application's protection.

**Better practice.** Use the helpers that already exist in `src/auth.php` in every form and handler, make log out a POST, ask for the current password before changing it, and set the cookie options before the session starts:

```php
session_set_cookie_params([
    'httponly' => true,      // scripts in the page cannot read the session cookie
    'samesite' => 'Lax',     // not sent with cross-site form posts
    'secure'   => $on_https, // only over HTTPS when the site uses it
]);
session_start();
```

```php
// in each form
<?php echo csrf_field(); ?>

// at the top of each handler, before anything is changed
require_csrf_token();
```

**Status.** Kept, documented. The pattern is shown on the one form where the risk is highest.

### 11. The QR ticket is readable and guessable

**What happened.** The QR code contains plain text: `confirm id, first name, last name, visit date, quantity` (`createQRcode()` in `src/function.php`). Confirm ids are consecutive numbers. The scanner looks up the ticket by the confirm id alone. QR images are named with `uniqid()`, which is based on the time, and can be opened without logging in.

**Why it matters.** Anyone can make a QR code for the next confirm id, and the customer's name is readable by any phone camera. A name with a comma in it also breaks the scanner, which splits the text on commas.

**Better practice.** Put only a long random value in the QR code, store it with the ticket, and let the scanner look up everything else:

```php
$ticket_code = bin2hex(random_bytes(16));   // 32 random characters, impossible to guess
// save $ticket_code in QR_CODE, and encode only $ticket_code in the image
```

**Status.** Kept, documented.

### 12. Statuses change only when someone opens a page

**What happened.** Two functions in `src/function.php` update the database based on today's date: `auto_update_order_stutus()` fails orders that were not paid in time, and `auto_update_qr_status()` marks old tickets as expired. They run when a page is loaded: the first on the slip page and the order history, the second only on the order history.

**Why it matters.** Until someone opens one of those pages, the database is wrong: an expired ticket still counts as valid, so the scanner accepts it. A rule that exists only in a page load is also easy to bypass. [#11](https://github.com/62070271/BISAD_Project/pull/11) had to repeat the "paid in time" rule in the approval code after a review found a late slip could be approved before the page-load update failed its order. Each of those page loads also runs an `UPDATE` that scans every order.

**Better practice.** Work out time-based states from the dates when they are read (for example, a ticket is expired when its visit date is before today), and check the rule wherever a decision depends on it. If a stored status must change on a date, change it with a scheduled job, not with page views.

**Status.** Partly fixed. The two places where a decision depends on the date now check it themselves: slip approval ([#11](https://github.com/62070271/BISAD_Project/pull/11)) and the scanner, which treats a ticket whose day has passed as expired whatever its stored status says ([#13](https://github.com/62070271/BISAD_Project/pull/13)). The page-load updates are kept as they were, so the stored statuses can still lag behind.

## Code structure

### 13. The page layout is copied into every page

**What happened.** The footer is a 75-line block copied into 10 pages. The `<head>` section and the navigation bar are copied in the same way, with small differences per role.

**Why it matters.** Changing the footer means editing 10 files, and the copies drift apart: `index.php` already has a different version.

**Better practice.** Keep shared parts of the page in their own files and include them:

```php
<?php $page_title = 'Prove Statement'; require 'partials/head.php'; ?>
...
<?php require 'partials/footer.php'; ?>
```

**Status.** Kept, documented. The pages are kept as they were designed in 2021.

### 14. Pages mix HTML, SQL and logic, and names follow no convention

**What happened.**

- Most pages run queries, handle form posts and print HTML in one file.
- The `*_front.php` / `*_back.php` naming is used for some pages only. Other names are `Editprofile.php`, `Profile&QR_Code.php` (an `&` in a file name has to be encoded in a link), and `prove.php` for the slip review page. `Summary_front.php` and `summary_back.php` differ in letter case, which broke links on Linux (fixed in [#10](https://github.com/62070271/BISAD_Project/pull/10)).
- `src/function.php` holds every kind of function: form checks, uploads, orders, QR codes, the daily summary.
- Function names mix styles and contain typos (`emtyInput`, `auto_update_order_stutus`), and some session keys contain a literal dollar sign (`$_SESSION['$date']`).

**Why it matters.** A reader has to open every file to find where something happens, and the same kind of thing is written in different ways.

**Better practice.** Agree on a structure and a naming convention before writing code. Keep the parts apart: templates that only print, handlers that only process a request, and functions that only talk to the database. For anything larger than a course project, a framework such as Laravel or Slim gives that structure from the start.

**Status.** Kept, documented. Restructuring would replace the 2021 code instead of improving it, and this repository is meant to show that code.

### 15. Prices and ticket ids are written into the code

**What happened.** `src/index.php` reads the four tickets by their ids (1, 2, 5 and 6), and `addToSummary()` in `src/function.php` sorts sales by the same ids. The daily summary in `src/Summary_front.php` multiplies the ticket counts by the prices written in the code (30, 150, 150 and 250 baht) and by 1.07 for VAT.

**Why it matters.** Changing a price in the `TICKET` table changes what customers pay but not what the summary shows. Adding a ticket type means editing several files.

**Better practice.** Read prices and ticket types from the database, and loop over them. Store the price on each order line when it is sold, because prices change later. Write a rate such as VAT in one named place.

**Status.** Kept, documented.

### 16. Old code was commented out instead of deleted

**What happened.** Old code was kept by commenting it out instead of deleting it: a whole earlier version of the profile form in `src/Editprofile.php`, an old summary table in `src/Summary_front.php`, a disabled upload form in `src/prove.php`, unused CSS rules, and single lines such as `// header("Location: up_payment.php?ok=bro");`. Some live code could never run: the `back` handler at the end of `src/index_back.php`, a `mysqli_close()` after the `return` statements in two functions of `src/function.php`, and stray `$result;` statements that do nothing.

**Why it matters.** A reader cannot tell what still runs, and commented-out code goes stale: much of it no longer matched the code around it.

**Better practice.** Delete code that is no longer used. Git keeps every old version, so nothing is lost: `git log -p -- <file>` or the `v1.0-coursework-2021` tag shows it.

**Status.** Fixed by [#14](https://github.com/62070271/BISAD_Project/pull/14). It deleted 273 lines across 11 files and added none. Explanatory comments were kept. The pages were compared before and after: once comments and whitespace are ignored, all 39 pages captured are identical.

## Working practice

### 17. The repository held uploads, caches and secrets

**What happened.** The app lived in a folder called `TEST/`. Uploaded pictures, generated QR images, a library's cache and error logs were committed, and there was no `.gitignore`.

**Why it matters.** Files created while the app runs are personal data, noise in every change, and size in the history forever.

**Better practice.** Add a `.gitignore` on the first day, and commit only what a person writes.

**Status.** Fixed by [#3](https://github.com/62070271/BISAD_Project/pull/3).

### 18. Nobody else could run the project

**What happened.** The app connected to a free hosted database with the password in the code. The database came as eight separate exports with no import order, and there was no README.

**Why it matters.** A project that only runs on its authors' setup cannot be checked, reused or shown.

**Better practice.** Write down how to run the project and try those steps on a clean machine. A container setup makes this one command.

**Status.** Fixed by [#3](https://github.com/62070271/BISAD_Project/pull/3) (one schema file, demo data, README) and [#8](https://github.com/62070271/BISAD_Project/pull/8) (Docker).

### 19. There were no tests

**What happened.** The app was checked by clicking through it.

**Why it matters.** Every change risks breaking something that is not clicked that day, and security fixes in particular are easy to get almost right.

**Better practice.** Automate the main flows and the attacks you have fixed, and run them before every merge. `tests/smoke_test.py` does this for all three roles over HTTP. It found several bugs during the 2026 work that reading the code had not (see [Found while fixing](#found-while-fixing)).

**Status.** Fixed by [#8](https://github.com/62070271/BISAD_Project/pull/8). The test does not run automatically on GitHub yet.

### 20. Outside files broke, and some were not credited

**What happened.**

- The scanner loaded its library from rawgit.com, a service that has since closed, so the scanner page stopped working.
- Some links used a different letter case from the file, which works on Windows and breaks on Linux.
- Two pages loaded a script that was never in the repository.
- A third-party date picker and jQuery were stored in a folder named after a group member (`Datepicka_Fong.S.W`), without their licence files.
- Some pictures have no known source, and some are loaded from other people's websites.

**Why it matters.** Pages fail without any change to the code, and the project cannot show that it is allowed to use what it contains.

**Better practice.** Pin outside files to an exact version and add an `integrity` hash. Keep bundled libraries in a neutral folder with their licence. Record the source and licence of every picture. Check links automatically; the smoke test now does.

**Status.** Partly fixed by [#10](https://github.com/62070271/BISAD_Project/pull/10): the scanner library, the letter case and the missing script. The folder name, the licence files and the pictures are not fixed.

### 21. Commit messages said nothing, and everyone pushed to `main`

**What happened.** The 218 commits of 2021 include 47 merges of `main` into `main`, 12 commits called "update" and others called "pic" or "Last push". Everyone worked directly on `main`.

**Why it matters.** The history cannot answer "when did this change, and why", which is what a history is for.

**Better practice.** Write a short message that says what the commit changes. Make each change on its own branch and merge it through a pull request whose description explains it. The work since 2026 is done this way.

**Status.** Kept in history.

## Found while fixing

The 2026 work made its own mistakes. These are the ones that were caught, and what caught them.

**A comment switched off the access checks.** The first version of the comment above `h()` in `src/auth.php` showed an example ending in `?>`. In PHP, `?>` ends the code block even inside a `//` comment, so the rest of `auth.php` was sent to the browser as text and none of its functions existed. `php -l` reported no error, because the file was valid. A comparison of every page before and after the change caught it. *Lesson:* a syntax check proves very little; compare what the pages actually output. The smoke test now fails if a page contains PHP source code.

**The affected-row count was always -1.** The safe approval in [#11](https://github.com/62070271/BISAD_Project/pull/11) checks how many rows an `UPDATE` changed. `mysqli_affected_rows()` returned -1 after `db_query()`, because the count belongs to the prepared statement, which no longer exists when the function returns. Every approval was refused. The first test run found it. *Lesson:* run the code; this was invisible when reading it.

**Prices lost their second decimal.** Moving to prepared statements ([#5](https://github.com/62070271/BISAD_Project/pull/5)) changed the type of the values the database returns: numbers come back as numbers instead of text, so 160.50 printed as 160.5. *Lesson:* changing how data is read can change how it looks. The prices are now formatted explicitly.

**Invalid characters erased whole values.** `htmlspecialchars()` returns an empty string for text that is not valid UTF-8 unless it is given `ENT_SUBSTITUTE`. Copilot's review of [#9](https://github.com/62070271/BISAD_Project/pull/9) found it.

**A late slip could still be approved.** Copilot's review of [#11](https://github.com/62070271/BISAD_Project/pull/11) found that the "pay before the visit date" rule was applied only by the page-load update in lesson 12, so an approval request that arrived first issued a ticket. The same review found that the test helper for simultaneous requests hid errors from its threads.

*Lesson from the last two:* several automated reviewers built on one model had reviewed these changes and missed both problems. A reviewer from a different tool found them. Different reviewers miss different things.

**A NUL byte in the date stopped the page.** The visit date check in [#13](https://github.com/62070271/BISAD_Project/pull/13) passed the posted text straight to `DateTime::createFromFormat()`. On PHP 8 that function throws an error for text containing a NUL byte (`%00` in a request), so `date=2030-12-30%00` showed a fatal error with a file path and stack trace instead of the "pick another date" message. PHP 7.4 just returned `false`, and the tests had passed on both versions because none of them sent a NUL byte. Copilot's review of [#15](https://github.com/62070271/BISAD_Project/pull/15) found it. The date is now matched against a strict pattern before it is parsed. *Lesson:* check the shape of input before handing it to a parser, and test with the bytes an attacker would send, not only with wrong-but-normal values. The same code can fail differently on different PHP versions.

## Versions

| Tag | Contents |
| --- | --- |
| [`v1.0-coursework-2021`](https://github.com/62070271/BISAD_Project/tree/v1.0-coursework-2021) | The project as submitted in 2021 |
| [`v2.0`](https://github.com/62070271/BISAD_Project/tree/v2.0) | The end of the 2026 review: every fix above, the Docker setup, the end-to-end test and this document |

To see everything that changed in the review: [v1.0-coursework-2021...v2.0](https://github.com/62070271/BISAD_Project/compare/v1.0-coursework-2021...v2.0).
