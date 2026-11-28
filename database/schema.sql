-- ============================================================================
-- BISAD zoo ticketing - database schema
--
-- Consolidated from the original per-table phpMyAdmin exports of May 2021
-- (one file per table, with keys and foreign keys added afterwards by ALTER
-- TABLE). Here every key and constraint is written inside its CREATE TABLE.
-- Import: phpMyAdmin > Import tab > choose this file, or from a shell:
--     mysql -u root < database/schema.sql
-- Then load the demo data with database/seed.sql.
-- Re-importing drops and recreates all tables, so any data in them is lost.
-- ============================================================================

CREATE DATABASE IF NOT EXISTS `bisad_zoo` CHARACTER SET utf8mb4 COLLATE utf8mb4_unicode_ci;
USE `bisad_zoo`;

-- Note: all tables use utf8mb4 (the original dumps mixed latin1 and utf8,
-- which cannot store the Thai text the app handles).

SET FOREIGN_KEY_CHECKS = 0;
DROP TABLE IF EXISTS `SUMMARY_ACCOUNT`;
DROP TABLE IF EXISTS `QR_CODE`;
DROP TABLE IF EXISTS `CONFIRM_SLIP`;
DROP TABLE IF EXISTS `ORDER_TICKET`;
DROP TABLE IF EXISTS `SLIP_OF_PAYMENT`;
DROP TABLE IF EXISTS `ORDERS`;
DROP TABLE IF EXISTS `TICKET`;
DROP TABLE IF EXISTS `USER`;
SET FOREIGN_KEY_CHECKS = 1;

-- ----------------------------------------------------------------------------
-- USER: every account (Customer buys tickets, Financial approves payment
-- slips, Reception scans QR codes at the gate).
-- user_password holds a hash made by PHP's password_hash(), not the password
-- itself. It is varchar(255) because a hash is 60 characters today and may get
-- longer when PHP changes its default algorithm (the original column was
-- varchar(50), which would cut a hash short).
-- ----------------------------------------------------------------------------
CREATE TABLE `USER` (
  `user_id` int(5) NOT NULL AUTO_INCREMENT,
  `first_name` varchar(255) NOT NULL,
  `last_name` varchar(255) NOT NULL,
  `Tel` varchar(10) NOT NULL,
  `email` varchar(255) NOT NULL,
  `user_password` varchar(255) NOT NULL,
  `gender` enum('Male','Female') NOT NULL,
  `year_of_birth` varchar(4) NOT NULL,
  `user_type` enum('Customer','Financial','Reception') NOT NULL,
  `user_image` varchar(255) NOT NULL,
  PRIMARY KEY (`user_id`)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci;

-- ----------------------------------------------------------------------------
-- TICKET: the four ticket products (type, price in baht, Thai description).
-- index.php looks up ticket_id 1, 2, 5 and 6, so those ids must exist.
-- ----------------------------------------------------------------------------
CREATE TABLE `TICKET` (
  `ticket_id` int(10) NOT NULL AUTO_INCREMENT,
  `type` enum('Thai_kid','Thai_adult','Foreigner_Adult','Foreigner_kid') NOT NULL,
  `price` int(10) NOT NULL,
  `description` varchar(255) NOT NULL,
  PRIMARY KEY (`ticket_id`)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci;

-- ----------------------------------------------------------------------------
-- ORDERS: one ticket order per row - booking (visit) date, totals with and
-- without VAT, and its status (Unpaid -> In_progress -> Complete or Fail).
-- ----------------------------------------------------------------------------
CREATE TABLE `ORDERS` (
  `order_id` int(10) NOT NULL AUTO_INCREMENT,
  `booking_date` date NOT NULL,
  `total_price` float(10,2) NOT NULL,
  `status` enum('In_progress','Complete','Fail','Unpaid') NOT NULL,
  `total_quantity` int(7) NOT NULL,
  `total_price_and_vat` float(10,2) NOT NULL,
  `user_id` int(7) NOT NULL,
  PRIMARY KEY (`order_id`),
  KEY `fk_user_id` (`user_id`),
  CONSTRAINT `fk_user_id` FOREIGN KEY (`user_id`) REFERENCES `USER` (`user_id`)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci;

-- ----------------------------------------------------------------------------
-- SLIP_OF_PAYMENT: the payment slip image a customer uploads for an order;
-- is_check becomes '1' once the Financial user has reviewed it.
-- DEFAULT '0' was added here: the upload code inserts a slip without is_check,
-- which only works on servers that are not in strict SQL mode.
-- ----------------------------------------------------------------------------
CREATE TABLE `SLIP_OF_PAYMENT` (
  `slip_id` int(7) NOT NULL AUTO_INCREMENT,
  `picture` varchar(255) NOT NULL,
  `time_stamp` date NOT NULL,
  `is_check` enum('0','1') NOT NULL DEFAULT '0',
  `order_id` int(5) NOT NULL,
  PRIMARY KEY (`slip_id`),
  KEY `fk_slip_order_id` (`order_id`),
  CONSTRAINT `fk_order_id_slip` FOREIGN KEY (`order_id`) REFERENCES `ORDERS` (`order_id`)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci;

-- ----------------------------------------------------------------------------
-- ORDER_TICKET: line items of an order (how many of each ticket type).
-- ----------------------------------------------------------------------------
CREATE TABLE `ORDER_TICKET` (
  `order_id` int(11) NOT NULL,
  `ticket_id` int(11) NOT NULL,
  `quantity` int(5) NOT NULL,
  PRIMARY KEY (`order_id`,`ticket_id`),
  KEY `fk_ticket_id` (`ticket_id`),
  CONSTRAINT `fk_order_id` FOREIGN KEY (`order_id`) REFERENCES `ORDERS` (`order_id`),
  CONSTRAINT `fk_ticket_id` FOREIGN KEY (`ticket_id`) REFERENCES `TICKET` (`ticket_id`)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci;

-- ----------------------------------------------------------------------------
-- CONFIRM_SLIP: a row is added when the Financial user approves a slip; its
-- confirm_id is what the QR code and the daily summary refer to.
-- ----------------------------------------------------------------------------
CREATE TABLE `CONFIRM_SLIP` (
  `confirm_id` int(11) NOT NULL AUTO_INCREMENT,
  `slip_id` int(5) NOT NULL,
  PRIMARY KEY (`confirm_id`),
  KEY `fk_slip_id` (`slip_id`),
  CONSTRAINT `fk_slip_id` FOREIGN KEY (`slip_id`) REFERENCES `SLIP_OF_PAYMENT` (`slip_id`)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci;

-- ----------------------------------------------------------------------------
-- QR_CODE: the generated entry QR code (image file name) for an approved
-- order. qrcode_status: '1' = valid, '0' = already scanned, '2' = expired.
-- ----------------------------------------------------------------------------
CREATE TABLE `QR_CODE` (
  `qr_id` int(7) NOT NULL AUTO_INCREMENT,
  `confirm_id` int(7) NOT NULL,
  `qrcode_status` enum('0','1','2') NOT NULL,
  `qr_code` varchar(255) NOT NULL,
  `user_id` int(10) NOT NULL,
  PRIMARY KEY (`qr_id`),
  KEY `fk_confirm_slip` (`confirm_id`),
  KEY `fk_qrcode_user` (`user_id`),
  CONSTRAINT `fk_confirm_id` FOREIGN KEY (`confirm_id`) REFERENCES `CONFIRM_SLIP` (`confirm_id`),
  CONSTRAINT `fk_user_id_qr` FOREIGN KEY (`user_id`) REFERENCES `USER` (`user_id`)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci;

-- ----------------------------------------------------------------------------
-- SUMMARY_ACCOUNT: one row per approved order (income and ticket counts by
-- type), summed per booking date on the Summary page.
-- ----------------------------------------------------------------------------
CREATE TABLE `SUMMARY_ACCOUNT` (
  `summary_id` int(5) NOT NULL AUTO_INCREMENT,
  `confirm_id` int(5) NOT NULL,
  `date_booking` date NOT NULL,
  `income` float(8,2) NOT NULL,
  `count_of_sale_ticket` int(8) NOT NULL,
  `count_thai_kid_ticket` int(8) NOT NULL,
  `count_thai_adult_ticket` int(8) NOT NULL,
  `count_foreigner_kid_ticket` int(8) NOT NULL,
  `count_foreigner_adult_ticket` int(8) NOT NULL,
  PRIMARY KEY (`summary_id`),
  KEY `fk_confirm_id` (`confirm_id`),
  CONSTRAINT `fk_confirm_id_summary` FOREIGN KEY (`confirm_id`) REFERENCES `CONFIRM_SLIP` (`confirm_id`)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci;
